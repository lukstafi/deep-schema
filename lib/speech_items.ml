(** One binary host per E4 action and next indicator. The residual test reads the scored
    head's error. Only that host's bit enters its observation history and graded
    recursion. Admit each host at most once, in parallel, after learning the deciding
    transition. Carry fits across admissions, clear evidence once. No paths, pruning or
    test-time growth.

    A frame advances each live item before prediction. Only [learn] fits it, including on
    the final transition. An utterance forgets earlier frames but retains weights and
    training evidence. Frozen diagnostics replace only the value passed to the head.
    Retrospective test means pool live predictions over scored transitions within each
    target action, keeping the recursion and all learned weights fixed. *)

open Speech
module D = Discovery

let hosts = 2 * outputs
let protocol = D.Carry 128
let initial_rate = 0.1
let action_of h = h / outputs
let bit_of h = h mod outputs

type item = {
  host : int;
  at : int;
  share : float;
  models : Gq.t array;
  mutable value : float;
  mutable input : float array;
  mutable pair : int;
  mutable updates : int;
  mutable sum : float;
  mutable seen : int;
}

let item ~host ~at ~share =
  let models =
    Array.init 4 (fun _ ->
        let m = Gq.create 2 in
        m.theta.(0) <- 0.5;
        m)
  in
  {
    host;
    at;
    share;
    models;
    value = 0.5;
    input = [||];
    pair = 0;
    updates = 0;
    sum = 0.;
    seen = 0;
  }

let forward i ~action ~obs =
  i.input <- [| 1.; i.value |];
  i.pair <- Items.pair_index ~action ~obs;
  i.value <- Gq.answer i.models.(i.pair) i.input

let fit i ~action ~target =
  i.sum <- i.sum +. i.value;
  i.seen <- i.seen + 1;
  if action = action_of i.host then (
    i.updates <- i.updates + 1;
    let alpha = Items.rate initial_rate i.updates in
    ignore (Gq.one_step i.models.(i.pair) ~x:i.input ~c:target ~alpha ~alpha_w:alpha))

let mean i = if i.seen = 0 then 0.5 else i.sum /. float i.seen

type check = {
  step : int;
  full : int;
  eligible : int;
  best : float option;
  local : int;
  exhausted : int;
  requested : int;
  made : int;
}

type t = {
  setting : Items.setting;
  cap : int;
  counts : D.counts array;
  history : float array array;
  residual_parameters : int;
  mutable candidates : (int * D.candidate) list;
  mutable items : item list;
  mutable steps : int;
  mutable fits : int;
  mutable checks : check list;
  mutable feature : action:int -> item -> float;
}

let create ~setting ~cap =
  let candidates =
    List.init hosts (fun h ->
        (h, D.candidate ~protocol ~actions:2 ~dim:0 [ action_of h ]))
  in
  {
    setting;
    cap;
    counts = Array.init hosts (fun h -> D.counts (action_of h));
    history = Array.init outputs (fun _ -> D.traces 2);
    residual_parameters =
      List.fold_left (fun n (_, (c : D.candidate)) -> n + Array.length c.u) 0 candidates;
    candidates;
    items = [];
    steps = 0;
    fits = 0;
    checks = [];
    feature = (fun ~action:_ i -> i.value);
  }

