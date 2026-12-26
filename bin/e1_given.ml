(* E1 with the questions given: a bank of GQ(λ) heads on flip or float/reset.

   Every head is told its question. The one-step question is "take this action, see 1".
   The two-step question is "take this action, then reset (or move left): does that show
   1?". Heads differ in what they read, in λ and in the step size. Each is scored at
   every step against the exact answer, and beside each stands the D of the weights the
   head should settle at, computed from the kernel. For the two-step question on cells
   with λ = 0 and a step of 1/n, a paired arm drops the GQ correction from the update.
   The settling series runs just those pairs and records which weight indices the
   kernel identifies as reachable.

   This is an experiment and not a test. It is not part of dune runtest or of CI. *)

open Deep_schema

type arm = {
  context : Context.t;
  question : Question.t;
  one_step : bool;
  head : Bank.t;
  mutable live : Context.live option;
  tally : Tally.t;
  settled : float array;  (** the weights the head should settle at *)
  settled_d : float array;  (** their D for each first action *)
  settled_wrong : float option;  (** and their share of wrong calls, one-step heads *)
}

let step_label arm =
  Bank.rule_name arm.head.rule ^ if arm.head.correction then "" else " (TD)"

let () =
  let world_name = ref "float/reset"
  and steps = ref 100_000
  and seed = ref 1
  and block = ref 10_000
  and alpha = ref 0.01
  and out = ref ""
  and settling = ref false
  and commit = ref "" in
  Arg.parse
    [
      ( "--world",
        Arg.Set_string world_name,
        "NAME  flip or float/reset (default float/reset)" );
      ("--steps", Arg.Set_int steps, "N  scored steps (default 100000)");
      ("--seed", Arg.Set_int seed, "N  seed of the generator (default 1)");
      ("--block", Arg.Set_int block, "N  steps per recorded block (default 10000)");
      ("--alpha", Arg.Set_float alpha, "A  the constant step size (default 0.01)");
      ("--settling", Arg.Set settling, " Run only the paired two-step 1/n heads");
      ("--out", Arg.Set_string out, "DIR  write manifest.json, blocks.csv and summary.txt");
      ("--commit", Arg.Set_string commit, "SHA  the commit of the code, for the manifest");
    ]
    (fun arg -> raise (Arg.Bad ("unexpected argument " ^ arg)))
    "e1_given [options]";
  let steps = !steps and seed = !seed and block = !block and alpha = !alpha in
  let world, follow =
    match !world_name with
    | "flip" -> (Flip.world, Flip.move_left)
    | "float/reset" -> (Float_reset.world, Float_reset.reset)
    | other ->
        prerr_endline ("e1_given: no world named " ^ other);
        exit 2
  in
  if steps <= 0 || block <= 0 || not (alpha > 0.0 && alpha <= 1.0) then begin
    prerr_endline
      "e1_given: --steps and --block must be positive, and --alpha above 0 and at most 1";
    exit 2
  end;
  let n_actions = World.n_actions world in
  let depth = 2 and exact_steps = 40 in
  let two_step = Question.then_take world ~follow in
  let questions =
    if !settling then [ (two_step, false, [ 0.0 ]) ]
    else
      [ (Question.one_step world, true, [ 0.0 ]); (two_step, false, [ 0.0; 0.5; 1.0 ]) ]
  in
  (* One over the visit count gives a running mean for one-step heads on cells.
     Bootstrapping heads and heads with added features also try a step that decays
     more slowly. *)
  let decay = Bank.Decay { initial = 0.1; half_life = 1000.0 } in
  let contexts =
    [ (Context.observation, true); (Context.observation_and_action world, true) ]
    @ if !settling then [] else [ (Context.observation_plus_action world, false) ]
  in
  let updates ~cells ~one_step ~lambda =
    if !settling then [ (Bank.Per_feature, true); (Bank.Per_feature, false) ]
    else
      (if cells then [ (Bank.Per_feature, true) ] else [])
      @ (if cells && (not one_step) && lambda = 0.0 then [ (Bank.Per_feature, false) ]
         else [])
      @ (if cells && one_step then [] else [ (decay, true) ])
      @ [ (Bank.Constant alpha, true) ]
  in
  let columns =
    Array.concat
      [
        [| "d" |];
        Array.map (fun a -> "d_" ^ a) world.actions;
        [| "outside"; "excess"; "wrong"; "log_loss" |];
      ]
  in
  let arms =
    List.concat_map
      (fun ((Context.Context c as context), cells) ->
        List.concat_map
          (fun (question, one_step, lambdas) ->
            List.concat_map
              (fun lambda ->
                let settled =
                  Exact.settles world c.observer ~features:c.features ~dim:c.dim question
                    ~lambda ~steps:exact_steps ()
                in
                let settled_d =
                  Exact.distance_of_weights world c.observer ~features:c.features
                    ~dim:c.dim question settled ~depth ~steps:exact_steps
                in
                let settled_wrong =
                  if one_step then
                    Some
                      (Exact.wrong_share_of_weights world c.observer ~features:c.features
                         ~dim:c.dim settled ~steps:exact_steps)
                  else None
                in
                List.map
                  (fun (rule, correction) ->
                    {
                      context;
                      question;
                      one_step;
                      head =
                        Bank.create world question ~dim:c.dim ~lambda ~rule ~correction
                          ~initial:(Context.constant context 0.5)
                          ();
                      live = None;
                      tally = Tally.create ~columns ~steps ~block;
                      settled;
                      settled_d;
                      settled_wrong;
                    })
                  (updates ~cells ~one_step ~lambda))
              lambdas)
          questions)
      contexts
  in
  let reader arm (c : Run.context) =
    match arm.live with
    | Some l -> l
    | None ->
        let l = Context.start arm.context ~action:c.previous_action ~obs:c.observation in
        arm.live <- Some l;
        l
  in
  (* Each head answers for every first action before the step is taken. *)
  let answer (c : Run.context) =
    List.map
      (fun arm ->
        let features = Context.read (reader arm c) in
        ( features,
          Array.init n_actions (fun action -> Bank.answer arm.head features ~action) ))
      arms
  in
  let learn (c : Run.context) answered ({ action; obs } : Run.outcome) =
    (* The exact answers at this step, shared by the heads of each question. *)
    let exact =
      List.map
        (fun (question, _, _) ->
          ( question.Question.name,
            Array.init n_actions (fun a ->
                Q.to_float (Question.exact world question c.belief ~action:a ~depth)) ))
        questions
    in
    List.iter2
      (fun arm (features, answers) ->
        let truth = List.assoc arm.question.name exact in
        let d = Score.actions answers ~truth in
        let wrong, loss = Score.call answers.(action) ~obs in
        Tally.add arm.tally ~step:c.step
          (Array.concat
             [ [| d.mean |]; d.squared; [| d.outside; d.excess; wrong; loss |] ]);
        let l = reader arm c in
        Context.advance l ~action ~obs;
        Bank.learn arm.head ~context:features ~action
          ~behaviour:(Q.to_float world.policy.(action))
          ~obs ~next_context:(Context.read l))
      arms answered
  in
  let run = Run.run world ~seed ~steps ~answer ~learn in

  (* The report. *)
  let lines = Buffer.create 4096 in
  let say fmt = Printf.ksprintf (fun s -> Buffer.add_string lines (s ^ "\n")) fmt in
  let half = Tally.last_half_from (List.hd arms).tally in
  let refused arm = Bank.refused_actions arm.head ~at_least:30 in
  say "%s, %d steps, seed %d, constant step size %s" world.name steps seed
    (Record.exactly alpha);
  say "";
  say "D over the last %d steps, the mean over first actions, beside the D of the"
    (steps - half);
  say "weights the head should settle at";
  say "%-40s %-20s %-4s %-14s %9s %9s" "head reads" "question" "λ" "step" "D" "settles";
  List.iter
    (fun arm ->
      say "%-40s %-20s %-4s %-14s %9.5f %9.5f" (Context.name arm.context)
        arm.question.name
        (Record.exactly arm.head.lambda)
        (step_label arm)
        (Tally.last_half arm.tally "d")
        (Score.mean arm.settled_d))
    arms;
  say "";
  say "One-step heads: the share of wrong calls beside what the settled weights give,";
  say "and the log loss";
  say "%-40s %-14s %9s %9s %9s" "head reads" "step" "wrong" "settles" "log loss";
  List.iter
    (fun arm ->
      match arm.settled_wrong with
      | Some settled ->
          say "%-40s %-14s %9.4f %9.4f %9.4f" (Context.name arm.context)
            (Bank.rule_name arm.head.rule)
            (Tally.last_half arm.tally "wrong")
            settled
            (Tally.last_half arm.tally "log_loss")
      | None -> ())
    arms;
  say "";
  say "%d of %d answers refused for want of support; %s steps per second of processor"
    (List.fold_left (fun n arm -> n + refused arm) 0 arms)
    (n_actions * List.length arms)
    (match Run.steps_per_second run with
    | Some r -> Printf.sprintf "%.0f" r
    | None -> "unmeasured");
  say "time, %d KiB peak heap, stream digest %s" (run.peak_heap_bytes / 1024)
    run.stream_digest;
  print_string (Buffer.contents lines);

  if !out <> "" then begin
    let dir = !out in
    Record.write ~dir "summary.txt" (Buffer.contents lines);
    let key arm =
      [
        Context.name arm.context;
        arm.question.name;
        Record.exactly arm.head.lambda;
        step_label arm;
      ]
    in
    Record.with_file ~dir "blocks.csv" (fun oc ->
        output_string oc
          (Record.csv_line
             ([
                "block"; "first_step"; "steps"; "reads"; "question"; "lambda"; "step_size";
              ]
             @ Array.to_list columns));
        List.iter
          (fun arm ->
            Tally.iter_blocks arm.tally (fun b first_step n means ->
                let cells =
                  Array.to_list
                    (Array.mapi
                       (fun i m ->
                         (* A two-step head makes no call about the next observation. *)
                         if
                           (not arm.one_step)
                           && (columns.(i) = "wrong" || columns.(i) = "log_loss")
                         then ""
                         else Record.measure m)
                       means)
                in
                output_string oc
                  (Record.csv_line
                     ([ string_of_int b; string_of_int first_step; string_of_int n ]
                     @ key arm @ cells))))
          arms);
    let arm_json arm : Record.json =
      let reachable_weights () =
        let (Context.Context c) = arm.context in
        let reached = Array.make c.dim false in
        Exact.joint world c.observer ~steps:exact_steps
        |> List.iter (fun (seen, mass) ->
            if Array.exists (fun p -> Q.sign p > 0) mass then
              Array.iteri
                (fun i x -> if x <> 0.0 then reached.(i) <- true)
                (c.features seen));
        (* The behaviour tries every first action in each reachable cell. *)
        List.init (n_actions * c.dim) Fun.id
        |> List.filter (fun i -> reached.(i mod c.dim))
        |> List.map (fun i -> Record.Int i)
      in
      let per_action name values =
        Record.Object
          ( Array.to_list
              (Array.mapi (fun a v -> (world.actions.(a), Record.Float v)) values)
          |> fun fields ->
            ignore name;
            fields )
      in
      Object
        ([
           ("reads", Record.String (Context.name arm.context));
           ("question", String arm.question.name);
           ("lambda", Float arm.head.lambda);
           ("step_size", String (Bank.rule_name arm.head.rule));
           ("parameters", Int (2 * Array.length arm.head.gq.theta));
           ("updates", Int arm.head.updates);
           ("refused", Int (refused arm));
           ("d", Float (Tally.whole arm.tally "d"));
           ("d_last_half", Float (Tally.last_half arm.tally "d"));
           ("d_settles", Float (Score.mean arm.settled_d));
           ( "d_last_half_by_first_action",
             per_action "d"
               (Array.map (fun a -> Tally.last_half arm.tally ("d_" ^ a)) world.actions)
           );
           ("d_settles_by_first_action", per_action "d" arm.settled_d);
           ("outside_last_half", Float (Tally.last_half arm.tally "outside"));
           ("excess_last_half", Float (Tally.last_half arm.tally "excess"));
           ( "weights",
             List (Array.to_list (Array.map (fun v -> Record.Float v) arm.head.gq.theta))
           );
           ( "weights_settle",
             List (Array.to_list (Array.map (fun v -> Record.Float v) arm.settled)) );
           ( "auxiliary_weights",
             List (Array.to_list (Array.map (fun v -> Record.Float v) arm.head.gq.w)) );
         ]
        @ (if arm.head.correction then [] else [ ("correction", Record.Bool false) ])
        @ (if !settling then [ ("reachable_weights", Record.List (reachable_weights ())) ]
           else [])
        @
        match arm.settled_wrong with
        | Some settled ->
            [
              ("wrong_last_half", Float (Tally.last_half arm.tally "wrong"));
              ("wrong_settles", Float settled);
              ("log_loss_last_half", Float (Tally.last_half arm.tally "log_loss"));
            ]
        | None -> [])
    in
    let manifest : Record.json =
      Object
        ([
           ("run", Record.String "E1 with the questions given, docs/experiments.md");
           ("behaviour", String "uniform over actions");
           ("initial_answer", Float 0.5);
           ("constant_step_size", Float alpha);
           ("support_asked", Int 30);
           ("block", Int block);
           ("last_half_from_step", Int half);
           ("commit", String !commit);
           ( "command",
             String
               (Printf.sprintf
                  "dune exec bin/e1_given.exe -- --world %s --steps %d --seed %d --block \
                   %d --alpha %s%s"
                  world.name steps seed block (Record.exactly alpha)
                  (if !settling then " --settling" else "")) );
         ]
        @ Run.manifest run
        @ [ ("arms", List (List.map arm_json arms)) ])
    in
    Record.write ~dir "manifest.json" (Record.to_string manifest ^ "\n")
  end
