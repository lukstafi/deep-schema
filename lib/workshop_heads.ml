(** Only the pulled handle has a label. A cell learns from the old readout derivative
    before consuming that pair. Normalisation affects the readout step only. *)
type clock = Global | Visits | Constant | Pair

let rate clock ~initial ~time ~visits ~pair =
  match clock with
  | Constant -> Discovery.growth_step
  | _ ->
      Items.rate initial (match clock with Global -> time | Pair -> pair | _ -> visits)

type shrink = Plain | Hold of int | Length of int

type heads = {
  rows : Gq.t array;
  visits : int array;
  clock : clock;
  shrink : shrink;
  magnitude : float array;
  since : int array array;
  mean : float array;
  seen : int array;
}
(** A head's step shrinks with [visits], the pulls of its handle since its clock last
    started. [since] is empty unless every weight has its own clock. It then keeps, for
    each head and weight, the visits at which that clock started.

    [mean] and [seen] are empty unless the heads are centred. They then hold the mean of
    each input over the pulls since it took its place, and the number of these pulls. A
    centred head learns on its inputs less their means. That shortens the input, whose
    squared length divides the step, by what never tells the head anything. The weights
    still read the plain inputs, so no answer moves when a mean does. A new start of the
    steps leaves the means alone.

    [shrink] says how the step of a centred head goes down with its visits n. The squared
    length S of its input divides the step, and S grows with the items. So with many items
    a [Plain] step, 0.1 / (S (1 + n / 1000)), is small before the head has learned to read
    them. [Hold c] counts n only from the visit after the first c for each input in use,
    and keeps the full 0.1 / S until then. [Length c] takes 0.1 / (S + n / c), which goes
    down more slowly the longer the input is. *)

let create ?(each = false) ?(centred = false) ?(shrink = Plain) actions dim clock =
  if each && clock <> Visits then invalid_arg "a clock for each weight counts visits";
  if each && centred then invalid_arg "centred heads have one clock each";
  (match shrink with
  | Plain -> ()
  | (Hold _ | Length _) when clock <> Visits || not centred ->
      invalid_arg "another way to shrink needs centred heads that count visits"
  | Hold c when c < 0 -> invalid_arg "a hold cannot be negative"
  | Length c when c <= 0 -> invalid_arg "a length needs labels"
  | Hold _ | Length _ -> ());
  let rows =
    Array.init actions (fun _ ->
        let h = Gq.create (dim + 1) in
        h.theta.(0) <- 0.5;
        h)
  in
  {
    rows;
    visits = Array.make actions 0;
    clock;
    shrink;
    magnitude = Array.make dim 0.;
    since = (if each then Array.init actions (fun _ -> Array.make (dim + 1) 0) else [||]);
    mean = (if centred then Array.make dim 0. else [||]);
    seen = (if centred then Array.make dim 0 else [||]);
  }

