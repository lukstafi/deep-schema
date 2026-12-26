(* M1: questions, the bank of GQ(λ) heads, refusal, and where a head settles. Everything
   here is exact arithmetic or a hand computation, apart from one identity checked along
   a seeded stream, which holds for any seed. *)

open Deep_schema
open Check

let near ?(within = 1e-12) a b = abs_float (a -. b) <= within
let fr = Float_reset.world
let then_reset = Question.then_take fr ~follow:Float_reset.reset
let then_left = Question.then_take Flip.world ~follow:Flip.move_left

let questions () =
  print_endline "Exact answers to questions";
  let p = Float_reset.answer_after_floats in
  require "float/reset: \"reset, see 1\" after k floats is p[k]"
    (List.for_all
       (fun k ->
         Q.equal
           (Question.exact fr then_reset
              (Float_reset.belief_after_floats k)
              ~action:Float_reset.reset ~depth:2)
           (p k))
       (List.init 7 Fun.id));
  require "float/reset: \"float, then reset, see 1\" after k floats is p[k+1]"
    (List.for_all
       (fun k ->
         Q.equal
           (Question.exact fr then_reset
              (Float_reset.belief_after_floats k)
              ~action:Float_reset.float ~depth:2)
           (p (k + 1)))
       (List.init 7 Fun.id));
  let at state = Array.init 2 (fun s -> if s = state then Q.one else Q.zero) in
  let flip belief action = Question.exact Flip.world then_left belief ~action ~depth:2 in
  require "flip: \"right, then left\" always shows 1"
    (List.for_all
       (fun belief -> Q.equal (flip belief Flip.move_right) Q.one)
       [ at Flip.left; at Flip.right; Filter.prior Flip.world ]);
  require "flip: \"left, then left\" never does once the first left is the question's own"
    (Q.equal (flip (at Flip.left) Flip.move_left) Q.zero
    && Q.equal (flip (at Flip.right) Flip.move_left) Q.one);
  require "flip: \"stay, then left\" shows 1 exactly from the right"
    (Q.equal (flip (at Flip.left) Flip.stay) Q.zero
    && Q.equal (flip (at Flip.right) Flip.stay) Q.one
    && Q.equal (flip (Filter.prior Flip.world) Flip.stay) (Q.of_ints 1 2));
  let one = Question.one_step fr in
  require "the one-step question is the filter's prediction"
    (List.for_all
       (fun k ->
         let b = Float_reset.belief_after_floats k in
         List.for_all
           (fun action ->
             Q.equal
               (Question.exact fr one b ~action ~depth:1)
               (Filter.predict fr b ~action ~obs:1))
           [ Float_reset.float; Float_reset.reset ])
       (List.init 5 Fun.id));
  require "a question that runs past the depth given is refused"
    (match
       Question.exact fr then_reset (Filter.prior fr) ~action:Float_reset.float ~depth:1
     with
    | _ -> false
    | exception Invalid_argument _ -> true)

