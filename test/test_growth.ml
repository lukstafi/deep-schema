(* Hand computations and implementation identities only. *)
open Deep_schema
open Check
module S = Workshop_stream
module H = Workshop_heads
module R = Growth

let close a b = abs_float (a -. b) < 1e-12

let filter drawers group =
  let w = Workshop.make ~drawers ~group () in
  let tracker = S.tracker w and exact = ref (Workshop.prior w) in
  let sampler = ref true in
  Array.iter
    (fun (p : Workshop.part) ->
      for s = 0 to p.world.n_states - 1 do
        for a = 0 to Workshop.elsewhere p do
          let row = List.map (fun (s, o, q) -> ((s, o), q)) (p.world.kernel s a) in
          Array.iteri
            (fun i value ->
              if value <> World.choose row (Z.of_int i) then sampler := false)
            (S.table p s a)
        done
      done)
    w.parts;
  require "integer sampler" !sampler;
  let same = ref true in
  String.iter
    (fun c ->
      let pair = Char.code c in
      let action = pair / 2 and obs = pair mod 2 in
      Array.iteri
        (fun i p -> if not (close p (S.answer tracker i)) then same := false)
        (Workshop.answers w !exact);
      S.advance tracker ~action ~obs;
      exact := Workshop.update w !exact ~action ~obs)
    (S.generate w 7 45);
  require "filter parity" !same;
  require "one supplied host per cause" (List.length (S.hosts w) = Workshop.causes w)

let heads () =
  let h = H.create 2 1 Visits in
  let x = [| 1.; 2. |] in
  h.rows.(1).theta.(1) <- 0.1;
  h.magnitude.(0) <- 0.1;
  let dh = H.derivative h.rows.(1) (-0.3) in
  H.learn h ~time:1000 ~action:1 ~obs:1 ~x ~prune:true;
  let change = 0.1 /. 1.001 *. 0.3 /. 5. in
  require "visit clock"
    (close h.rows.(1).theta.(0) (0.5 +. change) && h.rows.(0).theta.(0) = 0.5);
  require "old gradient" (close dh.(0) (-0.03));
  require "cached contributions" (close h.magnitude.(0) (0.1 +. (2. *. change)));
  H.reset h 0;
  require "reset column"
    (h.rows.(1).theta.(1) = 0. && h.rows.(1).w.(1) = 0. && h.magnitude.(0) = 0.)

