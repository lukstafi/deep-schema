(** One shared E0 stream. Run supplies the stationary prior and one unscored action. Only
    the first answer needs that action from the context. Thereafter advance has already
    saved the next pair before training. Records go to stdout. *)

open Deep_schema
open Td_net
open Record

let block = 10_000
let compare_at = 1_400_000
let steps = 1_500_000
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

type arm = {
  name : string;
  w : float array array array;
  initial : json;
  mutable current : answer option;
  tally : Tally.t;
  history : Tally.t;
  mutable snapshots : json list;
  mutable probes : json list;
}

let arm name w =
  {
    name;
    w;
    initial = weights w;
    current = None;
    tally = Tally.create ~columns ~steps ~block;
    history = Tally.create ~columns:[| "F"; "R" |] ~steps:7 ~block:1;
    snapshots = [];
    probes = [];
  }

let answer (c : Run.context) arm =
  match arm.current with
  | Some a -> a
  | None -> forward arm.w ~action:c.previous_action ~obs:c.observation neutral

let alpha arm step = if arm.name = "fixed" then 0. else rate step

let learn (c : Run.context) (o : Run.outcome) k arm a =
  let step = c.step and action = o.action in
  let pair = values a in
  let d = Score.actions pair ~truth:c.exact in
  let wrong, loss = Score.call pair.(action) ~obs:o.obs in
  let chosen = chosen_error a ~action ~exact:c.exact in
  let f = if action = 0 then 1. else 0. in
  Tally.add arm.tally ~step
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
  let next = advance arm.w a ~alpha:(alpha arm step) ~action ~obs:o.obs in
  arm.current <- Some next;
  let n = step + 1 in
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
          ([ Int (start + n); Float (alpha arm start) ]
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
    [
      ("name", String arm.name);
      ("parameters", Int 16);
      ("updates", Int (if arm.name = "fixed" then 0 else steps));
      ("initial_weights", arm.initial);
      ("snapshots", List (List.rev arm.snapshots));
      ("history", List (List.rev !history));
      ("probes", List arm.probes);
      ("blocks", List (List.rev !blocks));
    ]

let () =
  let seed = int_of_string Sys.argv.(1) in
  let rng = Cell.generator ~seed ~inputs:4 ~width:2 in
  let arms =
    [
      arm "zero" (init (fun () -> 0.));
      arm "random" (init (fun () -> Random.State.float rng 0.2 -. 0.1));
      arm "fixed" (hand ());
    ]
  in
  let k = ref Float_reset.since_reset.init in
  let run =
    Run.run Float_reset.world ~seed ~steps
      ~answer:(fun c ->
        k := Float_reset.since_reset.next !k ~action:c.previous_action ~obs:c.observation;
        List.map (answer c) arms)
      ~learn:(fun c answers o -> List.iter2 (learn c o !k) arms answers)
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