let by_hand () =
  print_endline "The bank on three steps, by hand";
  (* One feature, so two weights: one for float first and one for reset first. The
     question is "then reset, see 1", the behaviour uniform, the step size 0.1, both
     answers start at 0.5. The stream is float, reset showing 1, float.

     λ = 1. Step 1, float: the target policy would not float, so the ratio is 0 and the
     trace is the float feature. δ = 0 + θr - θf = 0. Nothing moves.
     Step 2, reset showing 1: the ratio is 1/(1/2) = 2 and the question went on after
     the float, so e = (2, 1). δ = 1 - θr = 0.5. θ = (0.5 + 0.1 x 0.5 x 2,
     0.5 + 0.1 x 0.5 x 1) = (0.6, 0.55) and w = 0.1 x 0.5 x (2, 1) = (0.1, 0.05).
     Step 3, float: the question ended at the reset, so e = (1, 0).
     δ = θr - θf = -0.05. θf = 0.6 - 0.005 = 0.595, and
     wf = 0.1 + 0.1 (-0.05 - 0.1) = 0.085. *)
  let run lambda =
    let h =
      Bank.create fr then_reset ~dim:1 ~lambda ~rule:(Constant 0.1) ~initial:[| 0.5 |] ()
    in
    let c = [| 1.0 |] in
    let step action obs =
      Bank.learn h ~context:c ~action ~behaviour:0.5 ~obs ~next_context:c
    in
    step Float_reset.float 0;
    let after_one = Array.copy h.gq.theta in
    step Float_reset.reset 1;
    let after_two = (Array.copy h.gq.theta, Array.copy h.gq.w) in
    step Float_reset.float 0;
    (h, after_one, after_two)
  in
  let f = Float_reset.float and r = Float_reset.reset in
  let h, one, (theta2, w2) = run 1.0 in
  require "λ = 1: the first float moves nothing" (near one.(f) 0.5 && near one.(r) 0.5);
  require "λ = 1: the reset trains both answers, the float's through the trace"
    (near theta2.(f) 0.6 && near theta2.(r) 0.55 && near w2.(f) 0.1 && near w2.(r) 0.05);
  require "λ = 1: the next float starts a new trace"
    (near h.gq.theta.(f) 0.595
    && near h.gq.theta.(r) 0.55
    && near h.gq.w.(f) 0.085
    && near h.gq.w.(r) 0.05
    && h.gq.e.(f) = 1.0
    && h.gq.e.(r) = 0.0);
  let ask action at_least = Bank.ask h [| 1.0 |] ~action ~at_least in
  require "two floats, one reset and only one float followed by a reset"
    (ask f 3 = Refused [ f ]
    && ask f 2 = Refused [ r ]
    && ask r 2 = Refused [ r ]
    && match (ask f 1, ask r 1) with Answer _, Answer _ -> true | _ -> false);
  (* λ = 0: nothing is inherited, so the reset trains its own answer alone. The float's
     answer then moves toward the reset's by bootstrapping: δ = 0.55 - 0.5 = 0.05. The
     correction term is zero while w is zero along the trace. *)
  let h, _, (theta2, _) = run 0.0 in
  require "λ = 0: the reset trains only its own answer"
    (near theta2.(f) 0.5 && near theta2.(r) 0.55);
  require "λ = 0: the float's answer then moves toward the reset's"
    (near h.gq.theta.(f) 0.505 && near h.gq.theta.(r) 0.55)

