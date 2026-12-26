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
  let results =
    List.map
      (fun arm ->
        let online = run arm ~learn:true train in
        let frozen = run arm ~learn:false test in
        steps := online.tally.steps + frozen.tally.steps;
        let percent t = 100. *. Tally.whole t.tally "wrong" in
        Printf.bprintf table "%-19s %8.2f %8.2f\n" arm.name (percent online)
          (percent frozen);
        let training = phase arm.name "train" online in
        let testing = phase arm.name "test" frozen in
        Object
          [
            ("arm", String arm.name);
            ("parameters", Int arm.parameters);
            ("updates", Int (if arm.parameters = 0 then 0 else online.tally.steps));
            ("train", training);
            ("test", testing);
          ])
      (arms seed)
  in
  let seconds = Sys.time () -. started in
  let manifest =
    Object
      [
        ("command", String "sh runs/e4/regenerate.sh");
        ("commit", String commit);
        ("ocaml", String Sys.ocaml_version);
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
