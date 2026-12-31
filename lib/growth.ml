open Workshop_heads
(** E2 single-handle growth. No layout, belief or cause enters a test. Every check ranks
    one snapshot. Old items can be displaced only after a full window of training labels.
    Slot histories never pass to replacements.

    [create] keeps the E1 history. For the reach comparison only, [create_with_history]
    can stretch age to N drawers or add action and pair traces at retention 1 - 1/N. Both
    settings use the handle count alone. With [Restart], the fits of the waiting
    candidates start their step again at every admission step. With [Window] they do so
    after every full window of labels since then too.

    An admission empties the evidence of every waiting candidate. With [chosen] it empties
    none. An item empties only those of the pulls it chose, as soon as it has looked, and
    their fits count from there. The window of another candidate holds errors that were
    measured already, so a new input changes nothing in it. This takes a pull that the
    item did not choose to have nothing to do with it, as [copies] does.

    With [waiting] as well, a handle watches before it asks. It looks once, at its own
    label number [look] of the stream, and asks for nothing until then. That test reads no
    item, so it can run before there is one. The item starts with this look and speaks at
    once. It holds back the other pulls it chose at the same check. With [Once] alone the
    look is never made again, so that setting is for a world that does not change.

    With [Again] a handle has one watch for as long as the learner lives. Each next [look]
    labels are a look of their own, whether the handle waits, is spoken for or has an
    item. The newest choice is the one that an item would start with. An item that is
    there keeps its own pulls. The look says whether one of them is lost, and then the
    item goes as [weed] says and its handle has the choice of that same look. A look that
    lies across a change of the world counts like any other, since nobody tells the
    learner. [Once] with [weed] looks again only at a handle that has an item, from its
    admission on. All others keep their one choice there. It is a control. With [weed] a
    handle whose last look chose nothing does not ask. An item without a pull of its own
    could lose none, so it would stay for good and keep its handle from another.

    An item learns by one of two updates. [Pairs] is the recorded one, a line for each
    preceding pair. [Lines] first watches the item's next [look] labels, looks once at
    which actions matter, and hands the item to [Recovery]. Until then its value stays at
    one half. What it watches starts at its admission, but the last outcome of each action
    is kept for all items from the first pull on. The creation test never sees which
    update is in use. [Prune] is refused with [Lines], because its full window counts
    training labels and an item that watches has none.

    Several items can come for one cause before the first has learned to explain it. With
    [copies] other than [Keep] an item that has looked speaks for every pull it chose. A
    handle that is spoken for gets no item. An item that still watches there goes, by one
    of two rules. [First] removes it at the speaker's look. [Both] waits for its own look
    and removes it if it chose the speaker's handle too. This reads the items' own choices
    and no layout. It assumes that causes share no pulls, and that a pull which tells an
    item about its cause has an outcome that depends on that cause alone. Where that
    fails, or an item chose a wrong pull, a needed handle can stay silent. [Both] keeps a
    needed item from going by one wrong choice.

    An item that goes has answered one half all along, so its weights move into the bias
    and no prediction changes. Nothing starts again and no evidence is lost. Its handle
    gets a new creation test, from nothing but its last pull. That test stays silent for
    as long as an item speaks for the handle. This rule never removes an item that has
    looked and stayed.

    With [weed] an item goes on looking. Each next [look] labels are a look of their own,
    by the test of the first. If a pull that the item chose does not pass, the item is
    stale and goes. A pull that passes for the first time changes nothing. So the rule
    notices a cause that lost a pull, and neither one that only gained pulls nor one that
    behaves differently. It is told nothing about a change of the world. [clear] removes
    every item there is, watching ones too.

    An item that has learned varies, so its going changes predictions. Its weights move
    into the bias at one half, as for an item that watches. That is what every item
    answers before it knows anything, and its last value would instead leave one chance
    outcome in every answer for good. Its handle gets a new creation test in the same way.
    The evidence and the steps of the tests that wait go on.

    [test] is for experiments alone too. It changes what the fits of the waiting
    candidates read, and nothing else. Those inputs are the last outcome of the handle,
    its age, the previous action and the averaged history, with no constant among them.
    [Constant] adds one. [Sign] adds an input of the same size that says on which side the
    previous pull was. [Own] leaves only the last outcome and the age, and [Own_constant]
    those and a constant. All handles are treated alike, so no layout enters.

    [wrong] is for experiments alone. It makes an item choose one more pull at its first
    look, as chance now and then does. The labels of a look train nothing, so from there
    on the item is one that made the mistake by itself. *)

