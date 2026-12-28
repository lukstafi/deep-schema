open Workshop_heads
(** E2 single-handle growth. No layout, belief or cause enters a test. Every check ranks
    one snapshot. Old items can be displaced only after a full window of training labels.
    Slot histories never pass to replacements.

    [create] keeps the E1 history. For the reach comparison only, [create_with_history]
    can stretch age to N drawers or add action and pair traces at retention 1 - 1/N. Both
    settings use the handle count alone. *)

type rule = Supplied | Delayed | Residual | Local | Exhausted | Random_hosts | Prune

type item = {
  host : int;
  born : int;
  models : Gq.t array;
  counts : int array;
  mutable value : float;
  mutable previous : float;
  mutable labels : int;
  mutable age : int;
  mutable total : float;
}

let item ?(born = 0) actions host =
  let models =
    Array.init (2 * actions) (fun _ ->
        let g = Gq.create 2 in
        g.theta.(0) <- 0.5;
        g)
  in
  {
    host;
    born;
    models;
    counts = Array.make (2 * actions) 0;
    value = 0.5;
    previous = 0.;
    labels = 0;
    age = 0;
    total = 0.;
  }

let advance r clock ~initial ~time ~pair ~last =
  let y = r.value in
  if pair / 2 = r.host && r.age > 0 then (
    r.labels <- r.labels + 1;
    r.counts.(last) <- r.counts.(last) + 1;
    let alpha = rate clock ~initial ~time ~visits:r.labels ~pair:r.counts.(last) in
    ignore
      (Gq.one_step r.models.(last) ~x:[| 1.; r.previous |]
         ~c:(float (pair mod 2))
         ~alpha ~alpha_w:alpha));
  r.age <- r.age + 1;
  r.previous <- y;
  let w = r.models.(pair).theta in
  r.value <- w.(0) +. (w.(1) *. y)

let contribute r magnitude = r.total <- r.total +. (magnitude *. abs_float r.value)
let utility actions r = r.total /. (float actions *. float r.age)

let carry added (c : Discovery.candidate) =
  {
    c with
    head = Array.append c.head (Array.make added 0.);
    pending = [];
    matches = 0;
    filled = 0;
    successes = 0;
    ring = Array.make Discovery.window (0, 0., 0.);
  }

type event = { at : int; host : int; slot : int; score : float; removed : int option }

type t = {
  rule : rule;
  parallel : bool;
  actions : int;
  cap : int;
  clock : clock;
  initial : float;
  rng : Random.State.t;
  history : float array;
  age_limit : float;
  slow : float array;
  candidates : Discovery.candidate option array;
  counts : Discovery.counts array;
  last_success : int array;
  mutable rows : item array;
  mutable events : event list;
  requests : int array;
  refused : int array;
  mutable deferred : int;
  mutable full : int;
  mutable refusing : int;
  mutable first_full : int option;
  mutable fits : int;
  mutable labels : int;
}

type history = Standard | Long_age | Slow | Both

let create_with_history history ~actions ~cap ~clock ~initial ~rule ~parallel ~seed =
  let age_limit =
    match history with Long_age | Both -> float (actions / 2) | _ -> 16.
  in
  let extra = match history with Slow | Both -> 3 * actions | _ -> 0 in
  let candidates =
    Array.init actions (fun a ->
        if rule = Residual then
          Some (Discovery.candidate ~extra ~protocol:(Carry 128) ~actions ~dim:1 [ a ])
        else None)
  in
  {
    rule;
    parallel;
    actions;
    cap;
    clock;
    initial;
    rng = Random.State.make [| seed; 2 |];
    history = Discovery.traces actions;
    age_limit;
    slow = Array.make extra 0.;
    candidates;
    counts = Array.init actions Discovery.counts;
    last_success = Array.make actions (-actions - 1);
    rows = [||];
    events = [];
    requests = Array.make actions 0;
    refused = Array.make actions 0;
    deferred = 0;
    full = 0;
    refusing = 0;
    first_full = None;
    fits = 0;
    labels = 0;
  }

let create = create_with_history Standard

let remember t ~action ~obs =
  Discovery.observe t.history ~action ~obs;
  if Array.length t.slow > 0 then
    let alpha = 2. /. float t.actions in
    let pair = t.actions + Items.pair_index ~action ~obs in
    Array.iteri
      (fun i v ->
        t.slow.(i) <-
          (((1. -. alpha) *. v) +. if i = action || i = pair then alpha else 0.))
      t.slow

(* The unscored pull supplies history, never evidence or a label. *)
let prime t ~action ~obs =
  if obs = 1 then t.last_success.(action) <- 0;
  Option.iter
    (fun (c : Discovery.candidate) ->
      c.last <- 0;
      c.outcome <- obs)
    t.candidates.(action)

