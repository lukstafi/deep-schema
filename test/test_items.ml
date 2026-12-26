(* E0 item 7 from kernel probabilities, then hand computations of the
   state supplied to the bank. No learner performance enters these checks. *)
open Deep_schema
open Check
open Items

let verdicts world host ~flip =
  (* At most 2^-64 mass still depends on the initial filter. *)
  let rows o = Exact.rows world o ~question:host ~steps:64 in
  let observed = rows Exact.last_observation in
  let all = evidence observed ~when_seen:(fun _ -> true) in
  let cell obs = evidence observed ~when_seen:(( = ) obs) in
  let zero = cell 0 and one = cell 1 in
  let recent = rows (Exact.last_activation ~host ~window:1) in
  let after z = evidence recent ~when_seen:(( = ) (Some (z, 1))) in
  let prefix = if flip then "flip." else "float_reset." in
  let stat ?(pin = false) name x =
    let key = prefix ^ name in
    if pin then check_with_pin key x key else check key x key
  in
  stat "reliability" (reliability all);
  stat "repeat_after_success" (reliability (after 1));
  stat ~pin:(not flip) "d.observation" (Exact.tabular_distance observed);
  let local = local_consistency reference all ~recent:(after 1) in
  let pooled = exhausted_context reference all ~cells:[ zero; one ] in
  let exhausted =
    if flip then (
      stat "reliability.observation.0" (reliability zero);
      stat "reliability.observation.1" (reliability one);
      pooled)
    else (
      require "repeating a failed reset succeeds" (Q.equal (reliability (after 0)) Q.one);
      stat ~pin:true "ratio.observation" (Q.div (reliability one) (reliability all));
      require "observation one prevents exhaustion" (not pooled);
      stat "refined.reliability" (reliability zero);
      exhausted_context reference zero ~cells:[ zero ])
  in
  let residual key rows =
    let total, unexplained = reference_errors rows in
    stat ~pin:(not flip) key (explained ~total ~unexplained);
    predictable_residual reference all ~total ~unexplained
  in
  let predictable = residual "share.observation" observed in
  require (prefix ^ "verdicts") ((local, exhausted, predictable) = (not flip, true, true));
  if not flip then
    require "previous action silences the residual"
      (not
         (residual "share.previous_action"
            (rows (Exact.pair Exact.last_observation Exact.last_action))))

let boundaries () =
  let e n = { trials = Q.of_int 10; successes = Q.of_int n } in
  let empty = { trials = Q.zero; successes = Q.zero } in
  require "host endpoints"
    (eligible reference (e 1)
    && eligible reference (e 9)
    && (not (eligible reference (e 0)))
    && not (eligible reference (e 10)));
  require "unsupported hosts and recent histories are silent"
    ((not (exhausted_context reference empty ~cells:[]))
    && not (local_consistency reference (e 5) ~recent:empty));
  require "skip empty cells" (exhausted_context reference (e 5) ~cells:[ empty; e 5 ]);
  require "margin inclusive" (local_consistency reference (e 5) ~recent:(e 7));
  require "ratio inclusive" (not (exhausted_context reference (e 5) ~cells:[ e 6 ]));
  let fires = predictable_residual reference (e 5) in
  require "share inclusive" (fires ~total:(Q.of_int 10) ~unexplained:(Q.of_int 9));
  require "no predictable error"
    ((not (fires ~total:Q.zero ~unexplained:Q.zero))
    && not (fires ~total:Q.one ~unexplained:Q.one));
  let recent = Exact.last_activation ~host:0 ~window:2 in
  let step s = recent.next s ~action:1 ~obs:0 in
  require "window ends after two steps"
    (step (Some (1, 1)) = Some (1, 2) && step (Some (1, 2)) = None)

let binary () =
  let d = duration ~host:0 in
  let yes () = d.advance ~action:0 ~obs:1 and wait () = d.advance ~action:1 ~obs:0 in
  yes ();
  wait ();
  require "initial duration expires" (d.value () = 0.);
  d.advance ~action:0 ~obs:0;
  yes ();
  wait ();
  yes ();
  wait ();
  require "success renews a two-step hold" (d.value () = 1.);
  wait ();
  require "duration expires at mean" (d.value () = 0.);
  let p = predicted ~host:0 ~actions:3 in
  let act action = p.advance ~action ~obs:0 in
  for _ = 1 to 29 do
    act 1;
    p.advance ~action:0 ~obs:1;
    act 2;
    act 0
  done;
  act 1;
  require "no early binary prediction" (p.value () = 0.);
  p.advance ~action:0 ~obs:1;
  act 2;
  act 0;
  act 1;
  require "credit goes to the preceding action" (p.value () = 1.);
  act 2;
  require "negative schema turns off" (p.value () = 0.);
  p.advance ~action:0 ~obs:1;
  require "observed outcome wins" (p.value () = 1.)

let near a b = abs_float (a -. b) < 1e-12

