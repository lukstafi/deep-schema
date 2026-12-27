(** Only the pulled handle has a label. A cell learns from the old readout derivative
    before consuming that pair. Normalisation affects the readout step only. *)
type clock = Global | Visits | Constant | Pair

let rate clock ~initial ~time ~visits ~pair =
  match clock with
  | Constant -> Discovery.growth_step
  | _ ->
      Items.rate initial (match clock with Global -> time | Pair -> pair | _ -> visits)

type heads = {
  rows : Gq.t array;
  visits : int array;
  clock : clock;
  magnitude : float array;
}

let create actions dim clock =
  let rows =
    Array.init actions (fun _ ->
        let h = Gq.create (dim + 1) in
        h.theta.(0) <- 0.5;
        h)
  in
  { rows; visits = Array.make actions 0; clock; magnitude = Array.make dim 0. }

let reset h i =
  Array.iter
    (fun (row : Gq.t) ->
      row.theta.(i + 1) <- 0.;
      row.w.(i + 1) <- 0.)
    h.rows;
  h.magnitude.(i) <- 0.

let learn h ~time ~action ~obs ~x ~prune =
  let row = h.rows.(action) in
  h.visits.(action) <- h.visits.(action) + 1;
  let alpha =
    rate h.clock ~initial:0.1 ~time ~visits:h.visits.(action) ~pair:0
    /. max 1. (Gq.dot x x)
  in
  let account sign =
    if prune then
      Array.iteri
        (fun i v -> h.magnitude.(i) <- v +. (sign *. abs_float row.theta.(i + 1)))
        h.magnitude
  in
  account (-1.);
  ignore (Gq.one_step row ~x ~c:(float obs) ~alpha ~alpha_w:alpha);
  account 1.

type source = {
  dim : int;
  parameters : int;
  read : float array -> unit;
  advance : int -> int -> float array -> unit;
}

let cell ~gru ~actions ~seed ~initial =
  let inputs = 2 * actions and width = actions / 4 in
  let module T = Cell.Trace in
  let module G = Cell.Gru in
  let make init start value gradient descend step parameters =
    let weights = ref (init ~seed ~inputs ~width) in
    let state = ref (start !weights) in
    let read x = Array.blit (value !state) 0 x 1 width in
    let advance time pair dh =
      (if time > 0 then
         let alpha = initial /. (1. +. (float time /. (1000. *. float actions))) in
         weights := descend (Items.descend alpha) !weights (gradient !state ~dh));
      state := step !weights !state (Context.one_hot inputs pair)
    in
    { dim = width; parameters; read; advance }
  in
  if gru then
    make G.init
      (fun w -> G.start w)
      (fun (s : G.state) -> s.h)
      G.gradient
      (fun f (w : G.weights) (g : G.weights) ->
        G.
          {
            candidate = f w.candidate g.candidate;
            reset = f w.reset g.reset;
            update = f w.update g.update;
          })
      G.step
      (3 * width * (inputs + 1 + width))
  else
    make T.init
      (fun w -> T.start w)
      (fun (s : T.state) -> s.h)
      T.gradient
      (fun f (w : T.weights) (g : T.weights) ->
        T.{ candidate = f w.candidate g.candidate; gate = f w.gate g.gate })
      T.step
      (2 * width * (inputs + 1))

let derivative row error =
  Array.init (Array.length row.Gq.theta - 1) (fun i -> error *. row.theta.(i + 1))
