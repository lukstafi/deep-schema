(* The parts every experiment shares: the run loop, the tallies and the record writers.
   A run is an experiment and is not tested. These checks are about the scaffolding, and
   each holds for any seed. *)

open Deep_schema
open Check
open Fixtures

let tallies () =
  print_endline "Tallies by block, whole run and last half";
  let fill ~steps ~block =
    let t = Tally.create ~columns:[| "step"; "one" |] ~steps ~block in
    for step = 0 to steps - 1 do
      Tally.add t ~step [| float_of_int step; 1.0 |]
    done;
    t
  in
  (* 1500 steps: the last half is steps 750 to 1499, whose mean is 1124.5. *)
  List.iter
    (fun block ->
      let t = fill ~steps:1500 ~block in
      require
        (Printf.sprintf "blocks of %d: the last half is 750 steps from step 750" block)
        (Tally.last_half_from t = 750
        && Tally.last_half_steps t = 750
        && Tally.last_half t "step" = 1124.5);
      require
        (Printf.sprintf "blocks of %d: the whole run is 1500 steps" block)
        (Tally.whole t "step" = 749.5 && Tally.whole t "one" = 1.0);
      require
        (Printf.sprintf "blocks of %d: the blocks cover each step once" block)
        (let total = ref 0 and consecutive = ref true and numbered = ref true in
         Tally.iter_blocks t (fun b first steps means ->
             total := !total + steps;
             if first <> b * block then numbered := false;
             (* a block's steps are consecutive from its first *)
             if means.(0) <> float_of_int first +. (float_of_int (steps - 1) /. 2.0) then
               consecutive := false);
         !total = 1500 && !consecutive && !numbered))
    [ 1000; 7; 1500; 4000 ];
  let t = fill ~steps:7 ~block:2 in
  require "an odd run's last half is the larger half"
    (Tally.last_half_from t = 3 && Tally.last_half_steps t = 4);
  let refuses f = match f () with _ -> false | exception Invalid_argument _ -> true in
  require "a step outside the run is refused"
    (refuses (fun () -> Tally.add t ~step:7 [| 0.0; 0.0 |])
    && refuses (fun () -> Tally.add t ~step:(-1) [| 0.0; 0.0 |]));
  require "a row of the wrong width is refused"
    (refuses (fun () -> Tally.add t ~step:0 [| 0.0 |]));
  require "an unknown column is refused" (refuses (fun () -> Tally.whole t "missing"))

let records () =
  print_endline "Record writers";
  require "a setting reads back as the float it was"
    (List.for_all
       (fun f -> float_of_string (Record.exactly f) = f)
       [ 0.1; 0.01; 0.0123456789; 1.0 /. 3.0; 1e-300; 5e-324; 123456789.123456789; 0.5 ]);
  require "and is written short when it can be"
    (Record.exactly 0.01 = "0.01" && Record.exactly 0.5 = "0.5");
  require "a number that does not exist is written as null"
    (Record.to_string (List [ Float nan; Float infinity; Float neg_infinity ])
    = "[\n  null,\n  null,\n  null\n]");
  require "a string cannot break out of its quotes"
    (Record.to_string (String "a\"b\\c\nd\001") = {|"a\"b\\c\nd\u0001"|});
  require "an object is laid out as its manifest will be read"
    (Record.to_string
       (Object
          [
            ("seed", Int 1);
            ("rate", Null);
            ("arms", List [ Object [ ("reads", String "nothing"); ("d", Float 0.25) ] ]);
          ])
    = "{\n\
      \  \"seed\": 1,\n\
      \  \"rate\": null,\n\
      \  \"arms\": [\n\
      \    {\"reads\": \"nothing\", \"d\": 0.25}\n\
      \  ]\n\
       }");
  require "a CSV field with a comma or a quote is quoted"
    (Record.csv_line [ "a"; "b,c"; {|d"e|}; "1.5" ] = "a,\"b,c\",\"d\"\"e\",1.5\n")

(** Run [w] and check the loop's promises against a replay of what it showed. *)
let loop (w : World.t) ~seed ~steps =
  let calls = ref 0 and lessons = ref 0 and in_order = ref true and exact_ok = ref true in
  (* The answer that has not had its lesson yet. *)
  let pending = ref None in
  (* The filter, kept here from the prior and the same actions and observations. *)
  let belief = ref None in
  let answer (c : Run.context) =
    if c.step <> !calls || !pending <> None then in_order := false;
    incr calls;
    pending := Some c.step;
    let b =
      match !belief with
      | Some b -> b
      | None ->
          (* The unscored first step is the previous action and current observation of
             step 0. *)
          Filter.update w (Filter.prior w) ~action:c.previous_action ~obs:c.observation
    in
    belief := Some b;
    Array.iteri
      (fun action p ->
        if p <> Q.to_float (Filter.predict w b ~action ~obs:1) then exact_ok := false)
      c.exact;
    c
  in
  let learn (c : Run.context) (answered : Run.context) (o : Run.outcome) =
    if answered != c || !pending <> Some c.step then in_order := false;
    incr lessons;
    pending := None;
    belief := Option.map (fun b -> Filter.update w b ~action:o.action ~obs:o.obs) !belief
  in
  let run = Run.run w ~seed ~steps ~answer ~learn in
  (run, !calls = steps && !lessons = steps && !pending = None && !in_order, !exact_ok)

let run_loop () =
  print_endline "The run loop";
  List.iter
    (fun (w : World.t) ->
      let run, counted, exact = loop w ~seed:3 ~steps:300 in
      require (w.name ^ ": one answer and one lesson for each step, in order") counted;
      require
        (w.name ^ ": the answers it shows are the filter's, from the prior on")
        exact;
      let again, _, _ = loop w ~seed:3 ~steps:300 in
      let other, _, _ = loop w ~seed:4 ~steps:300 in
      require
        (w.name ^ ": the same seed gives the same stream")
        (run.stream_digest = again.stream_digest);
      require
        (w.name ^ ": another seed gives another")
        (run.stream_digest <> other.stream_digest))
    [ noisy_look; Flip.world; Float_reset.world ];
  let run, _, _ = loop Flip.world ~seed:1 ~steps:1 in
  require "a manifest for a run too short to time has a null rate or a number"
    (match List.assoc "steps_per_second" (Run.manifest run) with
    | Null | Int _ -> true
    | _ -> false);
  require "a run of no steps is refused"
    (match
       Run.run Flip.world ~seed:1 ~steps:0 ~answer:ignore ~learn:(fun _ () _ -> ())
     with
    | _ -> false
    | exception Invalid_argument _ -> true)

let sampler () =
  print_endline "The sampler";
  (* Every integer below the denominator, counted by the outcome it selects. *)
  let exact weighted =
    let d = World.denominator weighted in
    let counts = Hashtbl.create 8 in
    let u = ref Z.zero in
    while Z.lt !u d do
      let x = World.choose weighted !u in
      Hashtbl.replace counts x (1 + Option.value (Hashtbl.find_opt counts x) ~default:0);
      u := Z.succ !u
    done;
    List.for_all
      (fun (x, p) ->
        Q.equal p
          (Q.make (Z.of_int (Option.value (Hashtbl.find_opt counts x) ~default:0)) d))
      weighted
  in
  let w = Float_reset.world in
  let stationary = Array.to_list (Array.mapi (fun s p -> (s, p)) (World.stationary w)) in
  require "the first state of a run has the filter's prior as its distribution, exactly"
    (exact stationary);
  require "so do an action and a step of the kernel"
    (exact (Array.to_list (Array.mapi (fun a p -> (a, p)) w.policy))
    && exact (List.map (fun (s, o, p) -> ((s, o), p)) (w.kernel 0 Float_reset.float))
    && exact [ ("a", Q.of_ints 1 6); ("b", Q.zero); ("c", Q.of_ints 5 6) ]);
  let rare = Q.make Z.one (Z.shift_left Z.one 60) in
  let lopsided = [ ("common", Q.sub Q.one rare); ("rare", rare) ] in
  require "an outcome of probability 2^-60 owns one integer in 2^60"
    (World.choose lopsided Z.zero = "common"
    && World.choose lopsided (Z.sub (Z.shift_left Z.one 60) (Z.of_int 2)) = "common"
    && World.choose lopsided (Z.pred (Z.shift_left Z.one 60)) = "rare");
  (* What a draw costs. [next] is the generator's next 30 bits, read from a copy. *)
  let next rng = Random.State.bits (Random.State.copy rng) in
  let rng = Random.State.make [| 5 |] in
  let before = next rng in
  let drawn = World.uniform_below rng Z.one in
  require "a bound of 1 gives 0 and draws nothing"
    (Z.equal drawn Z.zero && next rng = before);
  ignore (World.sample rng w ~state:2 ~action:Float_reset.reset);
  require "so a certain step of the kernel draws nothing" (next rng = before);
  let costs_one bound =
    List.for_all
      (fun seed ->
        let rng = Random.State.make [| seed |] in
        let twin = Random.State.copy rng in
        let drawn = World.uniform_below rng (Z.of_int bound) in
        let bits = Random.State.bits twin in
        Z.equal drawn (Z.of_int (bits land (bound - 1))) && next rng = next twin)
      (List.init 50 Fun.id)
  in
  require "a fair coin costs one draw and throws none away" (costs_one 2);
  require "so does any power of two" (costs_one 4 && costs_one 1024);
  let rng = Random.State.make [| 7 |] in
  require "every draw is below its bound"
    (List.for_all
       (fun bound ->
         let bound = Z.of_int bound in
         List.for_all
           (fun _ -> Z.lt (World.uniform_below rng bound) bound)
           (List.init 200 Fun.id))
       [ 1; 2; 3; 5; 6; 209; 1000 ]
    &&
    let wide = Z.succ (Z.shift_left Z.one 70) in
    List.for_all
      (fun _ -> Z.lt (World.uniform_below rng wide) wide)
      (List.init 200 Fun.id));
  require "a bound of zero is refused"
    (match World.uniform_below rng Z.zero with
    | _ -> false
    | exception Invalid_argument _ -> true)

let () =
  sampler ();
  tallies ();
  records ();
  run_loop ();
  finish ()
