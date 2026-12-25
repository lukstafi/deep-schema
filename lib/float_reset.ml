(** The float/reset benchmark.

    Five states in a row with the reset state at the right end. Action f moves one state
    left or right with equal chance and stays put when it would leave the row. Action r
    jumps to the reset state. The observation is 1 when r is taken in the reset state. The
    behaviour chooses between the two actions uniformly. *)

let n_states = 5
let reset_state = n_states - 1
let float = 0
let reset = 1

let world =
  {
    World.name = "float/reset";
    n_states;
    actions = [| "f"; "r" |];
    kernel =
      (fun state action ->
        if action = reset then
          [ (reset_state, (if state = reset_state then 1 else 0), Q.one) ]
        else
          let half = Q.of_ints 1 2 in
          [ (max (state - 1) 0, 0, half); (min (state + 1) reset_state, 0, half) ]);
    policy = World.uniform 2;
  }

(** The number of floats since the last reset, or [None] before the first reset. An item
    for the reset question can know this much. *)
let since_reset =
  {
    Exact.init = None;
    next = (fun k ~action ~obs:_ -> if action = reset then Some 0 else Option.map succ k);
  }

(** The filter's belief after a reset followed by [k] floats. *)
let belief_after_floats k =
  let b = ref (Filter.update world (Filter.prior world) ~action:reset ~obs:1) in
  for _ = 1 to k do
    b := Filter.update world !b ~action:float ~obs:0
  done;
  !b

(** The exact answer to "reset, see 1" after [k] floats since the last reset. The
    documents call it p[k]. *)
let answer_after_floats k =
  Filter.predict world (belief_after_floats k) ~action:reset ~obs:1