let count t ~time ~last ~action ~obs =
  let c = t.counts.(action) in
  Discovery.add c.all obs;
  Discovery.add c.cells.(last mod 2) obs;
  if time - t.last_success.(action) <= t.actions then Discovery.add c.recent obs;
  t.last_success.(action) <- (if obs = 1 then time else -t.actions - 1)

let observe t ~time ~last ~pair ~x =
  let action = pair / 2 and obs = pair mod 2 in
  (match t.rule with
  | Residual ->
      Option.iter
        (fun c ->
          let x = Array.sub x 0 (1 + Array.length t.rows) in
          Discovery.update ~age_limit:t.age_limit ~extra:t.slow c ~step:time ~x
            ~history:t.history ~previous:(last / 2) ~action ~obs;
          t.fits <- t.fits + 1)
        t.candidates.(action)
  | Supplied | Delayed -> ()
  | _ -> count t ~time ~last ~action ~obs);
  Array.iter
    (fun (r : item) ->
      let before = r.labels in
      advance r t.clock ~initial:t.initial ~time ~pair ~last;
      t.labels <- t.labels + r.labels - before)
    t.rows

let proposals t =
  let active = Array.make t.actions false in
  Array.iter (fun (r : item) -> active.(r.host) <- true) t.rows;
  let score a =
    let c = t.counts.(a) in
    let rel count = Items.reliability (Discovery.seen count) in
    if active.(a) then None
    else
      match t.rule with
      | Residual -> (
          match t.candidates.(a) with
          | Some candidate when Discovery.qualifies Items.reference candidate ->
              Some (Q.of_float (Discovery.share candidate))
          | _ -> None)
      | _ when c.all.n < Discovery.window -> None
      | Local when Discovery.local c -> Some (Q.sub (rel c.recent) (rel c.all))
      | Exhausted when Discovery.exhausted c ~refine:false ->
          let best =
            Array.fold_left
              (fun acc (cell : Discovery.count) ->
                if cell.n = 0 then acc else Q.max acc (rel cell))
              Q.zero c.cells
          in
          Some (Q.sub Items.reference.ratio (Q.div best (rel c.all)))
      | (Random_hosts | Prune) when Items.eligible Items.reference (Discovery.seen c.all)
        ->
          if
            t.parallel
            && Random.State.float t.rng 1.
               >= float Discovery.cadence /. float (Discovery.window * t.actions)
          then None
          else Some (Q.of_float (Random.State.float t.rng 1.))
      | _ -> None
  in
  let sorted =
    List.init t.actions Fun.id
    |> List.filter_map (fun a -> Option.map (fun s -> (a, s)) (score a))
    |> List.sort (fun (a, x) (b, y) ->
        match Q.compare y x with 0 -> compare a b | n -> n)
    |> List.map (fun (a, s) -> (a, Q.to_float s))
  in
  match (t.rule, t.parallel, sorted) with
  | (Random_hosts | Prune), false, h :: _ -> [ h ]
  | _ -> sorted

let victims t =
  if t.rule <> Prune then []
  else
    Array.to_list (Array.mapi (fun i r -> (i, r)) t.rows)
    |> List.filter (fun (_, (r : item)) -> r.labels >= Discovery.window)
    |> List.map (fun (i, r) -> (utility t.actions r, i))
    |> List.sort compare

let admit t heads at slot (host, score) =
  let r = item ~born:at t.actions host in
  let removed =
    if slot = Array.length t.rows then (
      t.rows <- Array.append t.rows [| r |];
      None)
    else
      let old = t.rows.(slot).host in
      t.rows.(slot) <- r;
      reset heads slot;
      Some old
  in
  t.events <- { at; host; slot; score; removed } :: t.events;
  t.candidates.(host) <- None;
  if t.first_full = None && Array.length t.rows = t.cap then t.first_full <- Some at

let decide t heads at passes =
  let before = Array.length t.rows in
  let available = ref (victims t) and denied = ref false and won = ref false in
  if before = t.cap then t.full <- t.full + 1;
  List.iter
    (fun ((a, _) as p) ->
      t.requests.(a) <- t.requests.(a) + 1;
      let win i =
        admit t heads at i p;
        won := true
      in
      if !won && not t.parallel then t.deferred <- t.deferred + 1
      else if Array.length t.rows < t.cap then win (Array.length t.rows)
      else
        match !available with
        | (_, i) :: rest ->
            available := rest;
            win i
        | [] ->
            denied := true;
            t.refused.(a) <- t.refused.(a) + 1)
    passes;
  if !denied then t.refusing <- t.refusing + 1;
  let added = Array.length t.rows - before in
  if t.rule = Residual && added > 0 then
    Array.iteri (fun i c -> t.candidates.(i) <- Option.map (carry added) c) t.candidates

let supply t heads at hosts =
  List.iter (fun a -> admit t heads at (Array.length t.rows) (a, 0.)) hosts
