(** One exploratory E4 pass. The regeneration script supplies byte-checked ae.train and
    ae.test only. Each nonblank row holds twelve space-separated coefficients. Blank rows
    separate utterances. No metadata files or labels. Write only fixed record names under
    the trusted runs/e4 directory, creating absent files or overwriting single-link
    regular files. Reject every other kind including links, pipes and devices. No user
    destinations or concurrent replacement. *)

open Deep_schema
open Speech

let read dir name =
  let utterances = ref [] and frames = ref [] in
  let flush () =
    if !frames <> [] then begin
      utterances := Array.of_list (List.rev !frames) :: !utterances;
      frames := []
    end
  in
  In_channel.with_open_text (Filename.concat dir name) (fun ic ->
      let rec loop () =
        match In_channel.input_line ic with
        | None -> flush ()
        | Some line ->
            let line = String.trim line in
            if line = "" then flush ()
            else
              frames :=
                Array.of_list (List.map float_of_string (String.split_on_char ' ' line))
                :: !frames;
            loop ()
      in
      loop ());
  Array.of_list (List.rev !utterances)

let save name contents =
  let dir = "runs/e4" in
  let path = Filename.concat dir name in
  (match Unix.lstat path with
  | { st_kind = S_REG; st_nlink = 1; _ } -> ()
  | exception Unix.Unix_error (ENOENT, _, _) -> ()
  | _ -> failwith ("Expected single-link regular file or absent: " ^ path));
  Record.write ~dir name contents

let seed = 1

module I = Speech_items

let settings =
  ("items", Items.reference, I.hosts)
  :: List.map
       (fun cap ->
         ( "stress-" ^ string_of_int cap,
           { Items.reference with share = Q.of_ints (-1) 10 },
           cap ))
       [ 1; 4; 16; 64; 120 ]

let report (t : I.t) arm test frozen =
  let open Record in
  let sum f xs = List.fold_left (fun n x -> n + f x) 0 xs in
  let check (c : I.check) =
    Object
      [
        ("step", Int c.step);
        ("full", Int c.full);
        ("eligible", Int c.eligible);
        ("best_share", Option.fold ~none:Null ~some:(fun s -> Float s) c.best);
        ("local", Int c.local);
        ("exhausted", Int c.exhausted);
        ("requested", Int c.requested);
        ("made", Int c.made);
      ]
  in
  let delta hold = I.ablate t arm test frozen hold in
  let one (i : I.item) =
    let wrong, loss = delta (fun j -> j.host = i.host) in
    ( wrong > 0,
      Object
        [
          ("action", Int (I.action_of i.host));
          ("sensor", Int (1 + (I.bit_of i.host / bins)));
          ("bin", Int (I.bit_of i.host mod bins));
          ("at", Int i.at);
          ("share", Float i.share);
          ("updates", Int i.updates);
          ("mean", Float (I.mean i));
          ("extra_mistakes", Int wrong);
          ("extra_loss", Float loss);
        ] )
  in
  let items = List.map one t.items in
  let wrong, loss = delta (fun _ -> true) in
  let requested = sum (fun (c : I.check) -> c.requested) t.checks in
  let made = sum (fun (c : I.check) -> c.made) t.checks in
  let kept = List.length t.items in
  let residual = t.residual_parameters in
  let graded =
    sum
      (fun (i : I.item) ->
        Array.fold_left
          (fun n (m : Gq.t) -> n + Array.length m.theta + Array.length m.w)
          0 i.models)
      t.items
  in
  let parameters = arm.parameters + residual + graded in
  ( parameters,
    Object
      [
        ("share", Float (Q.to_float t.setting.share));
        ("cap", Int t.cap);
        ("warm_up", Int (Discovery.warm I.protocol));
        ("window", Int Discovery.window);
        ("cadence", Int Discovery.cadence);
        ("item_initial_rate", Float I.initial_rate);
        ("residual_parameters", Int residual);
        ("graded_parameters", Int graded);
        ("live_readout_parameters", Int (arm.parameters - (I.hosts * (t.cap - kept))));
        ("residual_updates", Int t.fits);
        ("item_updates", Int (sum (fun (i : I.item) -> i.updates) t.items));
        ("checks", List (List.map check (List.rev t.checks)));
        ("requested", Int requested);
        ("refused", Int (requested - made));
        ("made", Int made);
        ("kept", Int kept);
        ("useful", Int (sum (fun (helps, _) -> Bool.to_int helps) items));
        ("all_held_extra_mistakes", Int wrong);
        ("all_held_extra_loss", Float loss);
        ("items", List (List.map snd items));
      ] )

