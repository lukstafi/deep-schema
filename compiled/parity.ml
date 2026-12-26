(** Numerical parity only. The references and the compiled routines start from the same
    arrays and advance independently for the rest of each trajectory. *)

module Cpu = Context
open Deep_schema
open Check

let worst = ref 0.

let compare_value ?bound label expected actual =
  let distance = abs_float (actual -. expected) in
  let tolerance = Option.value bound ~default:(1e-12 +. (1e-12 *. abs_float expected)) in
  if not (Float.is_finite actual && Float.is_finite expected && distance <= tolerance)
  then
    failwith
      (Printf.sprintf "%s expected %.17g got %.17g (bound %.3g)" label expected actual
         tolerance);
  worst := max !worst distance

let vector ?bound label expected actual =
  Array.iteri
    (fun j v -> compare_value ?bound (Printf.sprintf "%s[%d]" label j) v actual.(j))
    expected

let same_bits = Array.for_all2 (fun a b -> Int64.bits_of_float a = Int64.bits_of_float b)

let unchanged label (a : Gq.t) (b : Gq.t) =
  if not (same_bits a.theta b.theta && same_bits a.w b.w && same_bits a.e b.e) then
    failwith (label ^ " changed inactive state")

let weights ?bound label (a : Gq.t) (b : Gq.t) =
  vector ?bound (label ^ " theta") a.theta b.theta;
  vector ?bound (label ^ " w") a.w b.w;
  vector ?bound (label ^ " e") a.e b.e

let result label =
  Printf.printf "%s: max absolute error %.3g\n%!" label !worst;
  worst := 0.

let scalar ~alpha ~alpha_w ~x =
  let rates a = Array.make (Array.length x) a in
  Step.transition ~alpha:(rates alpha) ~alpha_w:(rates alpha_w) ~x

let e0 ctx =
  let row e = { Gq.theta = [| 0.2 |]; w = [| 0.1 |]; e = [| e |] } in
  let _, run = Step.bank ctx [| row 0.; row 5.; row 2.; row 2. |] in
  let input gamma rho =
    scalar ~alpha:0.1 ~alpha_w:0.2 ~x:[| 1. |] ~next:[| 0. |] ~c:1. ~gamma ~gamma_next:0.
      ~lambda:0.5 ~rho ()
  in
  let _, _, delta, out = run [| input 1. 1.; input 0. 1.; input 1. 2.; input 1. 0. |] in
  check_float "delta" delta.(0) "gq.update.delta";
  check_float "theta" out.(0).theta.(0) "gq.update.theta";
  check_float "w" out.(0).w.(0) "gq.update.w";
  check_float "rho=2" out.(2).e.(0) "gq.trace.ratio_two";
  check_float "rho=0" out.(3).e.(0) "gq.trace.ratio_zero";
  weights "one step ignores inherited trace" out.(0) out.(1);
  let _, run =
    Step.bank ctx [| { Gq.theta = [| 1.; 2. |]; w = [| 0.5; -1. |]; e = [| 0.; 0. |] } |]
  in
  let input =
    scalar ~alpha:0.1 ~alpha_w:0.2 ~x:[| 1.; 1. |] ~next:[| 0.; 1. |] ~c:0.5 ~gamma:1.
      ~gamma_next:0.9 ~lambda:0.5 ~rho:1. ()
  in
  let _, _, _, out = run [| input |] in
  weights ~bound:1e-12 "order"
    { Gq.theta = [| 0.93; 1.9525 |]; w = [| 0.46; -1.04 |]; e = [| 1.; 1. |] }
    out.(0);
  result "E0 and old weights"

let mask ctx =
  let rows =
    Array.init 2 (fun _ ->
        { Gq.theta = [| 0.25; 0.5 |]; w = [| 0.1; 0.3 |]; e = [| 2.; 3. |] })
  in
  let read, run = Step.bank ctx rows in
  let x = [| 1.; 0. |] in
  let input active =
    scalar ~active ~alpha:0.1 ~alpha_w:0.2 ~x ~next:x ~c:1. ~gamma:0. ~gamma_next:0.
      ~lambda:0. ~rho:0. ()
  in
  List.iter
    (fun action ->
      let before = read () in
      let _, _, _, out = run (Array.init 2 (fun i -> input (i = action))) in
      Array.iteri
        (fun i h ->
          if i = action then (
            ignore (Gq.one_step rows.(i) ~x ~c:1. ~alpha:0.1 ~alpha_w:0.2);
            weights "taken" rows.(i) h)
          else unchanged "mask" before.(i) h)
        out)
    [ 0; 1; -1 ];
  result "one-step masks"

