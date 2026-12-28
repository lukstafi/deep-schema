(** One shared E0 stream. Run supplies the stationary prior and one unscored action. Only
    the first answer needs that action from the context. Thereafter advance has already
    saved the next pair before training. Records go to stdout. *)

open Deep_schema
open Td_net
open Record

let block = 10_000
let compare_at = 1_400_000
let steps = 1_500_000
let retention_points = [ 0; block; 800_000; compare_at; steps ]
let vector x = List (Array.to_list (Array.map (fun v -> Float v) x))
let weights w = vector (Array.concat (Array.to_list (Array.concat (Array.to_list w))))

let probe w pair obs =
  let y = ref (values (forward w ~action:1 ~obs pair)) in
  let pairs =
    Array.init 7 (fun _ ->
        let p = !y in
        y := values (forward w ~action:0 ~obs:0 p);
        p)
  in
  Object
    [
      ("reset_bit", Int obs);
      ("pairs", List (Array.to_list (Array.map vector pairs)));
      ("logit_terms", vector (contributions w pairs.(1) pairs.(2)));
    ]

let columns =
  [|
    "F";
    "R";
    "chosen";
    "D_F";
    "D_R";
    "D";
    "wrong";
    "log_loss";
    "outside";
    "float_share";
    "float_sum_per_step";
    "reset_sum_per_step";
  |]

type schedule = Frozen | Published | Late

type arm = {
  name : string;
  schedule : schedule;
  w : float array array array;
  initial : json;
  mutable updates : int;
  mutable current : answer option;
  tally : Tally.t;
  early : Tally.t;  (** scores a retention run makes before its first reset *)
  history : Tally.t;
  mutable snapshots : json list;
  mutable probes : json list;
  mutable retention_probes : json list;
}

let arm name schedule w =
  {
    name;
    schedule;
    w;
    initial = weights w;
    updates = 0;
    current = None;
    tally = Tally.create ~columns ~steps ~block;
    early = Tally.create ~columns ~steps ~block:steps;
    history = Tally.create ~columns:[| "F"; "R" |] ~steps:7 ~block:1;
    snapshots = [];
    probes = [];
    retention_probes = [];
  }

let fixed name = arm name Frozen (hand ())

let answer (c : Run.context) arm =
  match arm.current with
  | Some a -> a
  | None -> forward arm.w ~action:c.previous_action ~obs:c.observation neutral

let step_size arm step =
  match arm.schedule with
  | Frozen -> None
  | Published -> Some (rate step)
  | Late -> Some (rate compare_at)

let retain_probe n arm =
  (* Use the same incoming pair so a probe changes only when the weights change. *)
  arm.retention_probes <-
    Object [ ("end", Int n); ("probes", List (List.map (probe arm.w neutral) [ 0; 1 ])) ]
    :: arm.retention_probes

let learn ~retention (c : Run.context) (o : Run.outcome) k arm a =
  let step = c.step and action = o.action in
  let pair = values a in
  let d = Score.actions pair ~truth:c.exact in
  let wrong, loss = Score.call pair.(action) ~obs:o.obs in
  let chosen = chosen_error a ~action ~exact:c.exact in
  let f = if action = 0 then 1. else 0. in
  (* The neutral pair stands for no history, and only a reset clears it from the hand-set
     pair. A retention run scores what that costs apart from what training costs. *)
  let scores = if retention && Option.is_none k then arm.early else arm.tally in
  Tally.add scores ~step
    [|
      pair.(0);
      pair.(1);
      chosen;
      d.squared.(0);
      d.squared.(1);
      d.mean;
      wrong;
      loss;
      d.outside;
      f;
      f *. chosen;
      (1. -. f) *. chosen;
    |];
  (match k with
  | Some k when step >= compare_at - block && step < compare_at && k <= 6 ->
      Tally.add arm.history ~step:k pair
  | _ -> ());
  let next =
    match step_size arm step with
    | None -> forward arm.w ~action ~obs:o.obs pair
    | Some alpha ->
        arm.updates <- arm.updates + 1;
        advance arm.w a ~alpha ~action ~obs:o.obs
  in
  arm.current <- Some next;
  let n = step + 1 in
  if retention && List.mem n retention_points then retain_probe n arm;
  if n = compare_at then arm.probes <- List.map (probe arm.w (values next)) [ 0; 1 ];
  if List.mem n [ 1; block; 800_000; compare_at; steps ] then
    arm.snapshots <-
      Object
        [ ("update", Int n); ("answered", vector pair); ("after_weights", weights arm.w) ]
      :: arm.snapshots

