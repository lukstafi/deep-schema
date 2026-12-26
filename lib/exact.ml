(** Exact statistics of a world under its behaviour.

    An observer is a deterministic machine that reads each action and observation and
    keeps a state: the last observation, the previous action, the exact filter's belief,
    an item. [joint] gives the distribution over pairs of observer state and hidden state
    after a number of steps from the stationary distribution. Every reference number is an
    expectation under such a distribution.

    The hidden state is stationary at every step, so the only departure from the long-run
    figures is in observer states that still depend on the start. In flip and float/reset
    that takes a window with no informative action, and its probability falls
    geometrically with the number of steps.

    [last_activation] measures the gap from the most recent trial of one host.
    [outcome_variance] accepts rows for any binary outcome, including a longer question.
    Neither requires a learner. *)

type 's observer = { init : 's; next : 's -> action:int -> obs:int -> 's }

let nothing = { init = (); next = (fun () ~action:_ ~obs:_ -> ()) }

(** The observation the previous step gave. This is what a head calls the current
    observation when it answers. *)
let last_observation = { init = 0; next = (fun _ ~action:_ ~obs -> obs) }

let last_action = { init = None; next = (fun _ ~action ~obs:_ -> Some action) }

(** At the next decision a just-taken host action is one step old. Older trials outside
    the window cannot contribute to local consistency. *)
let last_activation ~host ~window =
  if window < 1 then invalid_arg "Exact.last_activation: empty window";
  {
    init = None;
    next =
      (fun last ~action ~obs ->
        if action = host then Some (obs, 1)
        else
          match last with
          | Some (z, age) when age < window -> Some (z, age + 1)
          | _ -> None);
  }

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
    state with each hidden state. Observer states are compared structurally. With [limit],
    raises [Invalid_argument] as soon as any step would hold more observer states than
    that, before they are built. *)
