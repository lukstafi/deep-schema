(** A supplied host learns which actions deserve their own lines from past pairs and host
    outcomes only. The driver can supply a mask instead for controls. The pooled line fits
    the previous value, even when that value came from a limited line.

    Every residual uses the coefficients the fit keeps, on the training input, before any
    value is clipped. A line limit that is not stored affects prediction only. The raw
    coefficients and inverse covariance then describe the same regression, but its
    residual is the miss of a line the item does not use. A stored line limit replaces the
    coefficients, so the residual is the miss of the line in use. The coefficients are
    then no longer a least-squares solution, and the inverse covariance only sets the
    gain. Where the value is clipped, the item's own miss can differ from the residual: a
    line that passes one is still corrected when the item answers one and is right. *)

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

(** Add one host outcome to the evidence. Each action counts by its last outcome, if that
    lies at most [window] pulls back. *)
let observe ?(window = 16) e h time obs =
  e.labels <- e.labels + 1;
  e.successes <- e.successes + obs;
  Array.iteri
    (fun a at ->
      if at >= 0 && time - at <= window then (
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

(** How much better, in nats, the host's outcomes are explained by three opening rates
    than by one: after the action's last outcome was a failure, after it was a success,
    and with the action outside the window. If the action does not matter and the labels
    are independent, this passes x with probability about exp (-x). *)
let gain e a =
  let part n k =
    let term k all =
      if k = 0 then 0. else float k *. log (float (k * e.labels) /. (float n *. float all))
    in
    term k e.successes +. term (n - k) (e.labels - e.successes)
  in
  let p = 2 * a in
  let n = e.counts.(p) and m = e.counts.(p + 1) in
  let k = e.opens.(p) and l = e.opens.(p + 1) in
  part n k +. part m l +. part (e.labels - n - m) (e.successes - k - l)

(** Which actions a host tells apart, from past pairs and its own outcomes. Nothing here
    names a size: a learner knows how many actions it has.

    [Share d] looks back over one d-th of the number of actions. Under uniform behaviour
    every action then gets the same number of examples from the same number of host
    labels, whatever the size. It suits causes that last for a number of pulls in
    proportion to the number of actions, as the workshop's do.

    [Change] is [select]. [Evidence alpha] asks [gain] to pass log (actions / alpha), so
    alpha is the nominal number of wrong selections per host. Successive labels are not
    independent, so it is not an exact error rate. It is meant for one look at a time
    fixed in advance. Asking again as evidence grows selects more by chance. *)
type reach = Pulls of int | Share of int

type test = Change of float | Evidence of float
type rule = { reach : reach; test : test }

let window rule ~actions =
  match rule.reach with Pulls n -> n | Share d -> max 1 (actions / d)

let relevant rule e a =
  match rule.test with
  | Change threshold -> select e threshold a
  | Evidence alpha -> gain e a > log (float (Array.length e.counts / 2) /. alpha)

(** Written as test, level and reach: "evidence:0.01:A/8" or "change:0.2:16". *)
let rule name =
  match String.split_on_char ':' name with
  | [ test; level; reach ] ->
      let level = float_of_string level in
      if not (Float.is_finite level && level > 0.) then invalid_arg "grouping level";
      let positive n =
        let n = int_of_string n in
        if n < 1 then invalid_arg "grouping reach" else n
      in
      let test =
        match test with
        | "change" -> Change level
        | "evidence" -> Evidence level
        | _ -> invalid_arg "grouping test"
      in
      let reach =
        match String.split_on_char '/' reach with
        | [ "A"; d ] -> Share (positive d)
        | [ n ] -> Pulls (positive n)
        | _ -> invalid_arg "grouping reach"
      in
      { reach; test }
  | _ -> invalid_arg "grouping rule"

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

(** Among the lines that stay in the unit interval on inputs from zero to one, the one
    that adds least to the squared error, by the fit's own inverse covariance. Such a line
    has its values at zero and at one in the interval, so the choice is the line itself or
    the best point on an edge of a box. *)
let best p offset slope =
  let unit v = Float.max 0. (Float.min 1. v) in
  let inside v = v >= 0. && v <= 1. in
  if inside offset && inside (offset +. slope) then (offset, slope)
  else
    let at_zero k =
      let b = slope -. (p.b *. (offset -. k) /. p.a) in
      (k, unit (k +. b) -. k)
    in
    let at_one k =
      let v = p.a +. p.b and w = p.b +. p.d in
      let a = unit (offset -. (v *. (offset +. slope -. k) /. (v +. w))) in
      (a, k -. a)
    in
    (* The common factor 1 / det is left out. *)
    let cost (a, b) =
      let u = a -. offset and v = b -. slope in
      (p.d *. u *. u) -. (2. *. p.b *. u *. v) +. (p.a *. v *. v)
    in
    List.fold_left
      (fun x y -> if cost y < cost x then y else x)
      (at_zero 0.)
      [ at_zero 1.; at_one 0.; at_one 1. ]

type shape = Raw | Slope | Cut | Best
type limit = { shape : shape; stored : bool; clip : bool }

let limit = function
  | "false" -> { shape = Raw; stored = false; clip = false }
  | "true" -> { shape = Cut; stored = false; clip = false }
  | "value" -> { shape = Raw; stored = false; clip = true }
  | "slope-store" -> { shape = Slope; stored = true; clip = true }
  | "store" -> { shape = Cut; stored = true; clip = false }
  | "best" -> { shape = Best; stored = false; clip = false }
  | "best-store" -> { shape = Best; stored = true; clip = false }
  | _ -> invalid_arg "limit"

let apply shape p offset slope =
  match shape with
  | Raw -> (offset, slope)
  | Slope -> (offset, Float.max (-0.9999) (Float.min 0.9999 slope))
  | Cut -> project offset slope
  | Best -> best p offset slope

type fit = Step | Constant of float | Squares of float * limit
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
  mutable largest : float;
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
    largest = 0.5;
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
  | Squares (c, limit) when not line.touch ->
      let t = line.model.theta in
      squares r.covariance t ~c ~n:line.used ~x ~y;
      if limit.stored then (
        let a, b = apply limit.shape r.covariance t.(0) t.(1) in
        if a <> t.(0) || b <> t.(1) then r.projections <- r.projections + 1;
        t.(0) <- a;
        t.(1) <- b)
  | _ ->
      let alpha =
        match r.fit with
        | Constant a when not line.touch -> a
        | _ -> Items.rate 0.1 line.used
      in
      ignore (Gq.one_step line.model ~x:[| 1.; x |] ~c:y ~alpha ~alpha_w:alpha)

(** The coefficients that advance the item between pulls of its cause. *)
let pooled_line r =
  let t = r.pooled.model.theta in
  match r.fit with
  | Squares (_, { shape; stored = false; _ }) -> apply shape r.covariance t.(0) t.(1)
  | _ -> (t.(0), t.(1))

let advance r ~last ~pair teaching =
  if last >= 0 && pair / 2 = r.host then train r last (float (pair mod 2)) teaching;
  let line = r.by_pair.(pair) in
  let t = line.model.theta in
  r.previous <- r.value;
  (* Keep the two sums apart. On arm64 the compiler fuses the first and not the second,
     and the records in runs/e2-recovery depend on the last digits of both. *)
  let v =
    match r.fit with
    | Squares (_, { shape = Slope | Cut | Best; stored = false; _ }) when not line.touch
      ->
        let a, b = pooled_line r in
        if a <> t.(0) || b <> t.(1) then r.projections <- r.projections + 1;
        a +. (b *. r.previous)
    | _ -> t.(0) +. (t.(1) *. r.previous)
  in
  if v < 0. || v > 1. then r.outside <- r.outside + 1;
  r.value <-
    (match r.fit with
    | Squares (_, { clip = true; _ }) -> Float.max 0. (Float.min 1. v)
    | _ -> v);
  r.largest <- Float.max r.largest (abs_float r.value)

(** Scorer only. A false selection must not reset the true gap. *)
let gap ~touch age = if touch then 1 else if age = 0 then 0 else age + 1
