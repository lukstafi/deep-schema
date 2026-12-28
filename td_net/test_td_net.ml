open Deep_schema
open Td_net
open Check

let near x y = abs_float (x -. y) < 1e-12

let update () =
  let w = init (fun () -> 0.) in
  w.(0).(1).(1) <- log 3.;
  let a = forward w ~action:0 ~obs:0 [| 0.25; 0.5 |] in
  require "previous float gives F=1/2 and R=3/4"
    (near a.y.(0).value 0.5 && near a.y.(1).value 0.75);
  require "chosen reset against oracle 3/8"
    (near (chosen_error a ~action:1 ~exact:[| 0.; 0.375 |]) (9. /. 64.));
  let b = advance w a ~alpha:0.1 ~action:1 ~obs:1 in
  (* 0.1 × (1 − 3/4) × 3/4 × 1/4, times (0, 1, 1/4, 1/2). *)
  let expected = init (fun () -> 0.) in
  expected.(0).(1) <- [| 0.; log 3. +. 0.0046875; 0.001171875; 0.00234375 |];
  require "reset updates only its row in the float matrix"
    (Array.for_all2 (Array.for_all2 (Array.for_all2 near)) w expected);
  require "reset consumes both old predictions"
    (Array.for_all2 near b.x [| 1.; 0.; 0.5; 0.75 |]);
  let c = advance w b ~alpha:0.1 ~action:1 ~obs:1 in
  require "next answer precedes weight update"
    (near c.y.(1).value 0.5 && near w.(1).(1).(0) 0.0125);
  let d = advance w a ~alpha:0.1 ~action:0 ~obs:0 in
  require "float trains against zero"
    (near d.y.(0).value 0.5 && near w.(0).(0).(1) (-0.0125))

let fixed () =
  let w = hand () in
  let pair = ref (values (forward w ~action:1 ~obs:0 neutral)) in
  let error = ref 0. in
  for k = 0 to 29 do
    let p = Q.to_float (Float_reset.answer_after_floats k) in
    let d = Score.actions !pair ~truth:[| 0.; p |] in
    error := !error +. Float.ldexp d.mean (-k - 1);
    pair := values (forward w ~action:0 ~obs:0 !pair)
  done;
  require "fixed pair including worst-case tail" (!error +. Float.ldexp 1. (-30) < 1e-6);
  require "logit differences use the float matrix"
    (Array.for_all2 near
       (contributions w [| 0.001; 0.5 |] [| 0.003; 0.25 |])
       [| -2.; 0.0205 |])

let () =
  update ();
  fixed ();
  require "halving boundaries"
    (List.for_all
       (fun (n, r) -> near (rate n) r)
       [
         (0, 0.1);
         (799999, 0.1);
         (800000, 0.05);
         (899999, 0.05);
         (900000, 0.025);
         (1400000, 0.00078125);
       ]);
  finish ()
