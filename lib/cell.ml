(** Float64 state sources for one stream. [init ~seed ~inputs ~width] draws each affine
    row uniformly within ±1/sqrt(fan-in), with zero bias. The generator uses [| seed; 1 |]
    to distinguish initialization from the world stream in [Run.run]. [start weights]
    begins an episode at zero (or a supplied constant [~h]). [step weights state x]
    consumes one valid input, returning fresh state. Read [state.h] before updating
    weights. Skip padding by keeping the state. Treat weights and states as immutable,
    allocating fresh weights of the same shape for updates. The caller may reuse the input
    buffer.

    Each matrix has one row per channel. Columns are the inputs in order, then the bias,
    then (for Gru only) the previous state. The candidate's recurrent columns read the
    reset-gated state. The update gate weights the new candidate. Compute both sigmoid(x)
    and its complement sigmoid(-x) directly, so a gate rounded to one still has a small
    complement for the carry and the derivative.

    [gradient state ~dh] takes the loss derivative with respect to the latest h and
    returns the parameter derivatives in weight layout. Inputs are given. Trace carries
    the whole history, Gru the last eight steps with the incoming state held fixed. At
    frozen weights these are shared-weight gradients. Across online updates each step uses
    its own forward weights and the contributions are summed, so older contributions can
    be stale. The caller owns the readout, loss and optimizer. *)

type matrix = float array array

let affine rng ~inputs ~width ~recurrent =
  let fan_in = inputs + recurrent in
  let bound = 1. /. sqrt (float fan_in) in
  Array.init width (fun _ ->
      Array.init (fan_in + 1) (fun j ->
          if j = inputs then 0. else Random.State.float rng (2. *. bound) -. bound))

let generator ~seed ~inputs ~width =
  if inputs <= 0 || width <= 0 then invalid_arg "Cell.init: nonpositive dimension";
  Random.State.make [| seed; 1 |]

let check_length size x =
  if Array.length x <> size then invalid_arg "Cell: vector length mismatch"

let initial width = function
  | None -> Array.make width 0.
  | Some h ->
      check_length width h;
      Array.copy h

type gate = { value : float; complement : float }

let sigmoid x =
  let e = exp (-.abs_float x) in
  let small = e /. (1. +. e) and large = 1. /. (1. +. e) in
  if x < 0. then { value = small; complement = large }
  else { value = large; complement = small }

let slope g = g.value *. g.complement

let activate f weights x =
  Array.map
    (fun row ->
      check_length (Array.length row) x;
      f (Gq.dot row x))
    weights

let mix h g u =
  Array.mapi (fun i old -> (g.(i).complement *. old) +. (g.(i).value *. u.(i))) h

module Trace = struct
  type weights = { candidate : matrix; gate : matrix }
  type state = { h : float array; sensitivity : weights }

  let init ~seed ~inputs ~width =
    let rng = generator ~seed ~inputs ~width in
    let draw () = affine rng ~inputs ~width ~recurrent:0 in
    let candidate = draw () in
    { candidate; gate = draw () }

  let start ?h weights =
    let width = Array.length weights.candidate in
    let zeros () = Array.make_matrix width (Array.length weights.candidate.(0)) 0. in
    { h = initial width h; sensitivity = { candidate = zeros (); gate = zeros () } }

  let step weights state x =
    let h = state.h in
    check_length (Array.length weights.candidate) h;
    let x = Array.append x [| 1. |] in
    let u = activate tanh weights.candidate x and g = activate sigmoid weights.gate x in
    (* Each row affects only its own channel. The old sensitivity decays just like h. *)
    let carry p local =
      Array.mapi
        (fun i row ->
          let d = local i in
          Array.map2 (fun old xj -> (g.(i).complement *. old) +. (d *. xj)) row x)
        p
    in
    let candidate =
      carry state.sensitivity.candidate (fun i -> g.(i).value *. (1. -. (u.(i) *. u.(i))))
    and gate = carry state.sensitivity.gate (fun i -> slope g.(i) *. (u.(i) -. h.(i))) in
    { h = mix h g u; sensitivity = { candidate; gate } }

  let gradient state ~dh =
    let scale = Array.map2 (fun d row -> Array.map (( *. ) d) row) dh in
    { candidate = scale state.sensitivity.candidate; gate = scale state.sensitivity.gate }
end

module Gru = struct
  type weights = { candidate : matrix; update : matrix; reset : matrix }

  type frame = {
    weights : weights;
    gates_input : float array;
    candidate_input : float array;
    r : gate array;
    z : gate array;
    u : float array;
  }

  type state = { h : float array; inputs : int; recent : frame list }

  let init ~seed ~inputs ~width =
    let rng = generator ~seed ~inputs ~width in
    let draw () = affine rng ~inputs ~width ~recurrent:width in
    let candidate = draw () in
    let update = draw () in
    { candidate; update; reset = draw () }

  let start ?h weights =
    let width = Array.length weights.candidate in
    let inputs = Array.length weights.candidate.(0) - width - 1 in
    { h = initial width h; inputs; recent = [] }

  let horizon = 8

  let step weights state x =
    let h = state.h in
    check_length (Array.length weights.candidate) h;
    check_length state.inputs x;
    let gates_input = Array.concat [ x; [| 1. |]; h ] in
    let r = activate sigmoid weights.reset gates_input
    and z = activate sigmoid weights.update gates_input in
    (* Reset before the recurrent matrix: U (r × h). *)
    let candidate_input =
      Array.concat [ x; [| 1. |]; Array.map2 (fun gate v -> gate.value *. v) r h ]
    in
    let u = activate tanh weights.candidate candidate_input in
    let frame = { weights; gates_input; candidate_input; r; z; u } in
    let rec take n = function
      | [] -> []
      | _ when n = 0 -> []
      | f :: rest -> f :: take (n - 1) rest
    in
    { state with h = mix h z u; recent = frame :: take (horizon - 1) state.recent }

  let gradient state ~dh =
    let width = Array.length state.h and offset = state.inputs + 1 in
    check_length width dh;
    let zeros () = Array.make_matrix width (offset + width) 0. in
    let grad = { candidate = zeros (); update = zeros (); reset = zeros () } in
    (* Add the outer product for this use of a matrix, and propagate through
       its recurrent columns into the derivative of the recurrent input. *)
    let backward matrix dm x delta dst =
      Array.iteri
        (fun i row ->
          let d = delta i in
          Array.iteri (fun j xj -> row.(j) <- row.(j) +. (d *. xj)) x;
          for j = 0 to width - 1 do
            dst.(j) <- dst.(j) +. (d *. matrix.(i).(offset + j))
          done)
        dm
    in
    let back dh { weights; gates_input; candidate_input; r; z; u } =
      let old i = gates_input.(offset + i) in
      let drh = Array.make width 0. in
      backward weights.candidate grad.candidate candidate_input
        (fun i -> dh.(i) *. z.(i).value *. (1. -. (u.(i) *. u.(i))))
        drh;
      let prev =
        Array.init width (fun i ->
            (dh.(i) *. z.(i).complement) +. (drh.(i) *. r.(i).value))
      in
      backward weights.reset grad.reset gates_input
        (fun i -> drh.(i) *. old i *. slope r.(i))
        prev;
      backward weights.update grad.update gates_input
        (fun i -> dh.(i) *. (u.(i) -. old i) *. slope z.(i))
        prev;
      prev
    in
    ignore (List.fold_left back dh state.recent);
    grad
end
