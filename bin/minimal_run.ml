(* The minimal run of docs/experiments.md: tabular one-step heads on float/reset.

   Three heads answer "reset, see 1" at every step: one reads nothing, one the current
   observation, one the previous action. Each is scored against the exact filter by D, the
   mean squared distance between its answer and the filter's. The exact value of D for
   each head is computed from the kernel and printed beside what the run reached.

   This is an experiment and not a test. It is not part of dune runtest or of CI. *)

open Deep_schema

let world = Float_reset.world
let n_actions = World.n_actions world

type reader = { name : string; cells : int; cell : action:int -> obs:int -> int }
(** What a head may read when it answers. Each reader maps the previous action and the
    current observation to one of [cells] cells. *)

let readers =
  [
    { name = "nothing"; cells = 1; cell = (fun ~action:_ ~obs:_ -> 0) };
    { name = "current observation"; cells = 2; cell = (fun ~action:_ ~obs -> obs) };
    { name = "previous action"; cells = n_actions; cell = (fun ~action ~obs:_ -> action) };
  ]

(** How the step size of an update is chosen. *)
type rule =
  | Count  (** one over the number of updates the cell has had: a running mean *)
  | Constant of float

let rule_name = function Count -> "1/n" | Constant alpha -> Record.exactly alpha

type arm = {
  reader : reader;
  rule : rule;
  heads : Gq.t array;
  counts : int array array;  (** updates of each cell, by question *)
  mutable updates : int;
}
(** One arm: a reader with a step-size rule, holding one head for each action's question
    "take this action, see 1". *)

let initial_answer = 0.5

let make_arm reader rule =
  {
    reader;
    rule;
    heads = Array.init n_actions (fun _ -> Gq.create ~theta:initial_answer reader.cells);
    counts = Array.make_matrix n_actions reader.cells 0;
    updates = 0;
  }

let features reader cell =
  Array.init reader.cells (fun i -> if i = cell then 1.0 else 0.0)

(** What is tallied for each arm at each step. *)
let columns = [| "d_reset"; "d_float"; "wrong"; "log_loss"; "outside" |]

