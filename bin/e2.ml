(* One arm on a packed E2 stream. With --generate, write the stream to
   stdout instead. Input is exactly one initial pair plus the requested
   transitions on stdin, packed as Workshop_stream says. The length is free.
   Scoring runs before updates and shares work between the overlapping
   early blocks.

   Settings may follow the arguments of an item arm, each written key=value.
   Any of them adds one record per item to the output. The output without
   settings is that of the records in runs/e2 and runs/e2-reach.
     update=pairs, or update=squares:C:LIMIT for the least squares of Recovery
     group=RULE, look=LABELS   both needed by squares: the rule of its one look
     schedule=HOST@STEP,...    needed by the source "scheduled" alone
     heads=restart             every head's step starts again when items arrive
     heads=look                the same, but when an item finishes watching
     heads=touched             then only for the item's own handle and the pulls it
                               found to matter
     heads=weights             then in every head, but only for the bias and the weight
                               that reads the item
     step=centred              every head learns on its inputs less their means, which
                               shortens its input. For any source, with one step for
                               each head. It adds no record per item
     restarts=STEP,...         every head's step also starts again at these steps, which
                               rise. For experiments. Needs heads=restart. It adds no block
                               to those of after=. Not with change= or shrink=
     shrink=hold:C             a head keeps its full step for C labels for each item there
                               is, from the last start on, then shrinks as always. Like
                               the next one it needs step=centred and the visits clock,
                               not change=
     shrink=length:C           after n labels the step is 0.1 / (S + n/C), where S is the
                               squared length of the centred input. Without this key, or
                               with no room for items, it is 0.1 / (S (1 + n/1000))
     fits=restart              the creation test's fits start their step again when
                               items arrive, for the residual sources alone
     fits=window               they do so after every 512 labels since then too. Needs
                               watch=waiting or watch=again
     evidence=chosen           an admission leaves the evidence of the waiting handles
                               alone. An item empties that of the handles it chose, as
                               soon as it has looked. For the residual sources with
                               squares, not with copies=both. With stale= only if handles
                               watch, and with change=BEFORE:kept or fresh only if stale
                               items go too
     watch=waiting             a handle watches while it waits and asks for an item only
                               after its look, so its item has looked when it comes.
                               Needs evidence=chosen, and of the rules for the heads
                               allows only restart. Adds "waiting_counters", the
                               counters that all handles together start with. With
                               stale=remove a handle also watches while it has an item, and
                               has a new choice when that item goes
     watch=again               the same, but every handle looks again over each next LABELS
                               labels and asks with its newest choice. Needs stale=remove.
                               With evidence=chosen and stale=remove together "choices" has
                               a row for each item: the step at which it came, its handle
                               and the pulls it chose
     copies=first|both         a handle that a looked item chose gets no item, and an
                               item that watches there goes: at that look, or at its
                               own if both items chose the other's handle. For the
                               residual sources with squares, and not with heads=weights
     stale=remove              an item that has looked looks again over each next LABELS
                               labels, and goes if a pull it chose does not pass. For the
                               residual sources with squares, not with after=, and of the
                               rules for the heads only with restart. An item that goes
                               restarts nothing
     wrong=HOST@BORN:PULL,...  the item admitted at the handle HOST at the step BORN chooses
                               PULL too at its first look, as if by chance. For items
                               that look, not with change=. "wrong" repeats each entry
                               with the step of that look, or null if there was none. A
                               pull that the item chose anyway is refused
     test=constant             the creation test's fits get a constant input. For
                               experiments, like the next three. For the residual sources
                               without slow averages, not with change=
     test=sign                 they get one more input instead, 1 or -1 by the side of the
                               previous pull
     test=own                  they read only the last outcome and the age of the handle
     test=own-constant         they read those and a constant
     follow=LABELS             "followed" has a row for a handle at every so many of its
                               labels, if its drawer sticks and has no item yet and its
                               window is full: the step, the handle, its labels, the sums
                               over the window of the squared errors before and after the
                               second fit, that fit's weight of the age, and the constant
                               it has put together. It reads the layout and changes nothing
                               else. For the same sources as test=
     after=EVERY               also score a block after each admission and each look,
                               reading the heads at one pull in EVERY
     grid=16                   also score 16 checks per doubling where the output has 4, for
                               any source. "checks" has a row for each:
                               the step, the error over all handles and those of the
                               convention, sticking and coin handles. "finest" is the
                               arrival on them. It adds no record per item, and nothing
                               else in the output changes
     change=BEFORE:HOW         the workshop changes once, as drawn by Workshop_change,
                               after BEFORE scored pulls, one or more

   With a change, stdin is what --generate-change writes: two packed streams end to end,
   the initial pair and BEFORE transitions, then the change, then another initial pair and
   the requested transitions. The second initial pair is never scored. A learner that goes
   on trains on it, since leaving it out would tell the learner of the change. HOW is
     kept                      the learner goes on with everything it has. Handed items
                               stay too, and each cause that the change makes gets a new
                               one, on its first handle that has none
     fresh                     a new learner starts at the change
     deleted                   like kept, but every item goes at the change, before the
                               next pull. Heads, creation tests and all steps go on. For
                               the residual sources with squares, not with heads=weights
     steps                     like kept, but the steps of the heads and of a cell start
                               again. For sources without items alone
     means                     like kept, but the means of centred heads start again.
                               Needs step=centred
   A record then describes the time after the change. Its blocks count from there, while
   steps of events, births, looks and updates count from the learner's own start. For a
   learner that goes on, "before" is the whole record as it stood at the change. This key
   does not add the records per item.

   Centred heads with a change or stale=remove add their means to the record, one for each
   item alive or for each input of a source without items. With stale=remove "folds" has a
   row for each item that went by its own look: the step, its handle, its mean, and the
   root mean square over the heads of the weight times the distance of that mean from one
   half. By so much the answers would differ if the weight moved into the bias at the
   mean. *)
