(** A world with finitely many hidden states and one observed integer per step.

    The kernel is the only description of a world. The generator samples from it and the
    exact filter and every reference number are computed from it, so the world that is run
    and the world that is analysed cannot drift apart. *)

type t = {
  name : string;
  n_states : int;
  actions : string array;  (** one name per action *)
  kernel : int -> int -> (int * int * Q.t) list;
      (** [kernel state action] lists [(next state, observation, probability)]. The
          probabilities are positive and sum to one. A pair of next state and observation
          may be listed twice. *)
  policy : Q.t array;
      (** The behaviour: the probability of each action. It does not depend on the
          history. *)
}

let n_actions w = Array.length w.actions
let uniform n = Array.make n (Q.of_ints 1 n)

(** Raises [Invalid_argument] unless every row of the kernel and the policy are
    probability distributions over what the world declares. *)
let validate w =
  let fail what = invalid_arg (Printf.sprintf "World.validate %s: %s" w.name what) in
  if Array.length w.policy <> n_actions w then fail "policy and actions differ in length";
  if not (Q.equal (Rational.sum w.policy) Q.one) then fail "policy does not sum to one";
  Array.iter (fun p -> if Q.lt p Q.zero then fail "negative policy entry") w.policy;
  for s = 0 to w.n_states - 1 do
    for a = 0 to n_actions w - 1 do
      let total =
        List.fold_left
          (fun total (s', _, p) ->
            if s' < 0 || s' >= w.n_states then fail "next state out of range";
            if Q.leq p Q.zero then fail "kernel entry not positive";
            Q.add total p)
          Q.zero (w.kernel s a)
      in
      if not (Q.equal total Q.one) then fail "kernel row does not sum to one"
    done
  done

(** The probability that [action] taken in [state] gives [obs]. *)
let likelihood w ~state ~action ~obs =
  List.fold_left
    (fun total (_, o, p) -> if o = obs then Q.add total p else total)
    Q.zero (w.kernel state action)

(** State to state transition probabilities under the behaviour. *)
let transition w =
  let m = Array.make_matrix w.n_states w.n_states Q.zero in
  for s = 0 to w.n_states - 1 do
    Array.iteri
      (fun a pa ->
        List.iter
          (fun (s', _, p) -> m.(s).(s') <- Q.add m.(s).(s') (Q.mul pa p))
          (w.kernel s a))
      w.policy
  done;
  m

(** The stationary distribution over hidden states under the behaviour. Raises
    [Invalid_argument] when it is not unique. *)
let stationary w =
  let n = w.n_states in
  let m = transition w in
  (* pi m = pi, as n equations in the columns of m, then sum pi = 1. *)
  let a =
    Array.init (n + 1) (fun row ->
        Array.init n (fun s ->
            if row = n then Q.one
            else if row = s then Q.sub m.(s).(row) Q.one
            else m.(s).(row)))
  in
  let b = Array.init (n + 1) (fun row -> if row = n then Q.one else Q.zero) in
  Rational.solve a b

(** A uniform integer from zero up to but excluding [bound], from whole random bits. It
    draws the fewest bits that can reach [bound - 1] and tries again when the draw is too
    large, so fewer than half of all draws are thrown away. A bound of 1 draws nothing. *)
let rec uniform_below rng bound =
  if Z.leq bound Z.zero then invalid_arg "World.uniform_below: the bound must be positive";
  let draw = ref Z.zero and remaining = ref (Z.numbits (Z.pred bound)) in
  while !remaining > 0 do
    let take = min 30 !remaining in
    let bits = Random.State.bits rng land ((1 lsl take) - 1) in
    draw := Z.add (Z.shift_left !draw take) (Z.of_int bits);
    remaining := !remaining - take
  done;
  if Z.lt !draw bound then !draw else uniform_below rng bound

(** The least common denominator of a distribution's probabilities. *)
let denominator (weighted : ('a * Q.t) list) =
  List.fold_left (fun d (_, p) -> Z.lcm d (Q.den p)) Z.one weighted

let select d (weighted : ('a * Q.t) list) u =
  let rec go acc = function
    | [] -> invalid_arg "World.choose: the probabilities do not sum to one"
    | (x, p) :: rest ->
        let acc = Z.add acc (Z.divexact (Z.mul (Q.num p) d) (Q.den p)) in
        if Z.lt u acc then x else go acc rest
  in
  go Z.zero weighted

(** The outcome that the integer [u], below [denominator weighted], selects. Each outcome
    owns as many of those integers as its probability times the denominator, so a uniform
    [u] draws from the distribution exactly: an outcome of probability 2^-60 is drawn that
    often and not never. *)
let choose weighted u = select (denominator weighted) weighted u

(** Draw from a distribution with rational probabilities. A certain outcome uses no random
    bits. *)
let pick rng weighted =
  let d = denominator weighted in
  select d weighted (uniform_below rng d)

(** Draw a state from the stationary distribution, which is the exact filter's prior. *)
let sample_stationary rng w =
  pick rng (Array.to_list (Array.mapi (fun state p -> (state, p)) (stationary w)))

(** Draw an action from the behaviour. *)
let sample_action rng w =
  pick rng (Array.to_list (Array.mapi (fun a p -> (a, p)) w.policy))

(** Draw the next state and the observation. *)
let sample rng w ~state ~action =
  pick rng (List.map (fun (s', o, p) -> ((s', o), p)) (w.kernel state action))
