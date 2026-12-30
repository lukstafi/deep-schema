(* How often does a look lose a pull that matters? Reads a stream packed as
   --generate-change writes it for at most 64 drawers, with the change before step SPLIT. The
   arguments are the drawers, SPLIT, the labels of one look and the drawer whose place each
   drawer takes. No item and no learner is involved.

   Every handle looks again and again, each time at its next LABELS pulls, with the test
   evidence:0.001:A/8 and the code that an item uses. A look that ends before SPLIT is held
   against the causes before the change, and one that starts at SPLIT or later against those
   after it. A look across the change counts as neither. Handles of coins have no cause and
   are left out.

   For the handles whose cause changes it also finds the first look that ends at SPLIT or
   later and in which a pull of the old cause does not pass. The look across the change is
   the first of these. *)
open Deep_schema

let () =
  let n, split, labels, places =
    match List.tl (Array.to_list Sys.argv) with
    | n :: split :: labels :: places ->
        ( int_of_string n,
          int_of_string split,
          int_of_string labels,
          Array.of_list (List.map int_of_string places) )
    | _ -> invalid_arg "looks"
  in
  if n > 64 || Array.length places <> n then invalid_arg "looks";
  let actions = 2 * n in
  let rule = Recovery.rule "evidence:0.001:A/8" in
  let window = Recovery.window rule ~actions in
  let bar = log (float actions /. 0.001) in
  (* Groups of four conventions, then sticking drawers, then coins. *)
  let cause place =
    if place < n / 2 then place / 4 else if place < 3 * n / 4 then n + place else -1
  in
  let old = Array.init actions (fun a -> cause (a / 2)) in
  let now = Array.init actions (fun a -> cause places.(a / 2)) in
  let mates world h =
    if world.(h) < 0 then []
    else List.filter (fun a -> world.(a) = world.(h)) (List.init actions Fun.id)
  in
  let recent = Recovery.history actions in
  let evidence = Array.init actions (fun _ -> Recovery.evidence actions) in
  let start = Array.make actions 0 in
  let ended = Array.make actions 0 and noticed = Array.make actions None in
  let looks = ref 0 and lossy = ref 0 and weakest = ref infinity in
  let least h world =
    List.fold_left
      (fun low a -> min low (Recovery.gain evidence.(h) a))
      infinity (mates world h)
  in
  String.iteri
    (fun t code ->
      let code = Char.code code in
      let h = code / 2 and o = code land 1 in
      (* The first pull is never scored, and gives no label. *)
      if t > 0 then (
        Recovery.observe ~window evidence.(h) recent t o;
        if evidence.(h).labels = labels then (
          let judge world =
            if world.(h) >= 0 then (
              let low = least h world in
              incr looks;
              if low <= bar then incr lossy;
              weakest := min !weakest low)
          in
          if t < split then judge old else if start.(h) >= split then judge now;
          if t >= split && mates old h <> mates now h && old.(h) >= 0 then (
            ended.(h) <- ended.(h) + 1;
            if noticed.(h) = None && least h old <= bar then
              noticed.(h) <- Some (ended.(h), t - split + 1));
          evidence.(h) <- Recovery.evidence actions;
          start.(h) <- t + 1));
      Recovery.remember recent t code)
    (In_channel.input_all stdin);
  let changed =
    List.filter
      (fun h -> old.(h) >= 0 && mates old h <> mates now h)
      (List.init actions Fun.id)
  in
  let found = List.filter_map (fun h -> noticed.(h)) changed in
  let by k = List.length (List.filter (fun (look, _) -> look = k) found) in
  Printf.printf "%d,%d,%.17g,%.17g,%d,%d,%d,%d,%d\n" !looks !lossy !weakest bar
    (List.length changed) (List.length found) (by 1) (by 2)
    (List.fold_left (fun late (_, at) -> max late at) 0 found)
