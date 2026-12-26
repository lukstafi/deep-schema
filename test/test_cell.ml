(* Gradients of a linear readout, including every use of each shared weight. *)

open Deep_schema
open Cell
open Check

let h = [| 0.4; -0.6 |]
let dh = [| -0.7; 1.2 |]
let input t = [| float (t mod 3) -. 1.; 0.2; 0.5 -. (0.1 *. float t) |]
let near a b = abs_float (a -. b) <= 1e-12
let same = Array.for_all2 (Array.for_all2 near)

(* Perturb one scalar for every use within the differentiated interval. *)
let differences label loss weights grad =
  let eps = 1e-5 and worst = ref 0. in
  Array.iter2
    (fun row drow ->
      Array.iteri
        (fun j w ->
          row.(j) <- w +. eps;
          let plus = loss () in
          row.(j) <- w -. eps;
          let minus = loss () in
          row.(j) <- w;
          let estimate = (plus -. minus) /. (2. *. eps) in
          worst := Float.max !worst (abs_float (estimate -. drow.(j))))
        row)
    weights grad;
  report label (!worst <= 1e-8) (Printf.sprintf "max error %.3g   " !worst)

(* Independent reverse unroll. Recompute the gates from the inputs, save the
   activations and propagate the readout derivative back to the start. *)
let unroll (w : Trace.weights) xs =
  let forward (old, tape) x =
    let x = Array.append x [| 1. |] in
    let u = Array.map (fun row -> tanh (Gq.dot row x)) w.candidate in
    let g = Array.map (fun row -> 1. /. (1. +. exp (-.Gq.dot row x))) w.gate in
    let next = Array.mapi (fun i v -> v +. (g.(i) *. (u.(i) -. v))) old in
    (next, (x, old, u, g) :: tape)
  in
  let last, tape = Array.fold_left forward (h, []) xs in
  let row i =
    let du = Array.make 4 0. and dg = Array.make 4 0. in
    let d = ref dh.(i) in
    List.iter
      (fun (x, old, u, g) ->
        let a = !d *. g.(i) in
        Array.iteri
          (fun j v ->
            du.(j) <- du.(j) +. (v *. a *. (1. -. (u.(i) ** 2.)));
            dg.(j) <- dg.(j) +. (v *. a *. (u.(i) -. old.(i)) *. (1. -. g.(i))))
          x;
        d := !d -. a)
      tape;
    (du, dg)
  in
  (last, Array.split (Array.init 2 row))

let seed_tag () =
  let w = Trace.init ~seed:17 ~inputs:1 ~width:1 in
  let rng = Random.State.make [| 17; 1 |] in
  require "cell seed tag" (w.candidate.(0).(0) = Random.State.float rng 2. -. 1.)

(* With zero candidates, the candidate bias sensitivity is the gate and
   the old state decays by its complement. Scale the small terms to order one. *)
let saturated_gates () =
  let w : Trace.weights =
    { candidate = Array.make_matrix 2 2 0.; gate = [| [| 0.; -40. |]; [| 0.; 40. |] |] }
  in
  let state = Trace.step w (Trace.start ~h:[| 0.; 1. |] w) [| 0. |] in
  let scale = exp 40. in
  let grad = Trace.gradient state ~dh:[| scale; scale |] in
  require "small gate gradient" (near grad.candidate.(0).(1) 1.);
  require "small complement"
    (near (scale *. state.h.(1)) 1. && near grad.gate.(1).(1) (-1.))

let trace () =
  let w = Trace.init ~seed:17 ~inputs:3 ~width:2 in
  require "trace seed" (w = Trace.init ~seed:17 ~inputs:3 ~width:2);
  let run xs = Array.fold_left (Trace.step w) (Trace.start ~h w) xs in
  let xs = Array.init 16 input in
  let state = ref (Trace.start ~h w) in
  Array.iteri
    (fun t x ->
      state := Trace.step w !state x;
      let last, (candidate, gate) = unroll w (Array.sub xs 0 (t + 1)) in
      let grad = Trace.gradient !state ~dh in
      require
        (Printf.sprintf "trace unroll step %d" (t + 1))
        (Array.for_all2 near last !state.h
        && same grad.candidate candidate && same grad.gate gate))
    xs;
  let grad = Trace.gradient !state ~dh in
  let loss () = Gq.dot dh (run xs).h in
  differences "trace candidate" loss w.candidate grad.candidate;
  differences "trace gate" loss w.gate grad.gate

let gru_step () =
  (* Off-diagonal recurrence distinguishes resetting the input from resetting
     the product. Both updates are 1/4, and the reset gates are 1/4 and 3/4. *)
  let gate b = [| 0.; b; 0.; 0. |] in
  let b = log 3. in
  let w : Gru.weights =
    {
      reset = [| gate (-.b); gate b |];
      update = [| gate (-.b); gate (-.b) |];
      candidate = [| [| 1.; 0.; 0.; 1. |]; [| 0.; 1.; 1.; 0. |] |];
    }
  in
  let state = Gru.step w (Gru.start ~h w) [| 0.25 |] in
  require "GRU reset before multiplication"
    (near state.h.(0) (0.3 +. (0.25 *. tanh (-0.2)))
    && near state.h.(1) (-0.45 +. (0.25 *. tanh 1.1)))

let gru () =
  let w = Gru.init ~seed:23 ~inputs:3 ~width:2 in
  require "GRU seed" (w = Gru.init ~seed:23 ~inputs:3 ~width:2);
  let run h xs = Array.fold_left (Gru.step w) (Gru.start ~h w) xs in
  List.iter
    (fun n ->
      let xs = Array.init n input in
      let grad = Gru.gradient (run h xs) ~dh in
      (* Freeze the incoming state once, before perturbing any weight. *)
      let prefix = max 0 (n - 8) in
      let incoming = (run h (Array.sub xs 0 prefix)).h in
      let suffix = Array.sub xs prefix (n - prefix) in
      let loss () = Gq.dot dh (run incoming suffix).h in
      let check name = differences (Printf.sprintf "GRU %s at %d" name n) loss in
      check "candidate" w.candidate grad.candidate;
      check "reset" w.reset grad.reset;
      check "update" w.update grad.update)
    [ 1; 2; 8; 11 ]

(* Change the gates between steps while keeping the candidate shared. The
   derivative must still include its uses before each change. *)
let changing_gates () =
  let trace seed = Trace.init ~seed ~inputs:3 ~width:2 in
  let a = trace 1 in
  let b = { (trace 2) with candidate = a.candidate } in
  let run () = Trace.step b (Trace.step a (Trace.start a) (input 0)) (input 1) in
  let grad = Trace.gradient (run ()) ~dh in
  differences "trace across updates"
    (fun () -> Gq.dot dh (run ()).h)
    a.candidate grad.candidate;
  let gru seed = Gru.init ~seed ~inputs:3 ~width:2 in
  let a = gru 1 in
  let b = { (gru 2) with candidate = a.candidate } in
  let run () =
    let s = Gru.step a (Gru.start a) (input 0) in
    Gru.step a (Gru.step b s (input 1)) (input 2)
  in
  let grad = Gru.gradient (run ()) ~dh in
  differences "GRU across updates"
    (fun () -> Gq.dot dh (run ()).h)
    a.candidate grad.candidate

let () =
  seed_tag ();
  saturated_gates ();
  changing_gates ();
  trace ();
  gru_step ();
  gru ();
  finish ()