(* Four detours and four approaches. Only one approach ends in opening.
   The behaviour at the door differs from the behaviour at the junction. *)
let door ctx =
  let h = Gq.create ~theta:0.2 4 in
  let _, run = Step.bank ctx [| h |] in
  let gamma = ref 0. and lambda = 0.5 and alpha = 0.1 and alpha_w = 0.2 in
  let log = [ 0; 1; 2; 0; 1; 3; 0; 1; 3; 0; 1; 3 ] in
  List.iteri
    (fun i action ->
      let c, gamma_next, rho =
        match action with
        | 0 -> (2., 0., 0.)
        | 1 -> (0., 0.9, 2.)
        | 2 -> (6., 0., 4.)
        | _ -> (0., 0., 0.)
      in
      let x = Context.one_hot 4 action and next = Context.one_hot 4 2 in
      let input =
        scalar ~alpha ~alpha_w ~x ~next ~c ~gamma:!gamma ~gamma_next ~lambda ~rho ()
      in
      let _, _, delta, out = run [| input |] in
      Gq.trace h ~x ~gamma:!gamma ~lambda ~rho;
      let d = Gq.update h ~x ~x_next:next ~c ~gamma_next ~lambda ~alpha ~alpha_w in
      let label = Printf.sprintf "door %d" i in
      compare_value (label ^ " delta") d delta.(0);
      weights label h out.(0);
      gamma := gamma_next)
    log;
  result "door"

(* Only counters and event data cross from the oracle to the routine. The
   continuation entering the step must be captured before Bank.learn. *)
let replay ctx (world : World.t) heads =
  let states () = Array.map (fun (h : Bank.t) -> h.gq) heads in
  let read, run = Step.bank ctx (states ()) in
  fun step context action obs next_context ->
    let before = read () in
    let behaviour = Q.to_float world.policy.(action) in
    let answers = Array.map (fun h -> Bank.answer h context ~action) heads in
    let errors = Array.make (Array.length heads) 0. in
    let inputs =
      Array.mapi
        (fun i (h : Bank.t) ->
          let x = Bank.features h context ~action in
          let next = Bank.expected_features h next_context in
          let c = Q.to_float (h.question.cumulant ~action ~obs) in
          let gamma = h.gamma_previous in
          let gamma_next = Q.to_float (h.question.continues ~action ~obs) in
          errors.(i) <- c +. (gamma_next *. Gq.answer h.gq next) -. answers.(i);
          Bank.learn h ~context ~action ~behaviour ~obs ~next_context;
          let alpha =
            Array.map
              (fun n ->
                match h.rule with
                | Constant a -> a
                | Decay { initial; half_life } ->
                    initial /. (1. +. (float h.updates /. half_life))
                | Per_feature -> 1. /. float (max 1 n))
              h.visits
          in
          Step.transition ~x ~next ~c ~gamma ~gamma_next ~lambda:h.lambda
            ~rho:(h.target.(action) /. behaviour)
            ~correction:h.correction ~alpha ~alpha_w:alpha ())
        heads
    in
    let scored, after_score, delta, out = run inputs in
    let label = Printf.sprintf "%s step %d" world.name step in
    vector (label ^ " answer") answers scored;
    vector (label ^ " delta") errors delta;
    Array.iteri
      (fun i state ->
        let label = Printf.sprintf "%s row %d" label i in
        unchanged (label ^ " score") before.(i) after_score.(i);
        weights label state out.(i))
      (states ());
    out

