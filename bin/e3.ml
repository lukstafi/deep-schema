(** One independent workshop. Only the evaluator enumerates paths. A row labelled refused
    retains the raw prediction for error diagnostics. The decision studies use full
    history and the same uniform log. *)

open Deep_schema
open Drawer
open Drawer_log

let episodes = 10000
let lambdas = [ 0.; 0.5; 1. ]
let f = Record.measure
let int = string_of_int
let seed = int_of_string Sys.argv.(1)
let rng = Random.State.make [| seed |]
let convention = World.pick rng workshops
let calibration = if convention = Normal then Opened else Shut
let q = if seed mod 2 = 0 then 1 else 9
let game = { fair with q_left = Q.of_ints q 10; q_right = Q.of_ints (10 - q) 10 }
let row name fields = print_string (Record.csv_line (name :: int seed :: fields))

(* One symbol per episode. The calibration and behaviour distribution
   are constant within a tape, so the two action bits recover both propensities. *)
let tape name p =
  let policy = policy p (Random_left p) in
  let log = Array.init episodes (fun _ -> sample rng game convention policy) in
  let packed =
    String.init episodes (fun i ->
        let e = log.(i) in
        let o = e.outcome in
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".[Bool.to_int (e.history.mark = Blue)
                                            + (2 * first_id o.first)
                                            + (4 * (pull_id o.handle - 2))
                                            + (8 * Bool.to_int o.success)
                                            + (16 * Bool.to_int o.noise)])
  in
  row "logs"
    [
      name;
      Q.to_string p;
      (if calibration = Opened then "opened" else "shut");
      Q.to_string game.q_left;
      Q.to_string game.q_right;
      Digest.to_hex (Digest.string packed);
      packed;
    ];
  log

let label p =
  if p = informed then "inspect"
  else if p = always Left then "left"
  else if p = always Right then "right"
  else if p = remember then "remember"
  else invalid_arg "unknown policy"

let price s i cost h p a = answer s h p a -. (cost *. answer i h p a)

let oracle ?(w = Q.zero) cost policies =
  List.map
    (fun p ->
      let v =
        mean (histories game convention) (fun (h : history) ->
            value (branches game convention h p) (utility ~w cost))
      in
      (p, Q.to_float v))
    policies

let regret truth scores =
  List.assoc (winner truth) truth -. List.assoc (winner scores) truth

(* Conditional on this first cell and action, the pull is the only
   importance weight in the trace. Include the zero ratios. *)
let spread (head : Bank.t) p left right =
  let ratio n a prob = if n = 0 then 0. else head.target.(a) /. prob in
  let l = ratio left (pull_id Left) p and r = ratio right (pull_id Right) (1. -. p) in
  let avg a b = ((float left *. a) +. (float right *. b)) /. float (left + right) in
  let mu = avg l r in
  if left + right = 0 || mu = 0. then ""
  else f (sqrt (avg ((l -. mu) ** 2.) ((r -. mu) ** 2.)) /. mu)

let support_study log p source lambda =
  let s = heads ~coin:true lambda Success and i = heads ~coin:true lambda Count in
  let prefix = [ f p; (if source = Visible then "visible" else "history"); f lambda ] in
  let coin = policy Q.one (Random_left half) in
  let by_mark h =
    List.concat_map
      (fun policy ->
        let paths = branches game convention h policy in
        List.concat_map
          (fun (a, (exact, _)) ->
            let action = first_id a and context = mark h in
            let index = target h policy a in
            let one (name, heads, goal) =
              let head = heads.(index) in
              let truth = Q.to_float (exact goal) in
              let t =
                Tally.create ~columns:[| "D"; "outside" |] ~steps:episodes
                  ~block:(episodes / 2)
              in
              let predict () = Bank.answer head context ~action in
              let score step =
                let y = predict () in
                Tally.add t ~step [| Score.squared y truth; Score.outside y |]
              in
              let save () =
                let pairs =
                  match Hashtbl.find_opt head.seen context with
                  | None -> Array.make 4 0
                  | Some actions -> (
                      (* The observed successor is unique for this cell and action. *)
                      let ev = actions.(action) in
                      match List.of_seq (Hashtbl.to_seq_values ev.following) with
                      | [] -> Array.make 4 0
                      | [ counts ] -> counts
                      | _ -> assert false)
                in
                let l = pairs.(pull_id Left) and r = pairs.(pull_id Right) in
                let flag =
                  match support heads h policy a with
                  | Ok () -> "ok"
                  | Error missing ->
                      String.concat "+" (List.map (Array.get actions) missing)
                in
                row "support"
                  (prefix
                  @ [
                      (if h.mark = Red then "red" else "blue");
                      actions.(action);
                      (if index = coin_target then "coin" else label policy);
                      string_of_bool (index = target h informed a);
                      name;
                      int (l + r);
                      int l;
                      int r;
                      flag;
                      spread head p l r;
                      f truth;
                      f (predict ());
                      f (Tally.whole t "D");
                      f (Tally.last_half t "D");
                      f (Tally.last_half t "outside");
                    ])
              in
              (score, save)
            in
            List.map one [ ("success", s, success); ("count", i, inspections) ])
          (List.combine [ Inspect; Skip ] paths))
      [ coin; always Left; always Right ]
  in
  let red = by_mark { calibration; mark = Red }
  and blue = by_mark { calibration; mark = Blue } in
  Array.iteri
    (fun step (e : episode) ->
      List.iter
        (fun (score, _) -> score step)
        (if e.history.mark = Red then red else blue);
      train source e [ s; i ])
    log;
  List.iter (fun (_, save) -> save ()) (red @ blue);
  List.iter
    (fun cost ->
      let ok = covered s calibration library && covered i calibration library in
      let scores = before calibration library (price s i (Q.to_float cost)) in
      row "coverage"
        (prefix
        @ [
            f (Q.to_float cost);
            (if ok then label (winner scores) else "refused");
            (if ok then f (regret (oracle cost library) scores) else "");
          ]))
    [ low; high ];
  (s, i)

