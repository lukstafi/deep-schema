(** The exact filter: the distribution over hidden states given every action and
    observation so far. Its answer to a question is the reference every head is scored
    against. *)

type belief = Q.t array

(** Before any step the filter holds the stationary distribution. *)
let prior = World.stationary

(** The probability the filter gives to seeing [obs] after [action]. *)
let predict w (b : belief) ~action ~obs =
  let total = ref Q.zero in
  Array.iteri
    (fun s bs ->
      if not (Q.equal bs Q.zero) then
        total := Q.add !total (Q.mul bs (World.likelihood w ~state:s ~action ~obs)))
    b;
  !total

(** The belief after [action] gave [obs]. Raises [Invalid_argument] when the belief gives
    that outcome probability zero. *)
let update w (b : belief) ~action ~obs : belief =
  let next = Array.make w.World.n_states Q.zero in
  Array.iteri
    (fun s bs ->
      if not (Q.equal bs Q.zero) then
        List.iter
          (fun (s', o, p) -> if o = obs then next.(s') <- Q.add next.(s') (Q.mul bs p))
          (w.World.kernel s action))
    b;
  let total = Rational.sum next in
  if Q.equal total Q.zero then
    invalid_arg "Filter.update: the belief rules this outcome out";
  Array.map (fun x -> Q.div x total) next