let by_hand ctx =
  let world = Float_reset.world in
  let mixed : Question.t =
    {
      name = "until the first 1";
      cumulant = (fun ~action:_ ~obs -> Q.of_int obs);
      continues = (fun ~action:_ ~obs -> if obs = 1 then Q.zero else Q.one);
      target = [| Q.of_ints 1 4; Q.of_ints 3 4 |];
    }
  in
  let make question lambda initial correction =
    Bank.create world question ~dim:1 ~lambda ~initial:[| initial |] ~correction
      ~rule:(Constant 0.1) ()
  in
  let two = Question.then_take world ~follow:Float_reset.reset in
  let heads =
    [| make two 1. 0.5 true; make mixed 0.5 0.2 true; make mixed 0.5 0.2 false |]
  in
  List.iter (fun i -> heads.(i).gq.theta.(Float_reset.reset) <- 0.6) [ 1; 2 ];
  let learn = replay ctx world heads in
  let step t action obs = learn t [| 1. |] action obs [| 1. |] in
  ignore (step 1 Float_reset.float 0);
  let second = step 2 Float_reset.reset 1 in
  weights ~bound:1e-12 "two-step"
    { Gq.theta = [| 0.6; 0.55 |]; w = [| 0.1; 0.05 |]; e = [| 2.; 1. |] }
    second.(0);
  weights ~bound:1e-12 "mixed"
    { Gq.theta = [| 0.26; 0.64 |]; w = [| 0.06; 0.04 |]; e = [| 0.75; 1. |] }
    second.(1);
  let third = step 3 Float_reset.float 0 in
  vector ~bound:1e-12 "correction" [| 0.28775; 0.63775 |] third.(1).theta;
  vector ~bound:1e-12 "TD" [| 0.2885; 0.64 |] third.(2).theta;
  result "two-step and mixed targets"

let stream ctx world context follow =
  let dim = Context.dim context in
  let make question lambda rule =
    Bank.create world question ~dim ~lambda ~rule
      ~initial:(Context.constant context 0.25)
      ()
  in
  let two = Question.then_take world ~follow in
  let heads =
    [|
      make (Question.one_step world) 0. Per_feature;
      make two 0.5 (Constant 0.03);
      make two 1. (Decay { initial = 0.02; half_life = 32. });
    |]
  in
  let advance = replay ctx world heads in
  let answer (c : Run.context) =
    Context.start context ~action:c.previous_action ~obs:c.observation
  in
  let learn (c : Run.context) live (o : Run.outcome) =
    let x = Context.read live in
    Context.advance live ~action:o.action ~obs:o.obs;
    ignore (advance c.step x o.action o.obs (Context.read live))
  in
  ignore (Run.run world ~seed:17 ~steps:64 ~answer ~learn);
  result (world.name ^ " bank, 64 steps")

module Trace = Cell.Trace

let matrix ~saturated label expected actual =
  Array.iteri
    (fun i row ->
      let bound =
        if saturated then
          Some (1e-9 *. Array.fold_left (fun a x -> max a (abs_float x)) 0. row)
        else None
      in
      vector ?bound (Printf.sprintf "%s[%d]" label i) row actual.(i))
    expected

let sensitivities ?(saturated = false) label (a : Trace.weights) (b : Trace.weights) =
  matrix ~saturated (label ^ " candidate") a.candidate b.candidate;
  matrix ~saturated (label ^ " gate") a.gate b.gate

let state ?saturated label (a : Trace.state) (b : Trace.state) =
  vector (label ^ " h") a.h b.h;
  sensitivities ?saturated label a.sensitivity b.sensitivity