open Deep_schema
open Workshop_stream
open Workshop_heads
open Record
module R = Growth

let option = function None -> Null | Some n -> Int n
let list f a = List (List.map f a)
let ints a = list (fun n -> Int n) (Array.to_list a)

let clock = function
  | "global" -> Global
  | "visits" -> Visits
  | "constant" -> Constant
  | "pair" -> Pair
  | _ -> invalid_arg "clock"

type tally = {
  at : int;
  doubling : bool;
  mutable d : float;
  mutable outside : float;
  mutable wrong : float;
  mutable loss : float;
  mutable baseline : float;
  parts : float array;
  every : int;
  dense_only : bool;  (** read for the denser grid alone, so it leaves the items out *)
  items : (int * int, int * float) Hashtbl.t;
}

let tally ?(every = 1) ?(dense_only = false) n actions (at, doubling) =
  {
    at;
    doubling;
    d = 0.;
    outside = 0.;
    wrong = 0.;
    loss = 0.;
    baseline = 0.;
    parts = Array.make n 0.;
    every;
    dense_only;
    items = Hashtbl.create actions;
  }

let mean b = b.d /. float block

let describe w b =
  let avg x = Float (x /. float block) in
  let part i sum =
    Float (sum /. float (block * Workshop.elsewhere w.Workshop.parts.(i)))
  in
  List
    [
      Int b.at;
      avg b.d;
      avg b.outside;
      avg b.wrong;
      avg b.loss;
      avg b.baseline;
      List (Array.to_list (Array.mapi part b.parts));
      list
        (fun ((a, born), (n, total)) ->
          List [ Int a; Int born; Int n; Float (total /. float n) ])
        (Hashtbl.to_seq b.items |> List.of_seq |> List.sort compare);
    ]

(* [Gq.answer] on the bias and the first [used] inputs, summed in the same order. The inputs
   after them are zero, so the answer is the same. Every scored pull asks all heads, and a
   learner that may keep 2N items has reserved many more inputs than it uses. *)
let answer_with x used (row : Gq.t) =
  let total = ref 0. in
  for i = 0 to used do
    total := !total +. (row.theta.(i) *. x.(i))
  done;
  !total

(* Overall error, then that of the convention, sticking and coin handles. *)
let describe_kinds w b =
  let reads = block / b.every in
  let error kind =
    let sum = ref 0. and handles = ref 0 in
    Array.iteri
      (fun i (p : Workshop.part) ->
        if p.kind = kind then (
          sum := !sum +. b.parts.(i);
          handles := !handles + Workshop.elsewhere p))
      w.Workshop.parts;
    Float (!sum /. float (reads * !handles))
  in
  List
    [ Int b.at; Float (b.d /. float reads); error Convention; error Sticking; error Coin ]

let growth_record (t : R.t) =
  let sum a = Array.fold_left ( + ) 0 a in
  let event (e : R.event) =
    List [ Int e.at; Int e.host; Int e.slot; Float e.score; option e.removed ]
  in
  let remaining =
    Array.to_list t.candidates
    |> List.filter_map
         (Option.map (fun (c : Discovery.candidate) ->
              List
                [
                  Int (List.hd c.path);
                  Int (min c.filled Discovery.window);
                  (if c.filled >= Discovery.window then Float (Discovery.share c)
                   else Null);
                ]))
  in
  Object
    [
      ("alive", Int (Array.length t.rows));
      ("asked", Int (sum t.requests));
      ("refused", Int (sum t.refused));
      ("requests_by_host", ints t.requests);
      ("refusals_by_host", ints t.refused);
      ("deferred", Int t.deferred);
      ("full_checks", Int t.full);
      ("refusing_checks", Int t.refusing);
      ("first_full", option t.first_full);
      ("events", list event (List.rev t.events));
      ("remaining", List remaining);
    ]

(* Only for a learner that may remove items: each removal and the passes it silenced. *)
let removal_record (t : R.t) =
  let removal (r : R.removal) = List [ Int r.at; Int r.host; Int r.born; option r.by ] in
  [
    ("removals", list removal (List.rev t.removals)); ("silenced_by_host", ints t.silenced);
  ]

(* Whose step starts again when an item has looked. *)
type target = Every | Touched | Weights
type heads_rule = Keep | At_admission | At_look of target
type how = Kept | Fresh | Steps | Deleted | Means

type settings = {
  change : (int * how) option;
  update : R.update;
  schedule : (int * int) list;
  heads_rule : heads_rule;
  restarts : int list;
  centred : bool;
  shrink : shrink;
  fits : R.fits;
  copies : R.copies;
  weed : bool;
  wrong : R.mistake list;
  chosen : bool;
  waiting : R.waiting;
  test : R.test;
  follow : int option;
  after : int option;
  dense : bool;
  detailed : bool;
}

