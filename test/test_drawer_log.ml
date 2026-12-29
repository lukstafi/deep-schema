open Deep_schema
open Drawer
open Drawer_log
open Check

let close a b = abs_float (a -. b) < 1e-10
let red = { calibration = Opened; mark = Red }
let blue = { red with mark = Blue }

let episode history first handle success noise =
  { history; outcome = { first; handle; success; noise }; p_first = half; p_pull = half }

let () =
  (* The archived logs can only be read back with this flag order: from the low bit, blue,
     skip, right, success and noise. *)
  let ( let* ) values f = List.concat_map f values in
  let every_episode =
    let* noise = [ false; true ] in
    let* success = [ false; true ] in
    let* handle = [ Left; Right ] in
    let* first = [ Inspect; Skip ] in
    let* history = [ red; blue ] in
    [ episode history first handle success noise ]
  in
  require "packed_symbols"
    (Drawer_tape.packed (Array.of_list every_episode) = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567");
  (* An intervening left pull gives another backup but no direct visit
     to right. The third backup corrects right using the second one's
     auxiliary weight, before the second right outcome is learned. *)
  let lag clock correction =
    let open Drawer_lag in
    let head = create ~correction in
    let step head handle =
      train clock head (episode blue Skip handle (handle = Right) false)
    in
    let head = step head Right in
    let head = step head Left in
    let middle = read head blue Skip in
    (middle, read (step head Right) blue Skip)
  in
  let a n = 0.1 /. (1. +. (n /. 1000.)) in
  let (first, pull), (later, corrected) = lag Visits true in
  let _, (_, plain) = lag Visits false in
  let (_, global), _ = lag Global true in
  require "pull_clock"
    (close pull (a 1.)
    && close global (a 2.)
    && close plain (pull +. (a 2. *. (1. -. pull))));
  require "first_delay"
    (close first (a 3. *. pull) && close later (first +. (a 5. *. (pull -. first))));
  let adjusted = pull -. (a 5. *. first) in
  require "pull_feedback" (close corrected (adjusted +. (a 2. *. (1. -. adjusted))));
  require "calibration_and_memory"
    (List.for_all
       (fun (c, _) ->
         List.for_all
           (fun (h, _) ->
             let fixed = if correct c h.mark = Left then 0 else 1 in
             target h informed Inspect = fixed
             && target h informed Skip = 2
             && target h remember Skip = fixed)
           (histories fair c))
       workshops);
  require "shared_pull"
    (pull_cell Visible red Skip = pull_cell Visible blue Skip
    && pull_cell History red Skip <> pull_cell History blue Skip);
  let heads1 = heads ~coin:true ~rule:(Constant 0.1) 1. Success in
  train History (episode blue Inspect Right true false) [ heads1 ];
  require "informed_ratio"
    (close (answer heads1 blue informed Inspect) 0.2
    && close (answer heads1 blue (always Left) Inspect) 0.
    && close (Bank.answer heads1.(1) cells.(pull_cell History blue Inspect) ~action:3) 0.1
    );
  train History (episode red Skip Right false false) [ heads1 ];
  require "terminal_reset" (close (answer heads1 blue informed Inspect) 0.2);
  let charged = reprice heads1 (Utility (high, Q.one)) in
  require "new_price"
    (charged.(1).updates = 4
    && Q.equal (charged.(1).question.cumulant ~action:0 ~obs:0) (Q.neg high)
    && Q.equal (charged.(1).question.cumulant ~action:2 ~obs:2) Q.minus_one);
  let hs = heads ~coin:true 0. Success in
  let m = model () in
  let pair h first handle success =
    let e = episode h first handle success false in
    train Visible e [ hs ];
    fit m e
  in
  for _ = 1 to 30 do
    pair red Inspect Left true;
    pair blue Inspect Left false;
    pair red Skip Left true;
    pair blue Skip Left false
  done;
  require "target_support"
    (support hs red informed Inspect = Ok ()
    && support hs blue informed Inspect = Error [ 3 ]
    && support hs red informed Skip = Error [ 3 ]
    && support hs red remember Skip = Ok ());
  require "model_refusal"
    (try
       ignore (solve m 0.2 blue informed Inspect);
       false
     with Invalid_argument _ -> true);
  for _ = 1 to 30 do
    pair blue Inspect Right true
  done;
  let fitted = before Opened [ informed; always Left ] (solve m 0.2) in
  require "model_backup"
    (close (List.assoc informed fitted) 0.8 && close (List.assoc (always Left) fitted) 0.5);
  let estimate h p _ =
    if p = informed then 0.8 else if p = always Left = (h.mark = Red) then 1. else 0.
  in
  require "before_mark" (winner (before Opened library estimate) = informed);
  let oracle = [ (1, 0.4); (2, 0.3); (3, -0.4) ] in
  require "strict_order"
    (ranked oracle oracle
    && (not (ranked oracle [ (1, 0.4); (2, 0.); (3, 0.) ]))
    && not (ranked oracle [ (1, 0.4); (2, -0.4); (3, 0.3) ]));
  let r = recovery () in
  List.iteri (observe r) [ true; false; true; true ];
  require "sustained" (r.first = Some 0 && r.since = Some 2);
  let linear lambda =
    let s = heads lambda Success
    and i = heads lambda Count
    and n = heads lambda Noise
    and c = heads lambda (Utility (low, Q.one)) in
    let same field j =
      Array.for_all2 close
        (field c.(j))
        (Array.mapi
           (fun k v -> v -. (0.2 *. (field i.(j)).(k)) -. (field n.(j)).(k))
           (field s.(j)))
    in
    List.for_all
      (fun e ->
        train History e [ s; i; n; c ];
        List.for_all
          (fun j -> same (fun h -> h.Bank.gq.theta) j && same (fun h -> h.Bank.gq.w) j)
          [ 0; 1 ])
      [
        episode red Inspect Left true true;
        episode blue Skip Left false true;
        episode red Inspect Right false false;
        episode red Inspect Left true false;
      ]
  in
  require "critic_linearity" (List.for_all linear [ 0.; 0.5; 1. ]);
  List.iter
    (fun quiet ->
      let q = Q.of_ints 1 10 and loud = Q.of_ints 9 10 in
      let game =
        {
          fair with
          q_left = (if quiet = Left then q else loud);
          q_right = (if quiet = Right then q else loud);
        }
      in
      List.iter
        (fun (name, p) ->
          check_with_pin name
            (evaluate game p (utility ~w:Q.one low))
            ("drawer.noise." ^ name))
        [
          ("quiet", always quiet);
          ("inspect", informed);
          ("loud", always (if quiet = Left then Right else Left));
        ])
    [ Left; Right ];
  finish ()
