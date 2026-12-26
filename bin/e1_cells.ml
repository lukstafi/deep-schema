(* E1 step comparison. Each supplied item and its one-step head see the
   same stream. Only scoring reads the filter. A nonfinite score stops
   that arm, and its incomplete run cannot select a step. *)
open Deep_schema
open Record

(* Use the same width-one adapter as the chain comparison. *)
let gru ~actions ~host ~seed initial =
  let module G = Cell.Gru in
  let inputs = 2 * actions in
  let weights = ref (G.init ~seed ~inputs ~width:1) in
  let state = ref (G.start !weights) in
  let fit ~alpha ~dh =
    let grad = G.gradient !state ~dh in
    let step = Items.descend alpha in
    weights :=
      {
        candidate = step !weights.candidate grad.candidate;
        update = step !weights.update grad.update;
        reset = step !weights.reset grad.reset;
      }
  in
  Items.learned ~host ~inputs ~initial ~fit
    ~value:(fun () -> !state.h.(0))
    ~step:(fun x -> state := G.step !weights !state x)
    ~parameters:(fun () ->
      Array.concat [ !weights.candidate.(0); !weights.update.(0); !weights.reset.(0) ])

let () =
  let seed = ref 0 and flip = ref false and traces = ref [] and grus = ref [] in
  let add steps = Arg.Float (fun a -> steps := a :: !steps) in
  Arg.parse
    [
      ("--seed", Arg.Set_int seed, "stream and initialization seed");
      ("--flip", Arg.Set flip, "use flip");
      ("--trace", add traces, "trace cell initial step");
      ("--gru", add grus, "GRU initial step");
    ]
    (fun s -> raise (Arg.Bad s))
    "e1_cells";
  let seed = !seed in
  let world, host, threshold =
    if !flip then (Flip.world, Flip.move_left, 0.01)
    else (Float_reset.world, Float_reset.reset, 0.004)
  in
  let actions = World.n_actions world and policy = Array.map Q.to_float world.policy in
  let steps = 100_000 and block = Discovery.cadence in
  let rule = Bank.Decay { initial = 0.1; half_life = 1000. } in
  let arm name initial (item : Items.item) =
    let head =
      Bank.create world (Question.one_step world) ~dim:3 ~lambda:0. ~rule
        ~initial:[| 0.5; 0.5; 0. |]
        ~situation:(fun x -> Array.sub x 0 2)
        ()
    in
    let columns = [| "item"; "host"; "mean"; "wrong"; "loss"; "outside" |] in
    let tally = Tally.create ~steps ~block ~columns and failed = ref None in
    let answer (c : Run.context) =
      if c.step = 0 then item.advance ~action:c.previous_action ~obs:c.observation;
      let v = item.value () in
      let x = Array.append (Context.one_hot 2 c.observation) [| v |] in
      let ys = Array.init actions (fun action -> Bank.answer head x ~action) in
      fun (o : Run.outcome) ->
        if !failed = None then (
          let step = c.step and action = o.action in
          let d = Score.actions ys ~truth:c.exact in
          let error = Score.squared v c.exact.(host) in
          if not (Float.is_finite d.mean && Float.is_finite error) then
            failed := Some step
          else
            let wrong, loss = Score.call ys.(action) ~obs:o.obs in
            Tally.add tally ~step
              [| error; d.squared.(host); d.mean; wrong; loss; d.outside |];
            item.advance ~action ~obs:o.obs;
            (* A terminating question never uses the successor context. *)
            Bank.learn head ~context:x ~action ~behaviour:policy.(action) ~obs:o.obs
              ~next_context:x)
    in
    let describe () =
      let by_column f =
        Object (Array.to_list (Array.mapi (fun i k -> (k, f i k)) columns))
      in
      let means i = Array.map (fun b -> Tally.mean b i) tally.blocks in
      let option = function None -> Null | Some n -> Int n in
      let arrival =
        if !failed <> None then None
        else Discovery.arrival (means (Tally.index tally "host")) threshold
      in
      Object
        [
          ("source", String name);
          ("initial", Float initial);
          ("parameters", Int (Array.length (item.parameters ())));
          ("updates", Int (item.updates ()));
          ("head_parameters", Int (2 * Array.length head.gq.theta));
          ("head_updates", Int head.updates);
          ("failed", option !failed);
          ("T", option arrival);
          ( "half",
            if !failed <> None then Null
            else by_column (fun _ k -> Float (Tally.last_half tally k)) );
          ( "blocks",
            by_column (fun i _ ->
                List (Array.to_list (Array.map (fun v -> Float v) (means i)))) );
        ]
    in
    (answer, describe)
  in
  let arms =
    arm "graded" 0.1 (Items.graded ~host ~actions)
    :: List.rev_map
         (fun initial ->
           arm "trace" initial (Items.recurrent ~host ~actions ~seed ~initial))
         !traces
    @ List.rev_map (fun a -> arm "gru" a (gru ~actions ~host ~seed a)) !grus
  in
  let answer c = List.map (fun (f, _) -> f c) arms in
  let learn _ answers o = List.iter (fun f -> f o) answers in
  let run = Run.run world ~seed ~steps ~answer ~learn in
  print_endline
    (Record.to_string
       (Object
          (Run.manifest run
          @ [
              ("block", Int block);
              ("threshold", Float threshold);
              ("head_rule", String (Bank.rule_name rule));
              ("arms", List (List.map (fun (_, describe) -> describe ()) arms));
            ])))