let decide t =
  let full =
    List.filter (fun (_, (c : D.candidate)) -> c.filled >= D.window) t.candidates
  in
  let eligible =
    List.filter
      (fun (_, (c : D.candidate)) ->
        Items.eligible t.setting (D.evidence D.window c.successes))
      full
  in
  let order (a, x) (b, y) =
    match Float.compare (D.share y) (D.share x) with 0 -> Int.compare a b | n -> n
  in
  let ranked = List.sort order eligible in
  let best = match ranked with [] -> None | (_, c) :: _ -> Some (D.share c) in
  let passing = List.filter (fun (_, c) -> D.qualifies t.setting c) ranked in
  let winners = List.filteri (fun j _ -> j < t.cap - List.length t.items) passing in
  let count test =
    Array.fold_left
      (fun n (c : D.counts) -> if c.all.n >= D.window && test c then n + 1 else n)
      0 t.counts
  in
  t.checks <-
    {
      step = t.steps;
      full = List.length full;
      eligible = List.length eligible;
      best;
      local = count D.local;
      exhausted = count (D.exhausted ~refine:false);
      requested = List.length passing;
      made = List.length winners;
    }
    :: t.checks;
  if winners <> [] then (
    let add (host, c) = item ~host ~at:t.steps ~share:(D.share c) in
    t.items <- t.items @ List.map add winners;
    let carry (h, (c : D.candidate)) =
      if List.mem_assoc h winners then None
      else
        Some
          ( h,
            {
              c with
              matches = 0;
              filled = 0;
              successes = 0;
              ring = Array.make D.window (0, 0., 0.);
            } )
    in
    t.candidates <- List.filter_map carry t.candidates)

let restart t =
  Array.iter (fun a -> Array.fill a 0 (Array.length a) 0.) t.history;
  Array.iter (fun (c : D.counts) -> c.success <- false) t.counts;
  List.iter
    (fun (_, (c : D.candidate)) ->
      c.last <- -1;
      c.outcome <- 0)
    t.candidates

let learn t ~previous ~action ~current ~values target =
  let bit k = int_of_float target.(k) in
  Array.iteri
    (fun k a -> D.observe a ~action:previous ~obs:(int_of_float current.(k)))
    t.history;
  Array.iteri
    (fun h c ->
      let k = bit_of h in
      D.count c ~previous:(int_of_float current.(k)) ~action ~obs:(bit k))
    t.counts;
  List.iter
    (fun (h, c) ->
      if action_of h = action then (
        let k = bit_of h in
        (* The empty candidate head leaves the E4 readout solely responsible for y. *)
        let s = D.snapshot c ~step:t.steps ~x:[||] ~history:t.history.(k) ~previous in
        D.label c { s with y = values.(k) } ~step:t.steps ~obs:(bit k);
        t.fits <- t.fits + 1))
    t.candidates;
  List.iter (fun i -> fit i ~action ~target:target.(bit_of i.host)) t.items;
  t.steps <- t.steps + 1;
  if t.steps mod D.cadence = 0 then decide t

let arm name t =
  let source () =
    List.iter (fun i -> i.value <- 0.5) t.items;
    fun ~previous ~action _ current ->
      let x = Array.make t.cap 0. in
      List.iteri
        (fun j i ->
          forward i ~action:previous ~obs:(int_of_float current.(bit_of i.host));
          x.(j) <- t.feature ~action i)
        t.items;
      (x, ignore)
  in
  let base = linear ~initial:Copy name ~extra:t.cap ~cell_parameters:0 source in
  let start () =
    let predict = base.start () and first = ref true in
    fun ~previous ~action frame ->
      let p = predict ~previous ~action frame in
      let update target =
        if !first then restart t;
        first := false;
        learn t ~previous ~action ~current:(indicators frame) ~values:p.values target;
        p.learn target
      in
      { p with learn = update }
  in
  { base with start }

let mistakes s = s.stay.mistakes + s.change.mistakes

let with_feature t feature f =
  let saved = t.feature in
  t.feature <- feature;
  Fun.protect ~finally:(fun () -> t.feature <- saved) f

let ablate t arm test frozen hold =
  let feature ~action:_ i = if hold i then mean i else i.value in
  let held = with_feature t feature (fun () -> run arm ~learn:false test) in
  ( mistakes held - mistakes frozen,
    Tally.whole held.tally "log_loss" -. Tally.whole frozen.tally "log_loss" )

let collect_test_means t arm test =
  let totals = Array.make_matrix 2 hosts (0, 0.) in
  let collect ~action i =
    let n, sum = totals.(action).(i.host) in
    totals.(action).(i.host) <- (n + 1, sum +. i.value);
    i.value
  in
  let live = with_feature t collect (fun () -> run arm ~learn:false test) in
  let test_mean ~action i =
    let n, sum = totals.(action).(i.host) in
    sum /. float n
  in
  (live, test_mean)
