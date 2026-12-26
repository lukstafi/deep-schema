(** E4 predicts all twelve next bins within an utterance. Fit cuts on training frames
    only. An action labels the frame it produces, with the middle frame of an odd
    utterance in the first half. Each utterance starts fresh state, retaining the learned
    weights. Freeze by omitting updates, still stepping the cell. No speaker identity or
    continuous value reaches a head. *)

let sensors = 12
let bins = 5
let outputs = sensors * bins

let fit train =
  let frames = Array.concat (Array.to_list train) in
  Array.init sensors (fun i ->
      let column = Array.map (fun frame -> frame.(i)) frames in
      Array.sort Float.compare column;
      (* Upper endpoint of each fifth, using the nearest rank. *)
      Array.init (bins - 1) (fun k ->
          column.((((k + 1) * Array.length column) - 1) / bins)))

let encode edges frame =
  Array.mapi
    (fun i x -> Array.fold_left (fun n edge -> if x > edge then n + 1 else n) 0 edges.(i))
    frame

let action length t = if 2 * t < length then 0 else 1

let indicators frame =
  let x = Array.make outputs 0. in
  Array.iteri (fun i value -> x.((i * bins) + value) <- 1.) frame;
  x

let pair_count = sensors * (sensors - 1) / 2 * bins * bins

let pairs frame =
  let x = Array.make pair_count 0. in
  for j = 1 to sensors - 1 do
    for i = 0 to j - 1 do
      let pair = (j * (j - 1) / 2) + i in
      x.((((pair * bins) + frame.(i)) * bins) + frame.(j)) <- 1.
    done
  done;
  x

let head_rate = 0.2
let cell_rate = 0.01
let width = 16
let inputs = outputs + 2

(* A cell step returns the extra features and a backward pass for this frame.
   The weights outlive the episode, the sensitivities and history do not. *)
let descend = Array.map2 (Array.map2 (fun w grad -> w -. (cell_rate *. grad)))

let trace ~seed =
  let module T = Cell.Trace in
  let weights = ref (T.init ~seed ~inputs ~width) in
  fun () ->
    let state = ref (T.start !weights) in
    fun x ->
      state := T.step !weights !state x;
      let update dh =
        let d = T.gradient !state ~dh in
        weights :=
          {
            candidate = descend !weights.candidate d.candidate;
            gate = descend !weights.gate d.gate;
          }
      in
      (!state.h, update)

let gru ~seed =
  let module G = Cell.Gru in
  let weights = ref (G.init ~seed ~inputs ~width) in
  fun () ->
    let state = ref (G.start !weights) in
    fun x ->
      state := G.step !weights !state x;
      let update dh =
        let d = G.gradient !state ~dh in
        weights :=
          {
            candidate = descend !weights.candidate d.candidate;
            update = descend !weights.update d.update;
            reset = descend !weights.reset d.reset;
          }
      in
      (!state.h, update)

type prediction = { values : float array; learn : float array -> unit }

type arm = {
  name : string;
  parameters : int;
  start : unit -> previous:int -> action:int -> int array -> prediction;
}

let repeat =
  {
    name = "repeat";
    parameters = 0;
    start =
      (fun () ~previous:_ ~action:_ frame ->
        { values = indicators frame; learn = ignore });
  }

(* One-step GQ has no bootstrap or correction. Take its prediction update
   directly, normalising by feature energy so adding 66 active pairs does
   not multiply the size of a step. Differentiate half the summed squared
   error through the old readout before changing any of its weights. *)
let linear name ~extra ~cell_parameters source =
  let n = 1 + outputs + extra in
  let heads = Array.init 2 (fun _ -> Array.make_matrix outputs n 0.) in
  let start () =
    let step = source () in
    fun ~previous ~action frame ->
      let current = indicators frame in
      let features, backward = step ~previous frame current in
      let x = Array.concat [ [| 1. |]; current; features ] in
      let weights = heads.(action) in
      let values = Array.map (Gq.dot x) weights in
      let learn target =
        let alpha = head_rate /. Gq.dot x x in
        let dh = Array.make (if cell_parameters = 0 then 0 else extra) 0. in
        Array.iteri
          (fun i row ->
            let error = values.(i) -. target.(i) in
            Array.iteri (fun j d -> dh.(j) <- d +. (error *. row.(1 + outputs + j))) dh;
            Array.iteri (fun j w -> row.(j) <- w -. (alpha *. error *. x.(j))) row)
          weights;
        backward dh
      in
      { values; learn }
  in
  { name; parameters = (2 * outputs * n) + cell_parameters; start }

let recurrent name cell_parameters init =
  linear name ~extra:width ~cell_parameters (fun () ->
      let step = init () in
      fun ~previous _ current ->
        let a = Array.init 2 (fun i -> if i = previous then 1. else 0.) in
        step (Array.append current a))

let arms seed =
  [
    repeat;
    linear "current" ~extra:0 ~cell_parameters:0 (fun () ~previous:_ _ _ ->
        ([||], ignore));
    linear "pairs" ~extra:pair_count ~cell_parameters:0 (fun () ~previous:_ frame _ ->
        (pairs frame, ignore));
    recurrent "trace" (2 * width * (inputs + 1)) (trace ~seed);
    recurrent "gru" (3 * width * (inputs + 1 + width)) (gru ~seed);
  ]

let columns = [| "wrong"; "log_loss"; "outside" |]

let score values next =
  let wrong = ref 0 and loss = ref 0. and outside = ref 0 in
  Array.iteri
    (fun i actual ->
      let best = ref 0 in
      for b = 0 to bins - 1 do
        let p = values.((i * bins) + b) in
        if not (Float.is_finite p) then failwith "Non-finite speech prediction";
        if p > values.((i * bins) + !best) then best := b;
        if p < 0. || p > 1. then incr outside;
        let clipped = Float.min 0.999 (Float.max 0.001 p) in
        loss := !loss -. log (if b = actual then clipped else 1. -. clipped)
      done;
      if !best <> actual then incr wrong)
    next;
  [|
    float !wrong /. float sensors; !loss /. float outputs; float !outside /. float outputs;
  |]

let run arm ~learn utterances =
  let steps = Array.fold_left (fun n u -> n + Array.length u - 1) 0 utterances in
  let tally = Tally.create ~columns ~steps ~block:100 in
  let step = ref 0 in
  Array.iter
    (fun frames ->
      let predict = arm.start () and half = action (Array.length frames) in
      for t = 0 to Array.length frames - 2 do
        let p = predict ~previous:(half t) ~action:(half (t + 1)) frames.(t) in
        let next = frames.(t + 1) in
        Tally.add tally ~step:!step (score p.values next);
        if learn then p.learn (indicators next);
        incr step
      done)
    utterances;
  tally
