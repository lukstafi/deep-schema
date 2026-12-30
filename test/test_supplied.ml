open Deep_schema
open Supplied
open Check
module S = Workshop_stream

let parity n =
  let w = Workshop.make ~drawers:n () in
  let f = S.tracker w in
  let stream = S.generate w 17 2000 in
  require "stream prefix" (String.sub stream 0 100 = S.generate w 17 100);
  let next = S.sampler w 17 in
  require "stream as integers" (String.for_all (fun ch -> Char.code ch = next ()) stream);
  require "one byte per pull"
    (String.length stream = 2000
    && List.init 2000 (S.reader w stream) = List.init 2000 (fun i -> Char.code stream.[i])
    );
  let rows =
    List.map
      (fun a -> (Growth.item (2 * n) a, create f Pair a, create f Exact a))
      (S.hosts w)
  in
  let last = ref (-1) and same = ref true and exact = ref true in
  String.iteri
    (fun time ch ->
      let pair = Char.code ch in
      S.advance f ~action:(pair / 2) ~obs:(pair mod 2);
      List.iter
        (fun (old, r, e) ->
          Growth.advance old Pair ~initial:0.15 ~time ~pair ~last:!last;
          advance r ~initial:0.15 ~keep:true ~last:!last pair;
          advance e ~initial:0. ~keep:true ~last:!last pair;
          if
            old.value <> r.value
            || old.labels <> List.fold_left (fun k c -> k + c.used) 0 r.cells
          then same := false;
          if abs_float (S.answer f r.host -. e.value) > 1e-12 then exact := false)
        rows;
      last := pair)
    stream;
  require "ordinary supplied parity" !same;
  require "fixed filter parity" !exact

let () =
  List.iter parity [ 16; 64 ];
  let w = Workshop.make ~drawers:256 () in
  let next = S.sampler w 17 in
  let pairs = List.init 20000 (fun _ -> next ()) in
  require "every pair at 256 drawers"
    (List.sort_uniq compare pairs = List.init 1024 Fun.id);
  let stream = S.generate w 17 20000 in
  require "two bytes per pull at 256 drawers" (String.length stream = 40000);
  require "stream read back at 256 drawers" (List.init 20000 (S.reader w stream) = pairs);
  require "low byte first at 256 drawers"
    (List.init 40000 (fun i -> Char.code stream.[i])
    = List.concat_map (fun pair -> [ pair mod 256; pair / 256 ]) pairs);
  let f = S.tracker (Workshop.make ~drawers:16 ()) in
  let r = create f Shared 16 in
  require "pool only unrelated pairs"
    (List.length r.cells = 5
    && r.by_pair.(0) == r.by_pair.(63)
    && r.by_pair.(32) != r.by_pair.(35)
    && List.length (create f Shared 0).cells = 17);
  let step last pair keep = advance r ~initial:0.1 ~last pair ~keep in
  step (-1) 32 true;
  step 32 33 false;
  step 33 2 true;
  step 2 32 true;
  require "thin clocks and preceding pair"
    (r.by_pair.(32).offered = 1 && r.by_pair.(32).used = 0 && r.by_pair.(0).used = 1
   && r.by_pair.(0).sum = 0.5 && r.gap = 1);
  let idle = create f Fixed_idle 16 and touch = create f Fixed_touch 16 in
  require "complementary fixed maps"
    (idle.by_pair.(32).train && (not idle.by_pair.(0).train)
    && (not touch.by_pair.(32).train)
    && touch.by_pair.(0).train);
  require "gap boundaries"
    (List.map (gap_bin 16) [ 0; 1; 2; 4; 5; 16; 17 ] = [ 0; 1; 2; 2; 3; 3; 4 ]);
  finish ()