let mixed_by_hand () =
  print_endline "A mixed target policy, by hand";
  (* The questions above have a target policy that takes one action, and a first action
     the policy would never take. That hides two faults: weights of 1 in place of the
     policy's probabilities, and a trace carried past the end of a question. This
     question shows both. It adds up the 1s until the first, under a policy that floats
     a quarter of the time. One feature, so two weights (float, reset), starting at
     (0.2, 0.6); behaviour uniform; λ = 0.5; step size 0.1.

     Step 1, float showing 0, the question goes on. e = (1, 0). The policy's expected
     features next are (0.25, 0.75), so δ = 0.25 x 0.2 + 0.75 x 0.6 - 0.2 = 0.3.
     θ = (0.23, 0.6), w = (0.03, 0).
     Step 2, reset showing 1, the question ends. The ratio is 0.75 / 0.5 = 1.5, so
     e = (0, 1) + 0.5 x 1.5 x (1, 0) = (0.75, 1). δ = 1 - 0.6 = 0.4.
     θ = (0.26, 0.64), w = (0.06, 0.04).
     Step 3, float showing 0. The question ended, so e = (1, 0) and not
     (1, 0) + 0.5 x 0.5 x (0.75, 1). δ = 0.25 x 0.26 + 0.75 x 0.64 - 0.26 = 0.285.
     The correction is (1 - λ) (w.e) = 0.5 x 0.06 = 0.03 times the expected features:
     θ = (0.26 + 0.1 (0.285 - 0.0075), 0.64 - 0.1 x 0.0225) = (0.28775, 0.63775).
     w = (0.06 + 0.1 (0.285 - 0.06), 0.04) = (0.0825, 0.04). *)
  let f = Float_reset.float and r = Float_reset.reset in
  let question : Question.t =
    {
      name = "1s until the first, floating a quarter of the time";
      cumulant = (fun ~action:_ ~obs -> Q.of_int obs);
      continues = (fun ~action:_ ~obs -> if obs = 1 then Q.zero else Q.one);
      target = [| Q.of_ints 1 4; Q.of_ints 3 4 |];
    }
  in
  let create ?correction () =
    Bank.create fr question ~dim:1 ~lambda:0.5 ~rule:(Constant 0.1) ~initial:[| 0.2 |]
      ?correction ()
  in
  let h = create () and td = create ~correction:false () in
  h.gq.theta.(r) <- 0.6;
  td.gq.theta.(r) <- 0.6;
  let c = [| 1.0 |] in
  let step action obs =
    Bank.learn h ~context:c ~action ~behaviour:0.5 ~obs ~next_context:c;
    Bank.learn td ~context:c ~action ~behaviour:0.5 ~obs ~next_context:c
  in
  let holds (h : Bank.t) theta w e =
    let all a b = near a.(f) (fst b) && near a.(r) (snd b) in
    all h.gq.theta theta && all h.gq.w w && all h.gq.e e
  in
  require "the policy's expected features are weighted by its probabilities"
    (Bank.expected_features h [| 1.0 |] = [| 0.25; 0.75 |]);
  step f 0;
  require "step 1: the answer builds on the policy's mix of the next answers"
    (holds h (0.23, 0.6) (0.03, 0.0) (1.0, 0.0));
  step r 1;
  require "step 2: the trace carries the float's credit, scaled by the ratio 1.5"
    (holds h (0.26, 0.64) (0.06, 0.04) (0.75, 1.0));
  step f 0;
  require "step 3: the trace is cut and the default keeps the correction"
    (holds h (0.28775, 0.63775) (0.0825, 0.04) (1.0, 0.0));
  (* Without the correction, only the trace contributes to θ: 0.26 + 0.1 x 0.285. *)
  require "step 3: removing the correction preserves the trace and auxiliary update"
    (holds td (0.2885, 0.64) (0.0825, 0.04) (1.0, 0.0))

(** Run [w] and train [heads], each reading [context]. *)
let train (w : World.t) context heads ~seed ~steps =
  let live = ref None in
  let reader (c : Run.context) =
    match !live with
    | Some l -> l
    | None ->
        let l = Context.start context ~action:c.previous_action ~obs:c.observation in
        live := Some l;
        l
  in
  let answer (c : Run.context) = Context.read (reader c) in
  let learn (c : Run.context) features (o : Run.outcome) =
    let l = reader c in
    Context.advance l ~action:o.action ~obs:o.obs;
    let next_context = Context.read l in
    List.iter
      (fun h ->
        Bank.learn h ~context:features ~action:o.action
          ~behaviour:(Q.to_float w.policy.(o.action))
          ~obs:o.obs ~next_context)
      heads
  in
  ignore (Run.run w ~seed ~steps ~answer ~learn)

let refusal () =
  print_endline "Refusal without support";
  let f = Float_reset.float and r = Float_reset.reset in
  let context = Context.observation in
  let heads w =
    let make q =
      Bank.create w q ~dim:(Context.dim context) ~lambda:0.5 ~rule:Per_feature ()
    in
    (make (Question.one_step w), make (Question.then_take w ~follow:r))
  in
  let ask h action = Bank.ask h [| 1.0; 0.0 |] ~action ~at_least:30 in
  let answered = function Bank.Answer _ -> true | Refused _ -> false in
  (* A behaviour that never resets. *)
  let never = { fr with name = "float only"; policy = [| Q.one; Q.zero |] } in
  let one, two = heads never in
  train never context [ one; two ] ~seed:1 ~steps:500;
  require "a log with no reset answers \"float, see 1\"" (answered (ask one f));
  require "it refuses \"reset, see 1\", naming the reset" (ask one r = Refused [ r ]);
  require "and refuses \"float, then reset\", which needs a reset it never saw"
    (ask two f = Refused [ r ] && ask two r = Refused [ r ]);
  (* The uniform behaviour supports all of them. *)
  let one, two = heads fr in
  train fr context [ one; two ] ~seed:1 ~steps:500;
  require "the uniform log covers both actions and the pair here"
    (List.for_all answered [ ask one f; ask one r; ask two f; ask two r ]);
  require "until more support is asked for than the log holds"
    (Bank.ask two [| 1.0; 0.0 |] ~action:f ~at_least:1000 <> Answer 0.0
    && not (answered (Bank.ask two [| 1.0; 0.0 |] ~action:f ~at_least:1000)))

