(** Creation tests for a binary host and one-item state sources. The predicates accept
    counts or probability masses from any world. The caller chooses the host refinement,
    recency window and, online, when enough evidence has arrived. The residual test takes
    squared errors, so the same decision applies to an online predictor and to the
    reference filter.

    A live item sees actions and observations only. Read it before the host activates. The
    outcome labels that prediction, then the item advances once for all its readers. These
    sources take a single, prescribed host action. They do not discover chains, search
    contexts or prune items. *)

type setting = { low : Q.t; high : Q.t; margin : Q.t; ratio : Q.t; share : Q.t }

let reference =
  {
    low = Q.of_ints 1 10;
    high = Q.of_ints 9 10;
    margin = Q.of_ints 1 5;
    ratio = Q.of_ints 6 5;
    share = Q.of_ints 1 10;
  }

type evidence = { trials : Q.t; successes : Q.t }

let supported e = Q.gt e.trials Q.zero
let reliability e = Q.div e.successes e.trials

let eligible s host =
  supported host && Q.leq s.low (reliability host) && Q.leq (reliability host) s.high

let local_consistency s host ~recent =
  eligible s host && supported recent
  && Q.geq (Q.sub (reliability recent) (reliability host)) s.margin

let exhausted_context s host ~cells =
  eligible s host
  && List.for_all
       (fun e ->
         (not (supported e)) || Q.lt (reliability e) (Q.mul s.ratio (reliability host)))
       cells

let explained ~total ~unexplained =
  if Q.gt total Q.zero then Q.sub Q.one (Q.div unexplained total) else Q.zero

let predictable_residual s host ~total ~unexplained =
  eligible s host && Q.gt total Q.zero && Q.geq (explained ~total ~unexplained) s.share

(** Under a history-independent behaviour policy the probability of taking the host action
    cancels from each conditional reliability. *)
let evidence rows ~when_seen =
  List.fold_left
    (fun e (r : _ Exact.row) ->
      if when_seen r.seen then
        {
          trials = Q.add e.trials r.mass;
          successes = Q.add e.successes (Q.mul r.mass r.exact);
        }
      else e)
    { trials = Q.zero; successes = Q.zero }
    rows

(** The filter residual has conditional mean zero given the history. Its cross term with
    the difference between the head and filter vanishes. *)
let reference_errors rows =
  let variance = Exact.outcome_variance rows in
  (Q.add (Exact.tabular_distance rows) variance, variance)

type item = {
  value : unit -> float;
  advance : action:int -> obs:int -> unit;
  parameters : unit -> float array;
  updates : unit -> int;
}

let source item =
  Source.append
    (Source.of_context Context.observation)
    ~value:item.value ~advance:item.advance

let duration ~host =
  let now = ref 0 and first = ref None and latest = ref 0 in
  let elapsed = ref 0 and periods = ref 0 in
  let value () =
    if Option.is_some !first && (!now - !latest) * max 1 !periods < max 1 !elapsed then 1.
    else 0.
  in
  let advance ~action ~obs =
    incr now;
    if action = host then
      if obs = 1 then (
        if Option.is_none !first then first := Some !now;
        latest := !now)
      else (
        (* A timer expiring is not evidence that the hidden condition ended. *)
        Option.iter
          (fun start ->
            elapsed := !elapsed + !now - start;
            incr periods)
          !first;
        first := None)
  in
  {
    value;
    advance;
    parameters = (fun () -> [| float !elapsed; float !periods |]);
    updates = (fun () -> !periods);
  }

let predicted ~host ~actions =
  let trials = Array.make actions 0 and successes = Array.make actions 0 in
  let last = ref None and bit = ref 0 and updates = ref 0 in
  let advance ~action ~obs =
    if action = host then (
      (* Only an observed host result labels the preceding action's schema. *)
      Option.iter
        (fun a ->
          trials.(a) <- trials.(a) + 1;
          successes.(a) <- successes.(a) + obs;
          incr updates)
        !last;
      bit := obs)
    else if trials.(action) >= 30 then
      if 10 * successes.(action) >= 9 * trials.(action) then bit := 1
      else if 10 * successes.(action) <= trials.(action) then bit := 0;
    last := Some action
  in
  {
    value = (fun () -> float !bit);
    advance;
    parameters = (fun () -> Array.map float (Array.append trials successes));
    updates = (fun () -> !updates);
  }

let pair_index ~action ~obs = (2 * action) + obs
let rate initial updates = Bank.decay ~initial ~half_life:1000. ~updates

let graded_features ~actions ~action ~obs y =
  let x = Array.make (4 * actions) 0. in
  let i = 2 * pair_index ~action ~obs in
  x.(i) <- 1.;
  x.(i + 1) <- y;
  x

let graded ~host ~actions =
  let learner =
    Chain.create
      ~policy:(Array.make actions (1. /. float actions))
      ~capacity:1 ~lambda:0. ~step:(rate 0.1)
  in
  Chain.add learner [ host ];
  let row = learner.rows.(0) in
  {
    value = (fun () -> learner.values.(0));
    advance = Chain.advance learner;
    parameters = (fun () -> Chain.parameters row);
    updates = (fun () -> row.updates);
  }

(** The first pair supplies input only. Thereafter a host observation labels the previous
    output, so fit before consuming the new pair. *)
let learned ~host ~inputs ~initial ~value ~fit ~step ~parameters =
  let updates = ref 0 and started = ref false in
  let advance ~action ~obs =
    if action = host && !started then (
      incr updates;
      fit ~alpha:(rate initial !updates) ~dh:[| value () -. float obs |]);
    step (Context.one_hot inputs (pair_index ~action ~obs));
    started := true
  in
  { value; advance; parameters; updates = (fun () -> !updates) }

let descend alpha = Array.map2 (Array.map2 (fun p d -> p -. (alpha *. d)))

let recurrent ~host ~actions ~seed ~initial =
  let module T = Cell.Trace in
  let inputs = 2 * actions in
  let weights = ref (T.init ~seed ~inputs ~width:1) in
  let state = ref (T.start !weights) in
  let fit ~alpha ~dh =
    let grad = T.gradient !state ~dh in
    let step = descend alpha in
    weights :=
      {
        candidate = step !weights.candidate grad.candidate;
        gate = step !weights.gate grad.gate;
      }
  in
  learned ~host ~inputs ~initial ~fit
    ~value:(fun () -> !state.h.(0))
    ~step:(fun x -> state := T.step !weights !state x)
    ~parameters:(fun () -> Array.append !weights.candidate.(0) !weights.gate.(0))

(** A width-one source uses the same host labels and step clock as the trace cell. *)
let gru ~actions ~host ~seed ~initial =
  let module G = Cell.Gru in
  let inputs = 2 * actions in
  let weights = ref (G.init ~seed ~inputs ~width:1) in
  let state = ref (G.start !weights) in
  let fit ~alpha ~dh =
    let grad = G.gradient !state ~dh in
    let step = descend alpha in
    weights :=
      {
        candidate = step !weights.candidate grad.candidate;
        update = step !weights.update grad.update;
        reset = step !weights.reset grad.reset;
      }
  in
  learned ~host ~inputs ~initial ~fit
    ~value:(fun () -> !state.h.(0))
    ~step:(fun x -> state := G.step !weights !state x)
    ~parameters:(fun () ->
      Array.concat [ !weights.candidate.(0); !weights.update.(0); !weights.reset.(0) ])