let graded_steps () =
  let g = graded ~host:0 ~actions:2 in
  let yes () = g.advance ~action:0 ~obs:1 in
  yes ();
  yes ();
  require "graded parameter count includes auxiliary weights"
    (Array.length (g.parameters ()) = 16);
  let a = 0.1 /. 1.001 in
  let y = 0.5 +. (a *. 0.5 *. 1.25) in
  require "learn before advancing" (near (g.value ()) y && g.updates () = 1);
  yes ();
  let m = (a *. 0.25) +. (0.1 /. 1.002 *. (1. -. y) *. 0.5) in
  require "use saved input for the slope"
    (near (g.value ()) (y +. (0.1 /. 1.002 *. (1. -. y)) +. (m *. y) -. (a *. 0.125)));
  g.advance ~action:0 ~obs:0;
  require "separate observation coefficients" (g.value () = 0.5);
  let weights = [| 0.; 0.; 0.; 0.; 1.; 0.; 1.; 0.; 0.; 1.; 0.; 1. |] in
  let frozen =
    {
      Exact.init = 0.5;
      next =
        (fun y ~action ~obs -> Gq.dot weights (graded_features ~actions:3 ~action ~obs y));
    }
  in
  let rows = Exact.rows Flip.world frozen ~question:Flip.move_left ~steps:40 in
  require "frozen graded item knows flip"
    (Q.equal (Exact.distance rows Q.of_float) Q.zero)

let recurrent_step () =
  let r = recurrent ~host:0 ~actions:2 ~seed:42 ~initial:0.1 in
  let w = r.parameters () in
  let sigmoid x = 1. /. (1. +. exp (-.x)) in
  let u = tanh w.(2) and gate = sigmoid w.(7) in
  let h = gate *. u in
  r.advance ~action:1 ~obs:0;
  require "cell consumes the unscored pair" (near (r.value ()) h && r.updates () = 0);
  let delta = (1. -. h) *. 0.1 /. 1.001 in
  let b = delta *. gate *. (1. -. (u *. u)) in
  let c = delta *. gate *. (1. -. gate) *. u in
  let next_gate = sigmoid (w.(6) +. c) in
  r.advance ~action:0 ~obs:1;
  require "cell credits the previous sensitivity"
    (near (r.value ()) (h +. (next_gate *. (tanh (w.(1) +. b) -. h)))
    && near (r.parameters ()).(2) (w.(2) +. b))

let readers () =
  let item = graded ~host:0 ~actions:3 in
  let s = source item and base = Source.of_context Context.observation in
  let head lambda =
    Bank.create Flip.world
      (Question.one_step Flip.world)
      ~dim:s.dim ~lambda
      ~rule:(Bank.Decay { initial = 0.1; half_life = 1000. })
      ~initial:(s.constant 0.5) ()
  in
  let a = head 0. and b = head 1. in
  let advance ~action ~obs =
    s.advance ~action ~obs;
    base.advance ~action ~obs
  in
  advance ~action:1 ~obs:0;
  let parity = ref true in
  List.iter
    (fun (action, obs) ->
      let context = s.read () in
      parity := !parity && context = s.read () && Array.sub context 0 2 = base.read ();
      advance ~action ~obs;
      List.iter
        (fun h ->
          Bank.learn h ~context ~action ~behaviour:(1. /. 3.) ~obs
            ~next_context:(s.read ()))
        [ a; b ])
    [ (0, 1); (2, 0); (0, 0); (1, 1) ];
  require "one shared advance" (!parity && item.updates () = 2);
  require "one-step lambda identity" (a.gq = b.gq)

let support () =
  let w = Float_reset.world and r = Float_reset.reset and f = Float_reset.float in
  let h =
    Bank.create w
      (Question.then_take w ~follow:r)
      ~dim:3 ~lambda:0. ~rule:Per_feature
      ~situation:(fun x -> Array.sub x 0 2)
      ()
  in
  let cell obs y = Array.append (Context.one_hot 2 obs) [| y |] in
  let step context action obs next_context =
    Bank.learn h ~context ~action ~behaviour:0.5 ~obs ~next_context
  in
  step (cell 0 0.1) f 0 (cell 0 0.2);
  (* Start an independent log so its reset cannot complete the earlier float.
     The learner keeps its counts, weights and traces. *)
  Bank.break_pair h;
  step (cell 0 0.2) r 0 (cell 0 0.1);
  require "independent logs cannot complete a pair even in the same cell"
    (Bank.support h (cell 0 0.1) ~action:f ~at_least:1 = Error [ r ]);
  step (cell 0 0.1) f 0 (cell 0 0.2);
  step (cell 0 0.2) r 1 (cell 1 0.3);
  require "support pools item values in the same observation cell"
    (Bank.refused_actions h ~at_least:1 = 0
    && Bank.support h (cell 0 0.4) ~action:f ~at_least:1 = Ok ());
  step (cell 1 0.3) r 1 (cell 1 0.4);
  require "only float lacks support in the second scored cell"
    (Bank.refused_actions h ~at_least:1 = 1
    && Bank.support h (cell 1 0.4) ~action:f ~at_least:1 = Error [ f ])

let () =
  verdicts Flip.world Flip.move_left ~flip:true;
  verdicts Float_reset.world Float_reset.reset ~flip:false;
  boundaries ();
  binary ();
  graded_steps ();
  recurrent_step ();
  readers ();
  support ();
  finish ()