let successor_support () =
  let f = Float_reset.float and r = Float_reset.reset in
  let q = { (Question.then_take fr ~follow:f) with target = World.uniform 2 } in
  let h = Bank.create fr q ~dim:2 ~lambda:0.0 ~rule:Per_feature () in
  let cell = Context.one_hot 2 in
  let step before action obs =
    Bank.learn h ~context:(cell before) ~action ~behaviour:0.5 ~obs
      ~next_context:(cell obs)
  in
  let ask () = Bank.ask h (cell 0) ~action:r ~at_least:1 in
  step 0 r 1;
  step 1 r 1;
  step 1 f 0;
  step 0 r 0;
  step 0 f 0;
  require "both target actions followed reset, but each in only one successor cell"
    (ask () = Refused [ f; r ]);
  step 0 r 1;
  step 1 f 0;
  require "only reset after a 0 is still missing" (ask () = Refused [ r ]);
  step 0 r 0;
  step 0 r 1;
  require "both actions now covered in both cells"
    (match ask () with Answer _ -> true | _ -> false)

let reused_buffers () =
  let f = Float_reset.float and r = Float_reset.reset in
  let h = Bank.create fr then_reset ~dim:1 ~lambda:0. ~rule:Per_feature () in
  let context = [| 0. |] and next_context = [| 0. |] in
  let step before action obs after =
    context.(0) <- before;
    next_context.(0) <- after;
    Bank.learn h ~context ~action ~behaviour:0.5 ~obs ~next_context
  in
  for _ = 1 to 2 do
    step 1. f 0 2.;
    step 2. r 1 3.
  done;
  context.(0) <- 4.;
  next_context.(0) <- 4.;
  require "buffer reuse preserves the two earlier reset visits"
    (Bank.support h [| 2. |] ~action:r ~at_least:2 = Ok ()
    && Bank.support h [| 2. |] ~action:r ~at_least:3 = Error [ r ]);
  require "buffer reuse preserves the two earlier float/reset pairs"
    (Bank.support h [| 1. |] ~action:f ~at_least:2 = Ok ()
    && Bank.support h [| 1. |] ~action:f ~at_least:3 = Error [ f ])

