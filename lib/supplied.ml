open Workshop
(** E2 development only, groups of four. Pair and Thin use the layout only for placement
    and accounting. The other arms know which pulls touch the cause. Exact maps and exact
    initialisation additionally use its transition law. Counts belong to the map that made
    the prediction, including when many pairs share it. A skipped label never skips a
    state transition. *)

open Workshop_stream
open Record

type arm = Pair | Thin | Shared | Fixed_idle | Fixed_touch | Exact | Start

let arm = function
  | "pair" -> Pair
  | "thin" -> Thin
  | "shared" -> Shared
  | "idle" -> Fixed_idle
  | "touch" -> Fixed_touch
  | "exact" -> Exact
  | "start" -> Start
  | _ -> invalid_arg "supplied diagnostic"

type cell = {
  model : Gq.t;
  touch : bool;
  train : bool;
  mutable offered : int;
  mutable used : int;
  mutable sum : float;
  mutable squares : float;
}

type item = {
  host : int;
  kind : kind;
  by_pair : cell array;
  cells : cell list;
  mutable value : float;
  mutable previous : float;
  mutable gap : int;
}

let create filter arm host =
  let w = filter.w in
  let part = fst w.routes.(host) in
  let kind = w.parts.(part).kind and d = filter.decay.(part) in
  let exact pair touch =
    let a = pair / 2 in
    match (kind, touch) with
    | Convention, true ->
        let same = filter.positive.(host) = filter.positive.(a) in
        let y = if same = (pair mod 2 = 1) then 1. else 0. in
        (0.5 +. (d *. (y -. 0.5)), 0.)
    | Convention, false -> (0.5 *. (1. -. d), d)
    | Sticking, _ -> (1. -. d, if touch then 0. else d)
    | Coin, _ -> assert false
  in
  let cells = ref [] in
  let make pair touch =
    let train =
      match arm with
      | Exact -> false
      | Fixed_idle -> touch
      | Fixed_touch -> not touch
      | _ -> true
    in
    let offset, slope = if train && arm <> Start then (0.5, 0.) else exact pair touch in
    let model = Gq.create 2 in
    model.theta.(0) <- offset;
    model.theta.(1) <- slope;
    let c = { model; touch; train; offered = 0; used = 0; sum = 0.; squares = 0. } in
    cells := c :: !cells;
    c
  in
  let shared = lazy (make 0 false) in
  let by_pair =
    Array.init
      (2 * n_actions w)
      (fun pair ->
        let touch = fst w.routes.(pair / 2) = part in
        if touch || arm = Pair || arm = Thin || arm = Start then make pair touch
        else Lazy.force shared)
  in
  let value = if arm = Exact || arm = Start then answer filter host else 0.5 in
  { host; kind; by_pair; cells = !cells; value; previous = 0.; gap = 0 }

let advance r ~initial ~keep ~last pair =
  let y = r.value in
  if last >= 0 && pair / 2 = r.host then (
    let c = r.by_pair.(last) in
    c.offered <- c.offered + 1;
    if c.train && keep then (
      c.used <- c.used + 1;
      c.sum <- c.sum +. r.previous;
      c.squares <- c.squares +. (r.previous *. r.previous);
      let alpha = Items.rate initial c.used in
      ignore
        (Gq.one_step c.model ~x:[| 1.; r.previous |]
           ~c:(float (pair mod 2))
           ~alpha ~alpha_w:alpha)));
  let c = r.by_pair.(pair) in
  r.gap <- (if c.touch then 1 else if r.gap = 0 then 0 else r.gap + 1);
  r.previous <- y;
  let theta = c.model.theta in
  r.value <- theta.(0) +. (theta.(1) *. y)

let gap_bin n g =
  if g = 0 then 0
  else if g = 1 then 1
  else if g <= n / 4 then 2
  else if g <= n then 3
  else 4

type totals = { mutable count : int; mutable total : float }

let empty () = { count = 0; total = 0. }

let add t v =
  t.count <- t.count + 1;
  t.total <- t.total +. v

let mean t = if t.count = 0 then Null else Float (t.total /. float t.count)

let accounting rows kind touch =
  let pairs = ref 0
  and maps = ref 0
  and learned = ref 0
  and offered = ref 0
  and used = ref 0
  and spread = ref 0. in
  Array.iter
    (fun r ->
      if r.kind = kind then (
        Array.iter (fun c -> if c.touch = touch then incr pairs) r.by_pair;
        List.iter
          (fun c ->
            if c.touch = touch then (
              incr maps;
              if c.train then incr learned;
              offered := !offered + c.offered;
              used := !used + c.used;
              if c.used > 0 then
                spread := !spread +. (c.squares -. (c.sum *. c.sum /. float c.used))))
          r.cells))
    rows;
  Object
    [
      ("pairs", Int !pairs);
      ("maps", Int !maps);
      ("learned", Int !learned);
      ("offered", Int !offered);
      ("used", Int !used);
      ("variance", if !used = 0 then Null else Float (!spread /. float !used));
    ]

(** [diagnose] adds the signed error by gap to each block, and each item's error, largest
    absolute value so far and line between pulls of its cause where it has just one. The
    records of the other studies hold the output without it. *)
