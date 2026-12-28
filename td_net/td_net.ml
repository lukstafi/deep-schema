(** Makino and Takagi (2008), §2, eqs. 1–9, without expansion. Each preceding action
    selects a matrix. Rows predict the next bit on float and reset (F, R). Columns are the
    current bit, its complement, previous F and previous R. Only the row for the action
    taken learns. Its trace ends at the observation, so its only multiplier is λ^0. The
    filter is for scoring alone. *)

open Deep_schema

type answer = { previous : int; x : float array; y : Cell.gate array }

let neutral = [| 0.5; 0.5 |]
let values a = Array.map (fun (g : Cell.gate) -> g.value) a.y

let init draw =
  Array.init 2 (fun _ -> Array.init 2 (fun _ -> Array.init 4 (fun _ -> draw ())))

let hand () =
  [|
    [| [| -5.94; -5.94; 26.56; -2.69 |]; [| 0.221; 0.221; -1000.; -0.082 |] |];
    [| [| -8.885; -8.885; 0.; 0. |]; [| 10.; 10.; 0.; 0. |] |];
  |]

let forward w ~action ~obs pair =
  let bit = float obs in
  let x = [| bit; 1. -. bit; pair.(0); pair.(1) |] in
  { previous = action; x; y = Cell.activate Cell.sigmoid w.(action) x }

(** The pair carried forward precedes this update (Tanner and Sutton, 2005, TD(λ)
    Networks, Fig. 3). The gradient treats the saved inputs as fixed. *)
let advance w a ~alpha ~action ~obs =
  let next = forward w ~action ~obs (values a) in
  let g = a.y.(action) in
  let scale = alpha *. (float obs -. g.value) *. Cell.slope g in
  let row = w.(a.previous).(action) in
  Array.iteri (fun i x -> row.(i) <- row.(i) +. (scale *. x)) a.x;
  next

(** Fig. 3c marks the first halving at 800,000 completed steps. *)
let rate completed = Float.ldexp 0.1 (-max 0 ((completed / 100_000) - 7))

let chosen_error a ~action ~exact = Score.squared a.y.(action).value exact.(action)

(** On another float the bit is always zero. Only the two recurrent terms can distinguish
    these histories in the logit of R. *)
let contributions w one two =
  let row = w.(Float_reset.float).(Float_reset.reset) in
  Array.init 2 (fun i -> row.(i + 2) *. (two.(i) -. one.(i)))
