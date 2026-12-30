(* E0 items 5 and 7, and the sizes in E2. Stationary statistics use the local
   kernels. The live filter is checked separately from the documented start. *)
open Deep_schema
open Workshop
open Check

let key k = "workshop." ^ k
let check k v = Check.check k v (key k)
let pin k v = check_with_pin k v (key k)
let count k n = check k (Q.of_int n)
let name = function Convention -> "convention" | Sticking -> "sticking" | Coin -> "coin"
let kinds = [ Convention; Sticking; Coin ]
let kind w a = w.parts.(fst w.routes.(a)).kind

let host w k =
  let rec find a = if kind w a = k then a else find (a + 1) in
  find 0

(* Two independent draws from the posterior, conditional on the same history.
   Each own pull reveals the old state (a coin has only one). Both copies then
   step independently from that state. Elsewhere neither learns anything and
   each steps from its own state. Thus the chance both would open is E[p²]. *)
let moments p =
  let w = p.world in
  let n = w.n_states in
  let kernel pair action =
    let first = pair / n in
    let second = if action = elsewhere p then pair mod n else first in
    List.concat_map
      (fun (i, obs, x) ->
        List.map (fun (j, _, y) -> ((i * n) + j, obs, Q.mul x y)) (w.kernel second action))
      (w.kernel first action)
  in
  let distribution = World.stationary { w with n_states = n * n; kernel } in
  fun action ->
    let opens state = World.likelihood w ~state ~action ~obs:1 in
    let mean f =
      Rational.sum
        (Array.mapi
           (fun pair mass -> Q.mul mass (f (opens (pair / n)) (opens (pair mod n))))
           distribution)
    in
    let rel = mean (fun x _ -> x) in
    let err = Q.sub rel (mean Q.mul) in
    (rel, err, Q.mul rel (Q.sub Q.one rel))

let statistics n =
  let w = make ~drawers:n () in
  let suffix = "." ^ string_of_int n in
  require ("one action per handle" ^ suffix) (n_actions w = 2 * n);
  require ("drawer layout" ^ suffix)
    (Array.for_all Fun.id
       (Array.init (2 * n) (fun a ->
            kind w a
            = if a < n then Convention else if a < 3 * n / 2 then Sticking else Coin)));
  count ("causes" ^ suffix) (causes w);
  let per_part = Array.map moments w.parts in
  let stats = Array.map (fun (i, a) -> per_part.(i) a) w.routes in
  let of_kind k = stats.(host w k) in
  let same = Array.mapi (fun a values -> values = of_kind (kind w a)) stats in
  require ("all handles agree within each kind" ^ suffix) (Array.for_all Fun.id same);
  let mean f =
    Rational.sum (Array.mapi (fun a triple -> Q.mul w.policy.(a) (f triple)) stats)
  in
  let error = mean (fun (_, e, _) -> e) and constant = mean (fun (_, _, c) -> c) in
  let distance = Q.sub constant error in
  pin ("threshold" ^ suffix) (Q.div distance (Q.of_int 20));
  if n <= 64 then begin
    (* No answer without a history can be better after the change than before it, and the
     threshold is a share of what such an answer misses. *)
    let changed = (Workshop_change.draw w 1).after in
    let moved = Array.map moments changed.parts in
    let distances =
      Array.map
        (fun (i, a) ->
          let _, e, c = moved.(i) a in
          Q.sub c e)
        changed.routes
    in
    require
      ("a change keeps the threshold" ^ suffix)
      (changed.routes <> w.routes
      && Q.equal distance (Rational.sum (Array.map2 Q.mul changed.policy distances)))
  end;
  if n = 64 then
    List.iter
      (fun k ->
        let _, err, c = of_kind k in
        pin (name k ^ ".distance" ^ suffix) (Q.sub c err))
      [ Convention; Sticking ];
  (if n = 16 then (
     List.iter
       (fun k ->
         let rel, err, c = of_kind k in
         let field s = name k ^ "." ^ s in
         pin (field "reliability") rel;
         pin (field "error") err;
         pin (field "share") (Items.explained ~total:c ~unexplained:err))
       kinds;
     pin "error" error;
     pin "constant" constant;
     pin "distance" distance)
   else
     let rel, _, _ = of_kind Sticking in
     pin ("sticking.reliability" ^ suffix) rel);
  (of_kind, error)

let sizes () =
  let base, err = statistics 16 in
  List.iter
    (fun n ->
      let current, e = statistics n in
      let close x y = Q.leq (Q.abs (Q.sub x y)) (Q.of_ints 5 1000) in
      require
        (Printf.sprintf "scaled hazard at %d" n)
        (close e err
        && List.for_all
             (fun k ->
               let _, x, _ = current k and _, y, _ = base k in
               close x y)
             kinds))
    [ 64; 256 ];
  List.iter
    (fun group ->
      let w = make ~drawers:64 ~group () in
      count "hosts.64" (n_actions w);
      count ("causes.group." ^ string_of_int group) (causes w))
    [ 2; 4; 8; 16 ];
  let w = make ~drawers:256 () in
  let actions = n_actions w and cap = 256 / 2 in
  let pairs = 2 * actions in
  (* Last result and age, previous action, two trace rates for actions and pairs. *)
  let history = 2 + actions + (2 * (actions + pairs)) in
  let inputs = actions + 2 in
  count "heads" actions;
  count "features" (1 + cap);
  count "pairs" pairs;
  count "cell.inputs" inputs;
  count "cell.weights" (cap * inputs);
  count "cell.kib" (cap * inputs * 4 / 1024);
  count "recursion" (pairs * cap * 2);
  count "residual" (actions * history);
  check "residual.millions" (Q.of_ints (actions * history) 1_000_000);
  let full = pairs * cap * (1 + cap) in
  count "full" full;
  count "full.millions" ((full + 500_000) / 1_000_000);
  base