type update = Pairs | Lines of { fit : Recovery.fit; rule : Recovery.rule; look : int }
type rule = Supplied | Delayed | Residual | Local | Exhausted | Random_hosts | Prune
type copies = Keep | First | Both
type fits = Continue | Restart | Window
type waiting = Blind | Once | Again  (** how often a handle without an item looks *)
type test = Whole | Constant | Sign | Own | Own_constant

type mistake = { host : int; born : int; pull : int; mutable made : int option }
(** One more pull for the item admitted at [host] at the step [born]. [made] is the step
    of the look that chose it. *)

type watch = {
  evidence : Recovery.evidence;
  recent : Recovery.history;
  rule : Recovery.rule;
  fit : Recovery.fit;
  look : int;
  again : bool;  (** whether to go on looking after the first look *)
  wrong : mistake list;
}

type stage = Table | Watching of watch | Learning of Recovery.t

type item = {
  host : int;
  born : int;
  mutable stage : stage;
  mutable looked : int option;
  mutable next_look : watch option;
  mutable stale : bool;
  models : Gq.t array;
  counts : int array;
  mutable value : float;
  mutable previous : float;
  mutable labels : int;
  mutable age : int;
  mutable total : float;
}
(** Only a [Table] item has [models] and [counts]. [labels] counts the host's pulls since
    admission, those watched included. [looked] is the step of the first look. [next_look]
    collects the labels of a later one. *)

let item ?(born = 0) ?(stage = Table) actions host =
  let pairs = if stage = Table then 2 * actions else 0 in
  let models =
    Array.init pairs (fun _ ->
        let g = Gq.create 2 in
        g.theta.(0) <- 0.5;
        g)
  in
  {
    host;
    born;
    stage;
    looked = None;
    next_look = None;
    stale = false;
    models;
    counts = Array.make pairs 0;
    value = 0.5;
    previous = 0.;
    labels = 0;
    age = 0;
    total = 0.;
  }

(** Whether an item that has looked gave the action lines of its own. *)
let selected (m : Recovery.t) a = m.by_pair.(2 * a).touch

let speaks_for (r : item) a =
  match r.stage with Learning m -> selected m a | Table | Watching _ -> false

let advance_table (r : item) clock ~initial ~time ~pair ~last =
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

(* The pulls that matter, at the label that completes a look. *)
let look w ~time ~pair =
  let actions = Array.length w.recent.times in
  let window = Recovery.window w.rule ~actions in
  Recovery.observe ~window w.evidence w.recent time (pair mod 2);
  if w.evidence.labels = w.look then
    Some (Array.init actions (Recovery.relevant w.rule w.evidence))
  else None

(* The first answer is still one half, whatever the pair. *)
let begin_learning fit host mask ~pair =
  let learner = Recovery.create fit host mask in
  Recovery.advance learner ~last:(-1) ~pair Observed;
  learner

let anew w = { w with evidence = Recovery.evidence (Array.length w.recent.times) }

(* A pull that passes for the first time changes nothing. *)
let lost_pull (r : item) mask =
  let lost a passes = speaks_for r a && not passes in
  Array.exists Fun.id (Array.mapi lost mask)

(* The label of the look decides the grouping. The next one is the first to train. *)
let watch (r : item) w ~time ~pair =
  Option.iter
    (fun mask ->
      List.iter
        (fun m ->
          if mask.(m.pull) then invalid_arg "the item chose this pull anyway";
          mask.(m.pull) <- true;
          m.made <- Some time)
        w.wrong;
      let learner = begin_learning w.fit r.host mask ~pair in
      r.stage <- Learning learner;
      r.looked <- Some time;
      if w.again then r.next_look <- Some (anew w);
      r.value <- learner.value)
    (look w ~time ~pair)

