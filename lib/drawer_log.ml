(** E3 on realised pairs only. At a given mark and first action the next observation is
    certain. Thus each continuation selects one fixed target head, including a distinct
    coin head for informed skip. This reduction would fail with a random intervening
    observation. The predictor may retain a mark the policy cannot see. Only the policy
    determines the target. *)

open Drawer

type source = Visible | History
type goal = Success | Count | Noise | Utility of Q.t * Q.t

let low = Q.of_ints 1 5
let high = Q.of_ints 4 5
let threshold = 30
let schedule = Bank.Decay { initial = 0.1; half_life = 1000. }
let first_id = function Inspect -> 0 | Skip -> 1
let pull_id = function Left -> 2 | Right -> 3
let actions = [| "inspect"; "skip"; "left"; "right" |]
let cell h = (if h.calibration = Opened then 0 else 2) + if h.mark = Red then 0 else 1
let dim = 12
let cells = Array.init dim (fun i -> Array.init dim (fun j -> if i = j then 1. else 0.))
let mark h = cells.(cell h)

let pull_cell source h first =
  match (first, source) with
  | Inspect, _ -> 4 + cell h
  | Skip, History -> 8 + cell h
  | Skip, Visible -> if h.calibration = Opened then 8 else 10

(* The two-head allocation uses a prefix of these indices, so the
   optional coin target must come last. *)
let left_target = 0
let right_target = 1
let coin_target = 2

let target h p first =
  match pulls h p first with
  | [ (Left, _) ] -> left_target
  | [ (Right, _) ] -> right_target
  | [ (Left, l); (Right, r) ] when Q.equal l half && Q.equal r half -> coin_target
  | _ -> invalid_arg "E3 expects a fixed pull or a fair coin"

let question goal index : Question.t =
  let cumulant ~action ~obs =
    let count = indicator (action = first_id Inspect)
    and success = indicator (obs land 1 <> 0)
    and noise = indicator (obs land 2 <> 0) in
    match goal with
    | Success -> success
    | Count -> count
    | Noise -> noise
    | Utility (cost, w) -> Q.sub (Q.sub success (Q.mul cost count)) (Q.mul w noise)
  in
  let left =
    if index = left_target then Q.one
    else if index = right_target then Q.zero
    else if index = coin_target then half
    else invalid_arg "E3: unknown target"
  in
  {
    name = "drawer";
    cumulant;
    continues = (fun ~action ~obs:_ -> indicator (action < 2));
    target = [| Q.zero; Q.zero; left; Q.sub Q.one left |];
  }

let heads ?(coin = false) ?(rule = schedule) lambda goal =
  Array.init
    (if coin then 3 else 2)
    (fun i ->
      Bank.create_for_actions ~n_actions:(Array.length actions) (question goal i) ~dim
        ~lambda ~rule ())

(** Change rewards between episodes, carrying both weight vectors and the step clock. The
    old critic is scored before continuing it. *)
let reprice heads goal =
  Array.mapi (fun i (h : Bank.t) -> { h with question = question goal i }) heads

let terminal = Array.make dim 0.

let train source e groups =
  let o = e.outcome in
  let pull = cells.(pull_cell source e.history o.first) in
  let step context action p obs next_context =
    let behaviour = Q.to_float p in
    List.iter
      (Array.iter (fun h -> Bank.learn h ~context ~action ~behaviour ~obs ~next_context))
      groups
  in
  step (mark e.history) (first_id o.first) e.p_first 0 pull;
  step pull (pull_id o.handle) e.p_pull
    (Bool.to_int o.success + (2 * Bool.to_int o.noise))
    terminal

let answer heads h p first =
  Bank.answer heads.(target h p first) (mark h) ~action:(first_id first)

let support heads h p first =
  Bank.support
    heads.(target h p first)
    (mark h) ~action:(first_id first) ~at_least:threshold

(** Each library member takes a deterministic first action. Choose once, after averaging
    its answers over the independent fair mark. *)
let start p =
  if Q.equal p.inspect Q.one then Inspect
  else if Q.equal p.inspect Q.zero then Skip
  else invalid_arg "E3 expects a deterministic first action"

let marks calibration = [ { calibration; mark = Red }; { calibration; mark = Blue } ]

let before calibration policies predict =
  List.map
    (fun p ->
      let first = start p in
      let score colour = predict { calibration; mark = colour } p first in
      (p, (score Red +. score Blue) /. 2.))
    policies

let covered heads calibration policies =
  List.for_all
    (fun p ->
      List.for_all (fun h -> support heads h p (start p) = Ok ()) (marks calibration))
    policies

type transition = { next : int; inspection : float }
(** A one-step table fitted on full histories. The successor of a first cell and action is
    deterministic. Record it and its inspection cost, then fit success by successor and
    handle. *)

type model = { next : transition option array array; pulls : (int * int) array array }

let model () =
  { next = Array.make_matrix 4 2 None; pulls = Array.make_matrix dim 2 (0, 0) }

let fit m e =
  let o = e.outcome in
  let next = pull_cell History e.history o.first in
  m.next.(cell e.history).(first_id o.first) <-
    Some { next; inspection = Q.to_float (inspections o) };
  let a = pull_id o.handle - 2 in
  let n, s = m.pulls.(next).(a) in
  m.pulls.(next).(a) <- (n + 1, s + Bool.to_int o.success)

let solve m cost h p first =
  let t = Option.get m.next.(cell h).(first_id first) in
  let pull handle =
    let n, s = m.pulls.(t.next).(pull_id handle - 2) in
    if n < threshold then invalid_arg "unsupported model pull";
    float s /. float n
  in
  List.fold_left
    (fun v (a, prob) -> v +. (Q.to_float prob *. pull a))
    0. (pulls h p first)
  -. (cost *. t.inspection)

let winner = function
  | [] -> invalid_arg "empty library"
  | x :: xs ->
      List.fold_left
        (fun ((_, best) as old) ((_, v) as item) -> if v > best then item else old)
        x xs
      |> fst

(** Every strict oracle comparison must hold. An estimated tie cannot resolve a strict
    order. *)
let ranked oracle estimates =
  List.for_all
    (fun (p, v) ->
      List.for_all
        (fun (q, u) -> v <= u || List.assoc p estimates > List.assoc q estimates)
        oracle)
    oracle

type recovery = { mutable first : int option; mutable since : int option }

let recovery () = { first = None; since = None }

let observe r n correct =
  if correct then (
    if r.first = None then r.first <- Some n;
    if r.since = None then r.since <- Some n)
  else r.since <- None
