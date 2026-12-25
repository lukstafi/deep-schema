(** The flip benchmark of Holmes and Isbell.

    Two hidden states, left and right. Action l moves left, r moves right and u stays. The
    observation is 1 when the state changed. The behaviour chooses among the three actions
    uniformly. *)

let left = 0
let right = 1
let move_left = 0
let move_right = 1
let stay = 2

let world =
  {
    World.name = "flip";
    n_states = 2;
    actions = [| "l"; "r"; "u" |];
    kernel =
      (fun state action ->
        let next =
          if action = move_left then left
          else if action = move_right then right
          else state
        in
        [ (next, (if next <> state then 1 else 0), Q.one) ]);
    policy = World.uniform 3;
  }
