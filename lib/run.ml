(** The loop for the minimal and E1 experiments: a world's generator run beside its exact
    filter.

    The first hidden state is drawn from the stationary distribution, which is the prior
    the filter starts from, so the filter's answers are exact from the first step. One
    unscored step follows, so that a previous action and a current observation exist.
    Then, at each scored step, the learner answers, the step is taken, and the learner is
    shown what happened.

    Answering and learning are two functions with a value passed between them. What a
    learner answers is therefore fixed before the action and the outcome of the step
    exist. *)

type context = {
  step : int;  (** counts the scored steps from 0 *)
  previous_action : int;
  observation : int;  (** what the previous step showed: the current observation *)
  exact : float array;
      (** for each action, the exact filter's probability that taking it now shows 1 *)
  belief : Filter.belief;
      (** the exact filter's belief, for scoring. A learner must not read it. *)
}

type outcome = { action : int; obs : int }

type t = {
  world : World.t;
  seed : int;
  steps : int;
  stream_digest : string;
      (** MD5 of the stream, one line "action observation" for each step taken *)
  processor_seconds : float;
  peak_heap_bytes : int;
}

let run (world : World.t) ~seed ~steps ~(answer : context -> 'a)
    ~(learn : context -> 'a -> outcome -> unit) =
  if steps <= 0 then invalid_arg "Run.run: steps must be positive";
  let rng = Random.State.make [| seed |] in
  let stream = Buffer.create (4 * (steps + 1)) in
  let state = ref (World.sample_stationary rng world) in
  let belief = ref (Filter.prior world) in
  let take () =
    let action = World.sample_action rng world in
    let state', obs = World.sample rng world ~state:!state ~action in
    Buffer.add_string stream (Printf.sprintf "%d %d\n" action obs);
    belief := Filter.update world !belief ~action ~obs;
    state := state';
    { action; obs }
  in
  let last = ref (take ()) in
  let started = Sys.time () in
  for step = 0 to steps - 1 do
    let context =
      {
        step;
        previous_action = !last.action;
        observation = !last.obs;
        exact =
          Array.init (World.n_actions world) (fun action ->
              Q.to_float (Filter.predict world !belief ~action ~obs:1));
        belief = !belief;
      }
    in
    let answered = answer context in
    let outcome = take () in
    learn context answered outcome;
    last := outcome
  done;
  {
    world;
    seed;
    steps;
    stream_digest = Digest.to_hex (Digest.string (Buffer.contents stream));
    processor_seconds = Sys.time () -. started;
    peak_heap_bytes = (Gc.quick_stat ()).top_heap_words * (Sys.word_size / 8);
  }

(** Steps per second of processor time, when the run took long enough to measure. *)
let steps_per_second t =
  if t.processor_seconds > 0.0 then Some (float_of_int t.steps /. t.processor_seconds)
  else None

(** What a manifest says about any run: the world, the seed, the stream and the machine.
    It names no host and no path. An experiment adds its own settings and results. *)
let manifest t : (string * Record.json) list =
  [
    ("world", String t.world.name);
    ("first_state", String "drawn from the stationary distribution");
    ("steps", Int t.steps);
    ("unscored_steps_first", Int 1);
    ("seed", Int t.seed);
    ("stream_digest_md5", String t.stream_digest);
    ("ocaml", String Sys.ocaml_version);
    ("os_type", String Sys.os_type);
    ("word_size", Int Sys.word_size);
    ("processor_seconds", Float (Float.round (t.processor_seconds *. 1000.0) /. 1000.0));
    ( "steps_per_second",
      match steps_per_second t with
      | Some r -> Int (int_of_float (Float.round r))
      | None -> Null );
    ("peak_heap_bytes", Int t.peak_heap_bytes);
  ]
