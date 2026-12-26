(** One linear GQ(λ) head on float64 arrays.

    The update follows the GQ quick reference, equations 1 to 6, with unit interest. Every
    right-hand side is computed from the old weights:

    {v
    e      = x + γ(s) λ ρ e_previous
    δ      = c + γ(s') dot(θ, x') - dot(θ, x)
    θ_next = θ + α   [δ e - γ(s') (1 - λ) dot(w, e) x']
    w_next = w + α_w [δ e - dot(w, x) x]
    v}

    A one-step question ends at once: γ(s') is zero, the trace is x and δ is the outcome
    minus the answer. *)

type t = {
  theta : float array;  (** the weights that answer the question *)
  w : float array;  (** the auxiliary weights *)
  e : float array;  (** the eligibility trace *)
}

let create ?(theta = 0.0) n =
  { theta = Array.make n theta; w = Array.make n 0.0; e = Array.make n 0.0 }

let dot a b =
  let total = ref 0.0 in
  Array.iteri (fun i x -> total := !total +. (x *. b.(i))) a;
  !total

let answer h x = dot h.theta x

(** Zero the trace, at the start of an episode. *)
let forget h = Array.fill h.e 0 (Array.length h.e) 0.0

(** Advance the trace to the transition that starts with features [x], the features of its
    state and action. [gamma] is the continuation at that state and [rho] the ratio of the
    target policy's probability of that action to the behaviour's. A zero ratio cuts what
    was inherited and leaves the action taken free to train its own value. *)
let trace h ~x ~gamma ~lambda ~rho =
  Array.iteri (fun i xi -> h.e.(i) <- xi +. (gamma *. lambda *. rho *. h.e.(i))) x

(** Update the weights on one transition whose trace has been advanced. [x_next] is the
    target policy's expected features at the next state and [gamma_next] the continuation
    there, zero at termination. [alpha i] and [alpha_w i] are the step sizes of feature
    [i]. With [correction = false], θ takes the TD(λ) update while the trace and the
    auxiliary update follow the same equations as before. Returns δ. *)
let update_each ?(correction = true) h ~x ~x_next ~c ~gamma_next ~lambda ~alpha ~alpha_w =
  let delta = c +. (gamma_next *. dot h.theta x_next) -. dot h.theta x in
  let we = dot h.w h.e and wx = dot h.w x in
  Array.iteri
    (fun i ei ->
      let change = delta *. ei in
      let change =
        if correction then change -. (gamma_next *. (1.0 -. lambda) *. we *. x_next.(i))
        else change
      in
      h.theta.(i) <- h.theta.(i) +. (alpha i *. change);
      h.w.(i) <- h.w.(i) +. (alpha_w i *. ((delta *. ei) -. (wx *. x.(i)))))
    h.e;
  delta

(** The same with one step size for every feature. *)
let update h ~x ~x_next ~c ~gamma_next ~lambda ~alpha ~alpha_w =
  update_each h ~x ~x_next ~c ~gamma_next ~lambda
    ~alpha:(fun _ -> alpha)
    ~alpha_w:(fun _ -> alpha_w)

(** The whole update for a one-step question: the trace is [x] and the question ends with
    outcome [c]. Returns δ. *)
let one_step h ~x ~c ~alpha ~alpha_w =
  trace h ~x ~gamma:0.0 ~lambda:0.0 ~rho:0.0;
  update h ~x ~x_next:x ~c ~gamma_next:0.0 ~lambda:0.0 ~alpha ~alpha_w