let settings ~name ~clock_of_heads ~clock ~initial ~steps ~actions ~cap words =
  let number text =
    match int_of_string_opt text with
    | Some n when n >= 0 -> n
    | _ -> invalid_arg "setting: number"
  in
  let given =
    List.map
      (fun word ->
        match String.index_opt word '=' with
        | None -> invalid_arg "setting: key=value"
        | Some i ->
            (String.sub word 0 i, String.sub word (i + 1) (String.length word - i - 1)))
      words
  in
  let keys = List.map fst given in
  if
    List.exists
      (fun k ->
        not
          (List.mem k
             [
               "update";
               "group";
               "look";
               "schedule";
               "heads";
               "restarts";
               "step";
               "shrink";
               "fits";
               "evidence";
               "watch";
               "copies";
               "stale";
               "wrong";
               "test";
               "follow";
               "after";
               "grid";
               "change";
             ]))
      keys
    || List.length (List.sort_uniq compare keys) <> List.length keys
  then invalid_arg "setting: unknown or repeated";
  let find key = List.assoc_opt key given in
  let update =
    match
      (Option.map (String.split_on_char ':') (find "update"), find "group", find "look")
    with
    | (None | Some [ "pairs" ]), None, None -> R.Pairs
    | Some [ "squares"; c; limit ], Some rule, Some look ->
        (* Recovery fixes these for the separate lines, so a command must not claim others. *)
        if clock <> Pair || initial <> 0.1 then invalid_arg "squares: pair clock from 0.1";
        let look = number look and c = float_of_string c in
        (* The first label weighs the prior by 1 - 1 / (c + 1/2). Zero forgets nothing. *)
        let first = 1. -. (1. /. (c +. 0.5)) in
        if look = 0 || not (c = 0. || (c > 0. && Float.is_finite c && first > 0.)) then
          invalid_arg "squares";
        Lines { fit = Squares (c, Recovery.limit limit); rule = Recovery.rule rule; look }
    | _ -> invalid_arg "setting: squares needs group and look, pairs takes neither"
  in
  let entry text =
    match String.split_on_char '@' text with
    | [ host; at ] ->
        let host = number host and at = number at in
        if host >= actions || at > steps then invalid_arg "schedule range";
        (host, at)
    | _ -> invalid_arg "schedule entry"
  in
  let schedule =
    match find "schedule" with
    | None -> []
    | Some text -> List.map entry (String.split_on_char ',' text)
  in
  if name = "scheduled" <> (schedule <> []) then invalid_arg "schedule source";
  if
    List.stable_sort (fun (_, a) (_, b) -> compare a b) schedule <> schedule
    || List.length (List.sort_uniq compare (List.map fst schedule))
       <> List.length schedule
    || List.length schedule > cap
  then invalid_arg "schedule order or length";
  let heads_rule =
    match find "heads" with
    | None -> Keep
    | Some "restart" -> At_admission
    | Some "look" -> At_look Every
    | Some "touched" -> At_look Touched
    | Some "weights" -> At_look Weights
    | Some _ -> invalid_arg "setting: heads"
  in
  if heads_rule <> Keep && clock_of_heads <> Visits then
    invalid_arg "setting: a rule for the heads needs the visits clock";
  (match (heads_rule, update) with
  | At_look _, Pairs -> invalid_arg "setting: items that learn by pairs never look"
  | _ -> ());
  let centred =
    match find "step" with
    | None -> false
    | Some "centred" -> true
    | Some _ -> invalid_arg "setting: step"
  in
  if centred && heads_rule = At_look Weights then
    invalid_arg "setting: centred heads have one step each";
  let fixed_world = find "change" = None in
  let shrink =
    match Option.map (String.split_on_char ':') (find "shrink") with
    | None -> Plain
    | Some [ "hold"; c ] -> Hold (number c)
    | Some [ "length"; c ] -> Length (number c)
    | Some _ -> invalid_arg "setting: shrink"
  in
  if shrink <> Plain && not fixed_world then invalid_arg "setting: shrink with change";
  let restarts =
    match find "restarts" with
    | None -> []
    | Some text -> List.map number (String.split_on_char ',' text)
  in
  let rec rise last = function
    | [] -> true
    | at :: rest -> at > last && at <= steps && rise at rest
  in
  if not (rise 0 restarts) then invalid_arg "setting: restarts order or range";
  if restarts <> [] && (heads_rule <> At_admission || shrink <> Plain || not fixed_world)
  then invalid_arg "setting: restarts need heads=restart alone and a fixed world";
  let fits =
    match find "fits" with
    | None -> R.Continue
    | Some "restart" -> Restart
    | Some "window" -> Window
    | Some _ -> invalid_arg "setting: fits"
  in
  if fits <> Continue && not (String.starts_with ~prefix:"residual" name) then
    invalid_arg "setting: only the residual test fits predictions";
  let copies =
    match find "copies" with
    | None -> R.Keep
    | Some "first" -> First
    | Some "both" -> Both
    | Some _ -> invalid_arg "setting: copies"
  in
  if copies <> Keep && heads_rule = At_look Weights then
    invalid_arg "setting: a weight's clock cannot move with its input";
  let weed =
    match find "stale" with
    | None -> false
    | Some "remove" -> true
    | Some _ -> invalid_arg "setting: stale"
  in
  if weed && (find "after" <> None || not (List.mem heads_rule [ Keep; At_admission ]))
  then invalid_arg "setting: stale with after or a rule for looks";
  let chosen =
    match find "evidence" with
    | None -> false
    | Some "chosen" -> true
    | Some _ -> invalid_arg "setting: evidence"
  in
  let waiting =
    match find "watch" with
    | None -> R.Blind
    | Some "waiting" -> Once
    | Some "again" -> Again
    | Some _ -> invalid_arg "setting: watch"
  in
  if waiting <> Blind && not (List.mem heads_rule [ Keep; At_admission ]) then
    invalid_arg "setting: no look comes after an admission to start the heads again";
  let test =
    match find "test" with
    | None -> R.Whole
    | Some "constant" -> Constant
    | Some "sign" -> Sign
    | Some "own" -> Own
    | Some "own-constant" -> Own_constant
    | Some _ -> invalid_arg "setting: test"
  in
  let follow = Option.map number (find "follow") in
  if follow = Some 0 then invalid_arg "setting: follow";
  if
    (test <> Whole || follow <> None)
    && (find "change" <> None || not (List.mem name [ "residual"; "residual-age" ]))
  then invalid_arg "setting: test and follow need the residual test and a fixed world";
  let mistake text =
    match String.split_on_char ':' text with
    | [ item; pull ] ->
        let host, born = entry item and pull = number pull in
        if pull >= actions then invalid_arg "wrong range";
        { R.host; born; pull; made = None }
    | _ -> invalid_arg "wrong entry"
  in
  let wrong =
    match find "wrong" with
    | None -> []
    | Some text -> List.map mistake (String.split_on_char ',' text)
  in
  if wrong <> [] && find "change" <> None then invalid_arg "setting: wrong with change";
  let after =
    match Option.map number (find "after") with
    | Some every when every = 0 || block mod every <> 0 ->
        invalid_arg "setting: after needs a divisor of the block"
    | after -> after
  in
  let dense =
    match find "grid" with
    | None -> false
    | Some "16" -> true
    | Some _ -> invalid_arg "setting: grid"
  in
  let change =
    match Option.map (String.split_on_char ':') (find "change") with
    | None -> None
    | Some [ at; how ] ->
        let how =
          match how with
          | "kept" -> Kept
          | "fresh" -> Fresh
          | "steps" -> Steps
          | "deleted" -> Deleted
          | "means" -> Means
          | _ -> invalid_arg "setting: change"
        in
        if number at = 0 then
          invalid_arg "setting: no change before the first scored pull";
        Some (number at, how)
    | Some _ -> invalid_arg "setting: change"
  in
  (match change with
  | Some (_, how)
    when chosen && not (weed && waiting <> Blind && List.mem how [ Kept; Fresh ]) ->
      invalid_arg
        "setting: evidence is kept only where the world does not change, or where \
         handles watch and stale items go"
  | _ -> ());
  if change <> None && (after <> None || List.mem name [ "late"; "scheduled" ]) then
    invalid_arg "setting: no change with after or a schedule";
  (match change with
  | Some (_, Deleted)
    when update = Pairs
         || (not (String.starts_with ~prefix:"residual" name))
         || heads_rule = At_look Weights ->
      invalid_arg "setting: these items cannot be deleted and made again"
  | Some (_, Means) when not centred ->
      invalid_arg "setting: only centred heads have means"
  | _ -> ());
  let detailed =
    List.exists (fun key -> not (List.mem key [ "change"; "step"; "grid" ])) keys
  in
  {
    change;
    update;
    schedule;
    heads_rule;
    restarts;
    centred;
    shrink;
    fits;
    copies;
    weed;
    wrong;
    chosen;
    waiting;
    test;
    follow;
    after;
    dense;
    detailed;
  }

