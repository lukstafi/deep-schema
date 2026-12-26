open Deep_schema
open Check
open Chain

let world = Float_reset.world
let path i = List.init i (fun _ -> 0) @ [ 1 ]
let near x y = abs_float (x -. y) < 1e-11

let given lambda n =
  let t = create ~policy:[| 0.5; 0.5 |] ~capacity:n ~lambda ~step:(fun _ -> 0.1) in
  for i = 0 to n - 1 do
    add t (path i)
  done;
  t

let answer b v = Array.map2 Q.mul b v |> Rational.sum |> Q.to_float

let ranks () =
  let beliefs = Array.init 5 Float_reset.belief_after_floats in
  require "reachable float beliefs span" (Rational.rank beliefs = 5);
  let moves =
    Array.init 2 (fun action ->
        Filter.update Flip.world (Filter.prior Flip.world) ~action ~obs:0)
  in
  require "reachable flip beliefs span" (Rational.rank moves = 2);
  for i = 0 to 4 do
    let v = vector world (path i) in
    require "path vector"
      (Array.for_all Fun.id
         (Array.mapi
            (fun k b ->
              near (answer b v) (Q.to_float (Float_reset.answer_after_floats (k + i))))
            beliefs));
    require "rank gain"
      (contribution world (List.init i path) (path i)
      = if i < 4 then Independent else Dependent)
  done;
  require "reset erases history" (contribution world [] [ 1; 0; 1 ] = Constant);
  require "right complements left" (contribution Flip.world [ [ 0 ] ] [ 1 ] = Dependent)

let rest () =
  let rows =
    Exact.rows world
      (Exact.pair Float_reset.since_reset Exact.last_observation)
      ~question:1 ~steps:60
    |> List.filter_map (fun (r : _ Exact.row) ->
        let k, o = r.seen in
        Option.map (fun k -> (k, o, Q.to_float r.mass, Q.to_float r.exact)) k)
  in
  let floats = List.filter (fun (k, _, _, _) -> k > 0) rows in
  let map f = List.map f floats in
  let weights = map (fun (_, _, w, _) -> w) and targets = map (fun (_, _, _, p) -> p) in
  let rec fit a b n =
    let rec y k = if k = 0 then 1. else a +. (b *. y (k - 1)) in
    let d, v =
      Linear.least_squares
        ~rows:(map (fun (k, _, _, _) -> [| 1.; y (k - 1) |]))
        ~weights ~targets
    in
    if n > 0 then fit v.(0) v.(1) (n - 1)
    else (
      require "self consistent" (near a v.(0) && near b v.(1));
      List.iter
        (fun (key, value) -> check_float_with_pin key value ("float_reset.rest." ^ key))
        [ ("offset", a); ("slope", b); ("d", d) ];
      (* Longer rows can just predict successive iterates. Their one-step
    errors vanish and the extra regressors are affine in the first. *)
      for i = 0 to 3 do
        let moment =
          List.fold_left
            (fun sum (k, _, w, p) ->
              let old = y (k - 1 + i) in
              require "copied bootstrap" (near (a +. (b *. old)) (y (k + i)));
              sum +. (w *. (p -. y k) *. old))
            0. floats
        in
        require "copied row adds no drift" (near moment 0.)
      done)
  in
  fit 0.3 0.2 30;
  let vectors = Array.init 4 (fun i -> vector world (path i)) in
  let cases =
    List.map
      (fun (k, o, w, _) ->
        let b = Float_reset.belief_after_floats k in
        (float o, w, Array.map (answer b) vectors))
      rows
  in
  for i = 1 to 3 do
    let weights = List.map (fun (_, w, _) -> w) cases
    and targets = List.map (fun (_, _, v) -> v.(i)) cases in
    let rows =
      List.map (fun (o, _, v) -> Array.append [| 1.; o |] (Array.sub v 0 i)) cases
    in
    let d, _ = Linear.least_squares ~rows ~weights ~targets in
    let noise =
      List.fold_left2 (fun s w p -> s +. (w *. p *. (1. -. p))) 0. weights targets
    in
    check_float_with_pin "ideal share"
      (d /. (d +. noise))
      ("float_reset.ideal_share." ^ string_of_int (i + 1))
  done

let traces () =
  List.iter
    (fun lambda ->
      let t = given lambda 2 in
      let take action obs = advance t ~action ~obs in
      take 1 1;
      take 0 0;
      take 1 1;
      let slope () = t.rows.(1).models.(3).theta.(1) in
      require "inherited count" (t.inherited = if lambda = 0. then 0 else 1);
      require "ratio and saved input"
        (near (slope ()) (0.1 *. 0.5 *. 0.5 *. lambda *. 2.));
      let u = given lambda 3 in
      List.iter (fun action -> advance u ~action ~obs:1) [ 1; 0; 1; 1 ];
      require "deviation cuts trace" (near u.rows.(2).models.(3).theta.(0) 0.5);
      let v = given lambda 2 in
      v.rows.(0).models.(0).theta.(0) <- 0.8;
      advance v ~action:0 ~obs:0;
      advance v ~action:0 ~obs:0;
      require "provisional suffix" (near v.rows.(1).models.(0).theta.(0) 0.53))
    [ 0.; 0.5; 1. ]