let drawer_support () =
  print_endline "Drawer support from logged pairs";
  let open Drawer in
  let inspect = 0 and skip = 1 and left = 2 and right = 3 in
  let kernel_read = ref false in
  let w : World.t =
    {
      name = "drawer log";
      actions = [| "inspect"; "skip"; "left"; "right" |];
      n_states = 1;
      policy = World.uniform 4;
      kernel =
        (fun _ _ ->
          kernel_read := true;
          [ (0, 0, Q.one) ]);
    }
  in
  let head handle =
    let question : Question.t =
      {
        name = "success";
        cumulant = (fun ~action:_ ~obs -> Question.shows_one obs);
        continues = (fun ~action ~obs:_ -> indicator (action = inspect || action = skip));
        target = Array.init 4 (fun a -> indicator (a = handle));
      }
    in
    Bank.create w question ~dim:2 ~lambda:0.0 ~rule:Per_feature ()
  in
  let l = head left and r = head right in
  let rng = Random.State.make [| 1 |] in
  (* Share a bias across marks and pool both first actions at the pull. A count
     of either active features or visits at the pull alone would be misleading. *)
  let mark_context = function Red -> [| 1.0; 1.0 |] | Blue -> [| 1.0; 0.0 |] in
  let pull = [| 0.0; 1.0 |] in
  let episode red inspect_probability =
    let policy =
      { inspect = inspect_probability; on_inspect = Fixed Left; on_skip = Fixed Right }
    in
    let e = sample rng { fair with red } Normal policy in
    let step context action probability obs next_context =
      List.iter
        (fun h ->
          Bank.learn h ~context ~action ~behaviour:(Q.to_float probability) ~obs
            ~next_context)
        [ l; r ]
    in
    step (mark_context e.history.mark)
      (if e.outcome.first = Inspect then inspect else skip)
      e.p_first 0 pull;
    step pull
      (if e.outcome.handle = Left then left else right)
      e.p_pull
      (Bool.to_int e.outcome.success)
      [| 0.0; 0.0 |]
  in
  for _ = 1 to 30 do
    episode Q.one Q.one;
    episode Q.one Q.zero;
    episode Q.zero Q.one
  done;
  let ask h mark action = Bank.ask h (mark_context mark) ~action ~at_least:30 in
  require "skip was common on red but never taken on blue"
    (ask r Blue skip = Refused [ skip ]);
  require
    "both handles occurred but only left followed inspect and only right followed skip"
    (ask r Red inspect = Refused [ right ] && ask l Red skip = Refused [ left ]);
  require "the logged pairs pass at the threshold"
    (match (ask l Red inspect, ask r Red skip) with
    | Answer _, Answer _ -> true
    | _ -> false);
  require "the oracle still answers both first actions without log support"
    (List.for_all
       (fun handle ->
         match
           forecasts
             (branches fair Normal { calibration = Opened; mark = Red } (always handle))
         with
         | [ (a, _); (b, _) ] ->
             Q.equal a.p_success (indicator (handle = Left))
             && Q.equal b.p_success a.p_success
         | _ -> false)
       [ Left; Right ]);
  require "the bank never consulted a kernel" (not !kernel_read)

let running_mean () =
  print_endline "A tabular one-step head is a running mean";
  (* Along any stream, with one over the visit count as its step, a head over cells holds
     the mean of the outcomes seen in each cell after each action. Count them here and
     compare. *)
  List.iter
    (fun (w : World.t) ->
      let context = Context.observation_and_action w in
      let dim = Context.dim context and n = World.n_actions w in
      let h = Bank.create w (Question.one_step w) ~dim ~lambda:0.0 ~rule:Per_feature () in
      let count = Array.make (dim * n) 0 and sum = Array.make (dim * n) 0 in
      let live = ref None in
      let reader (c : Run.context) =
        match !live with
        | Some l -> l
        | None ->
            let l = Context.start context ~action:c.previous_action ~obs:c.observation in
            live := Some l;
            l
      in
      let answer (c : Run.context) = Context.read (reader c) in
      let learn (c : Run.context) features (o : Run.outcome) =
        let l = reader c in
        Context.advance l ~action:o.action ~obs:o.obs;
        Array.iteri
          (fun i x ->
            if x <> 0.0 then begin
              count.((o.action * dim) + i) <- count.((o.action * dim) + i) + 1;
              sum.((o.action * dim) + i) <- sum.((o.action * dim) + i) + o.obs
            end)
          features;
        Bank.learn h ~context:features ~action:o.action
          ~behaviour:(Q.to_float w.policy.(o.action))
          ~obs:o.obs ~next_context:(Context.read l)
      in
      ignore (Run.run w ~seed:2 ~steps:3000 ~answer ~learn);
      let ok = ref true and cells = ref 0 in
      Array.iteri
        (fun i c ->
          if c > 0 then begin
            incr cells;
            if
              not
                (near ~within:1e-9 h.gq.theta.(i)
                   (float_of_int sum.(i) /. float_of_int c))
            then ok := false
          end)
        count;
      require
        (Printf.sprintf "%s: %d cells each hold their mean" w.name !cells)
        (!ok && !cells > 0))
    [ fr; Flip.world ]