(* A label with an error of one, after 3,000 visits and a restart. *)
let restarts () =
  let train restart each =
    let h = H.create ~each 2 2 Visits in
    Array.fill h.visits 0 2 3000;
    restart h;
    let x = [| 1.; 1.; 1. |] in
    let label action =
      h.rows.(action).theta.(0) <- 0.;
      H.learn h ~time:9000 ~action ~obs:1 ~x ~prune:false
    in
    List.iter label [ 0; 1 ];
    Array.map (fun (row : Gq.t) -> row.theta) h.rows
  in
  let old = 0.1 /. 4.001 /. 3. and fresh = 0.1 /. 1.001 /. 3. in
  let same expected found = Array.for_all2 (Array.for_all2 close) expected found in
  let all v = Array.make 3 v in
  require "no restart" (same [| all old; all old |] (train ignore false));
  require "a clock for each weight that never starts again"
    (same [| all old; all old |] (train ignore true));
  require "every head starts again"
    (same [| all fresh; all fresh |] (train H.restart false));
  require "one head starts again"
    (same [| all old; all fresh |] (train (fun h -> H.restart_head h 1) false));
  let input = [| fresh; old; fresh |] in
  require "one input starts again with the bias"
    (same [| input; input |] (train (fun h -> H.restart_input h 1) true));
  (* An input's clock that started at a count since taken back to zero would run negative. *)
  let after restart h =
    H.restart_input h 1;
    restart h
  in
  require "every head and its weights start again"
    (same [| all fresh; all fresh |] (train (after H.restart) true));
  require "one head and its weights start again"
    (same [| input; all fresh |] (train (after (fun h -> H.restart_head h 1)) true))

let centred () =
  let learn h ?(action = 0) obs x =
    H.learn h ~time:1 ~action ~obs ~x:(Array.append [| 1. |] x) ~prune:false
  in
  let theta (h : H.heads) a = h.rows.(a).theta in
  let same expected found = Array.for_all2 close expected found in
  (* The first pull is the mean itself, so only the bias learns, and by the whole step. The
     second is 1/2 away from the mean 5/2, at a squared length of 5/4. *)
  let h = H.create ~centred:true 2 1 Visits in
  learn h 1 [| 2. |];
  let bias = 0.5 +. (0.1 /. 1.001 *. 0.5) in
  require "a first input is its own mean" (same [| bias; 0. |] (theta h 0));
  learn h 0 [| 3. |];
  let move = -.(0.1 /. 1.002 /. 1.25 *. bias) in
  require "a step on the input less its mean"
    (same [| bias -. (0.25 *. move); 0.5 *. move |] (theta h 0));
  (* The other head reads the same mean, now 8/3, and has a step of its own. Its input is
     1/3 away, and the squared length is 10/9. *)
  learn h ~action:1 1 [| 3. |];
  let move = 0.1 /. 1.001 *. 0.9 *. 0.5 in
  require "one mean for all heads"
    (same [| 0.5 +. (move /. 9.); move /. 3. |] (theta h 1));
  let train shift =
    let h = H.create ~centred:true 2 2 Visits and rng = Random.State.make [| 5 |] in
    let answer x = Array.map (fun row -> Gq.answer row x) h.rows in
    List.init 300 (fun _ ->
        let a = Random.State.float rng 1. and b = Random.State.float rng 1. in
        let x = [| a +. shift; b -. (2. *. shift) |] in
        learn h ~action:(Random.State.int rng 2) (Random.State.int rng 2) x;
        answer (Array.append [| 1. |] x))
  in
  require "a constant added to an input changes no answer"
    (List.for_all2 (Array.for_all2 close) (train 0.) (train 3.));
  require "a clock for each weight is refused"
    (match H.create ~each:true ~centred:true 2 1 Visits with
    | exception Invalid_argument _ -> true
    | _ -> false);
  (* The items at 0 and 1 watch, so they say nothing. The look of the one at 2 removes the
     first. The next item comes to a new place and has a mean of its own. *)
  let fit = Recovery.(Squares (0., limit "value")) in
  let update = R.Lines { fit; rule = Recovery.rule "evidence:3:A/2"; look = 60 } in
  let t =
    R.create_with_history ~update ~copies:First Standard ~actions:6 ~cap:4 ~clock:Pair
      ~initial:0.1 ~rule:Residual ~parallel:true ~seed:0
  and h = H.create ~centred:true 6 4 Visits in
  learn h 1 [| 0.; 0.; 0.; 0. |];
  R.decide t h 1000 [ (0, 0.5); (1, 0.5) ];
  learn h 0 [| 0.5; 0.5; 0.; 0. |];
  R.decide t h 1200 [ (2, 0.5) ];
  List.iter
    (fun (obs, v) -> learn h obs [| 0.5; 0.5; v; 0. |])
    [ (1, 0.2); (0, 0.6); (1, 1.) ];
  let w = Array.copy (theta h 0) in
  require "an input that never moves gets no weight" (w.(1) = 0. && w.(2) = 0.);
  require "a mean starts with its item" (same [| 0.5; 0.5; 0.6; 0. |] h.mean);
  let mask = Array.init 6 (fun a -> a = 0 || a = 2) in
  t.rows.(2).stage <- Learning (Recovery.create fit 2 mask);
  t.rows.(2).looked <- Some 1500;
  R.yield t h 1500;
  require "the means move up with their inputs"
    (Array.map (fun (r : R.item) -> r.host) t.rows = [| 1; 2 |]
    && same [| w.(0); 0.; w.(3); 0.; 0. |] (theta h 0)
    && same [| 0.5; 0.6; 0.; 0. |] h.mean
    && Array.sub h.seen 0 2 = [| 4; 3 |]);
  R.decide t h 2000 [ (3, 0.5) ];
  learn h 1 [| 0.5; 0.9; 0.5; 0. |];
  require "an item in a new place starts its own mean"
    (same [| 0.5; 0.675; 0.5; 0. |] h.mean)

(* An input goes after its mean has settled away from one half. The heads must go on like
   heads that keep it, at one half and with its mean there: such an input says nothing. *)
let centred_removal () =
  let rng = Random.State.make [| 7 |] in
  let trained () =
    let h = H.create ~centred:true 2 3 Visits and rng = Random.State.make [| 9 |] in
    for _ = 1 to 400 do
      let u () = Random.State.float rng 1. in
      let a = u () and b = u () and c = u () in
      let obs = if u () < (0.2 *. a) +. (0.7 *. b *. b) then 1 else 0 in
      H.learn h ~time:1 ~action:(Random.State.int rng 2) ~obs
        ~x:[| 1.; a; b *. b; c |]
        ~prune:false
    done;
    h
  in
  let gone = trained () and frozen = trained () in
  let mean = Array.copy gone.mean in
  require "a mean away from one half and a weight to move"
    (mean.(1) < 0.4 && Array.for_all (fun (r : Gq.t) -> r.theta.(2) > 0.05) gone.rows);
  H.drop gone 1 ~value:R.neutral;
  frozen.mean.(1) <- 0.5;
  require "the other means go on"
    (gone.mean = [| mean.(0); mean.(2); 0. |] && gone.seen = [| 400; 400; 0 |]);
  let agree = ref true in
  for _ = 1 to 300 do
    let a = Random.State.float rng 1. and c = Random.State.float rng 1. in
    let short = [| 1.; a; c; 0. |] and long = [| 1.; a; 0.5; c |] in
    Array.iteri
      (fun i row ->
        let kept = frozen.rows.(i) in
        if
          not
            (close (Gq.answer row short) (Gq.answer kept long)
            && close (Gq.dot row.w short) (Gq.dot kept.w long))
        then agree := false)
      gone.rows;
    let action = Random.State.int rng 2 and obs = Random.State.int rng 2 in
    H.learn gone ~time:1 ~action ~obs ~x:short ~prune:false;
    H.learn frozen ~time:1 ~action ~obs ~x:long ~prune:false
  done;
  require "centred heads go on as if the input stayed at one half" !agree;
  let weights = Array.map (fun (r : Gq.t) -> Array.copy r.theta) gone.rows in
  H.restart_means gone;
  require "new means move no weight"
    (Array.map (fun (r : Gq.t) -> r.theta) gone.rows = weights);
  H.learn gone ~time:1 ~action:0 ~obs:1 ~x:[| 1.; 0.9; 0.1; 0. |] ~prune:false;
  require "new means start at the next input"
    (gone.mean = [| 0.9; 0.1; 0. |]
    && Array.sub gone.rows.(0).theta 1 3 = Array.sub weights.(0) 1 3)

let diagonal () =
  let r = R.item 2 0 and old = Items.graded ~host:0 ~actions:2 in
  let last = ref 0 in
  List.iteri
    (fun time pair ->
      R.advance r Visits ~initial:0.1 ~time ~pair ~last:!last;
      old.advance ~action:(pair / 2) ~obs:(pair mod 2);
      last := pair;
      require "diagonal prediction"
        (close r.value (old.value ()) && r.labels = old.updates ()))
    [ 1; 1; 2; 0; 2; 1; 2; 0; 3; 0 ];
  require "pair clock"
    (close (H.rate Pair ~initial:0.1 ~time:500 ~visits:19 ~pair:2) (0.1 /. 1.002));
  let probe = R.item 2 0 in
  R.advance probe Pair ~initial:0.4 ~time:0 ~pair:2 ~last:0;
  R.advance probe Pair ~initial:0.4 ~time:1 ~pair:1 ~last:2;
  require "item initial step" (close probe.models.(2).theta.(0) (0.5 +. (0.2 /. 1.001)));
  let w = Workshop.make ~drawers:16 () in
  let tracker = S.tracker w and r = R.item 32 0 in
  Array.iteri
    (fun pair (m : Gq.t) ->
      let a = pair / 2 in
      if fst w.routes.(a) = 0 then
        m.theta.(0) <- (if tracker.positive.(a) = (pair mod 2 = 1) then 0.01 else 0.99)
      else (
        m.theta.(0) <- 0.01;
        m.theta.(1) <- 0.98))
    r.models;
  List.iter
    (fun pair ->
      S.advance tracker ~action:(pair / 2) ~obs:(pair mod 2);
      R.advance r Visits ~initial:0.1 ~time:1 ~pair ~last:0;
      require "known recursion" (close r.value (S.answer tracker 0)))
    [ 3; 17; 21; 6; 35 ]

let setup rule parallel cap =
  ( R.create ~actions:4 ~cap ~clock:Visits ~initial:0.1 ~rule ~parallel ~seed:0,
    H.create 4 cap Visits )

let carry () =
  let t, h = setup Residual true 2 in
  let c = Option.get t.candidates.(3) in
  require "one bias" (c.head = [| 0.5 |]);
  c.fits <- 200;
  c.updates <- 200;
  c.filled <- 600;
  c.successes <- 100;
  c.ring.(0) <- (1, 1., 1.);
  R.decide t h 1000 [ (0, 0.9); (1, 0.8); (2, 0.6) ];
  let survivor = Option.get t.candidates.(3) in
  require "parallel reset"
    (survivor.head = [| 0.5; 0.; 0. |]
    && survivor.filled = 0 && survivor.fits = 200 && survivor.updates = 200
    && survivor.ring.(0) = (0, 0., 0.));
  require "parallel cap"
    (Array.length t.rows = 2
    && t.requests = [| 1; 1; 1; 0 |]
    && t.refused = [| 0; 0; 1; 0 |]);
  R.decide t h 2000 [ (2, 0.6); (3, 0.4) ];
  require "repeat refusals" (t.refused = [| 0; 0; 2; 1 |] && t.refusing = 2);
  let d =
    Discovery.create_with (Carry 128) ~policy:[| 0.5; 0.5 |] ~cap:1 ~threshold:0.1
  in
  let winner = List.hd d.candidates and old = List.nth d.candidates 1 in
  winner.filled <- 512;
  winner.successes <- 256;
  winner.ring.(0) <- (1, 1., 0.);
  old.filled <- 128;
  old.fits <- 256;
  old.head.(0) <- 0.4;
  let fresh = R.carry 1 old in
  Discovery.decide d 1000;
  require "carry parity" (fresh = List.hd d.candidates);
  let serial, h = setup Local false 1 in
  R.decide serial h 1000 [ (0, 1.); (1, 0.8) ];
  require "serial deferral" (serial.deferred = 1 && serial.refused.(1) = 0);
  R.count serial ~time:1 ~last:0 ~action:0 ~obs:1;
  R.count serial ~time:5 ~last:0 ~action:0 ~obs:1;
  R.count serial ~time:10 ~last:0 ~action:0 ~obs:1;
  require "local recency" (serial.counts.(0).recent.n = 1);
  let c = serial.counts.(1) in
  c.all.n <- 512;
  c.all.k <- 256;
  c.cells.(0).n <- 256;
  c.cells.(0).k <- 256;
  require "observation context" (not (Discovery.exhausted c ~refine:false))

(* The next label moves both fits by the bare step, since each error is one and each input
   a single one. *)
let moves name step (c : Discovery.candidate) =
  let unit n = Array.init n (fun i -> if i = 0 then 1. else 0.) in
  let head = c.head.(0) and u = c.u.(0) in
  Discovery.label c
    {
      ready = true;
      x = unit (Array.length c.head);
      psi = unit (Array.length c.u);
      y = 0.;
      r = 0.;
    }
    ~step:1 ~obs:1;
  require name (close (c.head.(0) -. head) step && close (c.u.(0) -. u) step)

(* Both copies of the rule must agree, on 3,000 fits and one admission. *)
let clocks () =
  let old = 0.1 /. 4.001 and fresh = 0.1 /. 1.001 in
  let age (c : Discovery.candidate) =
    c.fits <- 3000;
    c.updates <- 3000;
    c.matches <- 3000;
    c.filled <- 600;
    c.head.(0) <- 0.4;
    c.u.(0) <- 0.2
  in
  let kept (c : Discovery.candidate) =
    c.fits = 3000 && c.updates = 3000 && c.matches = 0 && c.filled = 0
    && c.head.(0) = 0.4
    && c.u.(0) = 0.2
  in
  List.iter
    (fun (name, fits, protocol, after) ->
      let grown () =
        let t =
          R.create_with_history ~fits Standard ~actions:4 ~cap:2 ~clock:Visits
            ~initial:0.1 ~rule:Residual ~parallel:true ~seed:0
        in
        Option.iter age t.candidates.(3);
        t
      in
      moves (name ^ " before an admission") old (Option.get (grown ()).candidates.(3));
      let t = grown () and h = H.create 4 2 Visits in
      R.decide t h 1000 [];
      moves (name ^ " at a check without one") old (Option.get t.candidates.(3));
      let t = grown () in
      R.decide t h 1000 [ (0, 0.9) ];
      let c = Option.get t.candidates.(3) in
      require (name ^ " keeps the rest") (kept c && c.head = [| 0.4; 0. |]);
      moves (name ^ " after an admission") after c;
      require (name ^ " counts every fit") (c.fits = 3001);
      let d =
        Discovery.create_with protocol ~policy:[| 0.5; 0.5 |] ~cap:1 ~threshold:0.1
      in
      let winner = List.hd d.candidates and other = List.nth d.candidates 1 in
      winner.filled <- 512;
      winner.successes <- 256;
      winner.ring.(0) <- (1, 1., 0.);
      age other;
      Discovery.decide d 1000;
      let c = List.hd d.candidates in
      require (name ^ " keeps the rest in E1") (c.path = other.path && kept c);
      moves (name ^ " after an admission in E1") after c)
    [
      ("the kept clock", R.Continue, Discovery.Carry 128, old);
      ("the restarted clock", Restart, Carry_restart 128, fresh);
    ]

let reach () =
  let run history age extra =
    let t =
      R.create_with_history history ~actions:128 ~cap:128 ~clock:Pair ~initial:0.1
        ~rule:Residual ~parallel:true ~seed:0
    in
    R.prime t ~action:3 ~obs:1;
    R.remember t ~action:3 ~obs:1;
    for _ = 1 to 31 do
      R.remember t ~action:2 ~obs:0
    done;
    let c = Option.get t.candidates.(3) in
    require "history weights" (Array.length c.u = 898 + extra);
    R.observe t ~time:32 ~last:4 ~pair:7 ~x:[| 1. |];
    (* On the first fit each update is proportional to that input. The
       previous outcome is one, so its update supplies the common factor. *)
    let scale = c.u.(0) in
    require "history age" (scale > 0. && close (c.u.(1) /. scale) age);
    require "frozen average" (close (c.u.(130 + 384 + 3) /. scale) (0.1 *. (0.9 ** 31.)));
    if extra > 0 && Array.length c.u = 898 + extra then
      let expected = ((63. /. 64.) ** 31.) /. 64. in
      require "rearming average"
        (close (c.u.(898 + 3) /. scale) expected
        && close (c.u.(898 + 128 + 7) /. scale) expected
        && c.u.(898 + 128 + 6) = 0.)
  in
  run Standard 1. 0;
  run Long_age 0.5 0;
  run Slow 1. 384;
  run Both 0.5 384

(* What the fits of a waiting candidate read in the experiments, for the handle 3 of 128. *)
let inputs () =
  let make ?(history = R.Long_age) ?(rule = R.Residual) test =
    R.create_with_history ~test history ~actions:128 ~cap:8 ~clock:Pair ~initial:0.1 ~rule
      ~parallel:true ~seed:0
  in
  let rate = 0.1 /. 1.001 in
  let run name test size last more norm =
    let t = make test in
    R.prime t ~action:3 ~obs:1;
    R.remember t ~action:3 ~obs:1;
    for _ = 1 to 31 do
      R.remember t ~action:(last / 2) ~obs:0
    done;
    let c = Option.get t.candidates.(3) in
    require (name ^ " size") (Array.length c.u = size && R.test_inputs t = size);
    R.observe t ~time:32 ~last ~pair:7 ~x:[| 1. |];
    (* The first error is a half and moves each weight by its input. The other inputs are
       the last outcome, 1, and the age, a half. *)
    let sparse = Array.sub c.u 2 (size - 2 - List.length more) in
    let read = Array.fold_left (fun sum v -> sum +. (v *. v)) 0. sparse in
    let step = c.u.(0) in
    let seen = 1. +. 0.25 +. norm +. (read /. (step *. step)) in
    require (name ^ " age") (close (c.u.(1) /. step) 0.5);
    require (name ^ " further")
      (List.for_all2
         (fun v u -> close (u /. step) v)
         more
         (Array.to_list (Array.sub c.u (size - List.length more) (List.length more))));
    require (name ^ " step") (close step (rate *. 0.5 /. Float.max 1. seen));
    require (name ^ " pulls") (read > 0. = (size > 100));
    (* A candidate made after a removal reads the same. *)
    let h = H.create 128 8 Visits in
    R.decide t h 1000 [ (3, 0.5) ];
    R.remove t h 2000 0 None;
    require (name ^ " made again") (Array.length (Option.get t.candidates.(3)).u = size);
    t
  in
  let left = 4 and right = 10 in
  ignore (run "whole" Whole 898 left [] 0.);
  ignore (run "constant" Constant 899 left [ 1. ] 1.);
  ignore (run "sign, left" Sign 899 left [ 1. ] 1.);
  ignore (run "sign, right" Sign 899 right [ -1. ] 1.);
  ignore (run "own" Own 2 left [] 0.);
  ignore (run "own and constant" Own_constant 3 left [ 1. ] 1.);
  (* Two labels with the same error after pulls on both sides: a constant adds them up and a
     sign takes them off each other. *)
  let twice test =
    let t = make test in
    let c = Option.get t.candidates.(3) in
    let label last =
      c.head.(0) <- 0.5;
      R.observe t ~time:640 ~last ~pair:7 ~x:[| 1. |];
      c.last <- -1;
      c.outcome <- 0
    in
    label 4;
    let first = c.u.(898) in
    label 10;
    (first, c.u.(898))
  in
  let first, both = twice Constant in
  require "a constant adds up" (first > 0. && both > 1.4 *. first);
  let first, both = twice Sign in
  require "a sign cancels" (first > 0. && Float.abs both < 0.6 *. first);
  (* Each block counts by the mean of its weights. *)
  let offset test more =
    let t = make test in
    let c = Option.get t.candidates.(3) in
    let fill from n v = Array.fill c.u from n v in
    c.u.(0) <- 100.;
    c.u.(1) <- 200.;
    if Array.length c.u > 100 then (
      fill 2 128 1.;
      fill 130 128 2.;
      fill 258 128 0.;
      fill 386 128 8.;
      fill 514 128 8.;
      fill 642 256 16.);
    if more then c.u.(Array.length c.u - 1) <- 32.;
    R.offset t c
  in
  require "offset of the blocks" (offset Whole false = 31.);
  require "offset with a constant" (offset Constant true = 63.);
  require "a sign is no offset" (offset Sign true = 31.);
  require "no offset without pulls" (offset Own false = 0.);
  require "offset of a constant alone" (offset Own_constant true = 32.);
  List.iter
    (fun (name, make) ->
      require name
        (match make () with exception Invalid_argument _ -> true | _ -> false))
    [
      ("other inputs with slow averages", fun () -> make ~history:Slow R.Constant);
      ("other inputs with both histories", fun () -> make ~history:Both R.Own);
      ("other inputs without a test", fun () -> make ~rule:Delayed R.Sign);
    ]

let first_pull () =
  let t, _ = setup Residual true 2 in
  R.prime t ~action:0 ~obs:1;
  let c = Option.get t.candidates.(0) in
  require "initial history" (c.last = 0 && c.outcome = 1 && c.updates = 0 && c.filled = 0);
  let t, _ = setup Local false 2 in
  R.prime t ~action:0 ~obs:1;
  R.count t ~time:1 ~last:1 ~action:0 ~obs:0;
  require "initial recency" (t.counts.(0).recent.n = 1 && t.counts.(0).all.n = 1);
  let t, _ = setup Local false 2 in
  Array.iteri
    (fun i (c : Discovery.counts) ->
      c.all.n <- 1000;
      c.all.k <- 500 + (100 * i);
      c.recent.n <- 10;
      c.recent.k <- 7 + i)
    t.counts;
  require "exact tie" (List.map fst (R.proposals t) = [ 0; 1; 2; 3 ])

let prune () =
  let t, h = setup Prune true 2 in
  R.decide t h 1000 [ (0, 1.); (1, 0.5) ];
  Array.iter
    (fun (r : R.item) ->
      r.age <- 1;
      r.labels <- 512)
    t.rows;
  (* Equal inputs and opposite errors give opposite readout weights.
     Each absolute weight for the first item is 0.05 / (1.001 × 2.0625). *)
  let x = [| 1.; 1.; 0.25 |] in
  H.learn h ~time:1 ~action:0 ~obs:1 ~x ~prune:true;
  H.learn h ~time:2 ~action:1 ~obs:0 ~x ~prune:true;
  t.rows.(0).value <- -0.5;
  Array.iteri (fun i r -> R.contribute r h.magnitude.(i)) t.rows;
  require "absolute contribution"
    (close (R.utility 4 t.rows.(0)) (0.05 /. 1.001 /. 2.0625 /. 4.));
  R.decide t h 2000 [ (2, 1.) ];
  require "signed cancellation"
    (t.rows.(0).host = 0 && t.rows.(1).host = 2 && t.rows.(1).born = 2000);
  t.rows.(1).age <- 1000;
  t.rows.(1).labels <- 8;
  t.rows.(0).labels <- 511;
  R.decide t h 3000 [ (3, 1.) ];
  require "minimum age" (t.rows.(1).host = 2 && t.refused.(3) = 1);
  let c = t.counts.(1) in
  c.all.n <- 512;
  c.all.k <- 256;
  let serial = { t with parallel = false } in
  require "evicted host returns" (List.map fst (R.proposals serial) = [ 1 ])

(* An item with the least-squares update, against the same steps taken by hand with
   Recovery. Whatever the stream, both must agree to the last digit. *)
let lines () =
  let actions = 32 and look = 60 and born = 1000 and host = 3 in
  let rule = Recovery.rule "evidence:3:A/8" in
  let fit = Recovery.(Squares (0., limit "value")) in
  let stream = S.generate (Workshop.make ~drawers:16 ()) 7 6001 in
  let pair i = Char.code stream.[i] in
  let grow hosts =
    let t =
      R.create_with_history
        ~update:(Lines { fit; rule; look })
        Standard ~actions ~cap:4 ~clock:Pair ~initial:0.1 ~rule:Delayed ~parallel:true
        ~seed:0
    in
    let h = H.create actions 4 Visits in
    R.prime t ~action:(pair 0 / 2) ~obs:(pair 0 mod 2);
    let step time =
      R.observe t ~time ~last:(pair (time - 1)) ~pair:(pair time) ~x:[||];
      List.iter (fun (a, at) -> if at = time then R.supply t h time [ a ]) hosts
    in
    (t, step)
  in
  let t, step = grow [ (host, born); (host + 1, 0); (host + 2, 5900) ] in
  R.supply t (H.create actions 4 Visits) 0 [ host + 1 ];
  Array.iter
    (fun r -> R.advance r Pair ~initial:0.1 ~time:0 ~pair:(2 * (host + 1)) ~last:0)
    t.rows;
  require "the unscored pull is no label" (t.rows.(0).labels = 0);
  let first = pair 0 / 2 in
  require "the unscored pull is history"
    (t.recent.times.(first) = 0 && t.recent.pairs.(first) = pair 0);
  let evidence = Recovery.evidence actions and recent = Recovery.history actions in
  Recovery.remember recent 0 (pair 0);
  let hand = ref None and looked = ref None and seen = ref 0 and trained = ref 0 in
  let same = ref true and silent = ref true in
  for time = 1 to 6000 do
    step time;
    let p = pair time in
    if time > born then (
      let own = p / 2 = host in
      if own then incr seen;
      (match !hand with
      | Some m ->
          if own then incr trained;
          Recovery.advance m ~last:(pair (time - 1)) ~pair:p Observed
      | None ->
          if own then Recovery.observe ~window:4 evidence recent time (p mod 2);
          if !seen = look then (
            let mask = Array.init actions (Recovery.relevant rule evidence) in
            let m = Recovery.create fit host mask in
            Recovery.advance m ~last:(-1) ~pair:p Observed;
            looked := Some time;
            hand := Some m));
      let item = t.rows.(1) in
      match !hand with
      | None -> if item.value <> 0.5 || item.looked <> None then silent := false
      | Some m -> if item.value <> m.value then same := false);
    Recovery.remember recent time p
  done;
  let item = t.rows.(1) and hand = Option.get !hand in
  require "one half while watching" !silent;
  require "one look, at its own label" (item.looked = !looked && item.labels = !seen);
  require "the same recursion as Recovery" (!same && hand.pooled.used > 0);
  (match item.stage with
  | Learning m ->
      let mask (m : Recovery.t) =
        Array.map (fun (c : Supplied.cell) -> c.touch) m.by_pair
      in
      let own = mask m in
      require "the grouping of that look"
        (own = mask hand && Array.mem true own && Array.mem false own);
      require "every later label trains"
        (List.fold_left (fun n (c : Supplied.cell) -> n + c.used) 0 m.cells = !trained);
      let cells = List.length m.cells in
      require "learned weights" (R.weights item = (2 * cells, (2 * cells) + 1))
  | _ -> require "learning" false);
  let late = t.rows.(2) in
  require "out of labels before its look"
    (late.born = 5900 && late.looked = None && late.value = 0.5 && late.labels < look
    && R.weights late = (0, (4 * actions) + 2));
  let updates =
    Array.fold_left
      (fun n (r : R.item) ->
        match r.stage with Learning _ -> n + r.labels - look | _ -> n)
      0 t.rows
  in
  require "watching is no update" (t.labels = updates)

(* Items at handles 0 to 3 of six, still watching. A look is made by hand from the pulls it
   chose, which is all that the rule reads of it. *)
let copies () =
  let fit = Recovery.(Squares (0., limit "value")) in
  let update = R.Lines { fit; rule = Recovery.rule "evidence:3:A/2"; look = 60 } in
  let grown ?(hosts = [ 0; 1; 2; 3 ]) copies =
    let t =
      R.create_with_history ~update ~fits:Restart ~copies Standard ~actions:6 ~cap:4
        ~clock:Pair ~initial:0.1 ~rule:Residual ~parallel:true ~seed:0
    and h = H.create 6 4 Visits in
    Recovery.remember t.recent 700 3;
    R.decide t h 1000 (List.map (fun a -> (a, 0.5)) hosts);
    Array.iteri
      (fun a (row : Gq.t) ->
        Array.iteri (fun i _ -> row.theta.(i) <- float ((7 * a) + (i * i))) row.theta)
      h.rows;
    Array.iter
      (Option.iter (fun (c : Discovery.candidate) ->
           Array.iteri (fun i _ -> c.head.(i) <- float (3 + (i * i))) c.head;
           c.filled <- 77))
      t.candidates;
    (t, h)
  in
  let hosts (t : R.t) = Array.to_list (Array.map (fun (r : R.item) -> r.host) t.rows) in
  let look (t : R.t) h at host chosen =
    let r = List.find (fun (r : R.item) -> r.host = host) (Array.to_list t.rows) in
    let mask = Array.init 6 (fun a -> List.mem a chosen) in
    r.stage <- Learning (Recovery.create fit host mask);
    r.looked <- Some at;
    R.yield t h at
  in
  let gone (t : R.t) =
    List.rev_map
      (fun (r : R.removal) -> (r.at, r.host, Option.value r.by ~default:(-1)))
      t.removals
  in
  (* What a head and a waiting candidate answer, by the items there are. *)
  let answers (t : R.t) (h : H.heads) value =
    let x = Array.append [| 1. |] (Array.map (fun (r : R.item) -> value r.host) t.rows) in
    let read w = Gq.dot x w in
    ( Array.map (fun (row : Gq.t) -> read row.theta) h.rows,
      read (Option.get t.candidates.(5)).head )
  in
  let value = function 0 -> 0.5 | 1 -> 0.5 | 2 -> 0.3 | 3 -> 0.9 | _ -> nan in
  let t, h = grown Keep in
  look t h 1500 0 [ 0; 1 ];
  R.decide t h 2000 [ (1, 0.5) ];
  require "nothing goes by default"
    (hosts t = [ 0; 1; 2; 3 ] && t.removals = [] && t.requests.(1) = 2);
  let t, h = grown First in
  let before = answers t h value in
  look t h 1500 2 [ 0; 1; 2 ];
  require "the speaker's look removes what watches at its pulls"
    (hosts t = [ 2; 3 ] && gone t = [ (1500, 1, 2); (1500, 0, 2) ]);
  let same (a, b) (c, d) = Array.for_all2 close a c && close b d in
  require "no answer changes" (same before (answers t h value));
  require "the later items keep their weights"
    (Array.sub h.rows.(1).theta 1 4 = [| 16.; 23.; 0.; 0. |]
    && Array.sub (Option.get t.candidates.(5)).head 1 2 = [| 12.; 19. |]);
  require "waiting candidates keep their evidence"
    ((Option.get t.candidates.(5)).filled = 77);
  require "a new test from the last pull"
    (match t.candidates.(1) with
    | None -> false
    | Some c ->
        c.head = [| 0.5; 0.; 0. |]
        && c.filled = 0 && c.fits = 0 && c.last = 700 && c.outcome = 1
        && c.protocol = Carry_restart 128);
  R.decide t h 2000 [ (1, 0.5); (4, 0.4) ];
  require "a handle that is spoken for asks for nothing"
    (hosts t = [ 2; 3; 4 ] && t.requests.(1) = 1 && t.silenced = [| 0; 1; 0; 0; 0; 0 |]);
  look t h 2500 3 [ 2; 3 ];
  require "an item that has looked stays" (hosts t = [ 2; 3; 4 ]);
  t.rows <- [| t.rows.(1); t.rows.(2) |];
  R.decide t h 3000 [ (1, 0.5) ];
  require "nobody speaks for it any more" (hosts t = [ 3; 4; 1 ]);
  let t, h = grown Both in
  let before = answers t h value in
  look t h 1500 2 [ 0; 1; 2 ];
  require "the copy waits for its own look" (hosts t = [ 0; 1; 2; 3 ]);
  look t h 1600 0 [ 0; 5 ];
  look t h 1700 3 [ 1; 2; 3 ];
  require "one side is not enough" (hosts t = [ 0; 1; 2; 3 ]);
  look t h 1800 1 [ 0; 1; 2 ];
  require "both chose the other's handle"
    (hosts t = [ 0; 2; 3 ] && gone t = [ (1800, 1, 2) ] && same before (answers t h value));
  let t, h = grown ~hosts:[ 0; 1 ] Both in
  look t h 1500 0 [ 0; 1; 2 ];
  R.decide t h 2000 [ (2, 0.5); (3, 0.4) ];
  require "one choice silences a handle" (hosts t = [ 0; 1; 3 ]);
  List.iter
    (fun (name, rule, update) ->
      require name
        (match
           R.create_with_history ~update ~copies:First Standard ~actions:4 ~cap:2
             ~clock:Pair ~initial:0.1 ~rule ~parallel:true ~seed:0
         with
        | exception Invalid_argument _ -> true
        | _ -> false))
    [ ("no test to give back", R.Delayed, update); ("no look to read", Residual, Pairs) ]

(* Waiting handles that keep their evidence. Of six handles, the first few get items. A look
   is made by hand from the pulls it chose, or a handle has made it while it waited. *)
let kept () =
  let fit = Recovery.(Squares (0., limit "value")) in
  let rule = Recovery.rule "evidence:3:A/2" in
  let update = R.Lines { fit; rule; look = 60 } in
  let make ?(actions = 6) ?(fits = R.Restart) ?(waiting = R.Blind) copies =
    ( R.create_with_history ~update ~fits ~copies ~chosen:true ~waiting Standard ~actions
        ~cap:4 ~clock:Pair ~initial:0.1 ~rule:Residual ~parallel:true ~seed:0,
      H.create actions 4 Visits )
  in
  let candidate (t : R.t) a = Option.get t.candidates.(a) in
  (* A window that has gone round once and passes: half its labels succeed, and the second
     fit explains three quarters of the error. *)
  let fill (c : Discovery.candidate) =
    Array.iteri
      (fun i _ -> c.ring.(i) <- (i mod 2, float (i + 1), float (i + 1) /. 4.))
      c.ring;
    c.filled <- 600;
    c.successes <- 256;
    c.updates <- 3000;
    c.fits <- 3000;
    c.matches <- 3000
  in
  let fill_all (t : R.t) = Array.iter (Option.iter fill) t.candidates in
  let hosts (t : R.t) = Array.to_list (Array.map (fun (r : R.item) -> r.host) t.rows) in
  let mask chosen = Array.init 6 (fun a -> List.mem a chosen) in
  let look (t : R.t) h at host chosen =
    let r = List.find (fun (r : R.item) -> r.host = host) (Array.to_list t.rows) in
    r.stage <- Learning (Recovery.create fit host (mask chosen));
    r.looked <- Some at;
    R.yield t h at
  in
  let is_kept (c : Discovery.candidate) =
    c.filled = 600 && c.successes = 256
    && Array.for_all Fun.id
         (Array.mapi
            (fun i v -> v = (i mod 2, float (i + 1), float (i + 1) /. 4.))
            c.ring)
    && Discovery.share c = 0.75
  in
  let is_empty (c : Discovery.candidate) =
    c.filled = 0 && c.successes = 0 && Array.for_all (( = ) (0, 0., 0.)) c.ring
  in
  let old = 0.1 /. 4.001 and fresh = 0.1 /. 1.001 in
  let explained (c : Discovery.candidate) obs =
    let d = float obs -. 0.5 in
    Discovery.label c
      {
        ready = true;
        x = Array.make (Array.length c.head) 0.;
        psi = Array.make (Array.length c.u) 0.;
        y = 0.5;
        r = d;
      }
      ~step:1 ~obs
  in
  let qualifies = Discovery.qualifies Items.reference in
  let t, h = make Keep in
  fill_all t;
  (* Weights that no fit starts with. *)
  let c = candidate t 4 in
  c.head.(0) <- 0.4;
  Array.iteri (fun i _ -> c.u.(i) <- 0.2 +. float i) c.u;
  let u = Array.copy c.u in
  R.decide t h 1000 [ (0, 0.9); (1, 0.8) ];
  require "an admission leaves the evidence of the others"
    (hosts t = [ 0; 1 ] && List.for_all (fun a -> is_kept (candidate t a)) [ 2; 3; 4; 5 ]);
  require "and the weights of both fits, with zeros for the new items"
    ((candidate t 4).head = [| 0.4; 0.; 0. |] && (candidate t 4).u = u);
  moves "and starts their step again" fresh (candidate t 4);
  List.iter
    (fun (name, copies) ->
      let t, h = make copies in
      R.decide t h 1000 [ (0, 0.9) ];
      fill_all t;
      R.yield t h 1400;
      require (name ^ ": no look, nothing emptied") (is_kept (candidate t 3));
      look t h 1500 0 [ 0; 3 ];
      let chosen = candidate t 3 and other = candidate t 4 in
      require (name ^ ": a look empties what it chose") (is_empty chosen);
      require (name ^ ": and spares the rest") (is_kept other);
      moves (name ^ ": the step of the chosen handle starts again") fresh chosen;
      moves (name ^ ": the step of another goes on") old other)
    [ ("copies kept", R.Keep); ("copies removed", First) ];
  let t, h = make Keep in
  R.decide t h 1000 [ (0, 0.9) ];
  fill_all t;
  look t h 1500 0 [ 0; 3 ];
  for i = 1 to 511 do
    explained (candidate t 3) (i mod 2)
  done;
  let early = qualifies (candidate t 3) in
  explained (candidate t 3) 0;
  require "a chosen handle needs a whole new window"
    ((not early) && qualifies (candidate t 3) && (candidate t 3).successes = 256);
  let t, h = make Keep in
  R.decide t h 1000 [ (0, 0.9) ];
  List.iter (fun a -> fill (candidate t a)) [ 3; 4 ];
  look t h 2000 0 [ 0; 3 ];
  R.decide t h 2000 (R.proposals t);
  require "a look at a check comes before the ranking" (hosts t = [ 0; 4 ]);
  let chose (t : R.t) a chosen = t.prospects.(a) <- Chose (mask chosen) in
  List.iter
    (fun (name, copies, silenced) ->
      let t, h = make ~waiting:Once copies in
      fill_all t;
      chose t 0 [ 0; 3; 5 ];
      chose t 1 [ 1 ];
      chose t 3 [ 0; 3; 5 ];
      R.decide t h 1000 [ (0, 0.9); (3, 0.8); (1, 0.7) ];
      require
        (name ^ ": one item for two siblings at a check, and one for a stranger")
        (hosts t = [ 0; 1 ]);
      require
        (name ^ ": the sibling held back is no request")
        (t.requests = [| 1; 1; 0; 0; 0; 0 |] && t.silenced.(3) = silenced);
      require
        (name ^ ": an item that comes with its look empties what it chose")
        (is_empty (candidate t 3) && is_empty (candidate t 5) && is_kept (candidate t 4));
      R.decide t h 2000 [ (3, 0.8) ];
      require
        (name ^ ": later the sibling asks if copies may stay")
        (hosts t = if copies = Keep then [ 0; 1; 3 ] else [ 0; 1 ]))
    [ ("copies kept", R.Keep, 0); ("copies removed", First, 1) ];
  (* The clock of a step for each window, at the labels on both sides of its end. *)
  let t, h = make ~waiting:Once ~fits:Window Keep in
  let c = candidate t 2 in
  c.updates <- 3000;
  c.fits <- 3000;
  c.matches <- 511;
  moves "the clock of a window ends at its last label" (0.1 /. 1.512) c;
  moves "and starts again at the next" fresh c;
  c.matches <- 300;
  chose t 0 [ 0 ];
  R.decide t h 1000 [ (0, 0.9) ];
  let c = candidate t 2 in
  moves "an admission starts it too" fresh c;
  require "from its first label" (c.matches = 1);
  (* On a stream, beside an item that watches the same labels. *)
  let actions = 32 and host = 3 in
  let stream = S.generate (Workshop.make ~drawers:16 ()) 7 6001 in
  let pair i = Char.code stream.[i] in
  let t, h = make ~actions ~waiting:Once First in
  let watcher =
    R.create_with_history ~update Standard ~actions ~cap:4 ~clock:Pair ~initial:0.1
      ~rule:Delayed ~parallel:true ~seed:0
  in
  R.supply watcher h 0 [ host ];
  List.iter (fun t -> R.prime t ~action:(pair 0 / 2) ~obs:(pair 0 mod 2)) [ t; watcher ];
  require "the counters of every watch"
    (R.waiting_counters t = actions * ((4 * actions) + 2));
  let seen = Array.make actions 0 and right = ref true in
  let x = [| 1.; 0.; 0.; 0.; 0. |] in
  let asks a = List.mem_assoc a (R.proposals t) in
  let admitted = ref None and hand = ref None and same = ref true in
  require "a handle that still watches gets no item"
    (match R.decide t h 0 [ (host, 0.5) ] with
    | exception Invalid_argument _ -> true
    | _ -> false);
  Array.fill t.requests 0 actions 0;
  for time = 1 to 6000 do
    let p = pair time and last = pair (time - 1) in
    let a = p / 2 in
    Array.iteri (fun i (r : R.item) -> x.(i + 1) <- r.value) t.rows;
    R.observe t ~time ~last ~pair:p ~x;
    R.observe watcher ~time ~last ~pair:p ~x;
    seen.(a) <- seen.(a) + 1;
    if !admitted = None then (
      Option.iter fill t.candidates.(a);
      if asks a <> (seen.(a) >= 60) then right := false);
    Option.iter (fun m -> Recovery.advance m ~last ~pair:p Observed) !hand;
    Option.iter
      (fun (m : Recovery.t) -> if t.rows.(0).value <> m.value then same := false)
      !hand;
    (* The next pull is the item's own, so its first label comes at once. *)
    if !admitted = None && time > 3000 && pair (time + 1) / 2 = host then (
      R.decide t h time [ (host, 0.5) ];
      admitted := Some time;
      let own = match t.prospects.(host) with Chose m -> m | _ -> [||] in
      let m = Recovery.create fit host own in
      m.previous <- 0.5;
      hand := Some m)
  done;
  require "a handle asks from its last watched label on" !right;
  (match (t.rows.(0).stage, watcher.rows.(0).stage) with
  | Learning m, Learning w ->
      let choice m = List.init actions (R.selected m) in
      require "the choice of an item that watched the same labels"
        (choice m = choice w && List.mem true (choice m) && List.mem false (choice m))
  | _ -> require "both have looked" false);
  require "it has looked when it comes" (t.rows.(0).looked = !admitted);
  require "it learns from one half on" !same;
  List.iter
    (fun (name, make) ->
      require name
        (match make () with exception Invalid_argument _ -> true | _ -> false))
    (let make ?(update = update) ?(copies = R.Keep) ?weed ?(chosen = true) ?waiting ?fits
         ?(rule = R.Residual) () =
       R.create_with_history ~update ~copies ?weed ~chosen ?waiting ?fits Standard
         ~actions:4 ~cap:2 ~clock:Pair ~initial:0.1 ~rule ~parallel:true ~seed:0
     in
     [
       ("kept evidence without a test", fun () -> make ~rule:Delayed ());
       ("kept evidence without a look", fun () -> make ~update:Pairs ());
       ("kept evidence with looks on both sides", fun () -> make ~copies:Both ());
       ("kept evidence with later looks", fun () -> make ~weed:true ());
       ("watching while waiting without it", fun () -> make ~chosen:false ~waiting:Once ());
       ("a step for each window without a watch", fun () -> make ~fits:Window ());
       ("looks again that no item goes by", fun () -> make ~waiting:Again ());
       ( "looks again without kept evidence",
         fun () -> make ~chosen:false ~weed:true ~waiting:Again () );
     ])

(* Items that have learned go: one that a later look shows to be stale, or all of them. *)
let weeds () =
  let fit = Recovery.(Squares (0., limit "value")) in
  let rule = Recovery.rule "evidence:0.001:A/2" in
  let grown ?(copies = R.Keep) ?(centred = false) () =
    let t =
      R.create_with_history
        ~update:(Lines { fit; rule; look = 60 })
        ~fits:Restart ~copies ~weed:true Standard ~actions:6 ~cap:4 ~clock:Pair
        ~initial:0.1 ~rule:Residual ~parallel:true ~seed:0
    and h = H.create ~centred 6 4 Visits in
    Recovery.remember t.recent 700 3;
    R.decide t h 1000 (List.map (fun a -> (a, 0.5)) [ 0; 1; 2; 3 ]);
    Array.iteri
      (fun a (row : Gq.t) ->
        Array.iteri (fun i _ -> row.theta.(i) <- float ((7 * a) + (i * i))) row.theta;
        Array.iteri (fun i _ -> row.w.(i) <- float (a + (2 * i))) row.w)
      h.rows;
    Array.fill h.visits 0 6 9;
    Array.iteri (fun i _ -> h.mean.(i) <- 0.1 *. float (i + 1)) h.mean;
    Array.iteri (fun i _ -> h.seen.(i) <- 10 + i) h.seen;
    List.iter
      (fun a ->
        let c = Option.get t.candidates.(a) in
        Array.iteri (fun i _ -> c.head.(i) <- float (3 + (i * i))) c.head;
        c.filled <- 77;
        c.matches <- 78;
        c.u.(0) <- 5.)
      [ 4; 5 ];
    (* Two items have looked. Their last values are far from one half. *)
    List.iter
      (fun (i, chosen, value) ->
        let r = t.rows.(i) in
        let mask = Array.init 6 (fun a -> List.mem a chosen) in
        r.stage <- Learning (Recovery.create fit r.host mask);
        r.looked <- Some 1500;
        r.value <- value)
      [ (0, [ 0; 4 ], 0.9); (1, [ 1; 5 ], 0.02) ];
    (t, h)
  in
  let hosts (t : R.t) = Array.to_list (Array.map (fun (r : R.item) -> r.host) t.rows) in
  let gone (t : R.t) =
    List.rev_map (fun (r : R.removal) -> (r.at, r.host, r.born, r.by)) t.removals
  in
  let waits (c : Discovery.candidate) = c.filled = 77 && c.matches = 78 && c.u.(0) = 5. in
  let returned (c : Discovery.candidate) ~items ~last =
    c.head = Array.init (1 + items) (fun i -> if i = 0 then 0.5 else 0.)
    && c.filled = 0 && c.fits = 0 && c.last = last
    && c.protocol = Carry_restart 128
  in
  let t, h = grown () in
  R.discard t h 1600;
  require "nothing goes that is not stale" (hosts t = [ 0; 1; 2; 3 ] && t.removals = []);
  t.rows.(1).stale <- true;
  R.discard t h 1600;
  require "the stale item goes"
    (hosts t = [ 0; 2; 3 ] && gone t = [ (1600, 1, 1000, None) ]);
  (* Item 1 has the second weight, 7a + 4 in theta and a + 4 in w. *)
  let folded (h : H.heads) =
    Array.for_all Fun.id
      (Array.mapi
         (fun a (row : Gq.t) ->
           let k = float a in
           row.theta
           = [|
               (7. *. k) +. (0.5 *. ((7. *. k) +. 4.));
               (7. *. k) +. 1.;
               (7. *. k) +. 9.;
               (7. *. k) +. 16.;
               0.;
             |]
           && row.w = [| k +. (0.5 *. (k +. 4.)); k +. 2.; k +. 6.; k +. 8.; 0. |])
         h.rows)
  in
  require "its weights move into the bias at one half" (folded h);
  require "the heads' steps go on" (h.visits = Array.make 6 9);
  let waiting = Option.get t.candidates.(4) in
  require "a waiting test goes on without the item"
    (waits waiting && waiting.head = [| 6.5; 4.; 12.; 19. |]);
  require "its handle gets a new test"
    (returned (Option.get t.candidates.(1)) ~items:3 ~last:700);
  let t, h = grown ~centred:true () in
  t.rows.(1).stale <- true;
  R.discard t h 1600;
  require "at one half in centred heads too, whatever the item's mean" (folded h);
  require "its mean goes with it and the others go on"
    (h.mean = [| 0.1; 0.1 *. 3.; 0.4; 0. |] && h.seen = [| 10; 12; 13; 0 |]);
  let t, h = grown () in
  R.clear t h 2000;
  require "all items go, watching ones too"
    (hosts t = []
    && gone t
       = [
           (2000, 3, 1000, None);
           (2000, 2, 1000, None);
           (2000, 1, 1000, None);
           (2000, 0, 1000, None);
         ]);
  require "only biases are left"
    (Array.for_all Fun.id
       (Array.mapi
          (fun a (row : Gq.t) -> row.theta = [| float (21 * a) +. 15.; 0.; 0.; 0.; 0. |])
          h.rows));
  require "every handle has a test"
    (List.for_all (fun a -> waits (Option.get t.candidates.(a))) [ 4; 5 ]
    && List.for_all
         (fun (a, last) -> returned (Option.get t.candidates.(a)) ~items:0 ~last)
         [ (0, -1); (1, 700); (2, -1); (3, -1) ]);
  R.decide t h 3000 [ (1, 0.5) ];
  let again = t.rows.(0) in
  require "a handle can have an item again"
    (hosts t = [ 1 ]
    && again.born = 3000 && again.looked = None && again.value = 0.5
    && t.candidates.(1) = None);
  R.clear t h 3500;
  R.clear t h 3600;
  require "nothing left to remove" (hosts t = [] && List.length t.removals = 5);
  let t, h = grown ~copies:First () in
  R.decide t h 2000 [ (4, 0.5) ];
  require "a stale item still speaks" (hosts t = [ 0; 1; 2; 3 ] && t.silenced.(4) = 1);
  t.rows.(0).stale <- true;
  R.discard t h 2500;
  R.decide t h 3000 [ (4, 0.5) ];
  require "its handles may ask once it is gone" (hosts t = [ 1; 2; 3; 4 ]);
  (* The host's outcome repeats the last one of pull 1, or of pull 2, or is their maximum.
     Each world lasts for one look. *)
  let looks worlds =
    let recent = Recovery.history 6 and rng = Random.State.make [| 5 |] in
    let evidence = Recovery.evidence 6 in
    let stage =
      R.Watching { evidence; recent; rule; fit; look = 120; again = true; wrong = [] }
    in
    let r = R.item ~stage 6 0 and time = ref 0 and last = ref 0 in
    let pull a obs =
      incr time;
      let pair = (2 * a) + obs in
      R.advance r Pair ~initial:0.1 ~time:!time ~pair ~last:!last;
      Recovery.remember recent !time pair;
      last := pair
    in
    List.map
      (fun world ->
        for i = 1 to 120 do
          let b = Random.State.int rng 2 and c = Random.State.int rng 2 in
          pull 2 c;
          pull 1 b;
          pull 0 (match world with `One -> b | `Two -> c | `Either -> max b c);
          if i = 119 then require "no verdict before the last label" (not r.stale)
        done;
        r.stale)
      worlds
    |> fun stale ->
    ( stale,
      List.filter (R.speaks_for r) [ 0; 1; 2; 3; 4; 5 ],
      Option.map (fun (w : R.watch) -> w.evidence.labels) r.next_look,
      snd (R.weights r) )
  in
  (* One pooled line and two for a chosen pull, then 24 counters and two sums. *)
  require "each look has labels of its own"
    (looks [ `One; `One; `One ] = ([ false; false; false ], [ 1 ], Some 0, 7 + 26));
  require "a pull that is new changes nothing"
    (looks [ `One; `Either ] = ([ false; false ], [ 1 ], Some 0, 7 + 26));
  require "a pull that is lost makes the item stale"
    (looks [ `One; `One; `Two ] = ([ false; false; true ], [ 1 ], Some 0, 7 + 26));
  require "one lost pull of two is enough"
    (looks [ `Either; `One ] = ([ false; true ], [ 1; 2 ], Some 0, 11 + 26));
  List.iter
    (fun (name, rule, update) ->
      require name
        (match
           R.create_with_history ~update ~weed:true Standard ~actions:4 ~cap:2 ~clock:Pair
             ~initial:0.1 ~rule ~parallel:true ~seed:0
         with
        | exception Invalid_argument _ -> true
        | _ -> false))
    [
      ( "no test for a stale item to give back",
        R.Delayed,
        R.Lines { fit; rule; look = 60 } );
      ("no look to repeat", Residual, Pairs);
    ]

(* A handle goes on looking when stale items go. In each round pulls 2 and 1 have outcomes by
   chance and pull 0 repeats one of them, or their maximum, or neither. So handles 1 and 2
   are coins, and handles 3 to 5 are never pulled. A look has 120 labels, one a round. *)
let again () =
  let fit = Recovery.(Squares (0., limit "value")) in
  let rule = Recovery.rule "evidence:0.001:A/2" in
  let learner ?(fits = R.Restart) waiting =
    R.create_with_history
      ~update:(Lines { fit; rule; look = 120 })
      ~fits ~copies:First ~weed:true ~chosen:true ~waiting Standard ~actions:6 ~cap:4
      ~clock:Pair ~initial:0.1 ~rule:Residual ~parallel:true ~seed:0
  in
  let start ?fits waiting =
    (learner ?fits waiting, H.create 6 4 Visits, Random.State.make [| 5 |], ref 0, ref 0)
  in
  (* The learner acts after each pull as the driver has it act. *)
  let rounds (t, h, rng, time, last) n world =
    let pull a obs =
      incr time;
      let pair = (2 * a) + obs in
      let x = Array.make 5 0. in
      x.(0) <- 1.;
      Array.iteri (fun i (r : R.item) -> x.(i + 1) <- r.value) t.R.rows;
      R.observe t ~time:!time ~last:!last ~pair ~x;
      R.yield t h !time;
      R.discard t h !time;
      last := pair
    in
    for _ = 1 to n do
      let coin () = Random.State.int rng 2 in
      let b = coin () and c = coin () in
      let other = coin () in
      pull 2 c;
      pull 1 b;
      pull 0
        (match world with `One -> b | `Two -> c | `Either -> max b c | `None -> other)
    done
  in
  let pulls mask =
    List.filter (fun a -> mask.(a)) (List.init (Array.length mask) Fun.id)
  in
  let chose (t : R.t) a =
    match t.prospects.(a) with
    | Watches _ -> None
    | Chose m | Rechecks { chose = m; _ } -> Some (pulls m)
  in
  let next (t : R.t) a =
    match t.prospects.(a) with
    | Watches w | Rechecks { next = w; _ } -> Some w.evidence.labels
    | Chose _ -> None
  in
  let plant (t : R.t) a chosen =
    match t.prospects.(a) with
    | Watches w | Rechecks { next = w; _ } ->
        t.prospects.(a) <-
          Rechecks { chose = Array.init 6 (fun a -> List.mem a chosen); next = w }
    | Chose _ -> t.prospects.(a) <- Chose (Array.init 6 (fun a -> List.mem a chosen))
  in
  let hosts (t : R.t) = Array.to_list (Array.map (fun (r : R.item) -> r.host) t.rows) in
  let ask (t, h, _, time, _) a = R.decide t h !time [ (a, 0.5) ] in
  let refused f = match f () with exception Invalid_argument _ -> true | _ -> false in
  (* Evidence that lets a handle ask: an error that the second fit explains whole. *)
  let fill (t : R.t) a =
    let c = Option.get t.candidates.(a) in
    Array.iteri (fun i _ -> c.ring.(i) <- (i mod 2, 1., 0.)) c.ring;
    c.filled <- 600;
    c.successes <- 256
  in
  let asks (t : R.t) a = List.mem_assoc a (R.proposals t) in

  let ((t, _, _, _, _) as run) = start Again in
  rounds run 119 `One;
  let early = chose t 0 in
  rounds run 1 `One;
  let first = chose t 0 in
  rounds run 119 `Two;
  let between = chose t 0 in
  rounds run 1 `Two;
  require "a choice changes at the last label of a look"
    ((early, first, between, chose t 0) = (None, Some [ 1 ], Some [ 1 ], Some [ 2 ]));
  require "from the labels of that look alone" (next t 0 = Some 0);
  let c = Option.get t.candidates.(0) in
  require "and no evidence goes with it" (c.updates = 240 && c.filled = 240 - 128);
  rounds run 120 `None;
  fill t 0;
  let empty = chose t 0 = Some [] && not (asks t 0) in
  require "a handle that chose nothing does not ask"
    (empty && refused (fun () -> ask run 0) && hosts t = []);
  rounds run 120 `One;
  fill t 0;
  require "until it chooses again" (chose t 0 = Some [ 1 ] && asks t 0);

  let ((t, _, _, _, _) as run) = start Again in
  plant t 4 [ 0; 4 ];
  ask run 4;
  rounds run 120 `One;
  let first = chose t 0 in
  rounds run 120 `Two;
  require "a handle that is spoken for goes on looking"
    (hosts t = [ 4 ] && (first, chose t 0) = (Some [ 1 ], Some [ 2 ]));

  let ((t, h, _, time, _) as run) = start Again in
  let counters = R.waiting_counters t in
  rounds run 160 `One;
  ask run 0;
  let r = t.rows.(0) in
  let trained () =
    match r.stage with
    | Learning m -> List.fold_left (fun n (c : Supplied.cell) -> n + c.used) 0 m.cells
    | _ -> -1
  in
  require "an item can come partway through a look"
    (r.value = 0.5 && trained () = 0 && next t 0 = Some 40);
  rounds run 79 `One;
  let before = next t 0 in
  rounds run 1 `One;
  require "which ends on the handle's own count"
    (before = Some 119 && next t 0 = Some 0 && hosts t = [ 0 ]);
  require "and the item learns from every label" (trained () = 80 && r.labels = 80);
  (* The step clocks of the heads, all of a test that gets no label, and the clocks of one
     that does. None is at its start, so that a new start shows. *)
  Array.iteri (fun a _ -> h.visits.(a) <- 10 + a) h.visits;
  let waits = Option.get t.candidates.(4) in
  fill t 4;
  waits.updates <- 300;
  waits.fits <- 300;
  waits.matches <- 7;
  waits.head.(0) <- 0.3;
  waits.u.(0) <- 0.2;
  let state () =
    let c = Option.get t.candidates.(4) in
    ( (c.updates, c.fits, c.matches, c.filled, c.successes),
      (Array.copy c.head, Array.copy c.u, Array.copy c.ring) )
  in
  let clocks () =
    let c = Option.get t.candidates.(1) in
    (c.updates, c.fits)
  in
  let visits = Array.copy h.visits and still = state () in
  let updates, fits = clocks () in
  let goes_on n =
    h.visits = visits && state () = still && clocks () = (updates + n, fits + n)
  in
  rounds run 120 `One;
  require "a look with the same choice starts no head and no other test again"
    (chose t 0 = Some [ 1 ] && next t 0 = Some 0 && fits > 0 && goes_on 120);
  rounds run 120 `Either;
  require "a new pull changes the choice and not the item"
    (hosts t = [ 0 ]
    && chose t 0 = Some [ 1; 2 ]
    && List.filter (R.speaks_for r) [ 0; 1; 2; 3; 4; 5 ] = [ 1 ]);
  require "nor does one with another choice" (goes_on 240);
  (* Six watches of 24 counters and two sums. The item has three lines and the extra one of
     the pooled fit. *)
  require "a watch counts once"
    (counters = 6 * 26 && R.waiting_counters t = counters && R.weights r = (6, 7));
  rounds run 119 `Two;
  let there = hosts t in
  rounds run 1 `Two;
  require "a lost pull takes the item at the end of the look"
    (there = [ 0 ]
    && hosts t = []
    && List.map (fun (r : R.removal) -> (r.at, r.host, r.by)) t.removals
       = [ (!time, 0, None) ]);
  let c = Option.get t.candidates.(0) in
  require "its handle has the choice of that look and a new test"
    (chose t 0 = Some [ 2 ] && next t 0 = Some 0 && c.filled = 0 && c.updates = 0);

  let ((t, h, _, time, _) as run) = start Again in
  rounds run 60 `One;
  plant t 0 [ 1; 5 ];
  plant t 5 [ 5 ];
  ask run 0;
  fill t 5;
  let decide () = R.decide t h !time (R.proposals t) in
  decide ();
  let held = (hosts t, t.silenced.(5)) in
  rounds run 60 `One;
  decide ();
  require "a handle may ask at the step that ends the item which held it back"
    (held = ([ 0 ], 1) && hosts t = [ 5 ]);

  let ((t, _, _, _, _) as run) = start Once in
  let all = R.waiting_counters t in
  rounds run 120 `One;
  let first = chose t 0 and waits = R.waiting_counters t in
  rounds run 150 `Two;
  require "with one look a handle that waits keeps its choice"
    ((first, chose t 0, next t 0) = (Some [ 1 ], Some [ 1 ], None));
  ask run 0;
  let holds = R.waiting_counters t in
  require "its item looks from its admission on" (next t 0 = Some 0);
  rounds run 119 `Two;
  let there = hosts t in
  rounds run 1 `Two;
  require "and goes when a pull is lost"
    (there = [ 0 ] && hosts t = [] && chose t 0 = Some [ 2 ]);
  require "only the handle of an item counts again"
    ((all, waits, holds, R.waiting_counters t) = (6 * 26, 3 * 26, 4 * 26, 3 * 26));
  rounds run 240 `One;
  require "then the handle keeps that choice"
    (chose t 0 = Some [ 2 ] && chose t 1 = Some [] && next t 0 = None);
  require "a step for each window goes with looks again"
    (not (refused (fun () -> learner ~fits:Window Again)))

(* Handle 0 repeats the last outcome of pull 1, and pull 4 is a coin. The planted item takes
   4 for a pull of its own, with an item that watches there. *)
let mistakes () =
  let fit = Recovery.(Squares (0., limit "value")) in
  let rule = Recovery.rule "evidence:0.001:A/2" in
  let learner ?(update = R.Lines { fit; rule; look = 60 }) ?(weed = false)
      ?(waiting = R.Blind) wrong =
    let wrong =
      List.map (fun (host, born, pull) -> { R.host; born; pull; made = None }) wrong
    in
    R.create_with_history ~update
      ~copies:(if update = Pairs then Keep else First)
      ~weed ~chosen:(waiting <> Blind) ~waiting ~wrong Standard ~actions:6 ~cap:4
      ~clock:Pair ~initial:0.1 ~rule:Residual ~parallel:true ~seed:0
  in
  let ask t h at hosts = R.decide t h at (List.map (fun a -> (a, 0.5)) hosts) in
  let grown ?weed wrong =
    let t = learner ?weed wrong and h = H.create 6 4 Visits in
    ask t h 1000 [ 0; 4 ];
    (t, h, Random.State.make [| 5 |], ref 1000)
  in
  (* One look of handle 0. The learner acts after each pull as the driver has it act. *)
  let look (t, h, rng, time) =
    let last = ref 0 in
    let pull a obs =
      incr time;
      let pair = (2 * a) + obs in
      R.observe t ~time:!time ~last:!last ~pair ~x:[| 1.; 0.; 0.; 0.; 0. |];
      R.yield t h !time;
      R.discard t h !time;
      last := pair
    in
    for _ = 1 to 60 do
      let b = Random.State.int rng 2 in
      if Random.State.bool rng then pull 4 (Random.State.int rng 2);
      pull 1 b;
      pull 0 b
    done
  in
  let hosts (t : R.t) = Array.to_list (Array.map (fun (r : R.item) -> r.host) t.rows) in
  let gone (t : R.t) =
    List.rev_map (fun (r : R.removal) -> (r.at, r.host, r.born, r.by)) t.removals
  in
  let chosen (t : R.t) =
    let own (r : R.item) = r.host = 0 in
    let r = List.find own (Array.to_list t.rows) in
    List.filter (R.speaks_for r) [ 0; 1; 2; 3; 4; 5 ]
  in
  let ((plain, h, _, time) as run) = grown [] in
  look run;
  ask plain h !time [ 5 ];
  require "by itself the item chooses its own pull"
    (chosen plain = [ 1 ] && hosts plain = [ 0; 4; 5 ] && gone plain = []);
  let ((t, h, _, time) as run) = grown [ (0, 1000, 4); (0, 999, 5) ] in
  let made () = List.map (fun (m : R.mistake) -> m.made) t.wrong in
  require "no mistake before the look" (made () = [ None; None ]);
  look run;
  let at = !time in
  require "one more pull at the first look of that item alone"
    (chosen t = [ 1; 4 ] && made () = [ Some at; None ]);
  require "the item that watches there goes" (gone t = [ (at, 4, 1000, Some 0) ]);
  ask t h at [ 4; 5 ];
  require "the handle is silent" (hosts t = [ 0; 5 ] && t.silenced.(4) = 1);
  look run;
  require "an item that looks once keeps its mistake" (chosen t = [ 1; 4 ]);
  let ((t, h, _, time) as run) = grown ~weed:true [ (0, 1000, 4) ] in
  look run;
  require "the mistake is made with later looks too" (chosen t = [ 1; 4 ]);
  look run;
  require "the next look finds it out"
    (hosts t = [] && List.nth (gone t) 1 = (!time, 0, 1000, None));
  ask t h !time [ 4; 0 ];
  require "the handle may ask again" (hosts t = [ 4; 0 ]);
  look run;
  look run;
  require "a later item at the handle makes no mistake" (chosen t = [ 1 ]);
  let refused f = match f () with exception Invalid_argument _ -> true | _ -> false in
  require "a pull that was chosen anyway is no mistake"
    (refused (fun () -> look (grown [ (0, 1000, 1) ])));
  require "an item that never looks makes no mistake"
    (refused (fun () -> learner ~update:Pairs [ (0, 1000, 4) ]));
  require "nor one that looked before it was made"
    (refused (fun () -> learner ~waiting:Once [ (0, 1000, 4) ]));
  require "nor one whose handle looks again and again"
    (refused (fun () -> learner ~weed:true ~waiting:Again [ (0, 1000, 4) ]))

(* The steps of two heads by hand. The first pull of an input is its own mean, so the
   squared length is one, and the bias moves by the whole step for an error of one. *)
let shrinks () =
  let first ?(used = 2) ?(visits = 0) shrink =
    let h = H.create ~centred:true ~shrink 2 2 Visits in
    h.visits.(0) <- visits;
    h.rows.(0).theta.(0) <- 0.;
    H.learn h ~used ~time:1 ~action:0 ~obs:1 ~x:[| 1.; 2.; 3. |] ~prune:false;
    require "the other head keeps its visits" (h.visits.(1) = 0);
    h.rows.(0).theta.(0)
  in
  let label name shrink ?used visits step =
    let found = first ?used ~visits:(visits - 1) shrink in
    require
      (Printf.sprintf "%s at label %d: %g for %g" name visits found step)
      (close found step)
  in
  label "plain" Plain 1 (0.1 /. 1.001);
  label "plain" Plain 1000 0.05;
  (* 100 labels for each of two inputs. *)
  List.iter
    (fun (visits, step) -> label "hold" (Hold 100) visits step)
    [ (1, 0.1); (200, 0.1); (201, 0.1 /. 1.001); (1200, 0.05); (3200, 0.025) ];
  label "hold with no input in use" (Hold 100) ~used:0 1000 0.05;
  label "hold with three" (Hold 100) ~used:3 1300 0.05;
  label "no hold" (Hold 0) 1000 0.05;
  label "length" (Length 250) 250 0.05;
  label "length" (Length 250) 1000 0.02;
  (* An input 1/2 from its mean 5/2 has a squared length of 5/4. *)
  let second shrink =
    let h = H.create ~centred:true ~shrink 1 1 Visits in
    let learn x =
      H.learn h ~used:1 ~time:1 ~action:0 ~obs:1 ~x:[| 1.; x |] ~prune:false
    in
    learn 2.;
    h.rows.(0).theta.(0) <- 0.;
    h.visits.(0) <- 999;
    learn 3.;
    let long = h.rows.(0).theta.(1) in
    H.restart h;
    learn 3.;
    (long, h.visits.(0))
  in
  let step shrink expected =
    require "the step at a squared length of 5/4"
      (close (fst (second shrink)) (0.5 *. expected))
  in
  step Plain (0.1 /. 2. /. 1.25);
  step (Hold 500) (0.1 /. 1.5 /. 1.25);
  step (Length 250) (0.1 /. 5.25);
  (* A head that has no input learns its bias alone. Both rules leave it the plain step. *)
  let bare shrink =
    let h = H.create ~centred:true ~shrink 1 0 Visits in
    h.visits.(0) <- 999;
    h.rows.(0).theta.(0) <- 0.;
    H.learn h ~time:1 ~action:0 ~obs:1 ~x:[| 1. |] ~prune:false;
    h.rows.(0).theta.(0)
  in
  require "a head without inputs has the plain step"
    (List.for_all (fun shrink -> close (bare shrink) 0.05) [ Plain; Hold 50; Length 250 ]);
  require "a start counts from one again" (snd (second (Hold 500)) = 1);
  let refused make =
    match make () with exception Invalid_argument _ -> true | _ -> false
  in
  require "another way to shrink is refused where it would do nothing"
    (refused (fun () -> H.create ~shrink:(Hold 1) 2 1 Visits)
    && refused (fun () -> H.create ~centred:true ~shrink:(Hold 1) 2 1 Constant)
    && refused (fun () -> H.create ~centred:true ~shrink:(Length 0) 2 1 Visits))

let () =
  List.iter (filter 64) [ 2; 4; 8; 16 ];
  filter 16 4;
  heads ();
  restarts ();
  centred ();
  shrinks ();
  centred_removal ();
  diagonal ();
  carry ();
  clocks ();
  reach ();
  inputs ();
  lines ();
  copies ();
  kept ();
  weeds ();
  again ();
  mistakes ();
  first_pull ();
  prune ();
  require "strict relapse"
    (S.arrival ~threshold:(Q.of_ints 1 4) [ (1000, 0.); (2000, 0.25); (4000, 0.2) ]
    = Some 4000);
  require "miss" (S.arrival ~threshold:(Q.of_ints 1 4) [ (1000, 0.); (2000, 0.3) ] = None);
  let _, delta, _ = Expected.find "workshop.threshold.16.pinned" in
  require "pin above rounded threshold"
    (S.arrival ~threshold:delta [ (1000, 0.00632) ] = Some 1000);
  let steps = 524288 and count = ref 0 in
  for i = 0 to steps - 1 do
    if S.selection steps i then incr count
  done;
  require "selection stride" (!count = 2622);
  let grid = S.checkpoints steps in
  require "doubling subset"
    (List.length (List.filter snd grid) = 10
    && List.hd grid = (1000, true)
    && List.nth grid 4 = (2000, true));
  let steps = 67108864 in
  let usual = S.checkpoints steps and dense = S.checkpoints ~per:16 steps in
  let every k = List.filteri (fun i _ -> i mod k = 0) dense in
  let starts = List.map fst and doubling = List.filter snd in
  require "sizes of the grids"
    (List.map List.length [ dense; usual; doubling usual ] = [ 257; 65; 17 ]);
  require "usual grid in the dense one" (starts (every 4) = starts usual);
  require "doublings in the dense grid"
    (every 16 = doubling usual && every 16 = doubling dense);
  require "dense grid in order"
    (List.sort_uniq compare (starts dense) = starts dense
    && fst (List.nth dense 256) = 65536000);
  (* Rounding can put a check one pull past twice an earlier one. *)
  require "rounded doubling"
    (fst (List.nth dense 230) = 21247419 && fst (List.nth dense 246) = 42494839);
  finish ()
