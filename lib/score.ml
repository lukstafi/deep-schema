(** Scores for binary predictions. Distance and range use raw answers, equally weighted
    over all actions, including in-range answers with zero excess. Only log loss clips the
    answer. A tie predicts zero. *)

let squared y truth = (y -. truth) ** 2.
let excess y = Float.max 0. (Float.max (-.y) (y -. 1.))
let outside y = if y < 0. || y > 1. then 1. else 0.

let mean ?(f = Fun.id) xs =
  Array.fold_left (fun sum x -> sum +. f x) 0. xs /. float (Array.length xs)

type t = { squared : float array; mean : float; outside : float; excess : float }

let actions answers ~truth =
  let squared = Array.map2 squared answers truth in
  {
    squared;
    mean = mean squared;
    outside = mean ~f:outside answers;
    excess = mean ~f:excess answers;
  }

(** Wrong-call indicator and log loss for the action actually taken. *)
let call y ~obs =
  let wrong = if y > 0.5 = (obs = 1) then 0. else 1. in
  let p = Float.min 0.999 (Float.max 0.001 y) in
  (wrong, -.log (if obs = 1 then p else 1. -. p))
