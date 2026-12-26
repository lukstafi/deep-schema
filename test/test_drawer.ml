(* E0 item 6 and E3, using only the branches of the OCaml game. *)

open Deep_schema.Drawer
open Check

let low = Q.of_ints 1 5
let high = Q.of_ints 4 5
let noisy = { fair with q_left = Q.of_ints 3 10; q_right = Q.of_ints 3 5 }
let other = { fair with q_left = Q.of_ints 1 8; q_right = Q.of_ints 7 9 }

let conditioning () =
  (* A fixed pull also averages to a half. Check the coin at each history. *)
  let correct_at_mark (convention, mark, handle) =
    let history =
      List.find (fun (h, _) -> h.mark = mark) (histories fair convention) |> fst
    in
    let answers p = forecasts (branches fair convention history (policy p Informed)) in
    let expected p =
      [
        ({ p_success = Q.one; count = Q.one }, p);
        ({ p_success = half; count = Q.zero }, Q.sub Q.one p);
      ]
    in
    List.for_all (fun p -> answers p = expected p) [ Q.zero; half; Q.one ]
    && correct convention mark = handle
    && pulls history informed Inspect = [ (handle, Q.one) ]
    && pulls history informed Skip = [ (Left, half); (Right, half) ]
    && pulls history remember Skip = [ (handle, Q.one) ]
  in
  require "calibration and visibility determine the continuation"
    (List.for_all correct_at_mark
       [
         (Normal, Red, Left);
         (Normal, Blue, Right);
         (Reversed, Red, Right);
         (Reversed, Blue, Left);
       ])

let oracle () =
  let check_policy name key p =
    let check_success = if key = "skip" then check_with_pin else check ~pinned:false in
    check_success (name ^ " success") (evaluate fair p success)
      ("drawer." ^ key ^ ".success");
    check (name ^ " inspections") (evaluate fair p inspections)
      ("drawer." ^ key ^ ".count")
  in
  check_policy "inspect" "inspect" informed;
  check_policy "skip then flip" "skip" (policy Q.zero Informed);
  check_policy "always left" "skip" (always Left);
  check_policy "always right" "skip" (always Right);
  check_policy "remember" "remember" remember;
  let difference goal =
    Q.sub (evaluate fair informed goal) (evaluate fair (always Left) goal)
  in
  check_with_pin "cost at the tie"
    (Q.div (difference success) (difference inspections))
    "drawer.tie";
  List.iter
    (fun (cost, level) ->
      check_with_pin
        ("inspect at " ^ level ^ " cost")
        (evaluate fair informed (utility cost))
        ("drawer.inspect." ^ level);
      List.iter
        (fun (handle, label) ->
          check_with_pin
            ("skip and pull " ^ label ^ " at " ^ level ^ " cost")
            (evaluate fair (always handle) (utility cost))
            "drawer.skip.success")
        [ (Left, "left"); (Right, "right") ])
    [ (low, "low"); (high, "high") ];
  List.iter
    (fun (game, w, cost) ->
      let worth p base noise =
        Q.equal (evaluate game p (utility ~w cost)) (Q.sub base (Q.mul w noise))
      in
      require
        ("noise charge at q_left = " ^ Q.to_string game.q_left)
        (worth (always Left) half game.q_left
        && worth (always Right) half game.q_right
        && worth informed (Q.sub Q.one cost) (Q.mul half (Q.add game.q_left game.q_right))
        ))
    [ (noisy, half, low); (other, Q.of_ints 2 3, high) ]

