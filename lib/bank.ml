(** A head of the bank: one question, answered for every first action from what a context
    lets it read.

    The head is a linear GQ(λ) learner over the context's features crossed with the
    action: a block of weights for each first action. It learns from every logged step,
    whichever action was taken. The step trains the value of the action that was taken,
    and through the trace, scaled by the ratio of the target policy to the behaviour, the
    values of the actions before it.

    A head also keeps count of what the log has shown it, and refuses a question about
    behaviour the log does not support. *)

(** How the step size of an update is chosen. *)
type rule =
  | Constant of float
  | Decay of { initial : float; half_life : float }
      (** [initial / (1 + n / half_life)] at the head's n-th update *)
  | Per_feature
      (** one over the number of updates in which the feature was active: a running mean
          when the features are cells *)

let rule_name = function
  | Constant a -> Record.exactly a
  | Decay { initial; half_life } ->
      Printf.sprintf "%s/(1+n/%s)" (Record.exactly initial) (Record.exactly half_life)
  | Per_feature -> "1/n"

type t = {
  question : Question.t;
  n_actions : int;
  dim : int;  (** how many features the context gives *)
  lambda : float;
  rule : rule;
  gq : Gq.t;
  target : float array;
  mutable gamma_previous : float;
      (** the continuation after the previous step: what the trace inherits through *)
  mutable updates : int;
  visits : int array;  (** for each feature, the updates in which it was active *)
  seen : int array;  (** for each action, the logged steps that took it *)
  continued : bool array;
      (** for each action, whether the question ever went on after it *)
}

let create (w : World.t) question ~dim ~lambda ~rule ?(initial_answer = 0.0) () =
  let n_actions = World.n_actions w in
  {
    question;
    n_actions;
    dim;
    lambda;
    rule;
    gq = Gq.create ~theta:initial_answer (dim * n_actions);
    target = Array.map Q.to_float question.target;
    gamma_previous = 0.0;
    updates = 0;
    visits = Array.make (dim * n_actions) 0;
    seen = Array.make n_actions 0;
    continued = Array.make n_actions false;
  }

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

(** Learn from one logged step: [action] was taken at [context] with probability
    [behaviour], gave [obs], and led to [next_context]. *)
let learn h ~context ~action ~behaviour ~obs ~next_context =
  let x = features h context ~action in
  let x_next = expected_features h next_context in
  let c = Q.to_float (h.question.cumulant ~action ~obs) in
  let gamma_next = Q.to_float (h.question.continues ~action ~obs) in
  let rho = h.target.(action) /. behaviour in
  Gq.trace h.gq ~x ~gamma:h.gamma_previous ~lambda:h.lambda ~rho;
  h.updates <- h.updates + 1;
  Array.iteri (fun i xi -> if xi <> 0.0 then h.visits.(i) <- h.visits.(i) + 1) x;
  let step =
    match h.rule with
    | Constant a -> fun _ -> a
    | Decay { initial; half_life } ->
        let a = initial /. (1.0 +. (float_of_int h.updates /. half_life)) in
        fun _ -> a
    | Per_feature -> fun i -> 1.0 /. float_of_int (max 1 h.visits.(i))
  in
  ignore
    (Gq.update_each h.gq ~x ~x_next ~c ~gamma_next ~lambda:h.lambda ~alpha:step
       ~alpha_w:step);
  h.gamma_previous <- gamma_next;
  h.seen.(action) <- h.seen.(action) + 1;
  if gamma_next <> 0.0 then h.continued.(action) <- true

(** Whether the log supports the question for the first action [action]: the log must hold
    at least [at_least] steps that took it, and, if the question goes on after it, as many
    steps for every action the target policy would then take. Otherwise the actions the
    log lacks are returned. *)
let support h ~action ~at_least =
  let lacking a = h.seen.(a) < at_least in
  let missing =
    if lacking action then [ action ]
    else if h.continued.(action) then
      List.filter
        (fun a -> h.target.(a) > 0.0 && lacking a)
        (List.init h.n_actions Fun.id)
    else []
  in
  if missing = [] then Ok () else Error missing

type reply = Answer of float | Refused of int list  (** the actions the log lacks *)

(** The answer for a first action, or a refusal naming what the log lacks. *)
let ask h context ~action ~at_least =
  match support h ~action ~at_least with
  | Ok () -> Answer (answer h context ~action)
  | Error missing -> Refused missing
