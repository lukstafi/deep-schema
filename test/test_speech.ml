open Deep_schema
open Speech
open Check

let frame b = Array.make sensors b
let near x y = abs_float (x -. y) < 1e-12

let () =
  let train = [| [| 6.; 1. |]; [| 3.; 2.; 4.; 5. |] |] in
  let edges = fit (Array.map (Array.map frame) train) in
  require "nearest ranks across frames" (edges.(0) = [| 2.; 3.; 4.; 5. |]);
  require "cuts include ties" (encode edges (frame 3.) = frame 1);
  require "upper tail" (encode edges (frame 9.) = frame 4);
  let u = [| frame 2; frame 2; frame 1 |] in
  let t = run repeat ~learn:false [| u; u |] in
  require "only adjacent frames" (t.steps = 4 && Tally.whole t "wrong" = 0.5);
  let seen = ref [] in
  let probe =
    {
      repeat with
      start =
        (fun () ~previous ~action f ->
          seen := (previous, action) :: !seen;
          { values = indicators f; learn = ignore });
    }
  in
  ignore (run probe ~learn:false [| u |]);
  require "action produces target" (List.rev !seen = [ (0, 0); (0, 1) ]);
  let p = pairs (Array.init sensors (fun i -> i mod bins)) in
  require "distinct pair offsets"
    (Array.fold_left ( +. ) 0. p = 66. && p.(1) = 1. && p.(57) = 1.);
  let models = arms 5 in
  let current = List.nth models 1 in
  let one = [| [| frame 2; frame 3 |] |] in
  let online = run current ~learn:true one in
  require "score before update" (Tally.whole online "wrong" = 1.);
  let predict action = (current.start () ~previous:0 ~action (frame 2)).values in
  require "one normalized update"
    (near (predict 1).(3) head_rate && predict 0 = Array.make outputs 0.);
  let frozen = run current ~learn:false one in
  require "frozen readout"
    (Tally.whole frozen "wrong" = 0. && near (predict 1).(3) head_rate);
  (* One extra feature of value 2 gives squared norm 17. On seeing
     the same transition again the twelve nonzero errors are -0.8,
     each reaching the feature through weight 0.2 * 2 / 17. *)
  let seen = ref [] in
  let probe =
    linear "probe" ~extra:1 ~cell_parameters:1 (fun () ~previous:_ _ _ ->
        ([| 2. |], fun dh -> seen := dh.(0) :: !seen))
  in
  ignore (run probe ~learn:true [| one.(0); one.(0) |]);
  require "gradient through old readout"
    (match !seen with [ d; 0. ] -> near d (-12. *. 0.8 *. 0.4 /. 17.) | _ -> false);
  (* Both arms have taken the same update. Give one an extra frozen
     utterance. Compare both the first answers and the next update,
     which also exposes stale sensitivities or GRU history. *)
  List.iter2
    (fun a b ->
      if a.name = "trace" || a.name = "gru" then begin
        let train arm = ignore (run arm ~learn:true one) in
        let first arm = (arm.start () ~previous:0 ~action:1 (frame 2)).values in
        train a;
        train b;
        ignore (run a ~learn:false [| u |]);
        require (a.name ^ " fresh first answer") (first a = first b);
        train a;
        train b;
        require (a.name ^ " fresh gradient") (first a = first b)
      end)
    models (arms 5);
  finish ()
