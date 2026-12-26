(** The two decisions of E3. A workshop keeps its convention. Every episode starts with a
    calibration (try left on red), then an independent mark. Only the evaluator sees the
    convention. The simulator samples the same branches the solver averages, with no
    intervening observations. Span is relative to the finite games and policies supplied,
    and reversal is strict at a decision if the optimal sets are disjoint. *)

type convention = Normal | Reversed
type mark = Red | Blue
type handle = Left | Right
type first = Inspect | Skip
type calibration = Opened | Shut
type history = { calibration : calibration; mark : mark }
type outcome = { first : first; handle : handle; success : bool; noise : bool }
type game = { red : Q.t; q_left : Q.t; q_right : Q.t }

let half = Q.of_ints 1 2
let fair = { red = half; q_left = Q.zero; q_right = Q.zero }

let weights a b p =
  if not (Q.is_real p && Q.leq Q.zero p && Q.leq p Q.one) then
    invalid_arg "Drawer: expected a probability";
  [ (a, p); (b, Q.sub Q.one p) ]

let binary a b p = List.filter (fun (_, p) -> Q.gt p Q.zero) (weights a b p)
let workshops = binary Normal Reversed half

let correct convention mark =
  match (convention, mark) with
  | Normal, Red | Reversed, Blue -> Left
  | Normal, Blue | Reversed, Red -> Right

let histories game convention =
  let calibration = if correct convention Red = Left then Opened else Shut in
  List.map (fun (mark, p) -> ({ calibration; mark }, p)) (binary Red Blue game.red)

let visible history = function Inspect -> Some history.mark | Skip -> None

type continuation = Fixed of handle | Informed | Remember | Random_left of Q.t
type policy = { inspect : Q.t; on_inspect : continuation; on_skip : continuation }

let policy inspect follow = { inspect; on_inspect = follow; on_skip = follow }
let informed = policy Q.one Informed
let always handle = policy Q.zero (Fixed handle)
let remember = policy Q.zero Remember
let library = [ informed; always Left; always Right ]
let firsts policy = weights Inspect Skip policy.inspect

let pulls history policy first =
  let indicated mark =
    match (history.calibration, mark) with
    | Opened, Red | Shut, Blue -> [ (Left, Q.one) ]
    | Opened, Blue | Shut, Red -> [ (Right, Q.one) ]
  in
  match if first = Inspect then policy.on_inspect else policy.on_skip with
  | Fixed h -> [ (h, Q.one) ]
  | Random_left p -> binary Left Right p
  | Remember -> indicated history.mark
  | Informed -> (
      match visible history first with
      | Some mark -> indicated mark
      | None -> binary Left Right half)

let outcomes game convention history first handle =
  let success = handle = correct convention history.mark in
  let q = match handle with Left -> game.q_left | Right -> game.q_right in
  List.map
    (fun (noise, p) -> ({ first; handle; success; noise }, p))
    (binary true false q)

type episode = { history : history; outcome : outcome; p_first : Q.t; p_pull : Q.t }
(** One realised path, with the behaviour probabilities of the two actions. [history]
    records what the actor saw at the first decision. At the second,
    [visible history outcome.first] gives the mark still in view. *)

let sample rng game convention policy =
  let draw choices = World.pick rng (List.map (fun (x, p) -> ((x, p), p)) choices) in
  let history = World.pick rng (histories game convention) in
  let first, p_first = draw (firsts policy) in
  let handle, p_pull = draw (pulls history policy first) in
  let outcome = World.pick rng (outcomes game convention history first handle) in
  { history; outcome; p_first; p_pull }

let indicator b = if b then Q.one else Q.zero
let success o = indicator o.success
let inspections o = indicator (o.first = Inspect)
let noises o = indicator o.noise

let utility ?(w = Q.zero) cost o =
  Q.sub (Q.sub (success o) (Q.mul cost (inspections o))) (Q.mul w (noises o))