let joint ?limit w observer ~steps : ('s * Q.t array) list =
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
                    (match limit with
                    | Some most when Hashtbl.length table >= most ->
                        invalid_arg "Exact.joint: more observer states than the limit"
                    | _ -> ());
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

(** The filter's expected squared error against a binary outcome. *)
let outcome_variance rows =
  List.fold_left
    (fun sum r -> Q.add sum (Q.mul r.mass (Q.mul r.exact (Q.sub Q.one r.exact))))
    Q.zero rows

(** {1 Questions that run for more than one step} *)

(** The situations for a question and one first action: what the observer holds, how often
    the situation occurs, and the exact answer in it. *)
let question_rows w observer (q : Question.t) ~action ~depth ~steps =
  List.map
    (fun ((seen, belief), weights) ->
      {
        seen;
        mass = Rational.sum weights;
        exact = Question.exact w q belief ~action ~depth;
      })
    (joint w (pair observer (filter w)) ~steps)

(** Where a linear GQ(λ) head settles: the weights θ with E[e (c + γ' θ·x' - θ·x)] = 0
    over the behaviour's stream, where e is the trace.

    The head reads [features] of the observer's state, crossed with the action as in
    {!Bank}. The expectation is taken by carrying the trace in the observer, so it is
    exact when the trace takes finitely many values, as it does for a question that the
    target policy ends within a few steps. [limit] bounds the situations held at any step
    of the enumeration, which stops with [Invalid_argument] when it is passed.

    A feature that is never active is left at zero. Raises [Invalid_argument] when the
    remaining equations do not fix the weights. *)
let settles (w : World.t) observer ~features ~dim (q : Question.t) ~lambda ~steps
    ?(limit = 20_000) () =
  let n_actions = World.n_actions w in
  let size = dim * n_actions in
  let policy = Array.map Q.to_float w.policy in
  let target = Array.map Q.to_float q.target in
  let cross context action =
    let x = Array.make size 0.0 in
    Array.blit context 0 x (action * dim) dim;
    x
  in
  let expected context =
    let x = Array.make size 0.0 in
    Array.iteri
      (fun action pi ->
        if pi <> 0.0 then
          Array.iteri (fun i c -> x.((action * dim) + i) <- pi *. c) context)
      target;
    x
  in
  (* The observer's state with the trace so far and the continuation it inherits through. *)
  let tracing =
    {
      init = (observer.init, Array.make size 0.0, 0.0);
      next =
        (fun (seen, e, gamma) ~action ~obs ->
          let x = cross (features seen) action in
          let rho = target.(action) /. policy.(action) in
          ( observer.next seen ~action ~obs,
            Array.mapi (fun i xi -> xi +. (gamma *. lambda *. rho *. e.(i))) x,
            Q.to_float (q.continues ~action ~obs) ));
    }
  in
  let situations = joint ~limit w tracing ~steps in
  let a = Array.make_matrix size size 0.0 and b = Array.make size 0.0 in
  let used = Array.make size false in
  List.iter
    (fun ((seen, e, gamma), weights) ->
      Array.iteri
        (fun state ws ->
          if not (Q.equal ws Q.zero) then
            Array.iteri
              (fun action mu ->
                if mu <> 0.0 then
                  List.iter
                    (fun (_, obs, p) ->
                      let weight = Q.to_float ws *. mu *. Q.to_float p in
                      let x = cross (features seen) action in
                      let rho = target.(action) /. mu in
                      let e' =
                        Array.mapi (fun i xi -> xi +. (gamma *. lambda *. rho *. e.(i))) x
                      in
                      let x' = expected (features (observer.next seen ~action ~obs)) in
                      let c = Q.to_float (q.cumulant ~action ~obs) in
                      let gamma' = Q.to_float (q.continues ~action ~obs) in
                      for i = 0 to size - 1 do
                        if e'.(i) <> 0.0 then begin
                          used.(i) <- true;
                          b.(i) <- b.(i) +. (weight *. e'.(i) *. c);
                          for j = 0 to size - 1 do
                            a.(i).(j) <-
                              a.(i).(j)
                              +. (weight *. e'.(i) *. (x.(j) -. (gamma' *. x'.(j))))
                          done
                        end
                      done)
                    (w.kernel state action))
              policy)
        weights)
    situations;
  (* Solve a θ = b on the features that are ever active. *)
  let active = List.filter (fun i -> used.(i)) (List.init size Fun.id) in
  let rows =
    List.map (fun i -> Array.of_list (List.map (fun j -> a.(i).(j)) active)) active
  in
  let solved =
    Linear.solve (Array.of_list rows) (Array.of_list (List.map (fun i -> b.(i)) active))
  in
  let theta = Array.make size 0.0 in
  List.iteri (fun k i -> theta.(i) <- solved.(k)) active;
  theta

(** D of a head with weights [theta], for each first action: the mean squared distance
    between its answer and the exact one, over the situations the world reaches. *)
let distance_of_weights (w : World.t) observer ~features ~dim (q : Question.t) theta
    ~depth ~steps =
  let n_actions = World.n_actions w in
  let d = Array.make n_actions 0.0 in
  List.iter
    (fun ((seen, belief), weights) ->
      let mass = Q.to_float (Rational.sum weights) in
      let context = features seen in
      for action = 0 to n_actions - 1 do
        let answer = ref 0.0 in
        Array.iteri
          (fun i c -> answer := !answer +. (theta.((action * dim) + i) *. c))
          context;
        let exact = Q.to_float (Question.exact w q belief ~action ~depth) in
        d.(action) <- d.(action) +. (mass *. ((!answer -. exact) ** 2.0))
      done)
    (joint w (pair observer (filter w)) ~steps);
  d

(** The share of steps on which a head with weights [theta], asked the one-step question
    about the action taken, calls the wrong observation. It says 1 when its answer is
    above one half. *)
let wrong_share_of_weights (w : World.t) observer ~features ~dim theta ~steps =
  List.fold_left
    (fun total (seen, weights) ->
      let mass = Q.to_float (Rational.sum weights) in
      let context = features seen in
      let wrong = ref 0.0 in
      Array.iteri
        (fun action mu ->
          let answer = ref 0.0 in
          Array.iteri
            (fun i c -> answer := !answer +. (theta.((action * dim) + i) *. c))
            context;
          let one = ref 0.0 in
          Array.iteri
            (fun state ws ->
              one :=
                !one
                +. (Q.to_float ws *. Q.to_float (World.likelihood w ~state ~action ~obs:1)))
            weights;
          wrong :=
            !wrong +. (Q.to_float mu *. if !answer > 0.5 then mass -. !one else !one))
        w.policy;
      total +. !wrong)
    0.0 (joint w observer ~steps)
