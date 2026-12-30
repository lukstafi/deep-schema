(* A cell trained across a change of the workshop, in a loop of its own beside the one of
   bin/e2.ml. The pulls come on stdin as --generate-change packs them for at most 64
   drawers. At the change the steps of the heads start again. Those of the cell do too if
   the last word is "both", and not if it is "heads". Prints the mean wrong calls and the
   mean log loss over the last 10,000 pulls. *)
open Deep_schema
open Workshop_heads

let () =
  match Array.to_list Sys.argv with
  | [ _; drawers; seed; before; after; name; initial; what ] ->
      let actions = 2 * int_of_string drawers and before = int_of_string before in
      let last = before + 1 + int_of_string after in
      let cell_too =
        match what with "both" -> true | "heads" -> false | _ -> invalid_arg "clocks"
      in
      let stream = really_input_string stdin (last + 1) in
      let cell =
        cell ~gru:(name = "gru") ~actions ~seed:(int_of_string seed)
          ~initial:(float_of_string initial)
      in
      let heads = create actions cell.dim Visits in
      let x = Array.make (cell.dim + 1) 1. in
      let wrong = ref 0. and loss = ref 0. in
      cell.advance 0 (Char.code stream.[0]) [||];
      for time = 1 to last do
        let pair = Char.code stream.[time] in
        let action = pair / 2 and obs = pair mod 2 in
        cell.read x;
        let y = Gq.answer heads.rows.(action) x in
        if time > last - 10_000 then (
          let w, l = Score.call y ~obs in
          wrong := !wrong +. w;
          loss := !loss +. l);
        let dh = derivative heads.rows.(action) (y -. float obs) in
        learn heads ~time ~action ~obs ~x ~prune:false;
        (* The first changed pull, at [before + 1], is the first step of the new clocks. *)
        let cell_time = if cell_too && time > before then time - before else time in
        cell.advance cell_time pair dh;
        if time = before then restart heads
      done;
      Printf.printf "[%.17g, %.17g]\n" (!wrong /. 10_000.) (!loss /. 10_000.)
  | _ -> invalid_arg "clocks: DRAWERS SEED BEFORE AFTER trace|gru STEP both|heads"
