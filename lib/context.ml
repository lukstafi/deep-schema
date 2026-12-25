(** What a head may read when it answers: a machine that follows the actions and
    observations, and the features it shows.

    The same definition serves both sides. The exact statistics enumerate the machine's
    states from the kernel, and a learner steps a live copy of it along the stream. *)

type t =
  | Context : {
      name : string;
      observer : 's Exact.observer;
      dim : int;
      features : 's -> float array;
      constant : float -> float array;
          (** the weights with which a head answers the given value in every state *)
    }
      -> t

let name (Context c) = c.name
let dim (Context c) = c.dim
let constant (Context c) = c.constant
let one_hot n i = Array.init n (fun j -> if j = i then 1.0 else 0.0)

(** The current observation, as one of two cells. Observations are 0 or 1. *)
let observation =
  Context
    {
      name = "current observation";
      observer = Exact.last_observation;
      dim = 2;
      features = one_hot 2;
      constant = Array.make 2;
    }

(** One cell for each pair of current observation and previous action. *)
let observation_and_action (w : World.t) =
  let n = World.n_actions w in
  Context
    {
      name = "observation and previous action, cells";
      observer = Exact.pair Exact.last_observation Exact.last_action;
      dim = 2 * n;
      features =
        (function
        | obs, Some action -> one_hot (2 * n) ((obs * n) + action)
        | _, None -> Array.make (2 * n) 0.0);
      constant = Array.make (2 * n);
    }

(** The current observation and the previous action as features that a linear head adds
    up: a constant, the observation, and an indicator for each action but the last. An
    indicator for every action would repeat the constant, and the weights would then not
    be fixed. *)
let observation_plus_action (w : World.t) =
  let n = World.n_actions w in
  let indicators = function
    | Some action -> Array.init (n - 1) (fun a -> if a = action then 1.0 else 0.0)
    | None -> Array.make (n - 1) 0.0
  in
  Context
    {
      name = "observation and previous action, added";
      observer = Exact.pair Exact.last_observation Exact.last_action;
      dim = 2 + (n - 1);
      features =
        (fun (obs, action) ->
          Array.append [| 1.0; float_of_int obs |] (indicators action));
      (* Only the constant feature carries the answer: every feature set to it would add
         up to more wherever two are active. *)
      constant =
        (fun answer -> Array.init (2 + (n - 1)) (fun i -> if i = 0 then answer else 0.0));
    }

(** A context being stepped along a stream. *)
type live =
  | Live : {
      observer : 's Exact.observer;
      features : 's -> float array;
      mutable state : 's;
    }
      -> live

(** Start a live copy after the first step of the stream, which took [action] and gave
    [obs]. *)
let start (Context c) ~action ~obs =
  Live
    {
      observer = c.observer;
      features = c.features;
      state = c.observer.next c.observer.init ~action ~obs;
    }

let read (Live l) = l.features l.state
let advance (Live l) ~action ~obs = l.state <- l.observer.next l.state ~action ~obs
