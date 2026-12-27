(** One seed of the E3 pull study. The runner checks the shared streams and the global GQ
    scores against E3. *)

open Deep_schema
open Drawer
open Drawer_log
open Drawer_lag

let episodes = Drawer_tape.episodes
let seed = int_of_string Sys.argv.(1)

let () =
  if int_of_string Sys.argv.(2) <> threshold then
    failwith "support cutoff MISMATCH between E3 and the pull study"

let started = Sys.time ()
let tapes = Drawer_tape.make seed
let { Drawer_tape.convention; calibration; _ } = tapes
let f = Record.measure
let int = string_of_int
let row fields = print_string (Record.csv_line fields)

let study log p clock correction =
  let head = ref (create ~correction) in
  let question h first =
    let exact = Bool.to_int (correct convention h.mark = Right) in
    let tally () =
      Tally.create
        ~columns:[| "D"; "outside"; "wrong"; "loss" |]
        ~steps:episodes ~block:(episodes / 2)
    in
    let earlier = tally () and pull = tally () in
    let score step =
      let add t y =
        let wrong, loss = Score.call y ~obs:exact in
        Tally.add t ~step
          [| Score.squared y (float exact); Score.outside y; wrong; loss |]
      in
      let a, b = read !head h first in
      add earlier a;
      add pull b
    in
    let save () =
      let bank = !head and action = first_id first in
      let visits = bank.visits.((action * dim) + cell h)
      and pairs = bank.visits.((pull_id Right * dim) + pull_cell History h first) in
      let supported = Bank.support bank (mark h) ~action ~at_least:threshold = Ok () in
      let emit name t final =
        row
          [
            "score";
            p;
            (if correction then "GQ" else "TD");
            (if clock = Global then "global" else "visits");
            name;
            (if h.mark = Red then "red" else "blue");
            actions.(action);
            int visits;
            int pairs;
            (if supported then "ok" else "refused");
            int exact;
            f final;
            f (Tally.whole t "D");
            f (Tally.last_half t "D");
            f (Tally.last_half t "outside");
            f (Tally.last_half t "wrong");
            f (Tally.last_half t "loss");
          ]
      in
      let a, b = read bank h first in
      emit "first" earlier a;
      emit "pull" pull b
    in
    (score, save)
  in
  let questions mark = List.map (question { calibration; mark }) [ Inspect; Skip ] in
  let red = questions Red and blue = questions Blue in
  Array.iteri
    (fun step (e : episode) ->
      List.iter
        (fun (score, _) -> score step)
        (if e.history.mark = Red then red else blue);
      head := train clock !head e)
    log;
  List.iter (fun (_, save) -> save ()) (red @ blue)

let study_tape prob log =
  let p = f (Q.to_float prob) in
  let stream = Drawer_tape.packed log in
  row
    [
      "log";
      p;
      Drawer_tape.calibration_label calibration;
      Digest.to_hex (Digest.string stream);
      stream;
    ];
  List.iter
    (fun clock ->
      study log p clock true;
      study log p clock false)
    [ Global; Visits ]

let () =
  Drawer_tape.iter tapes
    ~uniform:(fun old _ -> study_tape half old)
    ~biased:(fun _ -> study_tape);
  let seconds = Sys.time () -. started in
  row
    [
      "run";
      Sys.ocaml_version;
      f seconds;
      f (float (8 * episodes) /. seconds);
      int ((Gc.quick_stat ()).top_heap_words * (Sys.word_size / 8));
    ]
