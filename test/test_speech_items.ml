open Deep_schema
open Speech
open Speech_items
open Check

let frame b = Array.make sensors b
let near a b = abs_float (a -. b) < 1e-12
let fresh cap = create ~setting:Items.reference ~cap
let example host = item ~host ~at:0 ~share:0.2

let () =
  let t = fresh 2 in
  let model = arm "test" t in
  let u = [| frame 1; frame 3; frame 2; frame 2 |] in
  let reference = current Copy in
  List.iter
    (fun learn ->
      require "empty slots preserve repeat start and steps"
        (run model ~learn [| u |] = run reference ~learn [| u |]))
    [ true; false ];
  let h = outputs + 2 in
  let c = List.assoc h t.candidates in
  require "only target half labels host"
    (c.updates = 2 && c.outcome = 1 && t.counts.(h).all.k = 2);
  require "warm before evidence" (c.filled = 0 && Discovery.warm protocol = 128);
  (* Both bits changed. Score the two residuals against the saved answers. *)
  let sample k =
    let v = List.assoc k t.candidates in
    v.updates <- 128;
    v
  in
  let old = sample 1 and change = sample 3 in
  let prediction = model.start () ~previous:0 ~action:0 (frame 1) in
  prediction.learn (indicators (frame 3));
  let square v =
    let _, d, _ = v.Discovery.ring.(0) in
    d
  in
  require "scored residual before update"
    (old.filled = 1
    && near (square old) (prediction.values.(1) ** 2.)
    && near (square change) ((1. -. prediction.values.(3)) ** 2.));
  (* On the next utterance neither the recent success nor its age
     can enter a prediction. The learned fit survives. *)
  let previous_fits = change.fits in
  let first = model.start () ~previous:0 ~action:0 (frame 1) in
  first.learn (indicators (frame 3));
  require "fresh history with carried fit"
    (t.counts.(3).recent.n = 0
    && t.history.(3).(0) = 0.5
    && change.fits = previous_fits + 1);

  let t = fresh 2 in
  let seed h left =
    let v = List.assoc h t.candidates in
    v.updates <- 640;
    v.fits <- 640;
    v.u.(0) <- 0.3;
    v.filled <- Discovery.window;
    v.successes <- 256;
    v.ring.(0) <- (1, 1., left);
    v
  in
  ignore (seed 2 0.2);
  ignore (seed 1 0.5);
  let survivor = seed 3 0.5 in
  let short = seed 4 0. in
  short.filled <- 511;
  ignore (seed 5 0.95);
  t.steps <- 999;
  let model = arm "birth" t in
  let birth = model.start () ~previous:0 ~action:1 (frame 1) in
  birth.learn (indicators (frame 2));
  require "no retroactive training"
    (List.for_all (fun i -> i.seen = 0 && i.updates = 0) t.items);
  require "parallel winners by share then host"
    (List.map (fun i -> i.host) t.items = [ 2; 1 ]);
  require "cap refuses one full window"
    ((List.hd t.checks).requested = 3 && List.length t.candidates = hosts - 2);
  let kept = List.assoc 3 t.candidates in
  require "carry clears evidence alone"
    (kept.filled = 0 && kept.successes = 0
    && Discovery.errors kept = (0., 0.)
    && kept.u = survivor.u
    && kept.u.(0) = 0.3
    && kept.updates = 640);
  let i = example h and other = Items.graded ~host:1 ~actions:2 in
  (* Revisit the first pair after its weights have moved. *)
  let pairs = [ (0, 1); (1, 0); (1, 1); (0, 0); (1, 1); (0, 1) ] in
  List.iteri
    (fun n (action, obs) ->
      if n > 0 then fit i ~action ~target:(float obs);
      forward i ~action ~obs;
      other.advance ~action ~obs;
      require "graded recursion matches E1"
        (near i.value (other.value ()) && i.updates = other.updates ()))
    pairs;
  let t = fresh 1 in
  let i = example h in
  t.items <- [ i ];
  let model = arm "live" t in
  let pair = [| [| frame 1; frame 2 |] |] in
  let before = model.start () ~previous:0 ~action:1 (frame 1) in
  require "zero initial item weight" (before.values = indicators (frame 1));
  ignore (run model ~learn:true pair);
  require "last target fits matching item"
    (i.updates = 1 && near i.models.(0).theta.(0) (0.5 +. (Items.rate 0.1 1 *. 0.5)));
  let snapshot () =
    Marshal.to_string
      ( t.history,
        t.candidates,
        t.counts,
        t.steps,
        t.fits,
        t.checks,
        i.models,
        i.updates,
        i.sum,
        i.seen )
      []
  in
  let trained = snapshot () in
  let test = [| u; u |] in
  let frozen = run model ~learn:false test in
  let after = model.start () ~previous:0 ~action:1 (frame 1) in
  let predicted = 0.5 +. (1.25 *. Items.rate 0.1 1 *. 0.5) in
  require "frozen step starts fresh"
    (near i.value predicted
    && near after.values.(2) (head_rate *. (13. +. (0.5 *. predicted)) /. 13.25));
  let _, loss = ablate t model pair (run model ~learn:false pair) (fun _ -> true) in
  require "held input is training mean" (mean i = 0.5 && loss > 0.);
  require "freeze keeps fits and scores"
    (trained = snapshot () && run model ~learn:false test = frozen);
  let probe =
    i.value <- 1.;
    {
      repeat with
      start =
        (fun () ~previous:_ ~action:_ _ ->
          {
            values = indicators (frame (if t.feature ~action:1 i = 0.5 then 1 else 2));
            learn = ignore;
          });
    }
  in
  let wrong, _ = ablate t probe pair (run probe ~learn:false pair) (fun _ -> true) in
  require "useful input costs mistakes when held" (wrong = sensors);

  let t = fresh 1 in
  let i = example h in
  t.items <- [ i ];
  i.models.(0).theta.(0) <- 0.2;
  i.models.(0).theta.(1) <- 0.5;
  i.models.(1).theta.(0) <- 0.6;
  i.models.(2).theta.(0) <- 0.4;
  let model = arm "test means" t in
  let test =
    Array.map (Array.map frame) [| [| 0; 2; 0; 2 |]; [| 2; 0; 2 |]; [| 0; 2 |] |]
  in
  (* The boundary transition belongs to the next half. Each scored transition
     counts once even when the utterances have different lengths. *)
  let live, test_mean = collect_test_means t model test in
  require "test means use scored transitions within each target action"
    (near (test_mean ~action:0 i) ((0.45 +. 0.6) /. 2.)
    && near (test_mean ~action:1 i) ((0.6 +. 0.4 +. 0.5 +. 0.45) /. 4.));
  require "collecting test means leaves live scores and training evidence intact"
    (live = run model ~learn:false test && t.steps = 0 && i.seen = 0);
  finish ()