let settling () =
  print_endline "Where a head settles";
  let steps = 40 in
  let f = Float_reset.float and r = Float_reset.reset in
  (* With λ = 1 a head over cells settles at the mean of the exact answer in each cell. *)
  let means_match (w : World.t) (Context.Context c) q ~lambda =
    let theta =
      Exact.settles w c.observer ~features:c.features ~dim:c.dim q ~lambda ~steps ()
    in
    List.for_all
      (fun action ->
        List.for_all
          (fun (seen, mass, mean) ->
            Q.equal mass Q.zero
            ||
            let x = c.features seen in
            let answer = ref 0.0 in
            Array.iteri
              (fun i v -> answer := !answer +. (theta.((action * c.dim) + i) *. v))
              x;
            near ~within:1e-9 !answer (Q.to_float mean))
          (Exact.tabular (Exact.question_rows w c.observer q ~action ~depth:2 ~steps)))
      (List.init (World.n_actions w) Fun.id)
  in
  require "λ = 1, cells: the mean of the exact answer in each cell, on both worlds"
    (means_match fr (Context.observation_and_action fr) then_reset ~lambda:1.0
    && means_match fr Context.observation then_reset ~lambda:1.0
    && means_match Flip.world
         (Context.observation_and_action Flip.world)
         then_left ~lambda:1.0
    && means_match Flip.world Context.observation then_left ~lambda:1.0);
  require "a one-step question settles there whatever λ is"
    (List.for_all
       (fun lambda ->
         means_match fr (Context.observation_and_action fr) (Question.one_step fr) ~lambda
         && means_match Flip.world Context.observation
              (Question.one_step Flip.world)
              ~lambda)
       [ 0.0; 0.5; 1.0 ]);
  (* With λ = 0 the two-step answer is built from the one-step answer at the next cell.
     A head that reads the current observation sees 0 after every float, so "float, then
     reset" settles at its own answer to "reset" after a 0, whatever it saw before. The
     mean of the exact answer is not that: after a 1 the reset state is certain, and a
     float then leaves it half the time. *)
  let (Context.Context c) = Context.observation in
  let settled lambda =
    Exact.settles fr c.observer ~features:c.features ~dim:c.dim then_reset ~lambda ~steps
      ()
  in
  let at theta ~obs ~action = theta.((action * c.dim) + obs) in
  let zero = settled 0.0 and one = settled 1.0 in
  require
    "λ = 0, float/reset: \"float, then reset\" settles at the answer to \"reset\" after \
     a 0"
    (near ~within:1e-9 (at zero ~obs:1 ~action:f) (at zero ~obs:0 ~action:r)
    && near ~within:1e-9 (at zero ~obs:0 ~action:f) (at zero ~obs:0 ~action:r));
  require "λ = 1 does not: after a 1 it answers one half"
    (near ~within:1e-9 (at one ~obs:1 ~action:f) 0.5
    && not (near ~within:1e-3 (at zero ~obs:1 ~action:f) 0.5));
  let d theta =
    Exact.distance_of_weights fr c.observer ~features:c.features ~dim:c.dim then_reset
      theta ~depth:2 ~steps
  in
  require "so on the two-step answer λ = 0 settles further from the filter than λ = 1"
    ((d zero).(f) > (d one).(f) +. 1e-6 && near ~within:1e-9 (d zero).(r) (d one).(r))

let documented_settling () =
  print_endline "E1 two-step settling distances";
  let check_context (Context.Context c) w q prefix actions ~check_action ~check_mean =
    let steps = 40 in
    List.iter
      (fun (lambda, suffix) ->
        let theta =
          Exact.settles w c.observer ~features:c.features ~dim:c.dim q ~lambda ~steps ()
        in
        let d =
          Exact.distance_of_weights w c.observer ~features:c.features ~dim:c.dim q theta
            ~depth:2 ~steps
        in
        let key action = prefix ^ "." ^ action ^ "." ^ suffix in
        List.iter
          (fun (action, name) ->
            let k = key name in
            check_action k d.(action) k)
          actions;
        if check_mean && lambda = 0.0 then begin
          let mean = Array.fold_left ( +. ) 0.0 d /. float_of_int (Array.length d) in
          let k = key "mean" in
          check_float_with_pin k mean k
        end)
      [ (0.0, "0"); (0.5, "0.5"); (1.0, "1") ]
  in
  let flip = Flip.world in
  let flip_actions = [ (Flip.move_right, "right"); (Flip.stay, "stay") ] in
  (* E1 quotes only the individual first actions for observation-only flip. *)
  check_context Context.observation flip then_left "flip.settling.observation"
    flip_actions ~check_action:check_float ~check_mean:false;
  check_context
    (Context.observation_and_action flip)
    flip then_left "flip.settling.previous_action" flip_actions ~check_action:check_float
    ~check_mean:true;
  let float_actions = [ (Float_reset.float, "float") ] in
  check_context Context.observation fr then_reset "float_reset.settling.observation"
    float_actions ~check_action:check_float_with_pin ~check_mean:true;
  check_context
    (Context.observation_and_action fr)
    fr then_reset "float_reset.settling.previous_action" float_actions
    ~check_action:check_float_with_pin ~check_mean:true