let trace ctx =
  let w = Trace.init ~seed:17 ~inputs:3 ~width:2 in
  let h = [| 0.4; -0.6 |] and dh = [| -0.7; 1.2 |] in
  let xs =
    Array.init 16 (fun t -> [| float (t mod 3) -. 1.; 0.2; 0.5 -. (0.1 *. float t) |])
  in
  let weights, load, read, run = Step.cell ctx w in
  let unroll = Step.unroll ctx w ~h ~dh xs in
  let s = ref (Trace.start ~h w) in
  load !s;
  Array.iteri
    (fun i x ->
      let label = Printf.sprintf "prefix %d" (i + 1) in
      s := Trace.step w !s x;
      let got = run x in
      state label !s got;
      let gradient = Trace.gradient got ~dh in
      sensitivities (label ^ " gradient") (Trace.gradient !s ~dh) gradient;
      let loss, reverse = unroll i in
      compare_value (label ^ " loss") (Gq.dot dh got.h) loss;
      sensitivities (label ^ " unroll") reverse gradient)
    xs;
  result "trace and unroll, 16 prefixes";
  let incoming = Trace.start ~h:(read ()).h w in
  let expected = Trace.start ~h:!s.h w in
  load incoming;
  let a = run xs.(0) in
  state "after load" (Trace.step w expected xs.(0)) a;
  (* Another routine uses this context while the online cell skips a step. *)
  ignore (unroll 0);
  let b = read () in
  if
    not
      (same_bits a.h b.h
      && Array.for_all2 same_bits a.sensitivity.gate b.sensitivity.gate
      && Array.for_all2 same_bits a.sensitivity.candidate b.sensitivity.candidate)
  then failwith "skip";
  let changed = { w with gate = (Trace.init ~seed:2 ~inputs:3 ~width:2).gate } in
  weights changed;
  state "changing gates"
    (Trace.step changed (Trace.step w expected xs.(0)) xs.(1))
    (run xs.(1));
  result "load, skip and change gates"

let saturated_gates ctx =
  let w : Trace.weights =
    { candidate = Array.make_matrix 2 2 0.; gate = [| [| 0.; -40. |]; [| 0.; 40. |] |] }
  in
  let _, load, _, run = Step.cell ctx w in
  load (Trace.start ~h:[| 0.; 1. |] w);
  let s = run [| 0. |] and scale = exp 40. in
  let grad = Trace.gradient s ~dh:[| scale; scale |] in
  let check = compare_value ~bound:1e-12 in
  check "small gate" 1. grad.candidate.(0).(1);
  check "small complement" 1. (scale *. s.h.(1));
  check "gate slope" (-1.) grad.gate.(1).(1);
  (* Zero local term, so only the old sensitivity can survive. *)
  let incoming = Trace.start w in
  incoming.sensitivity.gate.(1).(1) <- 1.;
  load incoming;
  let s = run [| 0. |] in
  check "small sensitivity carry" 1. (scale *. s.sensitivity.gate.(1).(1));
  result "saturated gates, scaled by exp 40"

let trajectory ctx ~saturated =
  (* The first column drives only the gates, so the candidate's derivative
     remains well conditioned even when a gate rounds to one. *)
  let w : Trace.weights =
    if saturated then
      {
        candidate = [| [| 0.; 0.25; 0.1; 0. |]; [| 0.; -0.3; 0.4; 0.2 |] |];
        gate = [| [| 1.; 0.; 0.; 0. |]; [| -1.; 0.; 0.; 0. |] |];
      }
    else Trace.init ~seed:17 ~inputs:3 ~width:2
  in
  let _, load, _, run = Step.cell ctx w in
  let s = ref (Trace.start ~h:[| 0.4; -0.6 |] w) in
  load !s;
  let answer (c : Run.context) =
    let direction = if c.previous_action = Float_reset.float then 1. else -1. in
    let x =
      [| (direction *. if saturated then 40. else 1.); float c.observation; direction |]
    in
    s := Trace.step w !s x;
    state ~saturated (Printf.sprintf "trace step %d" c.step) !s (run x)
  in
  ignore (Run.run Float_reset.world ~seed:17 ~steps:64 ~answer ~learn:(fun _ () _ -> ()));
  result (if saturated then "trace, 64 scaled steps" else "trace, 64 steps")

let () =
  let ctx = ref (Cpu.cpu ()) in
  Printf.printf "Backend %s, FP64\n%!" (Cpu.backend_name !ctx);
  e0 ctx;
  mask ctx;
  door ctx;
  by_hand ctx;
  stream ctx Flip.world (Context.observation_plus_action Flip.world) Flip.move_left;
  stream ctx Float_reset.world Context.observation Float_reset.reset;
  saturated_gates ctx;
  trace ctx;
  trajectory ctx ~saturated:false;
  trajectory ctx ~saturated:true;
  Cpu.release !ctx;
  finish ()
