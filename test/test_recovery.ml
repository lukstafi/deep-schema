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
  let r = create (Squares (0., true)) 0 [| false; true |] in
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
