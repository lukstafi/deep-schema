open Deep_schema
(** E2's grouping tests alone, at 16, 64 or 256 drawers. Watch the start of a stream and
    say which pulls each rule would give a line of their own. Nothing is trained. The
    layout only places the hosts and scores the answers.

    Arguments: drawers, seed, waits as shares of the budget ("128,32"), then rules of
    [Recovery.rule]. Emit JSON on stdout. With --pairs, drawers, seed and one wait, write
    the pairs themselves, two bytes each with the low byte first. The digest covers the
    same bytes. *)

open Workshop
open Recovery
open Record

let stop n share = 65536 * n / share

let watch n seed waits names =
  let w = Workshop.make ~drawers:n () in
  let actions = 2 * n in
  let hosts = Array.of_list (Workshop_stream.hosts w) in
  let kind a = w.parts.(fst w.routes.(a)).kind in
  let touches h a = fst w.routes.(h) = fst w.routes.(a) in
  let rules = List.map (fun name -> (name, rule name)) names in
  let evidence =
    List.map (fun (_, r) -> window r ~actions) rules
    |> List.sort_uniq compare
    |> List.map (fun window -> (window, Array.map (fun _ -> evidence actions) hosts))
  in
  let judge r k =
    let rows = List.assoc (window r ~actions) evidence in
    let truth = ref 0 and short = ref 0 in
    let missed = ref [] and extra = ref [] in
    let weakest = ref infinity and strongest = ref 0. in
    Array.iteri
      (fun i host ->
        if kind host = k then
          for a = 0 to actions - 1 do
            let e = rows.(i) in
            let chosen = relevant r e a and nats = deviance e a in
            let pull = List [ Int host; Int a ] in
            if touches host a then (
              incr truth;
              weakest := Float.min !weakest nats;
              if not chosen then (
                missed := pull :: !missed;
                if min e.counts.(2 * a) e.counts.((2 * a) + 1) < 24 then incr short))
            else (
              strongest := Float.max !strongest nats;
              if chosen then extra := pull :: !extra)
          done)
      hosts;
    Object
      [
        ("true", Int !truth);
        ("missed", List (List.rev !missed));
        ("short", Int !short);
        ("extra", List (List.rev !extra));
        ("weakest", Float !weakest);
        ("strongest", Float !strongest);
      ]
  in
  let next = Workshop_stream.sampler w seed in
  let h = history actions and bytes = Buffer.create 65536 in
  let last = List.fold_left (fun m d -> max m (stop n d)) 0 waits in
  let found = ref [] in
  for time = 0 to last do
    let pair = next () in
    Buffer.add_uint16_le bytes pair;
    Array.iteri
      (fun i host ->
        if time > 0 && host = pair / 2 then
          List.iter
            (fun (window, rows) -> observe ~window rows.(i) h time (pair mod 2))
            evidence)
      hosts;
    remember h time pair;
    List.iter
      (fun share ->
        if stop n share = time then
          let one (name, r) =
            ( name,
              Object
                [ ("convention", judge r Convention); ("sticking", judge r Sticking) ] )
          in
          found := (string_of_int share, Object (List.map one rules)) :: !found)
      waits
  done;
  Object
    [
      ("hosts", Int (Array.length hosts));
      ("prefix_digest", String (Digest.to_hex (Digest.string (Buffer.contents bytes))));
      ("waits", Object (List.rev !found));
    ]

let () =
  match Array.to_list Sys.argv with
  | [ _; "--pairs"; n; seed; share ] ->
      let n = int_of_string n in
      let next =
        Workshop_stream.sampler (Workshop.make ~drawers:n ()) (int_of_string seed)
      in
      set_binary_mode_out stdout true;
      let bytes = Buffer.create 65536 in
      for _ = 0 to stop n (int_of_string share) do
        Buffer.add_uint16_le bytes (next ())
      done;
      print_string (Buffer.contents bytes)
  | _ :: n :: seed :: waits :: (_ :: _ as rules) ->
      let waits = List.map int_of_string (String.split_on_char ',' waits) in
      watch (int_of_string n) (int_of_string seed) waits rules
      |> to_string |> print_endline
  | _ -> invalid_arg "drawers seed waits rules, or --pairs drawers seed wait"