let frozen () =
  (* Along floats every bootstrap error is zero. At the terminating
    reset average both observations with their true probabilities. *)
  List.iter
    (fun lambda ->
      for k = 0 to 10 do
        let trial obs =
          let t = given lambda 4 in
          Array.iteri
            (fun i r ->
              let c = r.models.(0).theta in
              c.(0) <- 0.;
              if i < 3 then c.(i + 2) <- 1.
              else (
                c.(0) <- 0.0625;
                c.(1) <- -0.0625;
                c.(3) <- 0.75);
              for j = 2 to 3 do
                r.models.(j).theta.(0) <- Q.to_float (Float_reset.answer_after_floats i)
              done)
            t.rows;
          advance t ~action:1 ~obs:0;
          for _ = 1 to k do
            advance t ~action:0 ~obs:0
          done;
          let p = Q.to_float (Float_reset.answer_after_floats k) in
          require "exact first prediction" (near t.values.(0) p);
          let weights () =
            Array.concat
              (List.concat_map
                 (fun r ->
                   Array.to_list (Array.map (fun h -> Array.copy h.Gq.theta) r.models))
                 (Array.to_list t.rows))
          in
          let before = weights () in
          advance t ~action:1 ~obs;
          let mass = if obs = 1 then p else 1. -. p in
          Array.map2 (fun x y -> mass *. (x -. y)) (weights ()) before
        in
        require "no expected drift"
          (Array.for_all2 (fun x y -> near (x +. y) 0.) (trial 0) (trial 1))
      done)
    [ 0.; 0.5; 1. ]

let online () =
  let module D = Discovery in
  let c = D.candidate ~actions:2 ~dim:2 [ 0; 1 ] in
  let x = [| 1.; 0. |] and history = D.traces 2 in
  let take step action obs = D.update c ~step ~x ~history ~previous:0 ~action ~obs in
  c.head.(0) <- 0.75;
  c.u.(1) <- 0.125;
  take 0 0 0;
  c.u.(1) <- 0.;
  c.head.(0) <- 0.25;
  take 1 1 1;
  require "label uses saved guess" (near (D.share c) 0.75 && c.updates = 1);
  take 2 0 0;
  take 3 0 0;
  take 4 1 0;
  require "overlap and mismatch" (c.updates = 2 && c.successes = 1);
  let v = D.candidate ~actions:2 ~dim:2 [ 1 ] in
  let example step obs =
    let guess = D.snapshot v ~step ~x ~history ~previous:0 in
    D.label v { guess with y = 0.25; r = 0.25 } ~step ~obs
  in
  example 0 1;
  for step = 1 to D.window do
    example step 0
  done;
  require "evict the oldest match" (v.successes = 0 && near (D.share v) (-3.));
  (* A small predictable error arrives before the large initial error
     expires. It must survive eviction even when the newest error is zero. *)
  let tiny = D.candidate ~actions:2 ~dim:2 [ 1 ] in
  for step = 0 to D.window do
    let guess = D.snapshot tiny ~step ~x ~history ~previous:0 in
    let y, r =
      match step with 0 -> (0.5, 0.) | 1 -> (0x1p-32, -0x1p-32) | _ -> (0., 0.)
    in
    D.label tiny { guess with y; r } ~step ~obs:0
  done;
  require "small error survives eviction" (D.share tiny = 1.);
  let g = D.create ~policy:[| 0.5; 0.5 |] ~cap:1 ~threshold:0.1 in
  let prepare (v : D.candidate) =
    let guess = D.snapshot v ~step:0 ~x:(Array.copy v.head) ~history ~previous:0 in
    for step = 0 to D.window - 1 do
      let obs = step mod 2 in
      D.label v { guess with y = 0.5; r = float obs -. 0.5 } ~step ~obs
    done
  in
  List.iter prepare g.candidates;
  D.decide g 1000;
  require "one winner on a tie"
    (Array.length g.chain.rows = 1 && g.chain.rows.(0).path = [ 0 ]);
  require "retire winner"
    (List.for_all (fun (v : D.candidate) -> v.path <> [ 0 ]) g.candidates);
  require "reset window"
    (List.for_all (fun (v : D.candidate) -> v.updates = 0) g.candidates);
  List.iter prepare g.candidates;
  D.decide g 2000;
  require "cap refusal" (g.refused = 3 && List.length g.events = 1);
  require "relapse and strictness"
    (D.arrival [| 0.; 0.5; 0. |] 0.5 = Some 3000 && D.arrival [| 0.; 1. |] 0.5 = None);
  let counts = D.counts 1 in
  D.count counts ~previous:0 ~action:1 ~obs:1;
  D.count counts ~previous:1 ~action:1 ~obs:1;
  D.count counts ~previous:1 ~action:0 ~obs:0;
  D.count counts ~previous:0 ~action:1 ~obs:0;
  require "one-step recency and refinement"
    (counts.recent.n = 1 && D.local counts
    && D.exhausted counts ~refine:true
    && not (D.exhausted counts ~refine:false))

