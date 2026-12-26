(** A question a head answers: what a way of behaving would show.

    A question names an outcome to add up, when to stop, and how to behave after the first
    action. A head answers it for each first action: the expected sum of [cumulant] from
    that action on, following [target] afterwards, until [continues] is zero.

    The outcome and the stopping rule read the action taken and the observation it gave,
    since those are all a learner sees of a step. The target policy does not read the
    history. *)

type t = {
  name : string;
  cumulant : action:int -> obs:int -> Q.t;
  continues : action:int -> obs:int -> Q.t;
      (** the continuation after this step: zero ends the question *)
  target : Q.t array;  (** the probability the target policy gives each action *)
}

(** 1 when the observation is 1 and 0 otherwise, whatever else a world can show. *)
let shows_one obs = if obs = 1 then Q.one else Q.zero

(** "Take this action, see 1." It stops after one step, so the target policy never acts.
*)
let one_step_for_policy policy =
  {
    name = "see 1";
    cumulant = (fun ~action:_ ~obs -> shows_one obs);
    continues = (fun ~action:_ ~obs:_ -> Q.zero);
    target = policy;
  }

let one_step (w : World.t) = one_step_for_policy w.policy

(** "Take this action, then take [follow]: does [follow] show 1?" For the first action
    [follow] itself this is the one-step question. For any other it runs for two steps. *)
let then_take (w : World.t) ~follow =
  {
    name = Printf.sprintf "then %s, see 1" w.actions.(follow);
    cumulant = (fun ~action ~obs -> if action = follow then shows_one obs else Q.zero);
    continues = (fun ~action ~obs:_ -> if action = follow then Q.zero else Q.one);
    target =
      Array.init (World.n_actions w) (fun a -> if a = follow then Q.one else Q.zero);
  }

(** The observations [action] can give from the states [belief] allows. *)
let outcomes (w : World.t) (belief : Filter.belief) ~action =
  let seen = ref [] in
  Array.iteri
    (fun state b ->
      if not (Q.equal b Q.zero) then
        List.iter
          (fun (_, obs, _) -> if not (List.mem obs !seen) then seen := obs :: !seen)
          (w.kernel state action))
    belief;
  List.sort compare !seen

(** The exact answer for the first action [action], given the filter's belief. [depth] is
    how many steps the question may run. Raises [Invalid_argument] if it would run longer.
*)
let rec exact (w : World.t) q (belief : Filter.belief) ~action ~depth =
  if depth <= 0 then invalid_arg "Question.exact: the question runs past the depth given";
  List.fold_left
    (fun total obs ->
      let p = Filter.predict w belief ~action ~obs in
      let gamma = q.continues ~action ~obs in
      let later =
        if Q.equal gamma Q.zero then Q.zero
        else
          let belief' = Filter.update w belief ~action ~obs in
          let value = ref Q.zero in
          Array.iteri
            (fun next pi ->
              if not (Q.equal pi Q.zero) then
                value :=
                  Q.add !value
                    (Q.mul pi (exact w q belief' ~action:next ~depth:(depth - 1))))
            q.target;
          Q.mul gamma !value
      in
      Q.add total (Q.mul p (Q.add (q.cumulant ~action ~obs) later)))
    Q.zero (outcomes w belief ~action)
