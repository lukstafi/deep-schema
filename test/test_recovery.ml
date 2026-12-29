open Deep_schema
open Recovery
open Check

let close a b = abs_float (a -. b) < 1e-12

let () =
  let p = prior () and t = [| 0.5; 0. |] in
  squares p t ~c:0. ~n:1 ~x:1. ~y:1.;
  require "two directions"
    (close t.(0) (0.5 +. (5. /. 21.))
    && close t.(1) (5. /. 21.)
    && close p.a (110. /. 21.)
    && close p.d p.a
    && close p.b (-100. /. 21.));
  let p = prior () in
  squares p [| 0.; 0. |] ~c:1.5 ~n:1 ~x:0. ~y:1.;
  require "forgetting" (close p.d 20.);
  let r = create (Squares (0., limit "true")) 0 [| false; true |] in
  let t = r.pooled.model.theta in
  require "sticking endpoint" (project 0.015625 0.984375 = (0.015625, 0.984375));
  t.(0) <- 0.25;
  t.(1) <- 0.875;
  advance r ~last:(-1) ~pair:0 Observed;
  require "projection only for prediction"
    (r.value = 0.5625 && t.(0) = 0.25 && t.(1) = 0.875);
  advance r ~last:0 ~pair:1 (Input 1.);
  require "raw residual taught input"
    (close t.(0) (0.25 -. (1.25 /. 21.)) && r.pooled.sum = 1.);
  let near (a, b) (c, d) = close a c && close b d in
  let p = prior () in
  require "best line keeps an inside line" (best p 0.25 0.5 = (0.25, 0.5));
  (* The four edges, then a corner. *)
  List.iter
    (fun ((a, b), nearest) -> require "best line on the box" (near (best p a b) nearest))
    [
      ((-0.3, 0.5), (0., 0.5));
      ((1.5, -0.2), (1., -0.2));
      ((0.4, -0.8), (0.6, -0.6));
      ((1.2, 0.4), (0.9, 0.1));
      ((3., 0.), (1., 0.));
    ];
  require "slope limit leaves the offset" (apply Slope p 0.3 1.2 = (0.3, 0.9999));
  (* A miss of 0.21 at input 1 adds a tenth to both coefficients and leaves an inverse
     covariance proportional to 11, -10, 11. The new line passes one at input 1. *)
  let taught name ~value =
    let r = create (Squares (0., limit name)) 0 [| false; true |] in
    let t = r.pooled.model.theta in
    t.(0) <- 0.3;
    t.(1) <- 0.8;
    r.previous <- 1.;
    r.value <- value;
    advance r ~last:0 ~pair:1 (Target 1.31);
    r
  in
  let raw = (0.4, 0.9) and cut = (0.1, 0.9) and nearest = (0.25, 0.75) in
  List.iter
    (fun (name, used, kept, top) ->
      let r = taught name ~value:0.5 in
      let t = r.pooled.model.theta in
      require (name ^ " line in use") (near (pooled_line r) used);
      require (name ^ " line kept") (near (t.(0), t.(1)) kept);
      require (name ^ " prediction") (close r.value (fst used +. (snd used /. 2.)));
      let r = taught name ~value:1. in
      require (name ^ " bound") (close r.value top);
      require (name ^ " largest") (close r.largest top);
      advance r ~last:(-1) ~pair:0 Observed;
      require (name ^ " next input") (close r.previous top))
    [
      ("false", raw, raw, 1.3);
      ("true", cut, raw, 1.);
      ("value", raw, raw, 1.);
      ("slope-store", raw, raw, 1.);
      ("store", cut, cut, 1.);
      ("best", nearest, raw, 1.);
      ("best-store", nearest, nearest, 1.);
    ];
  (* An unrelated pull, a success, then two unrelated pulls take the line past one. The
     item answers one and the host opens, but the fit still sees a residual of -71/1458. *)
  List.iter
    (fun name ->
      let r = create (Squares (0., limit name)) 0 [| true; false |] in
      let t = r.pooled.model.theta in
      let last = ref (-1) in
      let pull pair =
        advance r ~last:!last ~pair Observed;
        last := pair
      in
      List.iter pull [ 2; 1; 2; 2 ];
      require (name ^ " line past one") (near (t.(0), t.(1)) (47. /. 54., 5. /. 27.));
      require (name ^ " clipped answer") (r.value = 1.);
      pull 1;
      require
        (name ^ " residual before clipping")
        (close t.(1) ((5. /. 27.) -. (3020. *. 27. /. 79033. *. 71. /. 1458.))))
    [ "value"; "slope-store" ];
  let h = history 2 and e = evidence 2 in
  remember h 0 0;
  remember h 1 1;
  remember h 2 3;
  observe e h 17 1;
  observe e h 18 0;
  require "recent once" (e.counts = [| 0; 1; 0; 2 |] && e.opens = [| 0; 1; 0; 1 |]);
  let e =
    {
      counts = [| 24; 24; 23; 24 |];
      opens = [| 0; 24; 0; 0 |];
      labels = 100;
      successes = 50;
    }
  in
  require "two signs and support"
    (select e 0.25 0 && (not (select e 0.5 0)) && not (select e 0.25 1));
  (* One label at a time, with one earlier pull of action 1. *)
  let within name ~actions ~back =
    let h = history actions and e = evidence actions in
    remember h 0 3;
    observe ~window:(window (rule name) ~actions) e h back 1;
    e.counts.(3) = 1 && e.opens.(3) = 1
  in
  require "window in shares of the actions"
    (within "evidence:0.01:A/8" ~actions:32 ~back:4
    && (not (within "evidence:0.01:A/8" ~actions:32 ~back:5))
    && within "evidence:0.01:A/8" ~actions:512 ~back:64
    && not (within "evidence:0.01:A/8" ~actions:512 ~back:65));
  require "window in pulls"
    (within "change:0.2:16" ~actions:32 ~back:16
    && not (within "change:0.2:16" ~actions:512 ~back:17));
  (* 100 labels, half of them open. Action 0 gives opposite signs, action 1 two drops that
     the other 60 labels make up for, and action 2 was seen once. *)
  let table =
    {
      counts = [| 20; 20; 20; 20; 1; 0 |];
      opens = [| 0; 20; 0; 0; 1; 0 |];
      labels = 100;
      successes = 50;
    }
  in
  let nats k = float k *. log 2. in
  let drops = nats 40 +. (50. *. log (5. /. 3.)) +. (10. *. log (1. /. 3.)) in
  let once = nats 1 +. (49. *. log (98. /. 99.)) +. (50. *. log (100. /. 99.)) in
  require "gain by hand"
    (close (gain table 0) (nats 40)
    && close (gain table 1) drops
    && close (gain table 2) once);
  (* With 3 actions the cutoff log (3 / alpha) meets log 2 per label at alpha = 3 / 2^40. *)
  let passes alpha = relevant { reach = Pulls 16; test = Evidence alpha } table in
  let edge = 3. /. (2. ** 40.) in
  require "evidence cutoff" (passes (edge *. 1.01) 0 && not (passes (edge *. 0.99) 0));
  require "evidence without the support floor"
    (passes 0.01 0 && passes 0.01 1
    && (not (passes 0.01 2))
    && not (relevant (rule "change:0.2:16") table 0));
  let constant opens =
    { counts = [| 9; 9 |]; opens = [| opens; opens |]; labels = 30; successes = 0 }
  in
  require "a host that never opens" (gain (constant 0) 0 = 0.);
  require "a host that always opens" (gain { (constant 9) with successes = 30 } 0 = 0.);
  let relabelled =
    { table with counts = [| 20; 20; 1; 0; 20; 20 |]; opens = [| 0; 0; 1; 0; 0; 20 |] }
  in
  require "evidence under relabelling"
    (List.for_all2 (fun a b -> gain table a = gain relabelled b) [ 0; 1; 2 ] [ 2; 0; 1 ]);
  let refused name =
    match rule name with exception Invalid_argument _ -> true | _ -> false
  in
  require "settings that could only mislead"
    (List.for_all refused
       [
         "evidence:-0.001:A/8";
         "evidence:0:A/8";
         "evidence:nan:A/8";
         "change:inf:16";
         "evidence:0.01:A/0";
         "evidence:0.01:0";
         "evidence:0.01:B/8";
         "rate:0.2:16";
         "0.2";
       ]);
  let mistaken = create Step 0 [| false; true |] in
  let pull pair age =
    advance mistaken ~last:(-1) ~pair Observed;
    gap ~touch:(pair / 2 = 0) age
  in
  require "true gap" (pull 2 0 = 0 && pull 0 9 = 1 && pull 2 2 = 3);
  require "no update without a preceding pair" (mistaken.pooled.used = 0);
  advance mistaken ~last:2 ~pair:1 (Target 0.);
  require "touch ignores teacher" (mistaken.by_pair.(2).model.theta.(0) > 0.5);
  advance mistaken ~last:1 ~pair:1 (Target 0.);
  require "target only on idle" (mistaken.pooled.model.theta.(0) < 0.5);
  let r = create Step 1 [| false; true |] and s = create Step 0 [| true; false |] in
  let swap p = if p < 0 then p else p lxor 2 in
  let last = ref (-1) in
  List.iter
    (fun pair ->
      advance r ~last:!last ~pair Observed;
      advance s ~last:(swap !last) ~pair:(swap pair) Observed;
      last := pair)
    [ 0; 3; 2; 0; 0; 2 ];
  require "preceding pair under relabelling"
    (r.value = s.value && r.pooled.used = 2 && r.by_pair.(3).used = 1);
  finish ()