let optional = function None -> "" | Some n -> int n

(* The clock includes the prediction just before any new data. A final
   miss leaves 'since' empty even if a correct answer occurred earlier. *)
let track ~lambda ~study ~arm ~truth ~estimate ~heads =
  let r = recovery () in
  let scores = ref (estimate 0) in
  let cost = ref 0. in
  let outside = study = "noise" in
  let units = if outside then 2 else 1 in
  for episode = 0 to episodes do
    if episode > 0 && heads > 0 then scores := estimate episode;
    let loss = regret truth !scores in
    observe r (units * episode) (if outside then ranked truth !scores else loss = 0.);
    if episode > 0 then cost := !cost +. loss;
    if episode mod 1000 = 0 then
      row "blocks"
        [
          f lambda;
          study;
          arm;
          int episode;
          label (winner !scores);
          f loss;
          String.concat " " (List.map (fun (_, v) -> Record.exactly v) !scores);
        ]
  done;
  let scale = Option.map (( * ) heads) in
  row "decisions"
    [
      f lambda;
      study;
      arm;
      optional r.first;
      optional r.since;
      (if outside then optional (scale r.since) else "");
      f (!cost /. float episodes);
      f (regret truth !scores);
    ]

let decisions log fresh m lambda (s, i) =
  let old = heads lambda (Utility (low, Q.zero)) in
  Array.iter (fun e -> train History e [ old ]) log;
  let controls = library @ [ remember ] in
  (* All queried rows have the same logged pairs across cumulants.
     Replay coverage refers to the complete original log, available at time zero. *)
  if not (List.for_all (fun hs -> covered hs calibration controls) [ s; i; old ]) then
    failwith "uniform decision log lacks support";
  let fixed study policies =
    let truth = oracle high policies in
    let frozen arm predict =
      track ~lambda ~study ~arm ~truth
        ~estimate:(fun _ -> before calibration policies predict)
        ~heads:0
    in
    frozen "bank" (price s i 0.8);
    frozen "frozen" (answer old);
    frozen "model" (solve m 0.8)
  in
  fixed "cost" library;
  fixed "control" controls;
  (* Replay starts a new fit. Warm starts copy both sets of weights, but
     use the same new clock as the noise questions and the fresh critic. *)
  let goal = Utility (low, Q.one) in
  let warm = heads lambda goal
  and cold = heads lambda goal
  and noise = heads lambda Noise in
  Array.iteri
    (fun j (h : Bank.t) ->
      let src = old.(j).gq in
      Array.blit src.theta 0 h.gq.theta 0 (Array.length src.theta);
      Array.blit src.w 0 h.gq.w 0 (Array.length src.w))
    warm;
  let replay arm hs predict =
    track ~lambda ~study:"noise" ~arm ~truth:(oracle ~w:Q.one low library)
      ~estimate:(fun k ->
        if k > 0 then train History log.(k - 1) [ hs ];
        before calibration library predict)
      ~heads:(Array.length hs)
  in
  replay "bank" noise (fun h p a -> price s i 0.2 h p a -. answer noise h p a);
  replay "warm" warm (answer warm);
  replay "fresh" cold (answer cold);
  (* The two libraries read the same critic trajectory. *)
  let continuing = reprice old (Utility (high, Q.zero)) in
  let paths =
    Array.init (episodes + 1) (fun k ->
        if k > 0 then train History fresh.(k - 1) [ continuing ];
        before calibration controls (answer continuing))
  in
  List.iter
    (fun (study, policies) ->
      track ~lambda ~study ~arm:"continuing" ~truth:(oracle high policies)
        ~estimate:(fun k -> List.filter (fun (p, _) -> List.mem p policies) paths.(k))
        ~heads:2)
    [ ("cost", library); ("control", controls) ]

let () =
  let started = Sys.time () in
  let log = tape "old" half in
  let fresh = tape "new" half in
  let m = model () in
  Array.iter (fit m) log;
  List.iter
    (fun (name, prob) ->
      let log = if name = "old" then log else tape name prob in
      let p = Q.to_float prob in
      List.iter
        (fun lambda ->
          ignore (support_study log p Visible lambda);
          let bank = support_study log p History lambda in
          if p = 0.5 then decisions log fresh m lambda bank)
        lambdas)
    [ ("old", half); ("90", Q.of_ints 9 10); ("99", Q.of_ints 99 100); ("100", Q.one) ];
  let seconds = Sys.time () -. started in
  row "run"
    [
      Sys.ocaml_version;
      f seconds;
      f (float (10 * episodes) /. seconds);
      int ((Gc.quick_stat ()).top_heap_words * (Sys.word_size / 8));
    ]
