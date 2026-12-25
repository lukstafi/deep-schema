(* E0 items 3 and 4: the flip and float/reset worlds and their exact
   filters reproduce the numbers the documents quote. Every figure here
   is exact arithmetic on the kernel, apart from the two line searches
   for the best single item. The one seeded run checks only that the
   generator stays inside what the kernel allows, which holds for any
   seed. *)

open Deep_schema

let failures = ref []

let report label ok detail =
  Printf.printf "  %s: %s%s\n" label detail (if ok then "ok" else "MISMATCH");
  if not ok then failures := label :: !failures

(** Compare [value] with the documented value for [key]. *)
let check label value key =
  let text, documented, tolerance = Expected.find key in
  let ok = Q.leq (Q.abs (Q.sub value documented)) tolerance in
  report label ok (Printf.sprintf "%.6g   documented %s   " (Q.to_float value) text)

let check_float label value key = check label (Q.of_float value) key

(** Record a yes or no fact the documents state. *)
let require label ok = report label ok ""

(** Run the generator and check that the kernel allows every step it takes and that the
    filter never rules out what happened. *)
let generator_agrees_with_kernel (w : World.t) ~steps ~seed =
  let rng = Random.State.make [| seed |] in
  let state = ref 0 and belief = ref (Filter.prior w) and ok = ref true in
  for _ = 1 to steps do
    let action = World.sample_action rng w in
    let state', obs = World.sample rng w ~state:!state ~action in
    if not (List.exists (fun (s, o, _) -> s = state' && o = obs) (w.kernel !state action))
    then ok := false;
    (match Filter.update w !belief ~action ~obs with
    | b ->
        if Q.equal b.(state') Q.zero then ok := false;
        belief := b
    | exception Invalid_argument _ -> ok := false);
    state := state'
  done;
  !ok

let valid w =
  match World.validate w with () -> true | exception Invalid_argument _ -> false

let half = Q.of_ints 1 2
let third = Q.of_ints 1 3
let rec power x k = if k = 0 then Q.one else Q.mul x (power x (k - 1))

(* In flip and float/reset the actions alone fix the filter's belief:
   a filter that ignored every observation would pass both. This world
   is here so that the filter's use of the observation is tested. Two
   states. Looking leaves the state alone and shows it correctly three
   times in four. Shaking shows 0 and swaps the state one time in
   three. *)
let noisy_look =
  let look = 0 in
  {
    World.name = "noisy look";
    n_states = 2;
    actions = [| "look"; "shake" |];
    kernel =
      (fun state action ->
        if action = look then
          [ (state, state, Q.of_ints 3 4); (state, 1 - state, Q.of_ints 1 4) ]
        else [ (state, 0, Q.of_ints 2 3); (1 - state, 0, third) ]);
    policy = World.uniform 2;
  }

let filter_uses_observations () =
  print_endline "The filter on a world where observations carry information";
  let w = noisy_look in
  let look b obs = Filter.update w b ~action:0 ~obs in
  let shake b = Filter.update w b ~action:1 ~obs:0 in
  let is b x = Q.equal b.(1) x in
  require "the kernel and the policy are probability distributions" (valid w);
  let prior = Filter.prior w in
  require "the prior is even" (is prior half);
  (* By hand: odds of 3 to 1 for each look that shows 1. *)
  require "one look showing 1 gives 3/4" (is (look prior 1) (Q.of_ints 3 4));
  require "two give 9/10" (is (look (look prior 1) 1) (Q.of_ints 9 10));
  require "a look showing 0 after one showing 1 returns to even"
    (is (look (look prior 1) 0) half);
  (* A shake moves 3/4 to 3/4 x 2/3 + 1/4 x 1/3. *)
  require "a shake after a look showing 1 gives 7/12"
    (is (shake (look prior 1)) (Q.of_ints 7 12));
  require "the filter gives a look showing 1 probability 1/2 at the prior"
    (Q.equal (Filter.predict w prior ~action:0 ~obs:1) half);
  require "and 5/8 after one look showing 1"
    (Q.equal (Filter.predict w (look prior 1) ~action:0 ~obs:1) (Q.of_ints 5 8));
  require "the filter's belief is the state's distribution given it"
    (Exact.filter_is_calibrated w ~steps:6);
  require "the generator takes only steps the kernel and the filter allow"
    (generator_agrees_with_kernel w ~steps:2000 ~seed:1)

let one_update () =
  print_endline "E0 item 1: one GQ(λ) update";
  (* A scalar terminal step with a zero old trace. *)
  let h = Gq.create 1 in
  h.theta.(0) <- 0.2;
  h.w.(0) <- 0.1;
  let x = [| 1.0 |] in
  Gq.trace h ~x ~gamma:1.0 ~lambda:0.5 ~rho:1.0;
  let delta =
    Gq.update h ~x ~x_next:[| 0.0 |] ~c:1.0 ~gamma_next:0.0 ~lambda:0.5 ~alpha:0.1
      ~alpha_w:0.2
  in
  check_float "delta" delta "gq.update.delta";
  check_float "new theta" h.theta.(0) "gq.update.theta";
  check_float "new w" h.w.(0) "gq.update.w";
  (* The same step through the one-step entry point. *)
  let g = Gq.create 1 in
  g.theta.(0) <- 0.2;
  g.w.(0) <- 0.1;
  g.e.(0) <- 5.0;
  let delta' = Gq.one_step g ~x ~c:1.0 ~alpha:0.1 ~alpha_w:0.2 in
  require "a one-step question gives the same update whatever trace it inherits"
    (delta' = delta && g.theta.(0) = h.theta.(0) && g.w.(0) = h.w.(0));
  (* A nonterminal trace: e = x + γ λ ρ e_previous. *)
  let trace rho =
    let t = Gq.create 1 in
    t.e.(0) <- 2.0;
    Gq.trace t ~x ~gamma:1.0 ~lambda:0.5 ~rho;
    t.e.(0)
  in
  check_float "trace with a ratio of 2" (trace 2.0) "gq.trace.ratio_two";
  check_float "trace with a ratio of 0" (trace 0.0) "gq.trace.ratio_zero";
  (* The ratio belongs to the action of the transition being entered. Two steps: the
     target policy would take the first action and not the second. The second step's
     zero ratio cuts the first step's features out of the trace. *)
  let two_steps ~first ~second =
    let t = Gq.create 2 in
    Gq.trace t ~x:[| 1.0; 0.0 |] ~gamma:1.0 ~lambda:0.5 ~rho:first;
    Gq.trace t ~x:[| 0.0; 1.0 |] ~gamma:1.0 ~lambda:0.5 ~rho:second;
    (t.e.(0), t.e.(1))
  in
  require "a zero ratio at the second step cuts the first step's credit"
    (two_steps ~first:2.0 ~second:0.0 = (0.0, 1.0));
  require "and a zero ratio at the first step does not"
    (two_steps ~first:0.0 ~second:2.0 = (1.0, 1.0));
  (* A nonterminal update with two features, by hand. θ = (1, 2), w = (0.5, -1),
     e = x = (1, 1), x' = (0, 1), c = 0.5, γ' = 0.9, λ = 0.5, α = 0.1, α_w = 0.2.
     δ = 0.5 + 0.9 x 2 - 3 = -0.7, dot(w, e) = dot(w, x) = -0.5.
     θ' = θ + 0.1 [-0.7 (1, 1) - 0.9 x 0.5 x (-0.5) (0, 1)] = (0.93, 1.9525).
     w' = w + 0.2 [-0.7 (1, 1) + 0.5 (1, 1)] = (0.46, -1.04). *)
  let h = Gq.create 2 in
  h.theta.(0) <- 1.0;
  h.theta.(1) <- 2.0;
  h.w.(0) <- 0.5;
  h.w.(1) <- -1.0;
  let x = [| 1.0; 1.0 |] in
  Gq.trace h ~x ~gamma:1.0 ~lambda:0.5 ~rho:1.0;
  let delta =
    Gq.update h ~x ~x_next:[| 0.0; 1.0 |] ~c:0.5 ~gamma_next:0.9 ~lambda:0.5 ~alpha:0.1
      ~alpha_w:0.2
  in
  let near a b = abs_float (a -. b) < 1e-12 in
  require "a nonterminal update with two features matches the hand computation"
    (near delta (-0.7)
    && near h.theta.(0) 0.93
    && near h.theta.(1) 1.9525
    && near h.w.(0) 0.46
    && near h.w.(1) (-1.04))

let least_squares () =
  print_endline "Weighted least squares";
  let fit rows targets =
    Linear.least_squares ~rows ~weights:(List.map (fun _ -> 1.0) rows) ~targets
  in
  (* The line through (0, 1), (1, 3), (2, 5) is 1 + 2 x. *)
  let residual, coef =
    fit [ [| 1.0; 0.0 |]; [| 1.0; 1.0 |]; [| 1.0; 2.0 |] ] [ 1.0; 3.0; 5.0 ]
  in
  require "an exact line is recovered"
    (abs_float residual < 1e-12
    && abs_float (coef.(0) -. 1.0) < 1e-9
    && abs_float (coef.(1) -. 2.0) < 1e-9);
  require "two identical features are refused, not answered with a NaN"
    (match fit [ [| 1.0; 1.0 |]; [| 1.0; 1.0 |] ] [ 0.0; 1.0 ] with
    | _ -> false
    | exception Invalid_argument _ -> true)

let flip () =
  print_endline "E0 item 3: flip";
  let w = Flip.world in
  (* Forty steps leave (1/3)^40 of the weight on histories in which no
     action has yet fixed the state. *)
  let steps = 40 in
  require "the kernel and the policy are probability distributions" (valid w);
  require "both states are equally likely in the long run"
    (Array.for_all (Q.equal half) (World.stationary w));
  require "the filter's belief is the state's distribution given it"
    (Exact.filter_is_calibrated w ~steps:8);
  require "the generator takes only steps the kernel and the filter allow"
    (generator_agrees_with_kernel w ~steps:2000 ~seed:1);
  check "wrong share, no history"
    (Exact.wrong_share w Exact.nothing ~steps)
    "flip.wrong.no_history";
  for k = 1 to 3 do
    let wrong = Exact.wrong_share w (Exact.last_actions k) ~steps in
    check
      (Printf.sprintf "wrong share, %d previous action(s)" k)
      wrong
      (Printf.sprintf "flip.wrong.previous_actions.%d" k);
    require
      (Printf.sprintf "which is (1/3)^%d" (k + 1))
      (Q.equal wrong (power third (k + 1)))
  done;
  check "wrong share, exact filter"
    (Exact.wrong_share w (Exact.filter w) ~steps)
    "flip.wrong.filter";
  let d observer =
    Exact.tabular_distance (Exact.rows w observer ~question:Flip.move_left ~steps)
  in
  check "D of the left question, no history" (d Exact.nothing) "flip.d_left.no_history";
  for k = 1 to 3 do
    check
      (Printf.sprintf "D of the left question, %d previous action(s)" k)
      (d (Exact.last_actions k))
      (Printf.sprintf "flip.d_left.previous_actions.%d" k)
  done

let float_reset () =
  print_endline "E0 item 4: float/reset";
  let w = Float_reset.world in
  let reset = Float_reset.reset in
  (* Sixty-four steps leave 2^-64 of the weight on histories with no
     reset, the only ones in which an observer still depends on the
     start. *)
  let steps = 64 in
  require "the kernel and the policy are probability distributions" (valid w);
  require "the filter's belief is the state's distribution given it"
    (Exact.filter_is_calibrated w ~steps:10);
  require "the generator takes only steps the kernel and the filter allow"
    (generator_agrees_with_kernel w ~steps:2000 ~seed:1);
  let prior = Filter.prior w in
  require "a reset leaves the filter certain, whatever it shows"
    (List.for_all
       (fun obs ->
         let b = Filter.update w prior ~action:reset ~obs in
         Q.equal b.(Float_reset.reset_state) Q.one)
       [ 0; 1 ]);
  let p = Float_reset.answer_after_floats in
  for k = 0 to 6 do
    check (Printf.sprintf "p[%d]" k) (p k) (Printf.sprintf "float_reset.p.%d" k)
  done;
  require "p[k+4] = (1 - p[k])/16 + (3/4) p[k+2] for k up to 60"
    (List.for_all
       (fun k ->
         Q.equal
           (p (k + 4))
           (Q.add
              (Q.div (Q.sub Q.one (p k)) (Q.of_int 16))
              (Q.mul (Q.of_ints 3 4) (p (k + 2)))))
       (List.init 61 Fun.id));
  require "p[1] and p[2] sit exactly at one half"
    (Q.equal (p 1) half && Q.equal (p 2) half);
  let occupied = (World.stationary w).(Float_reset.reset_state) in
  check "share of steps in the reset state" occupied "float_reset.occupied";
  check "the same, as a decimal" occupied "float_reset.occupied.decimal";
  let wrong observer = Exact.wrong_share w observer ~steps in
  check "wrong share, no history" (wrong Exact.nothing) "float_reset.wrong.no_history";
  check "the same, as a decimal" (wrong Exact.nothing)
    "float_reset.wrong.no_history.decimal";
  check "wrong share, exact filter" (wrong (Exact.filter w)) "float_reset.wrong.filter";
  check "the same, as a decimal"
    (wrong (Exact.filter w))
    "float_reset.wrong.filter.decimal";
  check "wrong share, previous action" (wrong Exact.last_action)
    "float_reset.wrong.previous_action";
  check "wrong share, current observation"
    (wrong Exact.last_observation)
    "float_reset.wrong.no_history.decimal";
  let rows observer = Exact.rows w observer ~question:reset ~steps in
  check "D, constant answer"
    (Exact.tabular_distance (rows Exact.nothing))
    "float_reset.d.constant";
  let by_observation = rows Exact.last_observation in
  let answer_after obs =
    let _, _, answer =
      List.find (fun (seen, _, _) -> seen = obs) (Exact.tabular by_observation)
    in
    answer
  in
  require "a head reading the current observation answers 1 after a 1"
    (Q.equal (answer_after 1) Q.one);
  check "its answer after an observation of 0" (answer_after 0)
    "float_reset.answer.after_zero";
  require "so it still predicts 1 everywhere" (Q.gt (answer_after 0) half);
  check "D, head reading the current observation"
    (Exact.tabular_distance by_observation)
    "float_reset.d.observation";
  check "D, head reading the previous action"
    (Exact.tabular_distance (rows Exact.last_action))
    "float_reset.d.previous_action";

  (* One item, set to 1 after a reset and updated as y <- a + b y after
     a float. Its value depends on the floats since the last reset
     alone. With b fixed, y[k] = b^k + a s[k] with
     s[k] = (1 - b^k)/(1 - b), so the best a is a least-squares fit. *)
  let by_floats =
    List.filter_map
      (fun (r : _ Exact.row) ->
        Option.map (fun k -> (k, Q.to_float r.mass, Q.to_float r.exact)) r.seen)
      (rows Float_reset.since_reset)
  in
  let one_item b =
    let s k = (1.0 -. (b ** float_of_int k)) /. (1.0 -. b) in
    let bk k = b ** float_of_int k in
    let num = ref 0.0 and den = ref 0.0 in
    List.iter
      (fun (k, mass, exact) ->
        num := !num +. (mass *. s k *. (exact -. bk k));
        den := !den +. (mass *. s k *. s k))
      by_floats;
    let a = !num /. !den in
    let d =
      List.fold_left
        (fun d (k, mass, exact) -> d +. (mass *. ((bk k +. (a *. s k) -. exact) ** 2.0)))
        0.0 by_floats
    in
    (d, a)
  in
  let best_b = Linear.minimise (fun b -> fst (one_item b)) ~lo:0.0 ~hi:0.9 in
  let best_d, best_a = one_item best_b in
  check_float "one linear item: offset a" best_a "float_reset.item.offset";
  check_float "one linear item: coefficient b" best_b "float_reset.item.coefficient";
  check_float "one linear item: D" best_d "float_reset.item.d";
  (* With the value after a reset learned too, a linear head over the
     item answers A + B b^k. *)
  let free_item b =
    fst
      (Linear.least_squares
         ~rows:(List.map (fun (k, _, _) -> [| 1.0; b ** float_of_int k |]) by_floats)
         ~weights:(List.map (fun (_, mass, _) -> mass) by_floats)
         ~targets:(List.map (fun (_, _, exact) -> exact) by_floats))
  in
  let free_d = free_item (Linear.minimise free_item ~lo:0.01 ~hi:0.9) in
  check_float "one linear item, value after a reset learned too: D" free_d
    "float_reset.item.free.d";
  require "learning that value lowers D by less than 0.000001"
    (0.0 <= best_d -. free_d && best_d -. free_d < 1e-6);

  (* A chain of n predictions is exact when p[k+n] is a fixed affine
     function of p[k] .. p[k+n-1], which holds when the rows
     (1, p[k], .., p[k+n]) span fewer than n + 2 dimensions. *)
  let chain_exact n =
    let rows =
      Array.init 40 (fun k ->
          Array.init (n + 2) (fun j -> if j = 0 then Q.one else p (k + j - 1)))
    in
    Rational.rank rows < n + 2
  in
  require "three chained predictions are not exact" (not (chain_exact 3));
  require "four chained predictions are exact" (chain_exact 4)

let () =
  one_update ();
  filter_uses_observations ();
  least_squares ();
  flip ();
  float_reset ();
  match !failures with
  | [] -> print_endline "\nall documented values reproduced"
  | failed ->
      Printf.printf "\n%d mismatch(es): %s\n" (List.length failed)
        (String.concat "; " (List.rev failed));
      exit 1