let report arm =
  let blocks = ref [] and history = ref [] in
  Tally.iter_blocks arm.tally (fun _ start n v ->
      let share = v.(9) in
      let conditional sum p = if p = 0. then Null else Float (sum /. p) in
      blocks :=
        List
          ([
             Int (min steps (start + block));
             Float (Option.value ~default:0. (step_size arm start));
           ]
          @ List.init 9 (fun i -> Float v.(i))
          @ [
              Int (int_of_float (Float.round (float n *. share)));
              conditional v.(10) share;
              conditional v.(11) (1. -. share);
            ])
        :: !blocks);
  Tally.iter_blocks arm.history (fun k _ n v ->
      history :=
        Object
          [
            ("k", Int k);
            ("count", Int n);
            ("mean", vector v);
            ("p", Float (Q.to_float (Float_reset.answer_after_floats k)));
          ]
        :: !history);
  Object
    ([
       ("name", String arm.name);
       ("parameters", Int 16);
       ("updates", Int arm.updates);
       ("initial_weights", arm.initial);
       ("snapshots", List (List.rev arm.snapshots));
       ("history", List (List.rev !history));
       ("probes", List arm.probes);
       ("blocks", List (List.rev !blocks));
     ]
    @
    match arm.retention_probes with
    | [] -> []
    | probes ->
        let n = arm.early.whole.n in
        let chosen = if n = 0 then Null else Float (Tally.whole arm.early "chosen") in
        [
          ("before_first_reset", Object [ ("steps", Int n); ("chosen", chosen) ]);
          ("retention_probes", List (List.rev probes));
        ])

let check_frozen () =
  let control = fixed "renamed-control" in
  let training = arm "fixed" Published (hand ()) in
  let previous_action = Float_reset.reset and action = Float_reset.float in
  let c : Run.context =
    {
      step = 0;
      previous_action;
      observation = 0;
      exact = [| 0.; 1. |];
      belief = Filter.prior Float_reset.world;
    }
  in
  let run arm = learn ~retention:false c { action; obs = 0 } None arm (answer c arm) in
  run control;
  run training;
  if control.updates <> 0 || weights control.w <> control.initial then
    failwith "MISMATCH renamed control must remain frozen";
  if training.updates <> 1 || weights training.w = training.initial then
    failwith "MISMATCH published schedule must update an arm named fixed"

let check_first_reset () =
  let scored ~retention =
    let arm = arm "published" Published (hand ()) in
    let take step k previous_action observation action obs =
      let exact = [| 0.; 0.5 |] and belief = Filter.prior Float_reset.world in
      let c : Run.context = { step; previous_action; observation; exact; belief } in
      learn ~retention c { action; obs } k arm (answer c arm)
    in
    take 0 None Float_reset.float 0 Float_reset.reset 1;
    take 1 (Some 0) Float_reset.reset 1 Float_reset.float 0;
    if arm.updates <> 2 then failwith "MISMATCH unscored steps must still train";
    arm
  in
  let count (t : Tally.t) = t.whole.n in
  let after = scored ~retention:true and all = scored ~retention:false in
  if (count after.early, count after.tally) <> (1, 1) then
    failwith "MISMATCH retention scores must start after the first reset";
  if (count all.early, count all.tally) <> (0, 2) then
    failwith "MISMATCH the learned starts must score every step";
  (* Bit 1 after a reset gives F = sigmoid(-8.885), whatever the pair before it. *)
  let f = 1. /. (1. +. exp 8.885) in
  if Float.abs (Tally.whole after.tally "chosen" -. (f *. f)) > 1e-12 then
    failwith "MISMATCH the first score must come from the reset pair"

let run seed ~retention ~late =
  let rng = Cell.generator ~seed ~inputs:4 ~width:2 in
  let arms =
    if retention then
      [ arm "published" Published (hand ()); fixed "fixed" ]
      @ if late then [ arm "late" Late (hand ()) ] else []
    else
      [
        arm "zero" Published (init (fun () -> 0.));
        arm "random" Published (init (fun () -> Random.State.float rng 0.2 -. 0.1));
        fixed "fixed";
      ]
  in
  if retention then List.iter (retain_probe 0) arms;
  let k = ref Float_reset.since_reset.init in
  let run =
    Run.run Float_reset.world ~seed ~steps
      ~answer:(fun c ->
        k := Float_reset.since_reset.next !k ~action:c.previous_action ~obs:c.observation;
        List.map (answer c) arms)
      ~learn:(fun c answers o -> List.iter2 (learn ~retention c o !k) arms answers)
  in
  let names =
    [ "end"; "alpha" ]
    @ List.init 9 (Array.get columns)
    @ [ "n_float"; "chosen_float"; "chosen_reset" ]
  in
  print_endline
    (to_string
       (Object
          (Run.manifest run
          @ [
              ("block", Int block);
              ("compare_at", Int compare_at);
              ("block_columns", List (List.map (fun s -> String s) names));
              ("arms", List (List.map report arms));
            ])))

let () =
  match Array.to_list Sys.argv with
  | [ _; "--check" ] ->
      check_frozen ();
      check_first_reset ()
  | [ _; seed ] -> run (int_of_string seed) ~retention:false ~late:false
  | [ _; seed; "--retention" ] -> run (int_of_string seed) ~retention:true ~late:false
  | [ _; seed; "--retention-late" ] -> run (int_of_string seed) ~retention:true ~late:true
  | _ -> failwith "usage: e0_td_net SEED [--retention|--retention-late]"
