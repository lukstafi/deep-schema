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

(** The shortest decimal that reads back as the same float, so that a recorded setting
    replays the run it came from. *)
let exactly f =
  let rec go digits =
    let text = Printf.sprintf "%.*g" digits f in
    if digits >= 17 || float_of_string text = f then text else go (digits + 1)
  in
  go 1

let rule_name = function Count -> "1/n" | Constant alpha -> exactly alpha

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

type tally = {
  mutable steps : int;
  mutable d_reset : float;  (** squared distance to the filter, the reset question *)
  mutable d_float : float;  (** the same for the float question *)
  mutable wrong : int;  (** most likely observation was not the one that came *)
  mutable log_loss : float;
  mutable outside : int;  (** answers outside the unit interval, of two a step *)
}
(** Sums over a stretch of steps. *)

let new_tally () =
  { steps = 0; d_reset = 0.0; d_float = 0.0; wrong = 0; log_loss = 0.0; outside = 0 }

let add into from =
  into.steps <- into.steps + from.steps;
  into.d_reset <- into.d_reset +. from.d_reset;
  into.d_float <- into.d_float +. from.d_float;
  into.wrong <- into.wrong + from.wrong;
  into.log_loss <- into.log_loss +. from.log_loss;
  into.outside <- into.outside + from.outside

let mean total t = if t.steps = 0 then nan else total /. float_of_int t.steps

