(* E1 with one item per source. The JSON stream contains a manifest and
   block means for the table builder. Development compares the cells alone
   on the same histories, without the bank or any confirmation seeds. *)
open Deep_schema
open Record

let steps = 100_000
let block = 10_000
let wrong_block = 100
let rule = Bank.Decay { initial = 0.1; half_life = 1000. }
let floats a = List (Array.to_list (Array.map (fun x -> Float x) a))

let blocks tally =
  let rows = ref [] in
  Tally.iter_blocks tally (fun _ _ _ means -> rows := floats means :: !rows);
  List (List.rev !rows)

type reader = {
  name : string;
  source : Source.t;
  item : Items.item option;
  initial : float option;
  item_d : Tally.t;
  heads : (bool * Bank.t * Tally.t) list;
  wrong : Tally.t;
  limit : float array option;
}

let () =
  let world_name = ref ""
  and seed = ref 0
  and commit = ref ""
  and cell_step = ref 0.
  and develop = ref false in
  Arg.parse
    [
      ("--world", Arg.Set_string world_name, "flip or float/reset");
      ("--seed", Arg.Set_int seed, "stream and cell seed");
      ("--commit", Arg.Set_string commit, "code revision");
      ("--cell-step", Arg.Set_float cell_step, "initial cell step for confirmation");
      ("--develop", Arg.Set develop, "compare cell steps on development seeds");
    ]
    (fun s -> raise (Arg.Bad s))
    "e1_items [options]";
  let world, host =
    match !world_name with
    | "flip" -> (Flip.world, Flip.move_left)
    | "float/reset" -> (Float_reset.world, Float_reset.reset)
    | _ -> raise (Arg.Bad "unknown world")
  in
  let seed = !seed and develop = !develop in
  if
    not
      (if develop then seed >= 31 && seed <= 33
       else seed >= 1 && seed <= 30 && !cell_step > 0.)
  then
    invalid_arg
      "expected development seeds 31-33 or confirmation seeds 1-30 and a cell step";
  let actions = World.n_actions world in
  let one = Question.one_step world and follow = Question.then_take world ~follow:host in
  let ds = Array.map (fun a -> "d_" ^ a) world.actions in
  let columns = Array.concat [ [| "d" |]; ds; [| "outside"; "excess" |] ] in
  let tally columns = Tally.create ~steps ~block ~columns in
  let reader ?item ?limit name (source : Source.t) =
    (* Compare all four items on the same observable cells. A learned scalar
       such as the trace cell can change at every visit. *)
    let situation =
      match item with
      | None -> Fun.id
      | Some _ -> fun x -> Array.sub x 0 (Context.dim Context.observation)
    in
    let head ~single lambda columns =
      let q = if single then one else follow in
      ( single,
        Bank.create world q ~dim:source.dim ~lambda ~rule ~initial:(source.constant 0.5)
          ~situation (),
        tally columns )
    in
    let heads =
      if develop then []
      else
        [
          head ~single:true 0. (Array.append columns [| "wrong"; "log_loss" |]);
          head ~single:false 0. columns;
          head ~single:false 1. columns;
        ]
    in
    {
      name;
      source;
      item;
      initial = Option.map (fun (i : Items.item) -> i.value ()) item;
      item_d = tally [| "d" |];
      heads;
      wrong = Tally.create ~steps ~block:wrong_block ~columns:[| "wrong" |];
      limit;
    }
  in
  let baseline (Context.Context c as context) =
    let theta =
      Exact.settles world c.observer ~features:c.features ~dim:c.dim one ~lambda:0.
        ~steps:40 ()
    in
    let limit =
      Exact.distance_of_weights world c.observer ~features:c.features ~dim:c.dim one theta
        ~depth:1 ~steps:40
    in
    reader ~limit c.name (Source.of_context context)
  in
  let with_item name item = reader ~item name (Items.source item) in
  let cell initial =
    with_item
      (if develop then exactly initial else "trace cell")
      (Items.recurrent ~host ~actions ~seed ~initial)
  in
  let candidates = [ 0.03; 0.1; 0.3 ] in
  let readers =
    if develop then List.map cell candidates
    else
      [
        baseline Context.observation;
        baseline (Context.observation_and_action world);
        with_item "duration" (Items.duration ~host);
        with_item "predicted" (Items.predicted ~host ~actions);
        with_item "graded" (Items.graded ~host ~actions);
        cell !cell_step;
      ]
  in
  let answer (c : Run.context) =
    List.map
      (fun r ->
        if c.step = 0 then r.source.advance ~action:c.previous_action ~obs:c.observation;
        let x = r.source.read () in
        let answers =
          List.map
            (fun (_, h, _) -> Array.init actions (fun action -> Bank.answer h x ~action))
            r.heads
        in
        (x, answers))
      readers
  in
  let learn (c : Run.context) answered ({ action; obs } : Run.outcome) =
    let step = c.step in
    let later =
      if develop then [||]
      else
        Array.init actions (fun action ->
            Q.to_float (Question.exact world follow c.belief ~action ~depth:2))
    in
    List.iter2
      (fun r (context, answers) ->
        Option.iter
          (fun (i : Items.item) ->
            Tally.add r.item_d ~step [| (i.value () -. c.exact.(host)) ** 2. |])
          r.item;
        r.source.advance ~action ~obs;
        let next_context = r.source.read () in
        List.iter2
          (fun (single, (h : Bank.t), t) ys ->
            let truth = if single then c.exact else later in
            let squared = Array.map2 (fun y p -> (y -. p) ** 2.) ys truth in
            let mean xs = Array.fold_left ( +. ) 0. xs /. float actions in
            let excess =
              Array.map (fun y -> Float.max 0. (Float.max (-.y) (y -. 1.))) ys
            in
            let outside = mean (Array.map (fun y -> if y > 0. then 1. else 0.) excess) in
            let calls =
              if single then (
                let y = ys.(action) in
                let p = Float.min 0.999 (Float.max 0.001 y) in
                let wrong = if y > 0.5 = (obs = 1) then 0. else 1. in
                Tally.add r.wrong ~step [| wrong |];
                [| wrong; -.log (if obs = 1 then p else 1. -. p) |])
              else [||]
            in
            Tally.add t ~step
              (Array.concat
                 [ [| mean squared |]; squared; [| outside; mean excess |]; calls ]);
            Bank.learn h ~context ~action
              ~behaviour:(Q.to_float world.policy.(action))
              ~obs ~next_context)
          r.heads answers)
      readers answered
  in
  let run = Run.run world ~seed ~steps ~answer ~learn in
  let metrics (t : Tally.t) f =
    Object (Array.to_list (Array.map (fun key -> (key, Float (f t key))) t.columns))
  in
  let arm (single, (h : Bank.t), t) =
    Object
      [
        ("question", String h.question.name);
        ("lambda", if single then floats [| 0.; 1. |] else floats [| h.lambda |]);
        ("step", String (Bank.rule_name h.rule));
        ("parameters", Int (2 * Array.length h.gq.theta));
        ("updates", Int h.updates);
        ("weights", floats h.gq.theta);
        ("auxiliary", floats h.gq.w);
        ("refused", Int (Bank.refused_actions h ~at_least:30));
        ("whole", metrics t Tally.whole);
        ("last_half", metrics t Tally.last_half);
        ("blocks", blocks t);
      ]
  in
  let describe r =
    let fields =
      match (r.item, r.initial, r.limit) with
      | Some i, Some initial, _ ->
          let params = i.parameters () in
          [
            ("initial", Float initial);
            ("parameters", Int (Array.length params));
            ("values", floats params);
            ("updates", Int (i.updates ()));
            ("item_d", Float (Tally.whole r.item_d "d"));
            ("item_d_last_half", Float (Tally.last_half r.item_d "d"));
            ("item_blocks", blocks r.item_d);
          ]
      | None, None, Some limit -> [ ("one_step_kernel_d", floats limit) ]
      | _ -> assert false
    in
    Object
      ([ ("source", String r.name); ("heads", List (List.map arm r.heads)) ]
      @ fields
      @ if develop then [] else [ ("wrong_blocks", blocks r.wrong) ])
  in
  let args = if develop then "--develop" else "--cell-step " ^ exactly !cell_step in
  let manifest =
    Object
      (Run.manifest run
      @ [
          ("commit", String !commit);
          ( "command",
            String
              (Printf.sprintf "dune exec bin/e1_items.exe -- --world %s --seed %d %s"
                 world.name seed args) );
          ("host", String world.actions.(host));
          ("actions", List (Array.to_list (Array.map (fun s -> String s) world.actions)));
          ("behaviour", String "uniform");
          ("block", Int block);
          ("last_half_from_step", Int (steps / 2));
          ( "trace",
            String
              "width 1, pair index 2*action+obs, candidate then gate, bias last, initial \
               h=0, RNG [seed,1]" );
          ( "cell_initial_steps",
            if develop then floats (Array.of_list candidates) else floats [| !cell_step |]
          );
          ("source_half_life", Int 1000);
          ("sources", List (List.map describe readers));
        ]
      @
      if develop then []
      else
        [
          ("wrong_block", Int wrong_block);
          ("initial_answer", Float 0.5);
          ("support_asked", Int 30);
          ("duration", String "elapsed steps, completed periods, default one step");
          ( "predicted",
            String "trials then successes per action, support 30, cutoffs 0.1 and 0.9" );
          ( "graded",
            String
              "offset 0.5 and slope 0 per pair, then auxiliary weights, initial step 0.1"
          );
        ])
  in
  print_endline (Record.to_string manifest)