(* The blocks of one stretch of the stream. [origin] is the learner's step at its first
   scored prediction. *)
type stretch = {
  origin : int;
  length : int;
  digest : string;
  blocks : tally list;
  checks : tally list;  (** the denser grid, if a command asks for one *)
  final : tally;
  mutable waiting : tally list;
  mutable current : tally list;
  mutable selection_sum : float;
  mutable samples : int;
}

let stretch ?(dense = false) parts actions ~origin ~length ~digest =
  let blocks = List.map (tally parts actions) (checkpoints length) in
  let checks =
    if dense then
      List.map (tally ~dense_only:true parts actions) (checkpoints ~per:16 length)
    else []
  in
  let final = tally parts actions (length - block, false) in
  {
    origin;
    length;
    digest;
    blocks;
    checks;
    final;
    waiting = List.merge (fun a b -> compare a.at b.at) blocks checks @ [ final ];
    current = [];
    selection_sum = 0.;
    samples = 0;
  }

(* What each item had to learn from and what it made of it. The layout adds the
   pulls that touch its cause. A coin has none. *)
let item_record w (r : R.item) =
  let actions = Workshop.n_actions w in
  let members f =
    List (List.init actions Fun.id |> List.filter f |> List.map (fun a -> Int a))
  in
  let part a = fst w.Workshop.routes.(a) in
  let coin = w.parts.(part r.host).kind = Coin in
  let watched, learned =
    match r.stage with
    | Table -> (0, [])
    | Watching e -> (e.evidence.labels, [])
    | Learning m ->
        let trained =
          List.fold_left (fun n (c : Supplied.cell) -> n + c.used) 0 m.cells
        in
        let a, b = Recovery.pooled_line m in
        ( r.labels - trained,
          [
            ("selected", members (R.selected m));
            ("line", List [ Float a; Float b ]);
            ("largest", Float m.largest);
          ] )
  in
  Object
    ([
       ("host", Int r.host);
       ("born", Int r.born);
       ("looked", option r.looked);
       ("watched", Int watched);
       ("trained", Int (r.labels - watched));
       ("true", members (fun a -> part a = part r.host && not coin));
     ]
    @ learned)

