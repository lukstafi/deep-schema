(* E1. All arms see the same stream. Only the named oracle reads the
   belief. Exact path answers and rank classifications belong to scoring. *)
open Deep_schema
open Record
module D = Discovery

let decay = Bank.Decay { initial = 0.1; half_life = 1000. }
let fixed = Bank.Constant D.growth_step
let grid = [ 0.1; 0.03; 0.01; 0.003; 0.001; 0.0003; 0.00001; 0.; -0.1 ]
let floats xs = List (Array.to_list (Array.map (fun v -> Float v) xs))

let means tally name =
  Array.map (fun b -> Tally.mean b (Tally.index tally name)) tally.Tally.blocks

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

type arm = {
  name : string;
  head : Bank.t;
  tally : Tally.t;
  wrong : Tally.t;
  read : Run.context -> float array;
  learn : Run.context -> float array -> Run.outcome -> unit;
  extra : unit -> (string * json) list;
  item : unit -> float array;
  mutable failed : int option;
}

let () =
  let startup = ref false in
  let seed = ref 0 and flip = ref false and long = ref false and gru_step = ref 0. in
  Arg.parse
    [
      ( "--print-path",
        Arg.Unit
          (fun () ->
            print_endline Sys.executable_name;
            exit 0),
        "print the executable path for parallel runs" );
      ("--seed", Arg.Set_int seed, "stream seed");
      ("--flip", Arg.Set flip, "flip");
      ("--startup", Arg.Set startup, "paired creation protocols");
      ("--long", Arg.Set long, "supplied only");
      ("--gru", Arg.Set_float gru_step, "chosen GRU step");
    ]
    (fun s -> raise (Arg.Bad s))
    "e1_chain";
  let seed = !seed and flip = !flip and long = !long in
  let startup = !startup in
  let develop = seed >= 31 && seed <= 33 in
  if
    if startup then long || not (develop || (seed >= 101 && seed <= 130))
    else ((not develop) && (seed < 1 || seed > 30 || !gru_step <= 0.)) || (flip && long)
  then invalid_arg "seed or mode";
  let world, host, threshold =
    if flip then (Flip.world, Flip.move_left, 0.01)
    else (Float_reset.world, Float_reset.reset, 0.004)
  in
  let actions = World.n_actions world and policy = Array.map Q.to_float world.policy in
  let steps = if long then 1_500_000 else 100_000 in
  let block = if long then 50_000 else D.cadence in
  let history = D.traces actions in
  let obs (c : Run.context) = Context.one_hot 2 c.observation in
  let one = Question.one_step world in
  let path p = String.concat "" (List.map (Array.get world.actions) p) in
  let arm ?(rule = decay) ?(items = 0) ?(item = fun () -> [||]) ?(extra = fun () -> [])
      name dim read learn =
    let initial = Array.init dim (fun i -> if i < 2 then 0.5 else 0.) in
    let head =
      Bank.create world one ~dim ~lambda:0. ~rule ~initial
        ~situation:(fun x -> Array.sub x 0 2)
        ()
    in
    let columns =
      Array.concat
        [
          [| "host"; "mean"; "wrong"; "loss"; "outside" |];
          Array.map (fun a -> "d_" ^ a) world.actions;
          Array.init items (fun i -> "item" ^ string_of_int i);
        ]
    in
    {
      name;
      read;
      learn;
      head;
      extra;
      item;
      failed = None;
      tally = Tally.create ~steps ~block ~columns;
      wrong = Tally.create ~steps ~block:100 ~columns:[| "wrong" |];
    }
  in
  let no_update _ _ _ = () in
  let append c x = Array.append (obs c) x in
  let plain () =
    let context = Source.of_context (Context.observation_and_action world) in
    let previous =
      arm "previous" context.dim
        (fun c ->
          if c.step = 0 then context.advance ~action:c.previous_action ~obs:c.observation;
          context.read ())
        (fun _ _ o -> context.advance ~action:o.action ~obs:o.obs)
    in
    Array.fill previous.head.gq.theta 0 (Array.length previous.head.gq.theta) 0.5;
    [
      arm "observation" 2 obs no_update;
      previous;
      arm "traces" (2 + Array.length history) (fun c -> append c history) no_update;
      arm "oracle" (2 + world.n_states)
        (fun c -> append c (Array.map Q.to_float c.belief))
        no_update;
    ]
  in
  let counts = D.counts host in
  let residual = D.candidate ~actions ~dim:2 [ host ]
  and control = D.candidate ~actions ~dim:(2 * actions) [ host ] in
  Array.fill control.head 0 (2 * actions) 0.5;
  let checks =
    List.map
      (fun name -> (name, ref None))
      [ "local"; "exhausted"; "residual"; "pooled"; "previous" ]
  in
  let check name step result =
    let fire = List.assoc name checks in
    if !fire = None && result then fire := Some step
  in
  let judge (c : Run.context) (o : Run.outcome) =
    let action = o.action
    and obs' = o.obs
    and step = c.step
    and previous = c.previous_action in
    D.count counts ~previous:c.observation ~action ~obs:obs';
    let update x test = D.update test ~step ~x ~history ~previous ~action ~obs:obs' in
    update (obs c) residual;
    update (Context.one_hot (2 * actions) ((c.observation * actions) + previous)) control;
    let at = step + 1 in
    if at mod D.cadence = 0 then (
      if counts.all.n >= D.window then (
        check "local" at (D.local counts);
        check "pooled" at (D.exhausted counts ~refine:false);
        if flip || counts.cells.(0).n >= D.window then
          check "exhausted" at (D.exhausted counts ~refine:(not flip)));
      check "residual" at (D.qualifies Items.reference residual);
      check "previous" at (D.qualifies Items.reference control))
  in
  let scalar test name (s : Items.item) =
    let fire = if test = "" then ref (Some 0) else List.assoc test checks in
    let read (c : Run.context) =
      if c.step = 0 && !fire = Some 0 then
        s.advance ~action:c.previous_action ~obs:c.observation;
      append c [| (if !fire = None then 0. else s.value ()) |]
    in
    let extra () =
      [
        ("parameters", Int (Array.length (s.parameters ())));
        ("updates", Int (s.updates ()));
      ]
    in
    let item () = if test = "" then [| s.value () |] else [||] in
    arm ~extra ~item
      ~items:(if test = "" then 1 else 0)
      (if test = "" then name else test ^ "/" ^ name)
      3 read
      (fun _ _ o -> if !fire <> None then s.advance ~action:o.action ~obs:o.obs)
  in
  let scalars test =
    [
      scalar test "duration" (Items.duration ~host);
      scalar test "predicted" (Items.predicted ~host ~actions);
      scalar test "graded" (Items.graded ~host ~actions);
      scalar test "trace cell" (Items.recurrent ~host ~actions ~seed ~initial:0.3);
    ]
  in
  let chain_info (t : Chain.t) =
    let n = Array.length t.rows and cap = Array.length t.values in
    [
      ("parameters", Int (4 * actions * n * (n + 1)));
      ("inherited_updates", Int t.inherited);
      ("reserved_parameters", Int (4 * actions * cap * (cap + 1)));
      ("updates", Int (Array.fold_left (fun u (r : Chain.row) -> u + r.updates) 0 t.rows));
    ]
  in
  let chain_read (t : Chain.t) (c : Run.context) =
    if c.step = 0 then Chain.advance t ~action:c.previous_action ~obs:c.observation;
    append c t.values
  in
  let grow ?(protocol = D.Frozen) cap threshold =
    let g = D.create_with protocol ~policy ~cap ~threshold in
    let prefix =
      match protocol with
      | Frozen -> "share"
      | Carry w -> "carry" ^ string_of_int w
      | Discard w -> "discard" ^ string_of_int w
      | Delayed w -> "delayed" ^ string_of_int w
    in
    let extra () =
      let have = ref [] in
      let evidence (v : D.candidate) =
        [
          ("path", String (path v.path));
          ("support", Int (min D.window v.filled));
          ("matches", Int v.updates);
          ("share", Float (D.share v));
          ("successes", Int v.successes);
        ]
        @
        if not startup then []
        else
          [
            ("since_change", Int v.matches);
            ("fits", Int v.fits);
            ("evidence", Int v.filled);
            ( "head_error",
              if v.filled = 0 then Null
              else Float (fst (D.errors v) /. float (min D.window v.filled)) );
          ]
      in
      let classify p =
        match Chain.contribution world !have p with
        | Constant -> "constant"
        | Dependent -> "dependent"
        | Independent -> "independent"
      in
      let event (e : D.event) =
        let p = e.winner.path in
        let kind = classify p in
        have := p :: !have;
        Object
          ([ ("at", Int e.at); ("requests", Int e.requests); ("kind", String kind) ]
          @ evidence e.winner)
      in
      (* Terminal candidates are scored against the entire admitted prefix. *)
      let events = List.map event (List.rev g.events) in
      let remaining (c : D.candidate) =
        Object
          (evidence c
          @
          if startup then
            [
              ("kind", String (classify c.path));
              ("passes", Bool (D.qualifies g.setting c));
            ]
          else [])
      in
      let n = Array.length g.chain.rows in
      chain_info g.chain
      @ [
          ("events", List events);
          ("refused", Int g.refused);
          ("candidates", List (List.map remaining g.candidates));
          ("test_updates", Int (D.updates g));
          ("test_parameters", Int (List.length g.candidates * (2 + n + (7 * actions) + 2)));
          ("live_head_parameters", Int (2 * actions * (2 + n)));
        ]
      @ if startup then [ ("test_fits", Int (D.fits g)) ] else []
    in
    arm ~rule:fixed ~extra
      (if cap = 1 then "cap1" else prefix ^ "/" ^ exactly threshold)
      (2 + cap) (chain_read g.chain)
      (fun c x o ->
        D.advance g ~step:c.step ~x ~history ~previous:c.previous_action ~action:o.action
          ~obs:o.obs)
  in
  let given n lambda constant =
    let step = if constant then fun _ -> 0.005 else Items.rate 0.1 in
    let t = Chain.create ~policy ~capacity:n ~lambda ~step in
    for i = 0 to n - 1 do
      Chain.add t (List.init i (fun _ -> 0) @ [ 1 ])
    done;
    let name =
      Printf.sprintf "given/%d/%g/%s" n lambda (if constant then "fixed" else "decay")
    in
    arm
      ~extra:(fun () -> chain_info t)
      ~items:n
      ~item:(fun () -> t.values)
      name (2 + n) (chain_read t)
      (fun _ _ o -> Chain.advance t ~action:o.action ~obs:o.obs)
  in
  let supplied =
    if flip then []
    else
      List.concat_map
        (fun constant ->
          given 1 0. constant :: List.map (fun l -> given 4 l constant) [ 0.; 0.5; 1. ])
        [ false; true ]
  in
  let arms =
    if startup then
      List.concat_map
        (fun protocol -> List.map (grow ~protocol D.capacity) [ 0.1; 0.01; 0.001; -0.1 ])
        D.
          [
            Frozen;
            Discard 128;
            Delayed 128;
            Carry 128;
            Discard 512;
            Delayed 512;
            Carry 512;
          ]
    else if long then supplied
    else
      let grus =
        List.map
          (fun a -> scalar "" ("gru/" ^ exactly a) (gru ~actions ~host ~seed a))
          (if develop then [ 0.03; 0.1; 0.3 ] else [ !gru_step ])
      in
      plain ()
      @ List.concat_map scalars [ ""; "local"; "exhausted"; "residual" ]
      @ grus @ supplied
      @ [ grow 1 0.1 ]
      @ List.map (grow D.capacity) grid
  in
  let vectors =
    if flip then [||]
    else
      Array.init 3 (fun i ->
          Array.map Q.to_float
            (Chain.vector world (List.init (i + 1) (fun _ -> 0) @ [ host ])))
  in
  let answer (c : Run.context) =
    if c.step = 0 then D.observe history ~action:c.previous_action ~obs:c.observation;
    let truth =
      Array.append
        [| c.exact.(host) |]
        (if flip then [||]
         else
           let belief = Array.map Q.to_float c.belief in
           Array.map (Gq.dot belief) vectors)
    in
    List.map
      (fun a ->
        let x = a.read c in
        let ys = Array.init actions (fun action -> Bank.answer a.head x ~action) in
        let item = Array.mapi (fun i v -> Score.squared v truth.(i)) (a.item ()) in
        (x, ys, item))
      arms
  in
  let learn (c : Run.context) answers (o : Run.outcome) =
    let step = c.step and action = o.action in
    if not (long || startup) then judge c o;
    List.iter2
      (fun a (x, ys, item) ->
        if a.failed = None then (
          let d = Score.actions ys ~truth:c.exact in
          if not (Float.is_finite d.mean && Array.for_all Float.is_finite item) then
            a.failed <- Some step
          else
            let wrong, loss = Score.call ys.(action) ~obs:o.obs in
            Tally.add a.wrong ~step [| wrong |];
            Tally.add a.tally ~step
              (Array.concat
                 [
                   [| d.squared.(host); d.mean; wrong; loss; d.outside |]; d.squared; item;
                 ]);
            a.learn c x o;
            (* These heads terminate on every transition. No term reads a
               successor feature, even for the belief control. *)
            Bank.learn a.head ~context:x ~action ~behaviour:policy.(action) ~obs:o.obs
              ~next_context:x))
      arms answers;
    D.observe history ~action ~obs:o.obs
  in
  let run = Run.run world ~seed ~steps ~answer ~learn in
  let option = function None -> Null | Some n -> Int n in
  let describe a =
    let t = a.tally in
    let arrival name =
      if long || a.failed <> None then Null
      else option (D.arrival (means t name) threshold)
    in
    let metrics f =
      Object (Array.to_list (Array.map (fun k -> (k, Float (f t k))) t.columns))
    in
    Object
      ([
         ("name", String a.name);
         ("head_rule", String (Bank.rule_name a.head.rule));
         ("head_parameters", Int (2 * Array.length a.head.gq.theta));
         ("head_updates", Int a.head.updates);
         ("failed", option a.failed);
         ("T", arrival "host");
         ("T_mean", arrival "mean");
         ("whole", metrics Tally.whole);
         ("half", metrics Tally.last_half);
         ( "blocks",
           Object (Array.to_list (Array.map (fun k -> (k, floats (means t k))) t.columns))
         );
         ("wrong100", floats (means a.wrong "wrong"));
       ]
      @ a.extra ())
  in
  print_endline
    (Record.to_string
       (Object
          (Run.manifest run
          @ [
              ("block", Int block);
              ( "designated_tests",
                if long || startup then Null
                else
                  Object
                    [
                      ("activations", Int counts.all.n);
                      ("residual_parameters", Int (Array.length residual.u + 2));
                      ("previous_parameters", Int (Array.length control.u + (2 * actions)));
                      ("last_share", Float (D.share residual));
                      ("previous_last_share", Float (D.share control));
                    ] );
              ( "verdicts",
                Object
                  (if long || startup then []
                   else List.map (fun (k, v) -> (k, option !v)) checks) );
              ("arms", List (List.map describe arms));
            ])))
