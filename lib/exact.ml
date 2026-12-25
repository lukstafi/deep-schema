(** Exact statistics of a world under its behaviour.

    An observer is a deterministic machine that reads each action and observation and
    keeps a state: the last observation, the previous action, the exact filter's belief,
    an item. [joint] gives the distribution over pairs of observer state and hidden state
    after a number of steps from the stationary distribution. Every reference number is an
    expectation under such a distribution.

    The hidden state is stationary at every step, so the only departure from the long-run
    figures is in observer states that still depend on the start. In flip and float/reset
    that takes a window with no informative action, and its probability falls
    geometrically with the number of steps. *)

type 's observer = { init : 's; next : 's -> action:int -> obs:int -> 's }

let nothing = { init = (); next = (fun () ~action:_ ~obs:_ -> ()) }

(** The observation the previous step gave. This is what a head calls the current
    observation when it answers. *)
let last_observation = { init = 0; next = (fun _ ~action:_ ~obs -> obs) }

let last_action = { init = None; next = (fun _ ~action ~obs:_ -> Some action) }

(** The [k] previous actions, most recent first. *)
let last_actions k =
  let rec take n = function x :: rest when n > 0 -> x :: take (n - 1) rest | _ -> [] in
  { init = []; next = (fun past ~action ~obs:_ -> take k (action :: past)) }

let pair a b =
  {
    init = (a.init, b.init);
    next = (fun (x, y) ~action ~obs -> (a.next x ~action ~obs, b.next y ~action ~obs));
  }

let filter w =
  { init = Filter.prior w; next = (fun b ~action ~obs -> Filter.update w b ~action ~obs) }

(** For each observer state reached after [steps] steps, the joint probability of that
    state with each hidden state. Observer states are compared structurally. *)
let joint w observer ~steps : ('s * Q.t array) list =
  let n = w.World.n_states in
  let current = ref [ (observer.init, World.stationary w) ] in
  for _ = 1 to steps do
    let table = Hashtbl.create 64 in
    List.iter
      (fun (seen, weights) ->
        (* One call of [next] for each action and observation. *)
        let targets = Hashtbl.create 8 in
        let target action obs =
          match Hashtbl.find_opt targets (action, obs) with
          | Some t -> t
          | None ->
              let seen' = observer.next seen ~action ~obs in
              let t =
                match Hashtbl.find_opt table seen' with
                | Some t -> t
                | None ->
                    let t = Array.make n Q.zero in
                    Hashtbl.add table seen' t;
                    t
              in
              Hashtbl.add targets (action, obs) t;
              t
        in
        Array.iteri
          (fun state ws ->
            if not (Q.equal ws Q.zero) then
              Array.iteri
                (fun action pa ->
                  if not (Q.equal pa Q.zero) then
                    List.iter
                      (fun (state', obs, p) ->
                        let t = target action obs in
                        t.(state') <- Q.add t.(state') (Q.mul ws (Q.mul pa p)))
                      (w.World.kernel state action))
                w.World.policy)
          weights)
      !current;
    current := Hashtbl.fold (fun seen t acc -> (seen, t) :: acc) table []
  done;
  !current

(** True when, in every reachable situation, the filter's belief is the distribution of
    the hidden state given that belief. A filter whose arithmetic disagrees with the
    kernel fails this. A filter that ignores part of what it is shown passes: its belief
    is then right for the less it knows. Posteriors worked by hand test for that. *)
let filter_is_calibrated w ~steps =
  List.for_all
    (fun (belief, weights) ->
      let total = Rational.sum weights in
      Array.for_all2 (fun b x -> Q.equal b (Q.div x total)) belief weights)
    (joint w (filter w) ~steps)

(** The share of steps on which the most likely observation, given the observer's state
    and the action about to be taken, is not the one that comes. Observations are 0 or 1.
*)
let wrong_share w observer ~steps =
  List.fold_left
    (fun total (_, weights) ->
      let mass = Rational.sum weights in
      let wrong = ref Q.zero in
      Array.iteri
        (fun action pa ->
          let one = ref Q.zero in
          Array.iteri
            (fun state ws ->
              one := Q.add !one (Q.mul ws (World.likelihood w ~state ~action ~obs:1)))
            weights;
          wrong := Q.add !wrong (Q.mul pa (Q.min !one (Q.sub mass !one))))
        w.World.policy;
      Q.add total !wrong)
    Q.zero (joint w observer ~steps)

type 's row = { seen : 's; mass : Q.t; exact : Q.t }
(** One situation: what the observer holds, how often the situation occurs, and the exact
    filter's answer in it. *)

(** The situations for the question "take [question], see 1", asked at every step
    whichever action is then taken. *)
let rows w observer ~question ~steps =
  List.map
    (fun ((seen, belief), weights) ->
      {
        seen;
        mass = Rational.sum weights;
        exact = Filter.predict w belief ~action:question ~obs:1;
      })
    (joint w (pair observer (filter w)) ~steps)

(** D of a head that answers [answer seen]: the mean squared distance to the filter's
    answer. *)
let distance rows answer =
  List.fold_left
    (fun total r ->
      let d = Q.sub (answer r.seen) r.exact in
      Q.add total (Q.mul r.mass (Q.mul d d)))
    Q.zero rows

(** For each observer state, how often it occurs and the best answer given it alone, which
    is the mean of the filter's answer. *)
let tabular rows =
  let table = Hashtbl.create 16 in
  List.iter
    (fun r ->
      let mass, sum =
        Option.value (Hashtbl.find_opt table r.seen) ~default:(Q.zero, Q.zero)
      in
      Hashtbl.replace table r.seen (Q.add mass r.mass, Q.add sum (Q.mul r.mass r.exact)))
    rows;
  Hashtbl.fold (fun seen (mass, sum) acc -> (seen, mass, Q.div sum mass) :: acc) table []

(** D of the best head that reads the observer's state and nothing else. *)
let tabular_distance rows =
  let answers = tabular rows in
  distance rows (fun seen ->
      let _, _, answer = List.find (fun (s, _, _) -> s = seen) answers in
      answer)