let mistake_record (m : R.mistake) =
  List [ Int m.host; Int m.born; Int m.pull; option m.made ]

let run w seed steps name parallel cap head_clock item_clock initial threshold
    {
      change;
      update;
      schedule;
      heads_rule;
      restarts;
      centred;
      shrink;
      fits;
      copies;
      weed;
      wrong;
      chosen;
      waiting;
      test;
      follow;
      after;
      dense;
      detailed;
    } stream =
  let actions = Workshop.n_actions w in
  let change =
    Option.map (fun (at, how) -> (at, how, Workshop_change.draw w seed)) change
  in
  let packed = reader w stream in
  (* The world as it is now is the filter's own. *)
  let filter = ref (tracker w) in
  let w, skipped =
    match change with
    | Some (at, Fresh, c) ->
        for i = 0 to at do
          let pair = packed i in
          advance !filter ~action:(pair / 2) ~obs:(pair mod 2)
        done;
        filter := Workshop_change.tracker c !filter;
        (c.after, at + 1)
    | _ -> (w, 0)
  in
  let causes = hosts w in
  let parts = Array.length w.parts in
  (* One belief for each cause, in the order of the parts. A change moves handles only. *)
  let hidden =
    List.init parts Fun.id
    |> List.filter (fun i -> w.parts.(i).kind <> Workshop.Coin)
    |> Array.of_list
  in
  let passive dim read = { dim; parameters = 0; read; advance = (fun _ _ _ -> ()) } in
  let source, growth =
    match name with
    | "trace" | "gru" -> (cell ~gru:(name = "gru") ~actions ~seed ~initial, None)
    | "oracle" ->
        ( passive (List.length causes) (fun x ->
              Array.iteri (fun i part -> x.(1 + i) <- !filter.belief.(part)) hidden),
          None )
    | "traces" ->
        let h = Discovery.traces actions in
        let dim = Array.length h in
        ( {
            (passive dim (fun x -> Array.blit h 0 x 1 dim)) with
            advance =
              (fun _ pair _ -> Discovery.observe h ~action:(pair / 2) ~obs:(pair mod 2));
          },
          None )
    | _ ->
        let rule, history =
          match name with
          | "supplied" -> (R.Supplied, R.Standard)
          | "late" | "scheduled" -> (Delayed, Standard)
          | "local" -> (Local, Standard)
          | "exhausted" -> (Exhausted, Standard)
          | "residual" -> (Residual, Standard)
          | "residual-long" -> (Residual, Both)
          | "residual-age" -> (Residual, Long_age)
          | "residual-slow" -> (Residual, Slow)
          | "random" -> (Random_hosts, Standard)
          | "prune" -> (Prune, Standard)
          | _ -> invalid_arg "source"
        in
        let t =
          R.create_with_history ~update ~fits ~copies ~weed ~chosen ~waiting ~wrong ~test
            history ~rule ~parallel ~cap ~clock:item_clock ~initial ~actions ~seed
        in
        ( passive cap (fun x ->
              Array.iteri (fun i (r : R.item) -> x.(i + 1) <- r.value) t.rows;
              (* An item that went leaves its last value behind. *)
              let used = 1 + Array.length t.rows in
              Array.fill x used (Array.length x - used) 0.),
          Some t )
  in
  if detailed && growth = None then invalid_arg "settings without items";
  let at_first = Option.fold ~none:0 ~some:R.waiting_counters growth in
  (match change with
  | Some (_, Steps, _) when growth <> None || head_clock <> Visits ->
      invalid_arg "only heads and cells can start their steps again"
  | Some (_, (Kept | Means), c)
    when name = "supplied"
         && List.length causes + List.length (Workshop_change.handles c ~taken:causes)
            > cap ->
      invalid_arg "no room for the items handed over at the change"
  | _ -> ());
  let schedule =
    ref
      (match name with
      | "supplied" -> List.map (fun a -> (a, 0)) causes
      | "late" ->
          List.mapi (fun i a -> (a, (1 + (i mod 2)) * steps / 4)) causes
          |> List.stable_sort (fun (_, a) (_, b) -> compare a b)
      | _ -> schedule)
  in
  let each = heads_rule = At_look Weights in
  let heads = create ~each ~centred ~shrink actions source.dim head_clock in
  let x = Array.make (source.dim + 1) 0. in
  x.(0) <- 1.;
  let pair i = packed (skipped + i) in
  let consume i =
    let action = pair i / 2 and obs = pair i mod 2 in
    advance !filter ~action ~obs;
    Option.iter
      (fun (t : R.t) ->
        if i = 0 then R.prime t ~action ~obs;
        if t.rule = Residual then R.remember t ~action ~obs)
      growth
  in
  let digest = Digest.to_hex (Digest.string stream) in
  let last_stretch origin = stretch ~dense parts actions ~origin ~length:steps ~digest in
  let now =
    ref
      (match change with
      | Some (at, (Kept | Steps | Deleted | Means), _) ->
          let digest =
            Digest.to_hex (Digest.substring stream 0 (bytes_per_pull w * (at + 1)))
          in
          stretch ~dense parts actions ~origin:0 ~length:at ~digest
      | _ -> last_stretch 0)
  in
  let deletes = match change with Some (_, Deleted, _) -> true | _ -> false in
  let extra = ref [] and failed = ref None in
  let followed = ref [] in
  let note_wait every (t : R.t) time action =
    let part a = fst w.Workshop.routes.(a) in
    let has_item = Array.exists (fun (r : R.item) -> part r.host = part action) t.rows in
    match t.candidates.(action) with
    | Some c
      when w.parts.(part action).kind = Sticking
           && (not has_item)
           && c.updates mod every = 0
           && c.filled >= Discovery.window ->
        let total, left = Discovery.errors c in
        let figures = [ total; left; c.u.(1); R.offset t c ] in
        followed :=
          List
            (Int time :: Int action :: Int c.updates
            :: List.map (fun v -> Float v) figures)
          :: !followed
    | _ -> ()
  in
  let folds = ref [] in
  let choices = ref [] in
  (* An item that goes takes its choice with it, so note it when the item comes. *)
  let note_choice time (r : R.item) =
    if r.born = time then
      let pulls = List.filter (R.speaks_for r) (List.init actions Fun.id) in
      choices := List [ Int time; Int r.host; list (fun a -> Int a) pulls ] :: !choices
  in
  let note_fold time slot (r : R.item) =
    if r.stale then
      let mean = heads.mean.(slot) in
      let moved (row : Gq.t) =
        Score.squared (row.theta.(slot + 1) *. mean) (row.theta.(slot + 1) *. R.neutral)
      in
      let total = Array.fold_left (fun sum row -> sum +. moved row) 0. heads.rows in
      let apart = sqrt (total /. float actions) in
      folds := List [ Int time; Int r.host; Float mean; Float apart ] :: !folds
  in
  let recurrent = name = "trace" || name = "gru" in
  let started = Sys.time () in
  let rec supply t time =
    match !schedule with
    | (a, at) :: rest when at = time ->
        schedule := rest;
        R.supply t heads time [ a ];
        supply t time
    | _ -> ()
  in
  consume 0;
  source.advance 0 (pair 0) [||];
  Option.iter
    (fun (t : R.t) ->
      if t.rule = Supplied || t.rule = Delayed then (
        supply t 0;
        (* The initial pair supplies the input for the first scored label. *)
        Array.iter
          (fun r -> R.advance r t.clock ~initial ~time:0 ~pair:(pair 0) ~last:0)
          t.rows))
    growth;
  let exception Failed in
  let check v = if not (Float.is_finite v) then raise Failed in
  let score step action obs =
    let now = !now and routes = !filter.w.routes in
    let rec start () =
      match now.waiting with
      | b :: rest when b.at = step ->
          now.current <- b :: now.current;
          now.waiting <- rest;
          start ()
      | _ -> ()
    in
    start ();
    if now.current <> [] then
      now.current <- List.filter (fun b -> step < b.at + block) now.current;
    let select = selection now.length step in
    (* A sparse block reads the heads at one pull in [every] and leaves the items out. *)
    let due = List.filter (fun b -> (step - b.at) mod b.every = 0) now.current in
    if select || due <> [] then (
      let truth = Array.init actions (answer !filter) in
      let used = match growth with Some t -> Array.length t.rows | None -> source.dim in
      let ys = Array.map (answer_with x used) heads.rows in
      let d = Score.actions ys ~truth in
      (* A pull that only the denser grid reads must not end a run that would go on. *)
      if select || List.exists (fun b -> not b.dense_only) due then check d.mean;
      if select then (
        now.samples <- now.samples + 1;
        now.selection_sum <- now.selection_sum +. d.mean);
      let wrong, loss = Score.call ys.(action) ~obs in
      List.iter
        (fun b ->
          b.d <- b.d +. d.mean;
          b.wrong <- b.wrong +. wrong;
          b.loss <- b.loss +. loss;
          b.outside <- b.outside +. d.outside;
          Array.iteri
            (fun a (i, _) ->
              b.parts.(i) <- b.parts.(i) +. d.squared.(a);
              let base =
                if w.parts.(i).kind = Sticking then
                  float (actions / 2) /. float (actions - 1)
                else 0.5
              in
              b.baseline <- b.baseline +. (Score.squared base truth.(a) /. float actions))
            routes;
          if b.every = 1 && not b.dense_only then
            Option.iter
              (fun (t : R.t) ->
                Array.iter
                  (fun (r : R.item) ->
                    (* A pruned host may return before the block ends. *)
                    let key = (r.host, r.born) in
                    let n, total =
                      Option.value (Hashtbl.find_opt b.items key) ~default:(0, 0.)
                    in
                    Hashtbl.replace b.items key
                      (n + 1, total +. Score.squared r.value truth.(r.host)))
                  t.rows)
              growth)
        due)
  in
  let looks = after <> None || match heads_rule with At_look _ -> true | _ -> false in
  let finished_watching slot (r : R.item) =
    match (heads_rule, r.stage) with
    | At_look Every, _ -> restart heads
    | At_look Touched, Learning m ->
        for a = 0 to actions - 1 do
          if a = r.host || R.selected m a then restart_head heads a
        done
    | At_look Weights, _ -> restart_input heads slot
    | _ -> ()
  in
  let completed = ref 0 in
  (* The step at which the steps of the heads and of a cell last started. *)
  let started_at = ref 0 in
  let restarts = ref restarts in
  let added_restart time =
    match !restarts with
    | at :: rest when at = time ->
        restarts := rest;
        true
    | _ -> false
  in
  let before = ref None in
  let cross (c : Workshop_change.t) at how report =
    before := Some (report ());
    filter := Workshop_change.tracker c !filter;
    now := last_stretch (at + 1);
    if how = Means then restart_means heads;
    match (how, growth) with
    | Steps, _ ->
        restart heads;
        started_at := at
    | Deleted, Some t -> R.clear t heads at
    | _, Some t when t.rule = Supplied ->
        R.supply t heads at (Workshop_change.handles c ~taken:causes);
        if heads_rule = At_admission then restart heads
    | _ -> ()
  in
  let run_to total report =
    for time = 1 to total do
      let p = pair time and last = pair (time - 1) in
      let action = p / 2 and obs = p mod 2 in
      source.read x;
      let row = heads.rows.(action) in
      let error = Gq.answer row x -. float obs in
      check error;
      if time > !now.origin then score (time - 1 - !now.origin) action obs;
      let dh = if recurrent then derivative row error else [||] in
      Option.iter
        (fun (t : R.t) ->
          if t.rule = Prune then
            Array.iteri (fun i r -> R.contribute r heads.magnitude.(i)) t.rows;
          R.observe t ~time ~last ~pair:p ~x;
          Option.iter (fun every -> note_wait every t time action) follow)
        growth;
      let used = match growth with Some t -> Array.length t.rows | None -> source.dim in
      learn heads ~used ~time ~action ~obs ~x ~prune:(name = "prune");
      source.advance (time - !started_at) p dh;
      consume time;
      Option.iter
        (fun (t : R.t) ->
          (* Only a label of its own can end an item's watch. The item may go at once. *)
          let own (r : R.item) = r.host = action && r.looked = Some time in
          let looked = looks && Array.exists own t.rows in
          R.yield t heads time;
          if centred && weed then Array.iteri (note_fold time) t.rows;
          R.discard t heads time;
          let before = t.events in
          (match t.rule with
          | Supplied | Delayed -> supply t time
          | _ ->
              if time mod Discovery.cadence = 0 then R.decide t heads time (R.proposals t));
          let changed = ref (t.events != before) in
          let added = added_restart time in
          if (!changed && heads_rule = At_admission) || added then restart heads;
          if !changed && chosen && weed then Array.iter (note_choice time) t.rows;
          if looks then
            Array.iteri
              (fun slot (r : R.item) -> if own r then finished_watching slot r)
              t.rows;
          if looked then changed := true;
          match after with
          | Some every when !changed && time + block <= steps ->
              let b = tally ~every parts actions (time, false) in
              !now.current <- b :: !now.current;
              extra := b :: !extra
          | _ -> ())
        growth;
      completed := time;
      match change with
      | Some (at, ((Kept | Steps | Deleted | Means) as how), c) when time = at ->
          cross c at how report
      | _ -> ()
    done
  in
  let report () =
    let { origin; blocks; checks; final; selection_sum; samples; digest; _ } = !now in
    let w = !filter.w in
    let seconds = Sys.time () -. started in
    (* On a stretch shorter than a block the final one would start before the stretch. *)
    let complete b = b.at >= 0 && origin + b.at + block <= !completed in
    let reached blocks =
      if !failed <> None then Null
      else option (arrival ~threshold (List.map (fun b -> (b.at, mean b)) blocks))
    in
    let test_weights n =
      match growth with
      | Some t when t.rule = Residual -> (actions - n) * (R.test_inputs t + 1 + n)
      | _ -> 0
    in
    let dim, items, auxiliary, updates, fits, test, reserved =
      match growth with
      | None ->
          ( source.dim,
            source.parameters,
            0,
            (if recurrent then !completed else 0),
            0,
            0,
            source.parameters )
      | Some t ->
          let n = Array.length t.rows in
          let sum f = Array.fold_left (fun total r -> total + f (R.weights r)) 0 t.rows in
          (* An item with every pull separate still keeps its unused pooled line. *)
          let most =
            match update with Pairs -> 4 * actions | Lines _ -> (4 * actions) + 2
          in
          (n, sum fst, sum snd, t.labels, t.fits, test_weights n, cap * most)
    in
    let fields =
      [
        ("ocaml", String Sys.ocaml_version);
        ("stream_digest", String digest);
        ("processor_seconds", Float seconds);
        ("steps_per_second", Float (float !completed /. seconds));
        ("peak_heap_bytes", Int ((Gc.quick_stat ()).top_heap_words * (Sys.word_size / 8)));
        ("failed", option !failed);
        ("T", reached (List.filter (fun b -> b.doubling) blocks));
        ("fine", reached blocks);
        ("head_updates", Int !completed);
        ("source_updates", Int updates);
        ("test_fits", Int fits);
        ("head_weights", Int ((1 + dim) * actions));
        ("head_reserved", Int (Array.length x * actions));
        ("source_weights", Int items);
        ("source_reserved", Int reserved);
        ("test_weights", Int test);
        ("test_initial", Int (test_weights 0));
        ( "head_auxiliary",
          Int
            (((if each then 2 else 1) * (1 + dim) * actions)
            + if centred then 2 * dim else 0) );
        ("source_auxiliary", Int auxiliary);
        ("selection_samples", Int samples);
        ( "selection",
          if !failed = None then Float (selection_sum /. float samples) else Null );
        ("blocks", list (describe w) (List.filter complete blocks));
        ("final", if complete final then describe w final else Null);
        ("growth", match growth with None -> Null | Some t -> growth_record t);
      ]
    in
    let used = match growth with None -> source.dim | Some t -> Array.length t.rows in
    fields
    @ (if centred && (weed || change <> None) then
         [
           ("means", list (fun m -> Float m) (Array.to_list (Array.sub heads.mean 0 used)));
         ]
       else [])
    @ (if waiting <> Blind then [ ("waiting_counters", Int at_first) ] else [])
    @ (if dense then
         [
           ("finest", reached checks);
           ("checks", list (describe_kinds w) (List.filter complete checks));
         ]
       else [])
    @ (if centred && weed then [ ("folds", List (List.rev !folds)) ] else [])
    @ (if chosen && weed then [ ("choices", List (List.rev !choices)) ] else [])
    @
    match growth with
    | Some t when detailed ->
        ("items", List (Array.to_list (Array.map (item_record w) t.rows)))
        :: (if copies <> Keep || weed || deletes then removal_record t else [])
        @ (if follow <> None then [ ("followed", List (List.rev !followed)) ] else [])
        @ (if wrong <> [] then [ ("wrong", list mistake_record wrong) ] else [])
        @
        if after <> None then
          [ ("after", list (describe_kinds w) (List.filter complete (List.rev !extra))) ]
        else []
    | _ -> []
  in
  let total =
    match change with
    | Some (at, (Kept | Steps | Deleted | Means), _) -> at + 1 + steps
    | Some (_, Fresh, _) | None -> steps
  in
  (try run_to total report with Failed -> failed := Some !completed);
  match change with
  | Some (at, how, c) ->
      (* A learner that failed before the change has no time after it. *)
      if how <> Fresh && !before = None then (
        before := Some (report ());
        now := last_stretch (at + 1));
      let places = ("places", ints c.places) in
      let earlier = match !before with None -> Null | Some fields -> Object fields in
      Object (report () @ [ places; ("before", earlier) ])
  | None -> Object (report ())

let change_of n g seed =
  let drawers = int_of_string n in
  if not (List.mem drawers [ 16; 64; 256 ]) then invalid_arg "size";
  Workshop_change.draw
    (Workshop.make ~drawers ~group:(int_of_string g) ())
    (int_of_string seed)

let () =
  match Array.to_list Sys.argv with
  | [ _; "--supplied"; n; seed; length; name; step ] ->
      let drawers = int_of_string n in
      if drawers <> 16 && drawers <> 64 then invalid_arg "size";
      let w = Workshop.make ~drawers () in
      let stream = really_input_string stdin (int_of_string length + 1) in
      Supplied.run w (int_of_string seed) (Supplied.arm name) (float_of_string step)
        stream
      |> to_string |> print_endline
  | [ _; "--generate"; n; g; seed; steps ] ->
      let drawers = int_of_string n in
      if not (List.mem drawers [ 16; 64; 256 ]) then invalid_arg "size";
      let w = Workshop.make ~drawers ~group:(int_of_string g) () in
      print_string (generate w (int_of_string seed) (1 + int_of_string steps))
  | [ _; "--generate-change"; n; g; seed; before; after ] ->
      let c = change_of n g seed in
      print_string
        (Workshop_change.generate c (int_of_string seed) ~before:(int_of_string before)
           ~after:(int_of_string after))
  | [ _; "--places"; n; g; seed ] ->
      print_endline (to_string (ints (change_of n g seed).places))
  | _ :: n :: g :: seed :: length :: name :: mode :: cap :: h :: i :: initial :: delta
    :: words ->
      let drawers = int_of_string n in
      (* Their cost grows with the cube of the size, to days a seed at 256. *)
      if drawers > 64 && List.mem name [ "trace"; "gru" ] then
        invalid_arg "size: no trained cell above 64 drawers";
      let w = Workshop.make ~drawers ~group:(int_of_string g) () in
      let steps = int_of_string length in
      let item_clock = clock i and initial = float_of_string initial in
      let actions = Workshop.n_actions w and cap = int_of_string cap in
      let settings =
        settings ~name ~clock_of_heads:(clock h) ~clock:item_clock ~initial ~steps
          ~actions ~cap words
      in
      let earlier = match settings.change with None -> 0 | Some (at, _) -> at + 1 in
      let stream = really_input_string stdin (bytes_per_pull w * (earlier + steps + 1)) in
      let result =
        run w (int_of_string seed) steps name (mode = "parallel") cap (clock h) item_clock
          initial (Q.of_string delta) settings stream
      in
      print_endline (to_string result)
  | _ -> invalid_arg "e2: use runs/e2/regenerate.sh"
