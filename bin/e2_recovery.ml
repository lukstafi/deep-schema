open Deep_schema
(** E2 recovery, at 64 drawers unless told 16. Read one packed initial pair and a budget
    of pairs on stdin and emit JSON on stdout. Only keyed controls use the layout after
    placement for anything besides scoring. The threshold is a rate change for the first
    grouping test, zero for the grouping given, or a rule of [Recovery.rule]. Naming the
    drawers adds each item's largest value, input variance and line in use, and the signed
    error by gap. The form without them keeps the output of the records in
    runs/e2-recovery. *)

open Workshop
open Workshop_stream
open Recovery
open Record
open Supplied

let ints a = List (Array.to_list (Array.map (fun x -> Int x) a))
let budget n = n * 65536

let run fit teacher delay grouping ~n ~full stream =
  let steps = budget n and actions = 2 * n in
  let w = Workshop.make ~drawers:n () in
  let filter = tracker w in
  let hosts = Array.of_list (hosts w) in
  let size = Array.length hosts in
  let part a = fst w.routes.(a) in
  let kind a = w.parts.(part a).kind in
  let touches h a = part h = part a in
  let heads = Workshop_heads.create actions size Visits in
  let x = Array.make (size + 1) 0.5 in
  x.(0) <- 1.;
  let learned = Option.is_some grouping in
  let h = history actions in
  let evidence = if learned then Array.init size (fun _ -> evidence actions) else [||] in
  let start = if delay = 0 then 0 else steps / delay in
  let rows = ref [||] in
  let initialise () =
    rows :=
      Array.mapi
        (fun i host ->
          let member =
            match grouping with
            | Some rule -> relevant rule evidence.(i)
            | None -> touches host
          in
          Recovery.create fit host (Array.init actions member))
        hosts
  in
  let ages = Array.make size 0 and previous = Array.make size 0. in
  let pair i = Char.code stream.[i] in
  let consume time =
    let p = pair time in
    let action = p / 2 and obs = p mod 2 in
    Option.iter
      (fun rule ->
        if time <= start then (
          let window = window rule ~actions in
          if time > 0 then
            Array.iteri
              (fun i host ->
                if host = action then observe ~window evidence.(i) h time obs)
              hosts;
          remember h time p))
      grouping;
    if time = start then initialise ();
    let last = if time <= start then -1 else pair (time - 1) in
    Array.iteri
      (fun i (r : Recovery.t) ->
        let teaching =
          match teacher with
          | "input" ->
              let v = previous.(i) in
              previous.(i) <- answer filter r.host;
              Input v
          | "target" -> Target (answer filter r.host)
          | _ -> Observed
        in
        Recovery.advance r ~last ~pair:p teaching)
      !rows;
    Array.iteri
      (fun i host -> ages.(i) <- gap ~touch:(touches host action) ages.(i))
      hosts;
    Workshop_stream.advance filter ~action ~obs;
    if time > 0 then Workshop_heads.learn heads ~time ~action ~obs ~x ~prune:false
  in
  let selected = empty () and final = empty () in
  let bins k = Array.init k (fun _ -> empty ()) in
  let head = bins 3
  and item = bins 2
  and gaps = bins 5
  and bias = bins 5
  and errors = bins size in
  let index = function Convention -> 0 | Sticking -> 1 | Coin -> 2 in
  let grid =
    checkpoints steps
    |> List.filter_map (fun (at, d) -> if d then Some (at, empty ()) else None)
  in
  let active = ref grid in
  let completed = ref 0 and started = Sys.time () in
  let exception Failed in
  let check f = if not (Float.is_finite f) then raise Failed in
  let failed =
    try
      consume 0;
      for t = 0 to steps - 1 do
        Array.iteri
          (fun i (r : Recovery.t) ->
            check r.value;
            x.(i + 1) <- r.value)
          !rows;
        check (Gq.answer heads.rows.(pair (t + 1) / 2) x);
        (match !active with
        | (at, _) :: rest when t >= at + block -> active := rest
        | _ -> ());
        let checkpoint = match !active with (at, _) :: _ -> t >= at | [] -> false in
        let sample = selection steps t and score = t >= steps - block in
        if sample || score || checkpoint then (
          let truth = Array.init actions (answer filter) in
          let d =
            Score.actions (Array.map (fun row -> Gq.answer row x) heads.rows) ~truth
          in
          check d.mean;
          if sample then add selected d.mean;
          List.iter (fun (at, b) -> if at <= t then add b d.mean) !active;
          if score then (
            add final d.mean;
            Array.iteri (fun a v -> add head.(index (kind a)) v) d.squared;
            Array.iteri
              (fun i host ->
                let e = Score.squared x.(i + 1) truth.(host) in
                check e;
                add errors.(i) e;
                add item.(index (kind host)) e;
                if kind host = Sticking then (
                  let g = gap_bin n ages.(i) in
                  add gaps.(g) e;
                  add bias.(g) (x.(i + 1) -. truth.(host))))
              hosts));
        consume (t + 1);
        completed := t + 1
      done;
      Null
    with Failed -> Int !completed
  in
  let seconds = Sys.time () -. started in
  let accounts =
    Array.map
      (fun (r : Recovery.t) ->
        {
          host = r.host;
          kind = kind r.host;
          cells = r.cells;
          by_pair = r.by_pair;
          value = r.value;
          previous = r.previous;
          gap = 0;
        })
      !rows
  in
  let summary k =
    Object
      [
        ("head", mean head.(index k));
        ("item", mean item.(index k));
        ("touch", accounting accounts k true);
        ("idle", accounting accounts k false);
      ]
  in
  let result =
    Object
      ([
         ("steps", Int steps);
         ("D", mean final);
         ("selection", mean selected);
         ("samples", Int selected.count);
         ("convention", summary Convention);
         ("sticking", summary Sticking);
         ("coin", mean head.(2));
         ( "gaps",
           List (Array.to_list (Array.map (fun g -> List [ Int g.count; mean g ]) gaps))
         );
       ]
      @ if full then [ ("bias", List (Array.to_list (Array.map mean bias))) ] else [])
  in
  let details i (r : Recovery.t) =
    let members f =
      List (List.init actions Fun.id |> List.filter f |> List.map (fun a -> Int a))
    in
    let c = r.pooled in
    Object
      ([
         ("host", Int r.host);
         ("kind", String (if kind r.host = Sticking then "sticking" else "convention"));
         ("selected", members (fun a -> r.by_pair.(2 * a).touch));
         ("true", members (touches r.host));
         ("item", mean errors.(i));
         ("offset", Float c.model.theta.(0));
         ("slope", Float c.model.theta.(1));
         ("labels", Int c.used);
         ("projected", Int r.projections);
         ("outside", Int r.outside);
       ]
      @ (if learned then
           [
             ("support", ints evidence.(i).counts);
             ("prefix_labels", Int evidence.(i).labels);
           ]
         else [])
      @
      if full then
        let a, b = pooled_line r and used = float c.used in
        [
          ("line", List [ Float a; Float b ]);
          ("largest", Float r.largest);
          ("variance", Float ((c.squares -. (c.sum *. c.sum /. used)) /. used));
        ]
      else [])
  in
  let sum f =
    Array.fold_left
      (fun acc (r : Recovery.t) -> List.fold_left (fun a c -> a + f c) acc r.cells)
      0 !rows
  in
  let weights = sum (fun _ -> 2) in
  let auxiliary = match fit with Squares _ -> weights + size | _ -> weights in
  Object
    [
      ("stream_digest", String (Digest.to_hex (Digest.string stream)));
      ("processor_seconds", Float seconds);
      ("steps_per_second", Float (float !completed /. seconds));
      ("peak_heap_bytes", Int ((Gc.quick_stat ()).top_heap_words * Sys.word_size / 8));
      ("failed", failed);
      ("head_updates", Int !completed);
      ("source_updates", Int (sum (fun c -> c.used)));
      ("head_weights", Int (actions * (size + 1)));
      ("source_weights", Int weights);
      ("source_auxiliary", Int auxiliary);
      ( "grouping_counters",
        Int (if learned then (size * ((4 * actions) + 2)) + (2 * actions) else 0) );
      ("blocks", List (if failed = Null then [ result ] else []));
      ( "grid",
        List
          (List.filter_map
             (fun (at, b) ->
               if b.count = block then Some (List [ Int at; mean b ]) else None)
             grid) );
      ("items", List (Array.to_list (Array.mapi details !rows)));
    ]

let () =
  match Array.to_list Sys.argv with
  | _ :: name :: parameter :: projection :: teacher :: delay :: threshold :: drawers ->
      let n, full =
        match drawers with
        | [] -> (64, false)
        | [ "16" ] -> (16, true)
        | [ "64" ] -> (64, true)
        | _ -> invalid_arg "drawers"
      in
      let v = float_of_string parameter in
      let fit =
        match name with
        | "step" -> Step
        | "constant" -> Constant v
        | "squares" -> Squares (v, limit projection)
        | _ -> invalid_arg "fit"
      in
      let delay = int_of_string delay in
      let grouping =
        match float_of_string_opt threshold with
        | None -> Some (rule threshold)
        | Some t when t > 0. -> Some { reach = Pulls 16; test = Change t }
        | Some _ -> None
      in
      if
        (not (List.mem teacher [ "observed"; "input"; "target" ]))
        || (grouping <> None && (delay = 0 || teacher <> "observed"))
      then invalid_arg "control";
      run fit teacher delay grouping ~n ~full (really_input_string stdin (budget n + 1))
      |> to_string |> print_endline
  | _ -> invalid_arg "fit parameter limit teacher delay denominator threshold and drawers"