let watch_again (r : item) w ~time ~pair =
  Option.iter
    (fun mask ->
      r.stale <- lost_pull r mask;
      r.next_look <- Some (anew w))
    (look w ~time ~pair)

let advance (r : item) clock ~initial ~time ~pair ~last =
  match r.stage with
  | Table -> advance_table r clock ~initial ~time ~pair ~last
  | stage -> (
      let own = pair / 2 = r.host && time > r.born in
      if own then r.labels <- r.labels + 1;
      r.age <- r.age + 1;
      match stage with
      | Watching w -> if own then watch r w ~time ~pair
      | Learning learner ->
          Recovery.advance learner ~last ~pair Observed;
          if own then Option.iter (fun w -> watch_again r w ~time ~pair) r.next_look;
          r.value <- learner.value
      | Table -> ())

let counters w = (2 * Array.length w.evidence.counts) + 2

(** Prediction weights, and the further numbers the item keeps to learn them. A watching
    item has counters only, and one that goes on looking has them besides its lines. *)
let weights (r : item) =
  match r.stage with
  | Table ->
      let n = 2 * Array.length r.models in
      (n, n)
  | Watching w -> (0, counters w)
  | Learning learner ->
      let n = 2 * List.length learner.cells in
      (* The pooled line keeps three covariances in place of two gradient weights. *)
      (n, n + 1 + Option.fold ~none:0 ~some:counters r.next_look)

let contribute (r : item) magnitude =
  r.total <- r.total +. (magnitude *. abs_float r.value)

let utility actions (r : item) = r.total /. (float actions *. float r.age)

let extend added (c : Discovery.candidate) =
  { c with head = Array.append c.head (Array.make added 0.); pending = []; matches = 0 }

(* The ring goes with the counts, since a new label takes off what it overwrites. *)
let empty (c : Discovery.candidate) =
  {
    c with
    matches = 0;
    filled = 0;
    successes = 0;
    ring = Array.make Discovery.window (0, 0., 0.);
  }

let carry added c = empty (extend added c)

