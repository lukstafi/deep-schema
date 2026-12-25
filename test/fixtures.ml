(** Worlds and helpers the test executables share. *)

open Deep_schema

let valid w =
  match World.validate w with () -> true | exception Invalid_argument _ -> false

let third = Q.of_ints 1 3

(* In flip and float/reset the actions alone fix the filter's belief:
   a filter that ignored every observation would pass both. This world
   is here so that the filter's use of the observation is tested. Two
   states. Looking leaves the state alone and shows it correctly three
   times in four. Shaking shows 0 and swaps the state one time in
   three. *)
let noisy_look =
  let look = 0 in
  {
    World.name = "noisy look";
    n_states = 2;
    actions = [| "look"; "shake" |];
    kernel =
      (fun state action ->
        if action = look then
          [ (state, state, Q.of_ints 3 4); (state, 1 - state, Q.of_ints 1 4) ]
        else [ (state, 0, Q.of_ints 2 3); (1 - state, 0, third) ]);
    policy = World.uniform 2;
  }
