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
        (List.fold_left (fun n (_, steps, _) -> n + steps) 0 (Tally.blocks t) = 1500
        && List.for_all
             (fun (first, steps, means) ->
               (* a block's steps are consecutive from its first *)
               means.(0) = float_of_int first +. (float_of_int (steps - 1) /. 2.0))
             (Tally.blocks t)))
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
  let calls = ref 0 and in_order = ref true and exact_ok = ref true in
  (* The filter, kept here from the prior and the same actions and observations. *)
  let belief = ref None in
  let answer (c : Run.context) =
    if c.step <> !calls then in_order := false;
    incr calls;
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
    if answered != c then in_order := false;
    belief := Option.map (fun b -> Filter.update w b ~action:o.action ~obs:o.obs) !belief
  in
  let run = Run.run w ~seed ~steps ~answer ~learn in
  (run, !calls = steps && !in_order, !exact_ok)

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

let () =
  tallies ();
  records ();
  run_loop ();
  finish ()