(* Keep just the selected parts, in mixed-radix state order. Global actions
   outside them still advance every part but show zero in this projection. *)
let project w indices =
  let size i = w.parts.(i).world.n_states in
  let kernel state action =
    let selected, local = w.routes.(action) in
    let rec rows state = function
      | [] -> [ (0, 0, Q.one) ]
      | i :: rest ->
          let p = w.parts.(i) in
          let a = if selected = i then local else elsewhere p in
          let others = rows (state / size i) rest in
          List.concat_map
            (fun (s, o, x) ->
              List.map (fun (t, u, y) -> (s + (size i * t), o + u, Q.mul x y)) others)
            (p.world.kernel (state mod size i) a)
    in
    rows state indices
  in
  {
    World.name = "projection";
    n_states = List.fold_left (fun n i -> n * size i) 1 indices;
    actions = Array.init (n_actions w) string_of_int;
    policy = w.policy;
    kernel;
  }

let empty = Items.{ trials = Q.zero; successes = Q.zero }

let add (a : Items.evidence) (b : Items.evidence) =
  Items.{ trials = Q.add a.trials b.trials; successes = Q.add a.successes b.successes }

let evidence world ~host situations keep =
  List.fold_left
    (fun e (seen, weights) ->
      if not (keep seen) then e
      else
        let successes = Filter.predict world weights ~action:host ~obs:1 in
        add e { trials = Rational.sum weights; successes })
    empty situations

(* Conditioning on the action history makes the parts independent. Marginalising
   it does not: a pull cannot disarm two different sticking drawers at once. *)
let cells w ~host =
  let i, _ = w.routes.(host) in
  let observer = Exact.pair Exact.last_action Exact.last_observation in
  let by_part =
    Array.mapi
      (fun j _ ->
        let world = project w (if i = j then [ i ] else [ i; j ]) in
        let joint = Exact.joint world observer ~steps:1 in
        fun obs ->
          evidence world ~host joint (function
            | Some a, o -> o = obs && fst w.routes.(a) = j
            | None, _ -> false))
      w.parts
  in
  List.map
    (fun o -> Array.fold_left (fun e previous -> add e (previous o)) empty by_part)
    [ 0; 1 ]

let verdicts base =
  let w = make ~drawers:16 () in
  List.iter
    (fun k ->
      let action = host w k in
      let i, local = w.routes.(action) in
      let part = w.parts.(i).world in
      let window = n_actions w in
      let recent =
        Exact.joint part (Exact.last_activation ~host:local ~window) ~steps:window
      in
      let after =
        evidence part ~host:local recent (function Some (1, _) -> true | _ -> false)
      in
      let observed = cells w ~host:action in
      let rel, unexplained, constant = base k in
      let open Items in
      let all = { trials = Q.one; successes = rel } in
      let sum f = Rational.sum (Array.of_list (List.map f observed)) in
      require
        (name k ^ " observation masses")
        (Q.equal (sum (fun e -> e.trials)) Q.one
        && Q.equal (sum (fun e -> e.successes)) rel);
      let total = sum (fun e -> Q.mul e.successes (Q.sub Q.one (reliability e))) in
      require
        (name k ^ " observation effect")
        (if k = Sticking then Q.lt total constant else Q.equal total constant);
      let share = explained ~total ~unexplained in
      if k = Sticking then pin "sticking.share.observation" share
      else check (name k ^ ".share") share;
      let local = local_consistency reference all ~recent:after
      and exhausted = exhausted_context reference all ~cells:observed
      and residual = predictable_residual reference all ~total ~unexplained in
      require
        (name k ^ " verdicts")
        ((local, exhausted, residual) = (k = Convention, true, k <> Coin));
      require
        (name k ^ " soon after success")
        (Q.compare (reliability after) rel
        = match k with Convention -> 1 | Sticking -> -1 | Coin -> 0))
    kinds