let () =
  let commit = Sys.argv.(1) and dir = Sys.argv.(2) in
  let raw = read dir "ae.train" in
  let edges = fit raw in
  let apply = Array.map (Array.map (encode edges)) in
  let train = apply raw and test = apply (read dir "ae.test") in
  let cuts = Buffer.create 1024 in
  Buffer.add_string cuts "sensor,20%,40%,60%,80%\n";
  Array.iteri
    (fun i row ->
      Buffer.add_string cuts
        (Record.csv_line
           (string_of_int (i + 1) :: List.map Record.exactly (Array.to_list row))))
    edges;
  let blocks = Buffer.create 4096 and table = Buffer.create 512 in
  Buffer.add_string blocks "arm,split,from_step,steps,wrong,log_loss,outside\n";
  Buffer.add_string table "Wrong next bin (%)     train     test\n";
  let open Record in
  let group g =
    Object
      [
        ("calls", Int g.calls);
        ("mistakes", Int g.mistakes);
        ("log_loss", Float (log_loss g));
      ]
  in
  let phase name split { tally; stay; change } =
    Tally.iter_blocks tally (fun _ start steps values ->
        Buffer.add_string blocks
          (csv_line
             ([ name; split; string_of_int start; string_of_int steps ]
             @ List.map measure (Array.to_list values))));
    Object
      (("steps", Int tally.steps)
       :: List.map
            (fun col -> (col, Float (Tally.whole tally col)))
            (Array.to_list columns)
      @ [ ("stay", group stay); ("change", group change) ])
  in
  let started = Sys.time () in
  let steps = ref 0 in
  let evaluate ?growth arm =
    let online = run arm ~learn:true train in
    let frozen, test_mean_mistakes =
      match growth with
      | Some t when arm.name = "stress-120" ->
          let live, test_mean = I.collect_test_means t arm test in
          let held = I.with_feature t test_mean (fun () -> run arm ~learn:false test) in
          (live, Some (I.mistakes held))
      | _ -> (run arm ~learn:false test, None)
    in
    steps := online.tally.steps + frozen.tally.steps;
    let percent t = 100. *. Tally.whole t.tally "wrong" in
    Printf.bprintf table "%-19s %8.2f %8.2f\n" arm.name (percent online) (percent frozen);
    let training = phase arm.name "train" online in
    let testing = phase arm.name "test" frozen in
    let parameters, extra =
      match growth with
      | None -> (arm.parameters, [])
      | Some t ->
          let n, result = report t arm test frozen in
          (n, [ ("growth", result) ])
    in
    let diagnostic =
      match test_mean_mistakes with
      | None -> []
      | Some n -> [ ("all_test_means_mistakes", Int n) ]
    in
    Object
      ([
         ("arm", String arm.name);
         ("parameters", Int parameters);
         ("updates", Int (if arm.parameters = 0 then 0 else online.tally.steps));
         ("train", training);
         ("test", testing);
       ]
      @ extra @ diagnostic)
  in
  let original = List.map (fun a -> evaluate a) (arms seed) in
  let results =
    original
    @ List.map
        (fun (name, setting, cap) ->
          let growth = I.create ~setting ~cap in
          evaluate ~growth (I.arm name growth))
        settings
  in
  let seconds = Sys.time () -. started in
  let manifest =
    Object
      [
        ("command", String "sh runs/e4/regenerate.sh");
        ("commit", String commit);
        ("ocaml", String Sys.ocaml_version);
        ("host", String (Unix.gethostname ()));
        ("dataset", String "https://doi.org/10.24432/C5NS47");
        ( "sha256",
          Object [ ("ae.train", String Sys.argv.(3)); ("ae.test", String Sys.argv.(4)) ]
        );
        ("edges", String "edges.csv");
        ("seed", Int seed);
        ("width", Int width);
        ("head_rate", Float head_rate);
        ("cell_rate", Float cell_rate);
        ("processor_seconds", Float seconds);
        ("steps_per_second", Float (float !steps /. seconds));
        ("peak_heap_bytes", Int ((Gc.quick_stat ()).top_heap_words * (Sys.word_size / 8)));
        ("arms", List results);
      ]
  in
  save "edges.csv" (Buffer.contents cuts);
  save "blocks.csv" (Buffer.contents blocks);
  save "table.txt" (Buffer.contents table);
  save "manifest.json" (to_string manifest ^ "\n");
  print_string (Buffer.contents table)