let guards () =
  print_endline "Starting weights and guards";
  (* A head started at 0.5 answers 0.5 wherever the world can take it, whether its
     features are cells or are added up. *)
  let starts_at (w : World.t) (Context.Context c) =
    let start = c.constant 0.5 in
    List.for_all
      (fun (seen, _) ->
        let x = c.features seen in
        let answer = ref 0.0 in
        Array.iteri (fun i v -> answer := !answer +. (start.(i) *. v)) x;
        near !answer 0.5)
      (Exact.joint w c.observer ~steps:6)
  in
  require "a head started at 0.5 answers 0.5 in every situation, in each context"
    (List.for_all
       (fun (w : World.t) ->
         starts_at w Context.observation
         && starts_at w (Context.observation_and_action w)
         && starts_at w (Context.observation_plus_action w))
       [ fr; Flip.world ]);
  let h =
    Bank.create Flip.world then_left ~dim:4 ~lambda:0.0 ~rule:(Constant 0.1)
      ~initial:(Context.constant (Context.observation_plus_action Flip.world) 0.5)
      ()
  in
  require "and the bank gives each action's block those weights"
    (Bank.answer h [| 1.0; 1.0; 1.0; 0.0 |] ~action:Flip.stay = 0.5);
  (* Only a reset showing 1 needs a float. The bank cannot see that branch
     before it occurs in the log. *)
  let f = Float_reset.float and r = Float_reset.reset in
  let question : Question.t =
    {
      name = "after a reset that shows 1, does a float show 1";
      cumulant =
        (fun ~action ~obs -> if action = f then Question.shows_one obs else Q.zero);
      continues = (fun ~action ~obs -> if action = r && obs = 1 then Q.one else Q.zero);
      target = [| Q.one; Q.zero |];
    }
  in
  let h = Bank.create fr question ~dim:1 ~lambda:0.0 ~rule:(Constant 0.1) () in
  for _ = 1 to 30 do
    Bank.learn h ~context:[| 1.0 |] ~action:r ~behaviour:1.0 ~obs:0
      ~next_context:[| 1.0 |]
  done;
  let ask () = Bank.ask h [| 1.0 |] ~action:r ~at_least:30 in
  require "the log shows only terminal resets"
    (match ask () with Answer _ -> true | _ -> false);
  Bank.learn h ~context:[| 1.0 |] ~action:r ~behaviour:1.0 ~obs:1 ~next_context:[| 1.0 |];
  require "the first continuing reset needs its follow-up even at the end of the log"
    (ask () = Refused [ f ]);
  let signed =
    {
      then_reset with
      continues = (fun ~action ~obs:_ -> if action = f then Q.neg Q.one else Q.zero);
    }
  in
  let h = Bank.create fr signed ~dim:1 ~lambda:0.0 ~rule:Per_feature () in
  Bank.learn h ~context:[| 1.0 |] ~action:f ~behaviour:1.0 ~obs:0 ~next_context:[| 1.0 |];
  require "a negative continuation still needs the next action"
    (Bank.ask h [| 1.0 |] ~action:f ~at_least:1 = Refused [ r ]);
  require "\"see 1\" counts an observation of 1 and nothing else"
    (let q = Question.one_step fr and t = Question.then_take fr ~follow:r in
     Q.equal (q.cumulant ~action:r ~obs:2) Q.zero
     && Q.equal (q.cumulant ~action:r ~obs:1) Q.one
     && Q.equal (t.cumulant ~action:r ~obs:2) Q.zero);
  let refused f = match f () with _ -> false | exception Invalid_argument _ -> true in
  let all = List.length (Exact.joint fr (Exact.filter fr) ~steps:12) in
  require "the enumeration stops at its limit, and not below it"
    (refused (fun () -> Exact.joint ~limit:(all - 1) fr (Exact.filter fr) ~steps:12)
    && List.length (Exact.joint ~limit:all fr (Exact.filter fr) ~steps:12) = all);
  require "a linear system is solved"
    (let x = Linear.solve [| [| 2.0; 1.0 |]; [| 1.0; 3.0 |] |] [| 5.0; 10.0 |] in
     near x.(0) 1.0 && near x.(1) 3.0);
  require "one that is not square, or does not fix its unknowns, is refused"
    (refused (fun () -> Linear.solve [| [| 1.0; 2.0 |] |] [| 3.0 |])
    && refused (fun () ->
        Linear.solve [| [| 1.0; 2.0 |]; [| 2.0; 4.0 |] |] [| 1.0; 2.0 |]))

