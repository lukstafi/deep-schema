open Deep_schema
open Check

let () =
  let d = Score.actions [| -0.25; 0.; 1.; 1.5 |] ~truth:[| 0.; 0.5; 1.; 0.5 |] in
  require "raw squared distances" (d.squared = [| 0.0625; 0.25; 0.; 1. |]);
  require "mean over four actions" (d.mean = 21. /. 64.);
  require "endpoints are inside" (d.outside = 0.5);
  require "mean excess includes zeros" (d.excess = 3. /. 16.);
  let call label y obs error loss =
    let wrong, measured = Score.call y ~obs in
    require label (wrong = error && abs_float (measured -. loss) < 1e-12)
  in
  call "tie predicts zero" 0.5 0 0. (log 2.);
  call "tie misses one" 0.5 1 1. (log 2.);
  call "lower clip" (-0.25) 1 1. (log 1000.);
  call "upper clip" 1.5 0 1. (log 1000.);
  call "above half predicts one" 0.75 1 0. (log (4. /. 3.));
  call "zero outcome uses complement" 0.75 0 1. (log 4.);
  finish ()