let flat_check () =
  let w = make ~drawers:8 () in
  let flat = project w (List.init (Array.length w.parts) Fun.id) in
  World.validate flat;
  let product belief =
    Array.fold_right
      (fun marginal acc ->
        let n = Array.length marginal in
        Array.init (n * Array.length acc) (fun s -> Q.mul marginal.(s mod n) acc.(s / n)))
      belief [| Q.one |]
  in
  let rec agrees b full depth =
    Array.for_all2 Q.equal (product b) full
    && (depth = 0
       || Array.for_all Fun.id
            (Array.init (n_actions w) (fun action ->
                 Q.equal (predict w b ~action) (Filter.predict flat full ~action ~obs:1)
                 && List.for_all
                      (fun obs ->
                        agrees (update w b ~action ~obs)
                          (Filter.update flat full ~action ~obs)
                          (depth - 1))
                      (Question.outcomes flat full ~action))))
  in
  let b = prior w in
  require "product posterior through two pulls" (agrees b (product b) 2);
  let joint = Exact.joint flat Exact.last_observation ~steps:1 in
  require "observation cells match flat stationary joint"
    (Array.for_all Fun.id
       (Array.init (n_actions w) (fun host ->
            cells w ~host
            = List.map (fun obs -> evidence flat ~host joint (( = ) obs)) [ 0; 1 ])))

let histories () =
  let w = make ~drawers:16 () in
  let b = prior w in
  let yes = update w b ~action:0 ~obs:1 and no = update w b ~action:0 ~obs:0 in
  let at b action value = Q.equal (predict w b ~action) value in
  require "convention reads the observation"
    (at yes 0 (Q.of_ints 99 100) && at no 0 (Q.of_ints 1 100));
  require "both marks and handles share a convention"
    (Array.for_all Fun.id
       (Array.init 8 (fun a ->
            at yes a (Q.of_ints (if List.mem a [ 0; 3; 4; 7 ] then 99 else 1) 100)))
    && at yes 8 half);
  require "all sticking drawers start armed" (at b 16 Q.one && at b 23 Q.one);
  require "a first sticking failure is impossible"
    (match update w b ~action:16 ~obs:0 with
    | exception Invalid_argument _ -> true
    | _ -> false);
  let pulled = update w b ~action:16 ~obs:1 in
  require "immediate rearming on both handles"
    (at pulled 16 (Q.of_ints 1 16) && at pulled 17 (Q.of_ints 1 16) && at pulled 18 Q.one);
  let rec ages k c s r u =
    k > 200
    || at c 0 (Q.mul half (Q.add Q.one r))
       && at s 16 (Q.sub Q.one u)
       && at c 24 half
       && ages (k + 1)
            (update w c ~action:24 ~obs:0)
            (update w s ~action:24 ~obs:1)
            (Q.mul r (Q.of_ints 98 100))
            (Q.mul u (Q.of_ints 15 16))
  in
  require "idle steps age every cause"
    (ages 1 yes pulled (Q.of_ints 98 100) (Q.of_ints 15 16));
  (* A constant observation conveys nothing. Otherwise both benchmarks
     reset to the same next state for every possible observation. *)
  let actions_suffice (world : World.t) =
    Array.for_all Fun.id
      (Array.mapi
         (fun a _ ->
           let rows =
             List.concat_map (fun s -> world.kernel s a) (List.init world.n_states Fun.id)
           in
           let state, obs, _ = List.hd rows in
           List.for_all (fun (_, o, _) -> o = obs) rows
           || List.for_all (fun (s, _, _) -> s = state) rows)
         world.actions)
  in
  require "actions determine the benchmark beliefs"
    (actions_suffice Flip.world
    && actions_suffice Float_reset.world
    && not (actions_suffice w.parts.(0).world))

let stream n =
  let w = make ~drawers:n () in
  Array.iter (fun p -> World.validate p.world) w.parts;
  let head =
    Bank.one_step ~policy:w.policy ~dim:1 ~rule:Bank.Per_feature ~initial:[| 0.5 |] ()
  in
  let rng () = Random.State.make [| 19 |] in
  let r = rng () and replay = rng () in
  let rec loop state b steps =
    let targets = answers w b in
    let d =
      Array.mapi
        (fun action p ->
          let raw = Bank.answer head [| 1. |] ~action in
          (raw -. p) ** 2.)
        targets
    in
    let action = sample_action r w in
    let next, obs = sample r w ~state ~action in
    let posterior = update w b ~action ~obs in
    action = sample_action replay w
    && (next, obs) = sample replay w ~state ~action
    && Array.for_all Fun.id
         (Array.mapi
            (fun i s ->
              let part = w.parts.(i) in
              let selected, a = w.routes.(action) in
              let local = if selected = i then a else elsewhere part in
              Q.gt posterior.(i).(s) Q.zero
              && List.exists
                   (fun (t, o, _) -> t = s && o = if selected = i then obs else 0)
                   (part.world.kernel state.(i) local))
            next)
    && Array.for_all Fun.id
         (Array.mapi
            (fun a score ->
              let diff = Q.sub half (predict w b ~action:a) in
              abs_float (score -. Q.to_float (Q.mul diff diff)) < 1e-12)
            d)
    && (steps = 1 || loop next posterior (steps - 1))
  in
  let state = start r w in
  require
    (Printf.sprintf "replay, kernel support and pre-pull bank scores at %d" n)
    (state = start replay w && loop state (prior w) 64)

let () =
  histories ();
  flat_check ();
  List.iter stream [ 16; 64; 256 ];
  verdicts (sizes ());
  finish ()