let agrees () =
  print_endline "The float statistics agree with the exact ones";
  (* A one-step head over cells settles at the best answer for each cell, so its D and
     its share of wrong calls must be the ones the rational code gives, which are the
     documented numbers. *)
  let steps = 40 in
  let check_world (w : World.t) label (Context.Context c) ~mean_key ~check_mean ~d_key
      ~wrong_key =
    let q = Question.one_step w in
    let theta =
      Exact.settles w c.observer ~features:c.features ~dim:c.dim q ~lambda:0.0 ~steps ()
    in
    let d =
      Exact.distance_of_weights w c.observer ~features:c.features ~dim:c.dim q theta
        ~depth:1 ~steps
    in
    let ok = ref true in
    Array.iteri
      (fun action d_action ->
        let exact =
          Q.to_float
            (Exact.tabular_distance (Exact.rows w c.observer ~question:action ~steps))
        in
        if not (near ~within:1e-9 d_action exact) then ok := false)
      d;
    require (label ^ ": D for each first action is the rational code's") !ok;
    let mean = Array.fold_left ( +. ) 0.0 d /. float_of_int (Array.length d) in
    check_mean mean_key mean mean_key;
    let wrong =
      Exact.wrong_share_of_weights w c.observer ~features:c.features ~dim:c.dim theta
        ~steps
    in
    require
      (label ^ ": the share of wrong calls is the rational code's")
      (near ~within:1e-9 wrong (Q.to_float (Exact.wrong_share w c.observer ~steps)));
    Option.iter
      (fun (key, action) -> check_float (label ^ ": D, " ^ key) d.(action) key)
      d_key;
    Option.iter (fun key -> check_float (label ^ ": wrong, " ^ key) wrong key) wrong_key
  in
  check_world fr "float/reset, current observation" Context.observation
    ~mean_key:"float_reset.one_step.observation.mean" ~check_mean:check_float_with_pin
    ~d_key:(Some ("float_reset.d.observation", Float_reset.reset))
    ~wrong_key:(Some "float_reset.wrong.no_history");
  check_world fr "float/reset, observation and previous action"
    (Context.observation_and_action fr)
    ~mean_key:"float_reset.one_step.previous_action.mean" ~check_mean:check_float_with_pin
    ~d_key:None ~wrong_key:(Some "float_reset.wrong.previous_action");
  check_world Flip.world "flip, current observation" Context.observation ~d_key:None
    ~mean_key:"flip.one_step.observation.mean" ~check_mean:check_float
    ~wrong_key:(Some "flip.wrong.no_history");
  check_world Flip.world "flip, observation and previous action"
    (Context.observation_and_action Flip.world)
    ~mean_key:"flip.one_step.previous_action.mean" ~check_mean:check_float ~d_key:None
    ~wrong_key:(Some "flip.wrong.previous_actions.1")

let () =
  questions ();
  by_hand ();
  mixed_by_hand ();
  refusal ();
  successor_support ();
  reused_buffers ();
  drawer_support ();
  running_mean ();
  settling ();
  documented_settling ();
  agrees ();
  guards ();
  finish ()