let selection () =
  let with_memory = remember :: library in
  require "strict reversal before the mark" (reversal fair library Before_mark low high);
  require "no reversal after the mark" (not (reversal fair library After_mark low high));
  require "no reversal with memory" (not (reversal fair with_memory Before_mark low high));
  require "a tie is not a strict reversal"
    (not (reversal fair library Before_mark half high));
  let every boundary test = List.for_all test (decisions fair boundary) in
  let mixed = policy low Informed in
  require "mixed forecasts agree with the direct oracle at both costs"
    (every Before_mark (fun d ->
         let forecasts = predictions_at fair [ mixed ] d in
         List.for_all
           (fun cost ->
             Q.equal (fst (best forecasts cost)) (evaluate fair mixed (utility cost)))
           [ low; high ]));

  require "inspect wins then both fixed handles tie at either calibration"
    (every Before_mark (fun d ->
         snd (best (predictions_at fair library d) low) = [ informed ]
         && snd (best (predictions_at fair library d) high)
            = [ always Left; always Right ]));
  List.iter
    (fun cost ->
      require "memory wins outright at one"
        (every Before_mark (fun d ->
             best (predictions_at fair with_memory d) cost = (Q.one, [ remember ])));
      require "a selector seeing the mark gets one"
        (every After_mark (fun d ->
             Q.equal (fst (best (predictions_at fair library d) cost)) Q.one)))
    [ low; high ];
  let biased = { fair with red = Q.of_ints 9 10 } in
  List.iter
    (fun d ->
      let value, winners = best (predictions_at biased library d) low in
      check_with_pin "fixed handle for red" value "drawer.biased";
      require "at a tenth inspecting ties the handle for red"
        (List.length winners = 1
        && winners <> [ informed ]
        && snd (best (predictions_at biased library d) (Q.of_ints 1 10))
           = informed :: winners))
    (decisions biased Before_mark)

let span () =
  (* Swap the pulls between inspect and skip. At either mark this preserves
     marginal success but changes success without inspection. *)
  let mixed a b = { inspect = half; on_inspect = Fixed a; on_skip = Fixed b } in
  let policies =
    [ mixed Left Right; mixed Right Left; policy half Informed; remember ] @ library
  in
  let witness = span_witness ~games:[ noisy; other ] ~policies in
  let full = witness ~condition:Fun.id ~heads:forecast_key in
  let uninspected o = indicator (o.first = Skip && o.success) in
  let left o = Q.sub (utility low o) (Q.mul half (indicator (o.handle = Left))) in
  let noise = utility ~w:half low in
  require "uninspected success inside" (full uninspected = None);
  require "left charge inside" (full left = None);
  require "noise charge outside"
    (match full noise with
    | Some (a, b) ->
        a.history = b.history && a.policy = b.policy && a.game <> b.game
        && not (Q.equal a.goal_value b.goal_value)
    | None -> false);
  let pooled paths = [ value paths inspections; value paths success ] in
  require "pooling first actions loses uninspected success"
    (Option.is_some (witness ~condition:Fun.id ~heads:pooled uninspected));
  require "hiding the mark loses the left charge"
    (Option.is_some
       (span_witness ~games:[ noisy ] ~policies
          ~condition:(fun h -> h.calibration)
          ~heads:forecast_key left));
  require "a noise head brings the noise charge inside"
    (witness ~condition:Fun.id
       ~heads:(fun paths -> value paths noises :: forecast_key paths)
       noise
    = None)

let generator () =
  let rng = Random.State.make [| 3 |] in
  let behaviour = policy low (Random_left (Q.of_ints 2 3)) in
  let valid convention =
    let e = sample rng noisy convention behaviour in
    let o = e.outcome in
    (e.history.calibration = if convention = Normal then Opened else Shut)
    && o.success = (o.handle = correct convention e.history.mark)
    && Q.equal e.p_first (if o.first = Inspect then low else high)
    && Q.equal e.p_pull (Q.of_ints (if o.handle = Left then 2 else 1) 3)
  in
  require "sample logs only the realised path and its action probabilities"
    (List.for_all
       (fun (c, _) -> Array.for_all Fun.id (Array.init 16 (fun _ -> valid c)))
       workshops);
  let certain red mark handle =
    let game = { red; q_left = Q.one; q_right = Q.zero } in
    let e = sample rng game Normal (always handle) in
    e.history.mark = mark && e.outcome.handle = handle && e.outcome.noise = (handle = Left)
  in
  require "sample respects certain marks and handle noise"
    (List.for_all (fun h -> certain Q.one Red h && certain Q.zero Blue h) [ Left; Right ])

let () =
  conditioning ();
  oracle ();
  selection ();
  span ();
  generator ();
  finish ()