let () =
  let steps = ref 100_000
  and seed = ref 1
  and block = ref 1000
  and alpha = ref 0.01
  and out = ref ""
  and commit = ref "" in
  Arg.parse
    [
      ("--steps", Arg.Set_int steps, "N  scored steps (default 100000)");
      ("--seed", Arg.Set_int seed, "N  seed of the generator (default 1)");
      ("--block", Arg.Set_int block, "N  steps per recorded block (default 1000)");
      ("--alpha", Arg.Set_float alpha, "A  the constant step size (default 0.01)");
      ("--out", Arg.Set_string out, "DIR  write manifest.json, blocks.csv and summary.txt");
      ("--commit", Arg.Set_string commit, "SHA  the commit of the code, for the manifest");
    ]
    (fun arg -> raise (Arg.Bad ("unexpected argument " ^ arg)))
    "minimal_run [options]";
  let steps = !steps and seed = !seed and block = !block and alpha = !alpha in
  (* A step size above one makes a running average overshoot its target, and the noise
     figure printed below has no meaning there. *)
  if steps <= 0 || block <= 0 || not (alpha > 0.0 && alpha <= 1.0) then begin
    prerr_endline
      "minimal_run: --steps and --block must be positive, and --alpha above 0 and at \
       most 1";
    exit 2
  end;
  let rules = [ Count; Constant alpha ] in
  let arms = List.concat_map (fun reader -> List.map (make_arm reader) rules) readers in

  (* The exact figures, from the kernel. *)
  let exact_steps = 64 in
  let exact_d, exact_wrong, cell_noise =
    let stats observer =
      let rows =
        Exact.rows world observer ~question:Float_reset.reset ~steps:exact_steps
      in
      (* The variance a single outcome has around the answer of its cell, averaged over
         cells: what a constant step size leaves in the answer. *)
      let noise =
        List.fold_left
          (fun total (_, mass, answer) ->
            Q.add total (Q.mul mass (Q.mul answer (Q.sub Q.one answer))))
          Q.zero (Exact.tabular rows)
      in
      ( Q.to_float (Exact.tabular_distance rows),
        Q.to_float (Exact.wrong_share world observer ~steps:exact_steps),
        Q.to_float noise )
    in
    let a = stats Exact.nothing
    and b = stats Exact.last_observation
    and c = stats Exact.last_action in
    let pick f =
      [ ("nothing", f a); ("current observation", f b); ("previous action", f c) ]
    in
    (pick (fun (d, _, _) -> d), pick (fun (_, w, _) -> w), pick (fun (_, _, n) -> n))
  in

  (* The run. A head answers both questions from its cell before the step is taken.
     Then only the question about the action taken learns from the step. *)
  let tallies = List.map (fun arm -> (arm, Tally.create ~columns ~steps ~block)) arms in
  let answer (context : Run.context) =
    List.map
      (fun (arm, _) ->
        let cell =
          arm.reader.cell ~action:context.previous_action ~obs:context.observation
        in
        let x = features arm.reader cell in
        (cell, x, Array.init n_actions (fun q -> Gq.answer arm.heads.(q) x)))
      tallies
  in
  let learn (context : Run.context) answered ({ action; obs } : Run.outcome) =
    List.iter2
      (fun (arm, tally) (cell, x, answers) ->
        let sq question = (answers.(question) -. context.exact.(question)) ** 2.0 in
        let p = answers.(action) in
        let clipped = Float.min 0.999 (Float.max 0.001 p) in
        let outside =
          Array.fold_left (fun n a -> if a < 0.0 || a > 1.0 then n + 1 else n) 0 answers
        in
        Tally.add tally ~step:context.step
          [|
            sq Float_reset.reset;
            sq Float_reset.float;
            (if (if p > 0.5 then 1 else 0) <> obs then 1.0 else 0.0);
            -.log (if obs = 1 then clipped else 1.0 -. clipped);
            float_of_int outside /. float_of_int n_actions;
          |];
        arm.counts.(action).(cell) <- arm.counts.(action).(cell) + 1;
        arm.updates <- arm.updates + 1;
        let alpha =
          match arm.rule with
          | Count -> 1.0 /. float_of_int arm.counts.(action).(cell)
          | Constant alpha -> alpha
        in
        ignore
          (Gq.one_step arm.heads.(action) ~x ~c:(float_of_int obs) ~alpha ~alpha_w:alpha))
      tallies answered
  in
  let run = Run.run world ~seed ~steps ~answer ~learn in
  let half = Tally.last_half_from (snd (List.hd tallies)) in

  (* The report. *)
  let lines = Buffer.create 2048 in
  let say fmt = Printf.ksprintf (fun s -> Buffer.add_string lines (s ^ "\n")) fmt in
  say "float/reset, %d steps, seed %d, constant step size %s" steps seed
    (Record.exactly alpha);
  say "";
  say "D on \"reset, see 1\": mean squared distance to the exact filter's answer";
  say "%-20s %-5s %9s %9s %9s %9s" "head reads" "step" "all" "last half" "exact" "+ noise";
  List.iter
    (fun (arm, tally) ->
      let exact = List.assoc arm.reader.name exact_d in
      let noise =
        match arm.rule with
        | Count -> "-"
        | Constant a ->
            Printf.sprintf "%.4f"
              (exact +. (a /. (2.0 -. a) *. List.assoc arm.reader.name cell_noise))
      in
      say "%-20s %-5s %9.4f %9.4f %9.4f %9s" arm.reader.name (rule_name arm.rule)
        (Tally.whole tally "d_reset")
        (Tally.last_half tally "d_reset")
        exact noise)
    tallies;
  say "";
  say "Share of wrong most-likely predictions, log loss, and D on \"float, see 1\"";
  say "%-20s %-5s %9s %9s %9s %9s %9s" "head reads" "step" "wrong" "exact" "log loss"
    "D float" "outside";
  List.iter
    (fun (arm, tally) ->
      let late = Tally.last_half tally in
      say "%-20s %-5s %9.4f %9.4f %9.4f %9.2g %9.4f" arm.reader.name (rule_name arm.rule)
        (late "wrong")
        (List.assoc arm.reader.name exact_wrong)
        (late "log_loss") (late "d_float") (late "outside"))
    tallies;
  say "(these columns are over the last %d steps; \"outside\" is the share of answers"
    (steps - half);
  say "outside the unit interval)";
  say "";
  say "\"+ noise\" is the exact D plus a/(2 - a) times the variance of one outcome";
  say "around its cell's answer: what a constant step size a would leave in a running";
  say "average if outcomes within a cell were independent. They are not, so read it";
  say "as a guide to the size of the gap and not as a prediction.";
  say "";
  say "%s steps per second of processor time, %d KiB peak heap, stream digest %s"
    (match Run.steps_per_second run with
    | Some r -> Printf.sprintf "%.0f" r
    | None -> "unmeasured")
    (run.peak_heap_bytes / 1024) run.stream_digest;
  print_string (Buffer.contents lines);

  if !out <> "" then begin
    let dir = !out in
    Record.write ~dir "summary.txt" (Buffer.contents lines);
    let csv = Buffer.create 4096 in
    Buffer.add_string csv
      (Record.csv_line
         ([ "block"; "first_step"; "steps"; "reads"; "step_size" ] @ Array.to_list columns));
    List.iter
      (fun (arm, tally) ->
        List.iteri
          (fun i (first_step, n, means) ->
            Buffer.add_string csv
              (Record.csv_line
                 ([
                    string_of_int i;
                    string_of_int first_step;
                    string_of_int n;
                    arm.reader.name;
                    rule_name arm.rule;
                  ]
                 @ List.map Record.measure (Array.to_list means))))
          (Tally.blocks tally))
      tallies;
    Record.write ~dir "blocks.csv" (Buffer.contents csv);
    let arm_json (arm, tally) : Record.json =
      Object
        [
          ("reads", String arm.reader.name);
          ("step_size", String (rule_name arm.rule));
          ("parameters", Int (2 * n_actions * arm.reader.cells));
          ("updates", Int arm.updates);
          ("d_reset", Float (Tally.whole tally "d_reset"));
          ("d_reset_last_half", Float (Tally.last_half tally "d_reset"));
          ("d_reset_exact", Float (List.assoc arm.reader.name exact_d));
          ("wrong_last_half", Float (Tally.last_half tally "wrong"));
          ("log_loss_last_half", Float (Tally.last_half tally "log_loss"));
          ("outside_last_half", Float (Tally.last_half tally "outside"));
        ]
    in
    let manifest : Record.json =
      Object
        ([
           ("run", Record.String "minimal run, docs/experiments.md");
           ("behaviour", String "uniform over actions");
           ("questions", String "take each action, see 1");
           ("update", String "GQ one-step, the question of the action taken");
           ("initial_answer", Float initial_answer);
           ("constant_step_size", Float alpha);
           ("block", Int block);
           ("last_half_from_step", Int half);
           ("commit", String !commit);
           ( "command",
             String
               (Printf.sprintf
                  "dune exec bin/minimal_run.exe -- --steps %d --seed %d --block %d \
                   --alpha %s"
                  steps seed block (Record.exactly alpha)) );
         ]
        @ Run.manifest run
        @ [ ("arms", List (List.map arm_json tallies)) ])
    in
    Record.write ~dir "manifest.json" (Record.to_string manifest ^ "\n")
  end
