(* One arm on a packed E2 stream. With --generate, write the stream to
   stdout instead. Input is exactly one initial pair plus the requested
   transitions on stdin. Scoring runs before updates and shares work
   between the overlapping early blocks. *)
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
  items : (int * int, int * float) Hashtbl.t;
}

let tally n actions (at, doubling) =
  {
    at;
    doubling;
    d = 0.;
    outside = 0.;
    wrong = 0.;
    loss = 0.;
    baseline = 0.;
    parts = Array.make n 0.;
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

let run w seed steps name parallel cap head_clock item_clock initial threshold stream =
  let actions = Workshop.n_actions w and filter = tracker w in
  let causes = hosts w in
  let parts = Array.length w.parts in
  let supply = Array.of_list causes in
  let passive dim read = { dim; parameters = 0; read; advance = (fun _ _ _ -> ()) } in
  let source, growth =
    match name with
    | "trace" | "gru" -> (cell ~gru:(name = "gru") ~actions ~seed ~initial, None)
    | "oracle" ->
        ( passive (List.length causes) (fun x ->
              Array.iteri
                (fun i a -> x.(1 + i) <- filter.belief.(fst w.routes.(a)))
                supply),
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
          | "late" -> (Delayed, Standard)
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
          R.create_with_history history ~rule ~parallel ~cap ~clock:item_clock ~initial
            ~actions ~seed
        in
        ( passive cap (fun x ->
              Array.iteri (fun i (r : R.item) -> x.(i + 1) <- r.value) t.rows),
          Some t )
  in
  let heads = create actions source.dim head_clock in
  let x = Array.make (source.dim + 1) 0. in
  x.(0) <- 1.;
  let pair i = Char.code stream.[i] in
  let consume i =
    let action = pair i / 2 and obs = pair i mod 2 in
    advance filter ~action ~obs;
    Option.iter
      (fun (t : R.t) ->
        if i = 0 then R.prime t ~action ~obs;
        if t.rule = Residual then R.remember t ~action ~obs)
      growth
  in
  let blocks = List.map (tally parts actions) (checkpoints steps) in
  let final = tally parts actions (steps - block, false) in
  let waiting = ref (blocks @ [ final ]) and current = ref [] in
  let selection_sum = ref 0. and samples = ref 0 and failed = ref None in
  let recurrent = name = "trace" || name = "gru" in
  let started = Sys.time () in
  consume 0;
  source.advance 0 (pair 0) [||];
  Option.iter
    (fun (t : R.t) ->
      if t.rule = Supplied then (
        R.supply t heads 0 causes;
        (* The initial pair supplies the input for the first scored label. *)
        Array.iter
          (fun r -> R.advance r t.clock ~initial ~time:0 ~pair:(pair 0) ~last:0)
          t.rows))
    growth;
  let exception Failed in
  let check v = if not (Float.is_finite v) then raise Failed in
  let score step action obs =
    let rec start () =
      match !waiting with
      | b :: rest when b.at = step ->
          current := b :: !current;
          waiting := rest;
          start ()
      | _ -> ()
    in
    start ();
    if !current <> [] then current := List.filter (fun b -> step < b.at + block) !current;
    let select = selection steps step in
    if select || !current <> [] then (
      let truth = Array.init actions (answer filter) in
      let ys = Array.map (fun row -> Gq.answer row x) heads.rows in
      let d = Score.actions ys ~truth in
      check d.mean;
      if select then (
        incr samples;
        selection_sum := !selection_sum +. d.mean);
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
            w.routes;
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
        !current)
  in
  let completed = ref 0 in
  (try
     for time = 1 to steps do
       let p = pair time and last = pair (time - 1) in
       let action = p / 2 and obs = p mod 2 in
       source.read x;
       let row = heads.rows.(action) in
       let error = Gq.answer row x -. float obs in
       check error;
       score (time - 1) action obs;
       let dh = if recurrent then derivative row error else [||] in
       Option.iter
         (fun (t : R.t) ->
           if t.rule = Prune then
             Array.iteri (fun i r -> R.contribute r heads.magnitude.(i)) t.rows;
           R.observe t ~time ~last ~pair:p ~x)
         growth;
       learn heads ~time ~action ~obs ~x ~prune:(name = "prune");
       source.advance time p dh;
       consume time;
       Option.iter
         (fun (t : R.t) ->
           match t.rule with
           | Supplied -> ()
           | Delayed ->
               List.iteri
                 (fun i a ->
                   if time = (1 + (i mod 2)) * steps / 4 then R.supply t heads time [ a ])
                 causes
           | _ ->
               if time mod Discovery.cadence = 0 then
                 R.decide t heads time (R.proposals t))
         growth;
       completed := time
     done
   with Failed -> failed := Some !completed);
  let seconds = Sys.time () -. started in
  let complete b = b.at + block <= !completed in
  let reached fine =
    if !failed <> None then Null
    else
      option
        (arrival ~threshold
           (List.filter_map
              (fun b -> if fine || b.doubling then Some (b.at, mean b) else None)
              blocks))
  in
  let test_weights n =
    match growth with
    | Some t when t.rule = Residual ->
        (actions - n) * ((7 * actions) + Array.length t.slow + 3 + n)
    | _ -> 0
  in
  let dim, items, updates, fits, test, reserved =
    match growth with
    | None ->
        ( source.dim,
          source.parameters,
          (if recurrent then !completed else 0),
          0,
          0,
          source.parameters )
    | Some t ->
        let n = Array.length t.rows in
        (n, n * 4 * actions, t.labels, t.fits, test_weights n, cap * 4 * actions)
  in
  Object
    [
      ("ocaml", String Sys.ocaml_version);
      ("stream_digest", String (Digest.to_hex (Digest.string stream)));
      ("processor_seconds", Float seconds);
      ("steps_per_second", Float (float !completed /. seconds));
      ("peak_heap_bytes", Int ((Gc.quick_stat ()).top_heap_words * (Sys.word_size / 8)));
      ("failed", option !failed);
      ("T", reached false);
      ("fine", reached true);
      ("head_updates", Int !completed);
      ("source_updates", Int updates);
      ("test_fits", Int fits);
      ("head_weights", Int ((1 + dim) * actions));
      ("head_reserved", Int (Array.length x * actions));
      ("source_weights", Int items);
      ("source_reserved", Int reserved);
      ("test_weights", Int test);
      ("test_initial", Int (test_weights 0));
      ("head_auxiliary", Int ((1 + dim) * actions));
      ("source_auxiliary", Int (if Option.is_some growth then items else 0));
      ("selection_samples", Int !samples);
      ( "selection",
        if !failed = None then Float (!selection_sum /. float !samples) else Null );
      ("blocks", list (describe w) (List.filter complete blocks));
      ("final", if complete final then describe w final else Null);
      ("growth", match growth with None -> Null | Some t -> growth_record t);
    ]

let () =
  match Array.to_list Sys.argv with
  | _ :: "--supplied" :: n :: seed :: length :: name :: step :: rest
    when rest = [] || rest = [ "diagnose" ] ->
      let drawers = int_of_string n in
      if drawers <> 16 && drawers <> 64 then invalid_arg "size";
      let w = Workshop.make ~drawers () in
      let stream = really_input_string stdin (int_of_string length + 1) in
      Supplied.run ~diagnose:(rest <> []) w (int_of_string seed) (Supplied.arm name)
        (float_of_string step) stream
      |> to_string |> print_endline
  | [ _; "--generate"; n; g; seed; steps ] ->
      let drawers = int_of_string n in
      if drawers <> 16 && drawers <> 64 then invalid_arg "size";
      let w = Workshop.make ~drawers ~group:(int_of_string g) () in
      print_string (generate w (int_of_string seed) (1 + int_of_string steps))
  | [ _; n; g; seed; length; name; mode; cap; h; i; initial; delta ] ->
      let w = Workshop.make ~drawers:(int_of_string n) ~group:(int_of_string g) () in
      let steps = int_of_string length in
      let stream = really_input_string stdin (steps + 1) in
      let result =
        run w (int_of_string seed) steps name (mode = "parallel") (int_of_string cap)
          (clock h) (clock i) (float_of_string initial) (Q.of_string delta) stream
      in
      print_endline (to_string result)
  | _ -> invalid_arg "e2: use runs/e2/regenerate.sh"