(** A handle's own look: before the first, after the last, or between two. *)
type prospect =
  | Watches of watch
  | Chose of bool array
  | Rechecks of { chose : bool array; next : watch }

type event = { at : int; host : int; slot : int; score : float; removed : int option }

type removal = { at : int; host : int; born : int; by : int option }
(** [by] is the host of the item that spoke for a copy's handle. A stale item goes by its
    own look, and [clear] takes them all, so there it is empty. *)

type t = {
  rule : rule;
  update : update;
  copies : copies;
  weed : bool;
  wrong : mistake list;
  chosen : bool;
  waiting : waiting;
  prospects : prospect array;
  test : test;
  protocol : Discovery.protocol;
  recent : Recovery.history;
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
  mutable removals : removal list;
  silenced : int array;
  requests : int array;
  refused : int array;
  mutable deferred : int;
  mutable full : int;
  mutable refusing : int;
  mutable first_full : int option;
  mutable fits : int;
  mutable labels : int;
}
(** [silenced] counts, for each handle, the checks at which its test passed while an item
    spoke for it. Such a pass is no request. [prospects] is empty if [waiting] is [Blind].
*)

type history = Standard | Long_age | Slow | Both

let reads_pulls = function Whole | Constant | Sign -> true | Own | Own_constant -> false

(* What a test for experiments adds to the inputs of a fit. *)
let further test ~last =
  match test with
  | Whole | Own -> [||]
  | Constant | Own_constant -> [| 1. |]
  | Sign -> [| (if last / 2 mod 2 = 0 then 1. else -1.) |]

let new_candidate test ~slow ~protocol ~actions host =
  let extra = slow + Array.length (further test ~last:0) in
  let actions = if reads_pulls test then actions else 0 in
  Discovery.candidate ~extra ~protocol ~actions ~dim:1 [ host ]

let create_with_history ?(update = Pairs) ?(fits = Continue) ?(copies = Keep)
    ?(weed = false) ?(chosen = false) ?(waiting = Blind) ?(wrong = []) ?(test = Whole)
    history ~actions ~cap ~clock ~initial ~rule ~parallel ~seed =
  if rule = Prune && update <> Pairs then invalid_arg "pruning needs the pairs update";
  if (copies <> Keep || weed) && (rule <> Residual || update = Pairs) then
    invalid_arg "removing items needs the residual test and items that look";
  let blind = waiting = Blind in
  if chosen && (rule <> Residual || update = Pairs || copies = Both || (weed && blind))
  then
    invalid_arg
      "keeping evidence needs the residual test and items that look once, or handles \
       that watch";
  if (not blind) && not chosen then
    invalid_arg "watching while waiting needs kept evidence";
  if waiting = Again && not weed then
    invalid_arg "handles that look again need stale items to go";
  if fits = Window && blind then
    invalid_arg "a step for each window needs handles that watch while they wait";
  if wrong <> [] && (update = Pairs || not blind) then
    invalid_arg "an item without a first look of its own chooses no wrong pull";
  if test <> Whole && (rule <> Residual || history = Slow || history = Both) then
    invalid_arg "other inputs need the residual test without slow averages";
  let age_limit =
    match history with Long_age | Both -> float (actions / 2) | _ -> 16.
  in
  let extra = match history with Slow | Both -> 3 * actions | _ -> 0 in
  let protocol =
    match fits with
    | Continue -> Discovery.Carry 128
    | Restart -> Carry_restart 128
    | Window -> Carry_window 128
  in
  let recent = Recovery.history actions in
  let prospects =
    match update with
    | Lines { fit; rule; look } when not blind ->
        Array.init actions (fun _ ->
            let evidence = Recovery.evidence actions in
            Watches { evidence; recent; rule; fit; look; again = false; wrong = [] })
    | _ -> [||]
  in
  let candidates =
    Array.init actions (fun a ->
        if rule = Residual then Some (new_candidate test ~slow:extra ~protocol ~actions a)
        else None)
  in
  {
    rule;
    update;
    copies;
    weed;
    wrong;
    chosen;
    waiting;
    prospects;
    test;
    protocol;
    recent;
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
    removals = [];
    silenced = Array.make actions 0;
    requests = Array.make actions 0;
    refused = Array.make actions 0;
    deferred = 0;
    full = 0;
    refusing = 0;
    first_full = None;
    fits = 0;
    labels = 0;
  }

let create = create_with_history ~update:Pairs Standard

(** The counters of the handles' own watches, those at a handle with an item included. *)
let waiting_counters t =
  Array.fold_left
    (fun n p ->
      match p with Watches w | Rechecks { next = w; _ } -> n + counters w | Chose _ -> n)
    0 t.prospects

(** The inputs of a waiting candidate's second fit. *)
let test_inputs t =
  2
  + (if reads_pulls t.test then 7 * t.actions else 0)
  + Array.length t.slow
  + Array.length (further t.test ~last:0)

(** The constant that a waiting candidate's second fit has put together. The indicators of
    the previous action sum to one, and so does each block of averages in the long run. So
    equal weights in a block act as a constant, and under uniform behaviour a block adds
    the mean of its weights. Not for slow averages. *)
let offset t (c : Discovery.candidate) =
  let mean from n = Array.fold_left ( +. ) 0. (Array.sub c.u from n) /. float n in
  let a = t.actions in
  let blocks = [ (2, a); (2 + a, a); (2 + (2 * a), 2 * a); (2 + (4 * a), a) ] in
  let blocks = (2 + (5 * a), 2 * a) :: blocks in
  (if reads_pulls t.test then
     List.fold_left (fun sum (from, n) -> sum +. mean from n) 0. blocks
   else 0.)
  +.
  match t.test with
  | Constant | Own_constant -> c.u.(Array.length c.u - 1)
  | Whole | Sign | Own -> 0.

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
  Recovery.remember t.recent 0 (Items.pair_index ~action ~obs);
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

(* The handle's look has ended with this choice. *)
let choose t a w chose =
  let item = Array.find_opt (fun (r : item) -> r.host = a) t.rows in
  Option.iter (fun r -> r.stale <- lost_pull r chose) item;
  let goes_on =
    match (t.waiting, item) with
    | Again, _ -> true
    | _, Some r -> not r.stale
    | _, None -> false
  in
  t.prospects.(a) <- (if goes_on then Rechecks { chose; next = anew w } else Chose chose)

let observe t ~time ~last ~pair ~x =
  let action = pair / 2 and obs = pair mod 2 in
  (match t.rule with
  | Residual ->
      Option.iter
        (fun c ->
          let x = Array.sub x 0 (1 + Array.length t.rows) in
          let history = if reads_pulls t.test then t.history else [||] in
          let extra = match t.test with Whole -> t.slow | test -> further test ~last in
          Discovery.update ~age_limit:t.age_limit ~extra c ~step:time ~x ~history
            ~previous:(last / 2) ~action ~obs;
          t.fits <- t.fits + 1)
        t.candidates.(action)
  | Supplied | Delayed -> ()
  | _ -> count t ~time ~last ~action ~obs);
  Array.iter
    (fun (r : item) ->
      let before = r.labels in
      let trains = match r.stage with Watching _ -> false | _ -> true in
      advance r t.clock ~initial:t.initial ~time ~pair ~last;
      if trains then t.labels <- t.labels + r.labels - before)
    t.rows;
  (if t.prospects <> [||] then
     match t.prospects.(action) with
     | Watches w | Rechecks { next = w; _ } ->
         Option.iter (choose t action w) (look w ~time ~pair)
     | Chose _ -> ());
  Recovery.remember t.recent time pair

(** What an item at this handle would start with, if the handle may have one. *)
let choice t a =
  match t.prospects.(a) with
  | Watches _ -> None
  | Chose mask | Rechecks { chose = mask; _ } ->
      if t.weed && not (Array.mem true mask) then None else Some mask

let may_ask t a = t.prospects = [||] || choice t a <> None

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
          | Some candidate
            when may_ask t a && Discovery.qualifies Items.reference candidate ->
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
  let stage =
    match t.update with
    | Pairs -> Table
    | Lines { fit; rule; look } when t.prospects <> [||] ->
        let chose =
          match choice t host with
          | Some mask -> mask
          | None -> invalid_arg "a handle that has chosen no pull gets no item"
        in
        (if t.weed && t.waiting = Once then
           let evidence = Recovery.evidence t.actions in
           let next =
             { evidence; recent = t.recent; rule; fit; look; again = false; wrong = [] }
           in
           t.prospects.(host) <- Rechecks { chose; next });
        Learning (begin_learning fit host chose ~pair:(2 * host))
    | Lines { fit; rule; look } ->
        let evidence = Recovery.evidence t.actions in
        let wrong =
          List.filter (fun (m : mistake) -> m.host = host && m.born = at) t.wrong
        in
        Watching { evidence; recent = t.recent; rule; fit; look; again = t.weed; wrong }
  in
  let r = item ~born:at ~stage t.actions host in
  (match stage with Learning _ -> r.looked <- Some at | Table | Watching _ -> ());
  let removed =
    if slot = Array.length t.rows then (
      t.rows <- Array.append t.rows [| r |];
      None)
    else
      let old = t.rows.(slot).host in
      t.rows.(slot) <- r;
      Some old
  in
  (* A new slot has no weights yet, but centred heads have to start its mean. *)
  reset heads slot;
  t.events <- { at; host; slot; score; removed } :: t.events;
  t.candidates.(host) <- None;
  if t.first_full = None && Array.length t.rows = t.cap then t.first_full <- Some at

(* What an item answers before it knows anything. *)
let neutral = 0.5

let remove t heads at slot by =
  let r = t.rows.(slot) in
  let others a = Array.of_list (List.filteri (fun i _ -> i <> slot) (Array.to_list a)) in
  t.rows <- others t.rows;
  drop heads slot ~value:neutral;
  let forget (c : Discovery.candidate) =
    let bias = c.head.(0) +. (neutral *. c.head.(slot + 1)) in
    let weights = others (Array.sub c.head 1 (Array.length c.head - 1)) in
    { c with head = Array.append [| bias |] weights }
  in
  Array.iteri (fun a c -> t.candidates.(a) <- Option.map forget c) t.candidates;
  (* A new candidate starts from the bias alone, so it takes its other inputs by [carry]. *)
  let fresh =
    new_candidate t.test ~slow:(Array.length t.slow) ~protocol:t.protocol
      ~actions:t.actions r.host
    |> carry (Array.length t.rows)
  in
  fresh.last <- t.recent.times.(r.host);
  fresh.outcome <- t.recent.pairs.(r.host) mod 2;
  t.candidates.(r.host) <- Some fresh;
  t.removals <- { at; host = r.host; born = r.born; by } :: t.removals

let empty_chosen t (r : item) =
  Array.iteri
    (fun a c -> if speaks_for r a then t.candidates.(a) <- Option.map empty c)
    t.candidates

(** Empty the evidence and remove the copies that the look at this step shows, if an item
    looked. Only the pulled handle has a label, so no two items look at once. *)
let yield t heads at =
  let looked (r : item) = r.looked = Some at in
  if (t.copies <> Keep || t.chosen) && Array.exists looked t.rows then (
    let rows = Array.to_list (Array.mapi (fun i r -> (i, r)) t.rows) in
    let own, r = List.find (fun (_, r) -> looked r) rows in
    if t.chosen then empty_chosen t r;
    match t.copies with
    | Keep -> ()
    | First ->
        let copy (_, (s : item)) =
          match s.stage with
          | Watching _ -> speaks_for r s.host
          | Table | Learning _ -> false
        in
        (* From the last slot down, so that the others keep their numbers. *)
        List.iter
          (fun (i, _) -> remove t heads at i (Some r.host))
          (List.rev (List.filter copy rows))
    | Both ->
        rows
        |> List.find_opt (fun (i, (s : item)) ->
            i <> own && speaks_for s r.host && speaks_for r s.host)
        |> Option.iter (fun (_, (s : item)) -> remove t heads at own (Some s.host)))

(** Remove the item that its look at this step showed to be stale, if there is one. *)
let discard t heads at =
  Option.iter
    (fun slot -> remove t heads at slot None)
    (Array.find_index (fun (r : item) -> r.stale) t.rows)

let clear t heads at =
  for slot = Array.length t.rows - 1 downto 0 do
    remove t heads at slot None
  done

let decide t heads at passes =
  let spoken_for a = Array.exists (fun r -> speaks_for r a) t.rows in
  (* With copies kept only an item of this very check counts. It empties the evidence that
     the handle passed on. *)
  let just_chosen a =
    Array.exists (fun (r : item) -> r.born = at && speaks_for r a) t.rows
  in
  let before = Array.length t.rows in
  let available = ref (victims t) and denied = ref false and won = ref false in
  if before = t.cap then t.full <- t.full + 1;
  let ask ((a, _) as p) =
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
          t.refused.(a) <- t.refused.(a) + 1
  in
  List.iter
    (fun ((a, _) as p) ->
      if t.copies <> Keep && spoken_for a then t.silenced.(a) <- t.silenced.(a) + 1
      else if not (t.chosen && just_chosen a) then ask p)
    passes;
  if !denied then t.refusing <- t.refusing + 1;
  let added = Array.length t.rows - before in
  if t.rule = Residual && added > 0 then (
    let renew = if t.chosen then extend added else carry added in
    Array.iteri (fun i c -> t.candidates.(i) <- Option.map renew c) t.candidates;
    if t.chosen then
      Array.iter (fun (r : item) -> if r.born = at then empty_chosen t r) t.rows)

let supply t heads at hosts =
  List.iter (fun a -> admit t heads at (Array.length t.rows) (a, 0.)) hosts