let startup () =
  let module D = Discovery in
  let history = D.traces 2 and x = [| 1.; 0. |] in
  let make protocol = D.candidate ~protocol ~actions:2 ~dim:2 [ 0 ] in
  let example c step =
    let s = D.snapshot c ~step ~x:(Array.copy c.head) ~history ~previous:0 in
    let obs = if step < 2 then 1 else step mod 2 in
    let y, r = if step < 2 then (0., 0.) else (0.5, float obs -. 0.5) in
    D.label c { s with y; r } ~step ~obs
  in
  let cold = make Frozen and trained = make (Discard 2) and wait = make (Delayed 2) in
  for step = 0 to D.window + 1 do
    List.iter (fun c -> example c step) [ cold; trained; wait ];
    if step = 1 then (
      require "discard excludes both outcomes and errors"
        (trained.successes = 0 && D.errors trained = (0., 0.));
      require "control delays both fits"
        (wait.head = [| 0.5; 0.5 |] && Array.for_all (( = ) 0.) wait.u && wait.fits = 0));
    if step = D.window - 1 then
      require "cold window" (near (D.share cold) (1. -. (2. /. 129.5)));
    if step = D.window then
      require "incomplete trained window" (not (D.qualifies Items.reference trained))
  done;
  require "training unchanged" (cold.head = trained.head && cold.u = trained.u);
  require "trained window"
    (trained.successes = 256
    && D.share trained = 1.
    && D.qualifies Items.reference trained
    && wait.fits = D.window);
  let overlap = D.candidate ~protocol:(Discard 1) ~actions:2 ~dim:2 [ 0; 0 ] in
  for step = 0 to 2 do
    D.update overlap ~step ~x ~history ~previous:0 ~action:0 ~obs:1
  done;
  require "warm at prediction" (overlap.fits = 2 && overlap.filled = 0);
  let policy = [| 0.5; 0.5 |] in
  let create f = f ~policy ~cap:2 ~threshold:0.1 in
  require "frozen by default"
    ((create D.create).candidates = (create (D.create_with Frozen)).candidates);
  let g = create (D.create_with (Carry 2)) in
  let first = List.hd g.candidates and other = List.nth g.candidates 1 in
  for step = 0 to D.window + 1 do
    example first step
  done;
  for step = 0 to 4 do
    example other step
  done;
  let before = D.updates g in
  D.decide g 1000;
  let survivor = List.hd g.candidates in
  require "conserve matches" (D.updates g = before && D.fits g = before);
  require "carry fits"
    (survivor.head = Array.append other.head [| 0. |]
    && survivor.u = other.u && survivor.updates = 5 && survivor.fits = 5
    && survivor.last = other.last
    && survivor.outcome = other.outcome);
  require "clear evidence"
    (survivor.matches = 0 && survivor.filled = 0 && survivor.successes = 0
    && D.errors survivor = (0., 0.));
  let child = List.nth g.candidates 1 in
  require "warm each child" (child.updates = 0 && child.protocol = Carry 2);
  let take c dim step action =
    D.update c ~step ~x:(Array.make dim 1.) ~history ~previous:0 ~action ~obs:1
  in
  take child 3 1001 0;
  require "partial before change" (child.pending <> []);
  for step = 0 to D.window - 1 do
    example survivor step
  done;
  D.decide g 2000;
  let child = List.hd g.candidates in
  require "drop pending" (child.path = [ 0; 0 ] && child.pending = []);
  if child.pending = [] then (
    take child 4 2001 0;
    require "no cross-feature label" (child.updates = 0))

let inert () =
  let head dim =
    Bank.create world (Question.one_step world) ~dim ~lambda:0.
      ~rule:(Bank.Constant 0.005)
      ~initial:(Array.init dim (fun i -> if i < 2 then 0.5 else 0.))
      ()
  in
  let small = head 2 and big = head 5 in
  List.iter
    (fun action ->
      let train h x =
        Bank.learn h ~context:x ~action ~behaviour:0.5 ~obs:action ~next_context:x;
        Bank.answer h x ~action
      in
      require "reserved slots inert"
        (train small [| 1.; 0. |] = train big [| 1.; 0.; 0.; 0.; 0. |]))
    [ 1; 0; 1; 1; 0 ]

let () =
  online ();
  startup ();
  inert ();

  ranks ();
  rest ();
  traces ();
  frozen ();
  finish ()
