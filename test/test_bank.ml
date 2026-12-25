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
      Bank.create fr then_reset ~dim:1 ~lambda ~rule:(Constant 0.1) ~initial_answer:0.5 ()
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
  require "the head counted what the log showed"
    (h.seen.(f) = 2 && h.seen.(r) = 1 && h.continued.(f) && not h.continued.(r));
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
  let h = Bank.create fr question ~dim:1 ~lambda:0.5 ~rule:(Constant 0.1) () in
  h.gq.theta.(f) <- 0.2;
  h.gq.theta.(r) <- 0.6;
  let c = [| 1.0 |] in
  let step action obs =
    Bank.learn h ~context:c ~action ~behaviour:0.5 ~obs ~next_context:c
  in
  let holds theta w e =
    let all a b = near a.(f) (fst b) && near a.(r) (snd b) in
    all h.gq.theta theta && all h.gq.w w && all h.gq.e e
  in
  require "the policy's expected features are weighted by its probabilities"
    (Bank.expected_features h [| 1.0 |] = [| 0.25; 0.75 |]);
  step f 0;
  require "step 1: the answer builds on the policy's mix of the next answers"
    (holds (0.23, 0.6) (0.03, 0.0) (1.0, 0.0));
  step r 1;
  require "step 2: the trace carries the float's credit, scaled by the ratio 1.5"
    (holds (0.26, 0.64) (0.06, 0.04) (0.75, 1.0));
  step f 0;
  require "step 3: the trace is cut where the question ended, and the correction applies"
    (holds (0.28775, 0.63775) (0.0825, 0.04) (1.0, 0.0))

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
  require "a log with both actions answers every question"
    (List.for_all answered [ ask one f; ask one r; ask two f; ask two r ]);
  require "until more support is asked for than the log holds"
    (Bank.ask two [| 1.0; 0.0 |] ~action:f ~at_least:1000 <> Answer 0.0
    && not (answered (Bank.ask two [| 1.0; 0.0 |] ~action:f ~at_least:1000)))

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

let agrees () =
  print_endline "The float statistics agree with the exact ones";
  (* A one-step head over cells settles at the best answer for each cell, so its D and
     its share of wrong calls must be the ones the rational code gives, which are the
     documented numbers. *)
  let steps = 40 in
  let check_world (w : World.t) label (Context.Context c) ~d_key ~wrong_key =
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
    ~d_key:(Some ("float_reset.d.observation", Float_reset.reset))
    ~wrong_key:(Some "float_reset.wrong.no_history");
  check_world fr "float/reset, observation and previous action"
    (Context.observation_and_action fr)
    ~d_key:None ~wrong_key:(Some "float_reset.wrong.previous_action");
  check_world Flip.world "flip, current observation" Context.observation ~d_key:None
    ~wrong_key:(Some "flip.wrong.no_history");
  check_world Flip.world "flip, observation and previous action"
    (Context.observation_and_action Flip.world)
    ~d_key:None ~wrong_key:(Some "flip.wrong.previous_actions.1")

let () =
  questions ();
  by_hand ();
  mixed_by_hand ();
  refusal ();
  running_mean ();
  settling ();
  agrees ();
  finish ()
