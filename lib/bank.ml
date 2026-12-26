(** A head of the bank: one question, answered for every first action from what a context
    lets it read.

    The head is a linear GQ(λ) learner over the context's features crossed with the
    action: a block of weights for each first action. It learns from every logged step,
    whichever action was taken. The step trains the value of the action that was taken,
    and through the trace, scaled by the ratio of the target policy to the behaviour, the
    values of the actions before it.

    Support covers one or two consecutive logged steps. By default a situation is the
    whole feature vector, matched exactly. Two situations can share weights without
    sharing support. Only continuations seen in the log count: an unobserved branch is
    invisible, even if the world allows it. Log steps in order and call {!break_pair}
    across gaps or independent logs. *)

(** How the step size of an update is chosen. *)
type rule =
  | Constant of float
  | Decay of { initial : float; half_life : float }
      (** [initial / (1 + n / half_life)] at the head's n-th update *)
  | Per_feature
      (** one over the number of updates in which the feature was active: a running mean
          when the features are cells *)

(** [updates] includes the example about to be learned, for heads and sources alike. *)
let decay ~initial ~half_life ~updates =
  initial /. (1.0 +. (float_of_int updates /. half_life))

let rule_name = function
  | Constant a -> Record.exactly a
  | Decay { initial; half_life } ->
      Printf.sprintf "%s/(1+n/%s)" (Record.exactly initial) (Record.exactly half_life)
  | Per_feature -> "1/n"

type evidence = {
  mutable steps : int;
  following : (float array, int array) Hashtbl.t;
      (** At each successor where the question continued, counts by next action. *)
}

type t = {
  question : Question.t;
  n_actions : int;
  dim : int;  (** how many features the context gives *)
  lambda : float;
  rule : rule;
  correction : bool;
  gq : Gq.t;
  target : float array;
  mutable gamma_previous : float;
      (** the continuation after the previous step: what the trace inherits through *)
  mutable updates : int;
  visits : int array;  (** for each feature, the updates in which it was active *)
  situation : float array -> float array;
  seen : (float array, evidence array) Hashtbl.t;
  mutable pending : (float array * int array) option;
      (** The last step may still need its successor's action. *)
}

(** [initial] gives the starting weights of one action's block, the same for every action:
    {!Context.constant} for a head that should start at one answer everywhere. Zero when
    absent. The correction to the primary weights is on by default. For sources that
    append learned values, [situation] can select the discrete features on which to claim
    support. It must be a fixed function of the context alone. *)
let create_for_actions ~n_actions (question : Question.t) ~dim ~lambda ~rule ?initial
    ?(correction = true) ?(situation = Fun.id) () =
  let gq = Gq.create ~theta:0.0 (dim * n_actions) in
  Option.iter
    (fun block ->
      if Array.length block <> dim then
        invalid_arg "Bank.create: the initial weights must be one for each feature";
      for action = 0 to n_actions - 1 do
        Array.blit block 0 gq.theta (action * dim) dim
      done)
    initial;
  {
    question;
    n_actions;
    dim;
    lambda;
    rule;
    correction;
    gq;
    target = Array.map Q.to_float question.target;
    gamma_previous = 0.0;
    updates = 0;
    visits = Array.make (dim * n_actions) 0;
    situation;
    seen = Hashtbl.create 8;
    pending = None;
  }

let create w = create_for_actions ~n_actions:(World.n_actions w)

(** The one-step bank for a factored world needs only its action policy. *)
let one_step ~policy =
  create_for_actions ~n_actions:(Array.length policy)
    (Question.one_step_for_policy policy)
    ~lambda:0.

(** The context's features placed in the block of [action]. *)
let features h context ~action =
  let x = Array.make (h.dim * h.n_actions) 0.0 in
  Array.blit context 0 x (action * h.dim) h.dim;
  x

(** The features the target policy expects at a context: each action's block weighted by
    the probability the policy gives it. *)
let expected_features h context =
  let x = Array.make (h.dim * h.n_actions) 0.0 in
  Array.iteri
    (fun action pi ->
      if pi <> 0.0 then
        Array.iteri (fun i c -> x.((action * h.dim) + i) <- pi *. c) context)
    h.target;
  x

(** The head's raw answer for a first action. It is linear and can leave the unit
    interval. *)
let answer h context ~action = Gq.answer h.gq (features h context ~action)

(** A caller may reuse its feature buffers. Keep a snapshot as the key. *)
let entry table context make =
  match Hashtbl.find_opt table context with
  | Some value -> value
  | None ->
      let value = make () in
      Hashtbl.add table (Array.copy context) value;
      value

(** Break adjacency for support alone. Counts, weights and traces stay intact. *)
let break_pair h = h.pending <- None

let record h context action continues next_context =
  let context = h.situation context in
  (match h.pending with
  | Some (expected, counts) when expected = context ->
      counts.(action) <- counts.(action) + 1
  | _ -> ());
  let actions =
    entry h.seen context (fun () ->
        Array.init h.n_actions (fun _ -> { steps = 0; following = Hashtbl.create 2 }))
  in
  let evidence = actions.(action) in
  evidence.steps <- evidence.steps + 1;
  (* Register even the last continuing step of a log. Until its successor acts,
     it contributes no pair. *)
  h.pending <-
    (if continues then
       let next_context = h.situation next_context in
       let counts =
         entry evidence.following next_context (fun () -> Array.make h.n_actions 0)
       in
       Some (Array.copy next_context, counts)
     else None)

(** Learn from one logged step: [action] was taken at [context] with probability
    [behaviour], gave [obs], and led to [next_context]. *)
let learn h ~context ~action ~behaviour ~obs ~next_context =
  let x = features h context ~action in
  let x_next = expected_features h next_context in
  let c = Q.to_float (h.question.cumulant ~action ~obs) in
  let continuation = h.question.continues ~action ~obs in
  let gamma_next = Q.to_float continuation in
  let rho = h.target.(action) /. behaviour in
  Gq.trace h.gq ~x ~gamma:h.gamma_previous ~lambda:h.lambda ~rho;
  h.updates <- h.updates + 1;
  Array.iteri (fun i xi -> if xi <> 0.0 then h.visits.(i) <- h.visits.(i) + 1) x;
  let step =
    match h.rule with
    | Constant a -> fun _ -> a
    | Decay { initial; half_life } ->
        let a = decay ~initial ~half_life ~updates:h.updates in
        fun _ -> a
    | Per_feature -> fun i -> 1.0 /. float_of_int (max 1 h.visits.(i))
  in
  ignore
    (Gq.update_each ~correction:h.correction h.gq ~x ~x_next ~c ~gamma_next
       ~lambda:h.lambda ~alpha:step ~alpha_w:step);
  h.gamma_previous <- gamma_next;
  record h context action (not (Q.equal continuation Q.zero)) next_context

(** Require [at_least] visits to this first action here. For each distinct continuing
    successor, require as many adjacent pairs for each action the target can take there.
    Report the first action if short, otherwise the missing target actions. *)
let support_in h situation ~action ~at_least =
  if at_least <= 0 then Ok ()
  else
    match Hashtbl.find_opt h.seen situation with
    | None -> Error [ action ]
    | Some actions -> (
        let evidence = actions.(action) in
        if evidence.steps < at_least then Error [ action ]
        else
          let lacking a =
            Q.gt h.question.target.(a) Q.zero
            && Seq.exists
                 (fun counts -> counts.(a) < at_least)
                 (Hashtbl.to_seq_values evidence.following)
          in
          match List.filter lacking (List.init h.n_actions Fun.id) with
          | [] -> Ok ()
          | missing -> Error missing)

let support h context ~action ~at_least =
  support_in h (h.situation context) ~action ~at_least

(** E1 scores every first action in every logged situation. Count a first action once if
    any of those situations lacks support. *)
let refused_actions h ~at_least =
  let refused action =
    Seq.exists
      (fun situation -> support_in h situation ~action ~at_least <> Ok ())
      (Hashtbl.to_seq_keys h.seen)
  in
  List.length (List.filter refused (List.init h.n_actions Fun.id))

type reply = Answer of float | Refused of int list  (** the actions the log lacks *)

(** The answer for a first action, or a refusal naming what the log lacks. *)
let ask h context ~action ~at_least =
  match support h context ~action ~at_least with
  | Ok () -> Answer (answer h context ~action)
  | Error missing -> Refused missing