let run ?(diagnose = false) w seed arm initial stream =
  let actions = n_actions w and steps = String.length stream - 1 in
  let n = actions / 2 and filter = tracker w in
  let rows = Array.of_list (List.map (create filter arm) (hosts w)) in
  let heads = Workshop_heads.create actions (Array.length rows) Visits in
  let x = Array.make (Array.length rows + 1) 1. in
  let largest = Array.make (Array.length rows) 0. in
  let mask = Random.State.make [| seed; 59 |] in
  let consume i last pair =
    let action = pair / 2 and obs = pair mod 2 in
    let keep = arm <> Thin || Random.State.int mask 4 = 0 in
    Array.iter (fun r -> advance r ~initial ~keep ~last pair) rows;
    Workshop_stream.advance filter ~action ~obs;
    if i > 0 then Workshop_heads.learn heads ~time:i ~action ~obs ~x ~prune:false
  in
  let started = Sys.time () and completed = ref 0 and results = ref [] in
  let pair i = Char.code stream.[i] in
  consume 0 (-1) (pair 0);
  let exception Failed in
  let check v = if not (Float.is_finite v) then raise Failed in
  let prefix stop =
    let selected = empty () and final = empty () in
    let heads_d = Array.init 3 (fun _ -> empty ())
    and item_d = Array.init 2 (fun _ -> empty ())
    and gaps = Array.init 5 (fun _ -> empty ())
    and bias = Array.init 5 (fun _ -> empty ())
    and errors = Array.map (fun _ -> empty ()) rows in
    let index = function Convention -> 0 | Sticking -> 1 | Coin -> 2 in
    for t = !completed to stop - 1 do
      let p = pair (t + 1) in
      Array.iteri (fun i r -> x.(i + 1) <- r.value) rows;
      if diagnose then
        Array.iteri
          (fun i r -> largest.(i) <- Float.max largest.(i) (abs_float r.value))
          rows;
      check (Gq.answer heads.rows.(p / 2) x);
      let select = selection stop t and score = t >= stop - block in
      if select || score then (
        let truth = Array.init actions (answer filter) in
        let d = Score.actions (Array.map (fun h -> Gq.answer h x) heads.rows) ~truth in
        check d.mean;
        if select then add selected d.mean;
        if score then (
          add final d.mean;
          Array.iteri
            (fun a (k, _) -> add heads_d.(index w.parts.(k).kind) d.squared.(a))
            w.routes;
          Array.iteri
            (fun i r ->
              let err = Score.squared r.value truth.(r.host) in
              check err;
              add errors.(i) err;
              add item_d.(index r.kind) err;
              if r.kind = Sticking then (
                let g = gap_bin n r.gap in
                add gaps.(g) err;
                add bias.(g) (r.value -. truth.(r.host))))
            rows));
      consume (t + 1) (pair t) p;
      completed := t + 1
    done;
    let kind k =
      let i = index k in
      Object
        [
          ("head", mean heads_d.(i));
          ("item", mean item_d.(i));
          ("touch", accounting rows k true);
          ("idle", accounting rows k false);
        ]
    in
    let details i r =
      Object
        [
          ("host", Int r.host);
          ("kind", String (if r.kind = Sticking then "sticking" else "convention"));
          ("item", mean errors.(i));
          ("largest", Float largest.(i));
          ( "line",
            match List.filter (fun c -> not c.touch) r.cells with
            | [ c ] -> List [ Float c.model.theta.(0); Float c.model.theta.(1) ]
            | _ -> Null );
        ]
    in
    results :=
      Object
        ([
           ("steps", Int stop);
           ("selection", mean selected);
           ("samples", Int selected.count);
           ("D", mean final);
           ("convention", kind Convention);
           ("sticking", kind Sticking);
           ("coin", mean heads_d.(2));
           ( "gaps",
             List (Array.to_list (Array.map (fun g -> List [ Int g.count; mean g ]) gaps))
           );
         ]
        @
        if diagnose then
          [
            ("bias", List (Array.to_list (Array.map mean bias)));
            ("items", List (Array.to_list (Array.mapi details rows)));
          ]
        else [])
      :: !results
  in
  let failed =
    try
      List.iter
        (fun m ->
          let stop = m * 65536 * n in
          if stop <= steps then prefix stop)
        [ 1; 4; 16 ];
      if !completed <> steps then invalid_arg "prefix";
      Null
    with Failed -> Int !completed
  in
  let seconds = Sys.time () -. started in
  let sum f =
    Array.fold_left (fun a r -> List.fold_left (fun b c -> b + f c) a r.cells) 0 rows
  in
  Object
    [
      ("stream_digest", String (Digest.to_hex (Digest.string stream)));
      ("processor_seconds", Float seconds);
      ("steps_per_second", Float (float !completed /. seconds));
      ("peak_heap_bytes", Int ((Gc.quick_stat ()).top_heap_words * (Sys.word_size / 8)));
      ("failed", failed);
      ("head_updates", Int !completed);
      ("source_updates", Int (sum (fun c -> c.used)));
      ("head_weights", Int (Array.length x * actions));
      ("source_weights", Int (sum (fun c -> if c.train then 2 else 0)));
      ("fixed_weights", Int (sum (fun c -> if c.train then 0 else 2)));
      ("blocks", List (List.rev !results));
    ]