(** The share of answers outside the unit interval. Both questions answer at each step. *)
let outside_share t = mean (float_of_int t.outside /. float_of_int n_actions) t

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

  (* The run. The first state is drawn from the stationary distribution, which is the
     prior the filter starts from. One unscored step follows, so that a previous action
     and a current observation exist. *)
  let rng = Random.State.make [| seed |] in
  let stream = Buffer.create (2 * (steps + 1)) in
  let state = ref (World.sample_stationary rng world) in
  let belief = ref (Filter.prior world) in
  let last_action = ref 0 and last_obs = ref 0 in
  let advance () =
    let action = World.sample_action rng world in
    let state', obs = World.sample rng world ~state:!state ~action in
    Buffer.add_char stream (Char.chr (48 + action));
    Buffer.add_char stream (Char.chr (48 + obs));
    (action, state', obs)
  in
  let settle (action, state', obs) =
    belief := Filter.update world !belief ~action ~obs;
    state := state';
    last_action := action;
    last_obs := obs
  in
  settle (advance ());
  let blocks = (steps + block - 1) / block in
  (* For each arm: its blocks, the whole run, and the last half of the steps. *)
  let tallies =
    List.map
      (fun arm ->
        (arm, Array.init blocks (fun _ -> new_tally ()), new_tally (), new_tally ()))
      arms
  in
  let half = steps / 2 in
  let started = Sys.time () in
  for t = 0 to steps - 1 do
    let exact =
      Array.init n_actions (fun action ->
          Q.to_float (Filter.predict world !belief ~action ~obs:1))
    in
    let ((action, _, obs) as step) = advance () in
    List.iter
      (fun (arm, by_block, all, late) ->
        let cell = arm.reader.cell ~action:!last_action ~obs:!last_obs in
        let x = features arm.reader cell in
        let answers = Array.init n_actions (fun q -> Gq.answer arm.heads.(q) x) in
        let sq question = (answers.(question) -. exact.(question)) ** 2.0 in
        let p = answers.(action) in
        let clipped = Float.min 0.999 (Float.max 0.001 p) in
        let score =
          {
            steps = 1;
            d_reset = sq Float_reset.reset;
            d_float = sq Float_reset.float;
            wrong = (if (if p > 0.5 then 1 else 0) <> obs then 1 else 0);
            log_loss = -.log (if obs = 1 then clipped else 1.0 -. clipped);
            outside =
              Array.fold_left
                (fun n a -> if a < 0.0 || a > 1.0 then n + 1 else n)
                0 answers;
          }
        in
        add by_block.(t / block) score;
        add all score;
        if t >= half then add late score;
        (* Only the question about the action taken learns from this step. *)
        arm.counts.(action).(cell) <- arm.counts.(action).(cell) + 1;
        arm.updates <- arm.updates + 1;
        let alpha =
          match arm.rule with
          | Count -> 1.0 /. float_of_int arm.counts.(action).(cell)
          | Constant alpha -> alpha
        in
        ignore
          (Gq.one_step arm.heads.(action) ~x ~c:(float_of_int obs) ~alpha ~alpha_w:alpha))
      tallies;
    settle step
  done;
  let elapsed = Sys.time () -. started in

  (* The report. *)
  let lines = Buffer.create 2048 in
  let say fmt = Printf.ksprintf (fun s -> Buffer.add_string lines (s ^ "\n")) fmt in
  say "float/reset, %d steps, seed %d, constant step size %s" steps seed (exactly alpha);
  say "";
  say "D on \"reset, see 1\": mean squared distance to the exact filter's answer";
  say "%-20s %-5s %9s %9s %9s %9s" "head reads" "step" "all" "last half" "exact" "+ noise";
  List.iter
    (fun (arm, _, all, late) ->
      let exact = List.assoc arm.reader.name exact_d in
      let noise =
        match arm.rule with
        | Count -> "-"
        | Constant a ->
            Printf.sprintf "%.4f"
              (exact +. (a /. (2.0 -. a) *. List.assoc arm.reader.name cell_noise))
      in
      say "%-20s %-5s %9.4f %9.4f %9.4f %9s" arm.reader.name (rule_name arm.rule)
        (mean all.d_reset all) (mean late.d_reset late) exact noise)
    tallies;
  say "";
  say "Share of wrong most-likely predictions, log loss, and D on \"float, see 1\"";
  say "%-20s %-5s %9s %9s %9s %9s %9s" "head reads" "step" "wrong" "exact" "log loss"
    "D float" "outside";
  List.iter
    (fun (arm, _, _, late) ->
      say "%-20s %-5s %9.4f %9.4f %9.4f %9.2g %9.4f" arm.reader.name (rule_name arm.rule)
        (mean (float_of_int late.wrong) late)
        (List.assoc arm.reader.name exact_wrong)
        (mean late.log_loss late) (mean late.d_float late) (outside_share late))
    tallies;
  say "(these columns are over the last %d steps; \"outside\" is the share of answers"
    (steps - half);
  say "outside the unit interval)";
  say "";
  say "\"+ noise\" is the exact D plus a/(2 - a) times the variance of one outcome";
  say "around its cell's answer: what a constant step size a would leave in a running";
  say "average if outcomes within a cell were independent. They are not, so read it";
  say "as a guide to the size of the gap and not as a prediction.";
  let digest = Digest.to_hex (Digest.string (Buffer.contents stream)) in
  let rate = if elapsed > 0.0 then Some (float_of_int steps /. elapsed) else None in
  let rate_text =
    match rate with Some r -> Printf.sprintf "%.0f" r | None -> "unmeasured"
  in
  let peak = (Gc.quick_stat ()).top_heap_words * (Sys.word_size / 8) in
  say "";
  say "%s steps per second of processor time, %d KiB peak heap, stream digest %s"
    rate_text (peak / 1024) digest;
  print_string (Buffer.contents lines);

  if !out <> "" then begin
    let dir = !out in
    if not (Sys.file_exists dir) then Sys.mkdir dir 0o755;
    let write name f =
      let oc = open_out (Filename.concat dir name) in
      f oc;
      close_out oc
    in
    write "summary.txt" (fun oc -> output_string oc (Buffer.contents lines));
    write "blocks.csv" (fun oc ->
        output_string oc
          "block,first_step,steps,reads,step_size,d_reset,d_float,wrong,log_loss,outside\n";
        List.iter
          (fun (arm, by_block, _, _) ->
            Array.iteri
              (fun i (b : tally) ->
                Printf.fprintf oc "%d,%d,%d,%s,%s,%.9g,%.9g,%.9g,%.9g,%.9g\n" i
                  (i * block) b.steps arm.reader.name (rule_name arm.rule)
                  (mean b.d_reset b) (mean b.d_float b)
                  (mean (float_of_int b.wrong) b)
                  (mean b.log_loss b) (outside_share b))
              by_block)
          tallies);
    write "manifest.json" (fun oc ->
        let arm_json (arm, _, all, late) =
          Printf.sprintf
            "    {\"reads\": \"%s\", \"step_size\": \"%s\", \"parameters\": %d, \
             \"updates\": %d,\n\
            \     \"d_reset\": %.9g, \"d_reset_last_half\": %.9g, \"d_reset_exact\": %.9g,\n\
            \     \"wrong_last_half\": %.9g, \"log_loss_last_half\": %.9g, \
             \"outside_last_half\": %.9g}"
            arm.reader.name (rule_name arm.rule)
            (2 * n_actions * arm.reader.cells)
            arm.updates (mean all.d_reset all) (mean late.d_reset late)
            (List.assoc arm.reader.name exact_d)
            (mean (float_of_int late.wrong) late)
            (mean late.log_loss late) (outside_share late)
        in
        Printf.fprintf oc
          "{\n\
          \  \"run\": \"minimal run, docs/experiments.md\",\n\
          \  \"world\": \"%s\",\n\
          \  \"behaviour\": \"uniform over actions\",\n\
          \  \"questions\": \"take each action, see 1\",\n\
          \  \"update\": \"GQ one-step, the question of the action taken\",\n\
          \  \"first_state\": \"drawn from the stationary distribution\",\n\
          \  \"initial_answer\": %s,\n\
          \  \"steps\": %d,\n\
          \  \"unscored_steps_first\": 1,\n\
          \  \"last_half_from_step\": %d,\n\
          \  \"block\": %d,\n\
          \  \"seed\": %d,\n\
          \  \"constant_step_size\": %s,\n\
          \  \"stream_digest_md5\": \"%s\",\n\
          \  \"commit\": \"%s\",\n\
          \  \"command\": \"dune exec bin/minimal_run.exe -- --steps %d --seed %d \
           --block %d --alpha %s\",\n\
          \  \"ocaml\": \"%s\",\n\
          \  \"os_type\": \"%s\",\n\
          \  \"word_size\": %d,\n\
          \  \"processor_seconds\": %.3f,\n\
          \  \"steps_per_second\": %s,\n\
          \  \"peak_heap_bytes\": %d,\n\
          \  \"arms\": [\n\
           %s\n\
          \  ]\n\
           }\n"
          world.name (exactly initial_answer) steps half block seed (exactly alpha) digest
          !commit steps seed block (exactly alpha) Sys.ocaml_version Sys.os_type
          Sys.word_size elapsed
          (match rate with Some r -> Printf.sprintf "%.0f" r | None -> "null")
          peak
          (String.concat ",\n" (List.map arm_json tallies)))
  end
