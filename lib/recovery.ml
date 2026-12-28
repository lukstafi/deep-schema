(** A supplied host learns which actions deserve their own lines from past pairs and host
    outcomes only. The driver can supply a mask instead for controls. The pooled line fits
    the previous value, even when that value came from a projected line. Projection
    affects prediction only. The raw coefficients and inverse covariance always describe
    the same regression. *)

type evidence = {
  counts : int array;
  opens : int array;
  mutable labels : int;
  mutable successes : int;
}

let evidence actions =
  {
    counts = Array.make (2 * actions) 0;
    opens = Array.make (2 * actions) 0;
    labels = 0;
    successes = 0;
  }

type history = { times : int array; pairs : int array }

let history actions = { times = Array.make actions (-1); pairs = Array.make actions 0 }

let remember h time pair =
  h.times.(pair / 2) <- time;
  h.pairs.(pair / 2) <- pair

let observe e h time obs =
  e.labels <- e.labels + 1;
  e.successes <- e.successes + obs;
  Array.iteri
    (fun a at ->
      if at >= 0 && time - at <= 16 then (
        let p = h.pairs.(a) in
        e.counts.(p) <- e.counts.(p) + 1;
        e.opens.(p) <- e.opens.(p) + obs))
    h.times

let select e threshold a =
  let p = 2 * a in
  let deviation i =
    abs_float
      ((float e.opens.(i) /. float e.counts.(i)) -. (float e.successes /. float e.labels))
  in
  e.counts.(p) >= 24
  && e.counts.(p + 1) >= 24
  && (deviation p +. deviation (p + 1)) *. 0.5 > threshold

type covariance = { mutable a : float; mutable b : float; mutable d : float }

let prior () = { a = 10.; b = 0.; d = 10. }

let squares p theta ~c ~n ~x ~y =
  let lambda = if c = 0. then 1. else 1. -. (1. /. (c +. (float n *. 0.5))) in
  let u = p.a +. (p.b *. x) and v = p.b +. (p.d *. x) in
  let den = lambda +. u +. (v *. x) in
  let error = y -. (theta.(0) +. (theta.(1) *. x)) in
  theta.(0) <- theta.(0) +. (u /. den *. error);
  theta.(1) <- theta.(1) +. (v /. den *. error);
  p.a <- (p.a -. (u *. u /. den)) /. lambda;
  p.b <- (p.b -. (u *. v /. den)) /. lambda;
  p.d <- (p.d -. (v *. v /. den)) /. lambda

let project offset slope =
  let s = Float.max (-0.9999) (Float.min 0.9999 slope) in
  (Float.max (Float.max 0. (-.s)) (Float.min (Float.min 1. (1. -. s)) offset), s)

type fit = Step | Constant of float | Squares of float * bool
type teaching = Observed | Target of float | Input of float

type t = {
  host : int;
  fit : fit;
  pooled : Supplied.cell;
  by_pair : Supplied.cell array;
  cells : Supplied.cell list;
  covariance : covariance;
  mutable value : float;
  mutable previous : float;
  mutable projections : int;
  mutable outside : int;
}

let create fit host mask =
  let cells = ref [] in
  let make touch =
    let model = Gq.create 2 in
    model.theta.(0) <- 0.5;
    let line =
      Supplied.
        { model; touch; train = true; offered = 0; used = 0; sum = 0.; squares = 0. }
    in
    cells := line :: !cells;
    line
  in
  let pooled = make false in
  let by_pair =
    Array.init
      (2 * Array.length mask)
      (fun i -> if mask.(i / 2) then make true else pooled)
  in
  {
    host;
    fit;
    pooled;
    by_pair;
    cells = !cells;
    covariance = prior ();
    value = 0.5;
    previous = 0.;
    projections = 0;
    outside = 0;
  }

let train r last obs teaching =
  let line = r.by_pair.(last) in
  let x, y =
    match teaching with
    | Input x when not line.touch -> (x, obs)
    | Target y when not line.touch -> (r.previous, y)
    | _ -> (r.previous, obs)
  in
  line.offered <- line.offered + 1;
  line.used <- line.used + 1;
  line.sum <- line.sum +. x;
  line.squares <- line.squares +. (x *. x);
  match r.fit with
  | Squares (c, _) when not line.touch ->
      squares r.covariance line.model.theta ~c ~n:line.used ~x ~y
  | _ ->
      let alpha =
        match r.fit with
        | Constant a when not line.touch -> a
        | _ -> Items.rate 0.1 line.used
      in
      ignore (Gq.one_step line.model ~x:[| 1.; x |] ~c:y ~alpha ~alpha_w:alpha)

let advance r ~last ~pair teaching =
  if last >= 0 && pair / 2 = r.host then train r last (float (pair mod 2)) teaching;
  let line = r.by_pair.(pair) in
  let t = line.model.theta in
  r.previous <- r.value;
  r.value <-
    (match r.fit with
    | Squares (_, true) when not line.touch ->
        let a, b = project t.(0) t.(1) in
        if a <> t.(0) || b <> t.(1) then r.projections <- r.projections + 1;
        a +. (b *. r.previous)
    | _ -> t.(0) +. (t.(1) *. r.previous));
  if r.value < 0. || r.value > 1. then r.outside <- r.outside + 1

(** Scorer only. A false selection must not reset the true gap. *)
let gap ~touch age = if touch then 1 else if age = 0 then 0 else age + 1
