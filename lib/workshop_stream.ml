open Workshop
(** E2 packs each action/outcome pair in one byte up to 64 drawers, where every pair fits,
    and in two bytes, low byte first, above that. [generate] writes this format and
    [reader] reads it. [sampler] gives the same pairs as integers at any size. Sampling
    tabulates the kernel in its original order. The tracker sees only pairs. Its marginals
    are for the scorer and the oracle, never for discovery. *)

let table p state action =
  let row = List.map (fun (s, o, q) -> ((s, o), q)) (p.world.kernel state action) in
  let d = Z.to_int (World.denominator row) in
  Array.init d (fun i -> World.choose row (Z.of_int i))

(* Moves [state] on in place. *)
let sampler_from rng w state =
  let rows =
    Array.map
      (fun p ->
        Array.init p.world.n_states (fun s -> Array.init (elsewhere p + 1) (table p s)))
      w.parts
  in
  fun () ->
    let action = sample_action rng w in
    let part, local = w.routes.(action) in
    let obs = ref 0 in
    Array.iteri
      (fun i p ->
        let row = rows.(i).(state.(i)).(if i = part then local else elsewhere p) in
        let s, o =
          row.(if Array.length row = 1 then 0 else Random.State.int rng (Array.length row))
        in
        state.(i) <- s;
        if i = part then obs := o)
      w.parts;
    Items.pair_index ~action ~obs:!obs

let sampler w seed =
  let rng = Random.State.make [| seed |] in
  sampler_from rng w (start rng w)

let bytes_per_pull w = if 2 * n_actions w <= 256 then 1 else 2

(** The next [length] pairs of a sampler, packed. *)
let pack w next length =
  let width = bytes_per_pull w in
  let stream = Bytes.create (width * length) in
  for i = 0 to length - 1 do
    if width = 1 then Bytes.set_uint8 stream i (next ())
    else Bytes.set_uint16_le stream (2 * i) (next ())
  done;
  Bytes.unsafe_to_string stream

let generate w seed length = pack w (sampler w seed) length

let reader w stream =
  if bytes_per_pull w = 1 then String.get_uint8 stream
  else fun i -> String.get_uint16_le stream (2 * i)

let hosts w =
  Array.to_list
    (Array.mapi
       (fun a (i, j) -> if j = 0 && w.parts.(i).kind <> Coin then Some a else None)
       w.routes)
  |> List.filter_map Fun.id

type tracker = { w : t; belief : float array; decay : float array; positive : bool array }

let tracker w =
  let belief =
    Array.map (fun p -> if p.kind = Coin then 0.5 else Q.to_float p.initial.(1)) w.parts
  in
  let decay =
    Array.map
      (fun p ->
        let changed =
          List.fold_left
            (fun a (s, _, q) -> if s = 1 then a +. Q.to_float q else a)
            0.
            (p.world.kernel 0 (elsewhere p))
        in
        if p.kind = Convention then 1. -. (2. *. changed) else 1. -. changed)
      w.parts
  in
  let positive =
    Array.map
      (fun (i, a) ->
        Q.equal
          (World.likelihood w.parts.(i).world
             ~state:(w.parts.(i).world.n_states - 1)
             ~action:a ~obs:1)
          Q.one)
      w.routes
  in
  { w; belief; decay; positive }

let answer t action =
  let p = t.belief.(fst t.w.routes.(action)) in
  if t.positive.(action) then p else 1. -. p

let advance t ~action ~obs =
  let selected = fst t.w.routes.(action) in
  Array.iteri
    (fun i p ->
      let chosen = i = selected in
      let d = t.decay.(i) in
      match p.kind with
      | Coin -> ()
      | Convention ->
          let y =
            if chosen then float (Bool.to_int (t.positive.(action) = (obs = 1)))
            else t.belief.(i)
          in
          t.belief.(i) <- 0.5 +. (d *. (y -. 0.5))
      | Sticking ->
          t.belief.(i) <- (1. -. (d *. if chosen then 1. else 1. -. t.belief.(i))))
    t.w.parts

let block = 10000

(** Where the scored blocks of a run start, and whether each is on the doubling grid.
    [per] is the number of starts in each doubling. A multiple of 4 keeps every start of
    the default grid. *)
let checkpoints ?(per = 4) steps =
  let rec loop j =
    let at = int_of_float (Float.round (1000. *. (2. ** (float j /. float per)))) in
    if at + block > steps then [] else (at, j mod per = 0) :: loop (j + 1)
  in
  loop 0

let selection steps t = t >= steps / 2 && (t - (steps / 2)) mod 100 = 0

let arrival ~threshold blocks =
  List.fold_left
    (fun start (at, d) ->
      if Q.lt (Q.of_float d) threshold then if start = None then Some at else start
      else None)
    None blocks