(* A weight's clock counts from a number of visits, so it has to go back with them. *)
let restart_head h a =
  h.visits.(a) <- 0;
  if h.since <> [||] then Array.fill h.since.(a) 0 (Array.length h.since.(a)) 0

let restart h = Array.iteri (fun a _ -> restart_head h a) h.visits

(** Start the clocks of input [i] and of the bias again, in every head. The bias goes with
    it because items are not centred: a head that takes up an item has to move both. *)
let restart_input h i =
  Array.iteri
    (fun a since ->
      since.(0) <- h.visits.(a);
      since.(i + 1) <- h.visits.(a))
    h.since

let reset h i =
  Array.iter
    (fun (row : Gq.t) ->
      row.theta.(i + 1) <- 0.;
      row.w.(i + 1) <- 0.)
    h.rows;
  h.magnitude.(i) <- 0.;
  if h.mean <> [||] then (
    h.mean.(i) <- 0.;
    h.seen.(i) <- 0)

(** Every centred input's mean starts again, from its next value. No weight moves. *)
let restart_means h =
  Array.fill h.mean 0 (Array.length h.mean) 0.;
  Array.fill h.seen 0 (Array.length h.seen) 0

(** Take out input [i]. Every head goes on as if the input stayed at [value], so that
    share goes to the bias, and the inputs after it move up by one. No answer changes if
    the input has had this value at every step it was read.

    This holds for centred heads too, since their weights read the plain inputs. The mean
    goes with its input, and the other means go on. The answers at the input's mean and at
    [value] differ by the weight times the distance of the two. *)
let drop h i ~value =
  if h.since <> [||] then invalid_arg "a clock for each weight stays with its input";
  let close a i ~empty =
    let last = Array.length a - 1 in
    Array.blit a (i + 1) a i (last - i);
    a.(last) <- empty
  in
  let fold w =
    w.(0) <- w.(0) +. (value *. w.(i + 1));
    close w (i + 1) ~empty:0.
  in
  Array.iter
    (fun (row : Gq.t) ->
      fold row.theta;
      fold row.w)
    h.rows;
  close h.magnitude i ~empty:0.;
  if h.mean <> [||] then (
    close h.mean i ~empty:0.;
    close h.seen i ~empty:0)

(* The one-step update on the bias and the inputs less their means, written for weights
   that read the plain inputs. What the centring takes from an input goes to the bias. *)
let learn_centred h (row : Gq.t) ~x ~c ~step =
  let size = ref 1. and bias = ref 1. in
  Array.iteri
    (fun i m ->
      h.seen.(i) <- h.seen.(i) + 1;
      let m = m +. ((x.(i + 1) -. m) /. float h.seen.(i)) in
      h.mean.(i) <- m;
      let d = x.(i + 1) -. m in
      size := !size +. (d *. d);
      bias := !bias -. (m *. d);
      row.e.(i + 1) <- d)
    h.mean;
  row.e.(0) <- !bias;
  let alpha = step !size in
  let delta = c -. Gq.answer row x and auxiliary = Gq.dot row.w x in
  Array.iteri
    (fun i e ->
      row.theta.(i) <- row.theta.(i) +. (alpha *. delta *. e);
      row.w.(i) <- row.w.(i) +. (alpha *. (delta -. auxiliary) *. e))
    row.e

(* The step of a centred head, whose input has the squared length [size]. *)
let centred_step h rate ~used ~visits size =
  match h.shrink with
  | Plain -> rate visits /. size
  | Hold c -> rate (max 0 (visits - (c * used))) /. size
  | Length c -> 0.1 /. (size +. (float visits /. float c))

(** [used] is the number of inputs in use. Only [Hold] reads it. *)
let learn ?(used = 0) h ~time ~action ~obs ~x ~prune =
  let row = h.rows.(action) in
  h.visits.(action) <- h.visits.(action) + 1;
  let rate visits = rate h.clock ~initial:0.1 ~time ~visits ~pair:0 in
  let account sign =
    if prune then
      Array.iteri
        (fun i v -> h.magnitude.(i) <- v +. (sign *. abs_float row.theta.(i + 1)))
        h.magnitude
  in
  account (-1.);
  let c = float obs in
  (if h.mean <> [||] then
     learn_centred h row ~x ~c ~step:(centred_step h rate ~used ~visits:h.visits.(action))
   else
     let size = max 1. (Gq.dot x x) in
     if h.since = [||] then
       let alpha = rate h.visits.(action) /. size in
       ignore (Gq.one_step row ~x ~c ~alpha ~alpha_w:alpha)
     else
       let since = h.since.(action) in
       let alpha i = rate (h.visits.(action) - since.(i)) /. size in
       Gq.trace row ~x ~gamma:0. ~lambda:0. ~rho:0.;
       ignore
         (Gq.update_each row ~x ~x_next:x ~c ~gamma_next:0. ~lambda:0. ~alpha
            ~alpha_w:alpha));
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