let mean distribution value =
  List.fold_left (fun sum (x, p) -> Q.add sum (Q.mul p (value x))) Q.zero distribution

(** At the mark, each head answers separately for each possible first action. Average over
    the pull and its outcome before mixing the first actions. *)
let branches game convention history policy =
  List.map
    (fun (first, p) ->
      let answer goal =
        mean (pulls history policy first) (fun handle ->
            mean (outcomes game convention history first handle) goal)
      in
      (answer, p))
    (firsts policy)

let value branches goal = mean branches (fun answer -> answer goal)

let evaluate game policy goal =
  mean workshops (fun convention ->
      mean (histories game convention) (fun history ->
          value (branches game convention history policy) goal))

type forecast = { p_success : Q.t; count : Q.t }

(** Inspect, then skip, including actions of zero probability. Their exact answers exist
    even when a log could not support them. Only the mixture uses the weights. *)
let forecasts branches =
  List.map
    (fun (answer, p) -> ({ p_success = answer success; count = answer inspections }, p))
    branches

let forecast_key paths =
  List.concat_map (fun (f, p) -> [ p; f.count; f.p_success ]) (forecasts paths)

type situation = { game : game; history : history; policy : policy; goal_value : Q.t }

(** Compare any two candidate policies, even in different noise environments. The key
    omits the policy name and the world's parameters. A collision must agree on the
    observable history and every supplied head's answer. *)
let span_witness ~games ~policies ~condition ~heads goal =
  let row game convention history policy =
    let paths = branches game convention history policy in
    let goal_value = value paths goal in
    (condition history, heads paths, { game; history; policy; goal_value })
  in
  let rows =
    List.concat_map
      (fun game ->
        List.concat_map
          (fun (convention, _) ->
            List.concat_map
              (fun (history, _) -> List.map (row game convention history) policies)
              (histories game convention))
          workshops)
      games
  in
  let rec search = function
    | [] -> None
    | (h, answers, a) :: rest -> (
        let differs (h', other, b) =
          h = h'
          && List.equal Q.equal answers other
          && not (Q.equal a.goal_value b.goal_value)
        in
        match List.find_opt differs rest with
        | Some (_, _, b) -> Some (a, b)
        | None -> search rest)
  in
  search rows

type boundary = Before_mark | After_mark

(** One decision per calibration, split by mark only if the selector saw it. Each decision
    gives the distribution of histories still possible there. *)
let decisions game boundary =
  List.concat_map
    (fun (convention, _) ->
      let marks = histories game convention in
      match boundary with
      | Before_mark -> [ (convention, marks) ]
      | After_mark -> List.map (fun (h, _) -> (convention, [ (h, Q.one) ])) marks)
    workshops

(** Average the forecasts once at the selector's boundary, then reprice them. [evaluate]
    checks the averaging and repricing by scoring utility on the same branches. *)
let predictions_at game policies (convention, marks) =
  let predict policy =
    let by_mark =
      List.map (fun (h, p) -> (forecasts (branches game convention h policy), p)) marks
    in
    let average field = mean by_mark (fun heads -> mean heads field) in
    ( policy,
      { p_success = average (fun f -> f.p_success); count = average (fun f -> f.count) }
    )
  in
  List.map predict policies

let best predictions cost =
  let scores =
    List.map (fun (p, f) -> (p, Q.sub f.p_success (Q.mul cost f.count))) predictions
  in
  match scores with
  | [] -> invalid_arg "Drawer.best: empty library"
  | (_, v) :: rest ->
      let top = List.fold_left (fun acc (_, x) -> Q.max acc x) v rest in
      (top, List.filter_map (fun (p, x) -> if Q.equal x top then Some p else None) scores)

let reversal game policies boundary low high =
  List.exists
    (fun decision ->
      let predictions = predictions_at game policies decision in
      let _, before = best predictions low in
      let _, after = best predictions high in
      not (List.exists (fun p -> List.mem p after) before))
    (decisions game boundary)
