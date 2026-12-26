(** Fixed-shape FP64 graphs. Each update materializes all its results before any
    persistent write, so all reads see the incoming state. *)

open Ocannl
open Operation.DSL_modules
module A = Ir.Assignments

let () =
  Tensor.default_value_prec := Ir.Ops.double;
  Tensor.default_grad_prec := Ir.Ops.double

let input ?(grad_spec = Tensor.Prohibit_grad) ?(b = []) o l =
  Operation.init ~mutable_:true ~grad_spec ~l ~prec:Ir.Ops.double ~b ~o
    ~f:(fun _ -> 0.)
    ()

let store dst src = A.persisting [ dst.Tensor.value ] [%cd dst =: id src ~logic:"."]

type bank = {
  theta : Tensor.t;
  w : Tensor.t;
  e : Tensor.t;
  x : Tensor.t;
  next : Tensor.t;
  c : Tensor.t;
  decay : Tensor.t;
  gamma_next : Tensor.t;
  correct : Tensor.t;
  active : Tensor.t;
  alpha : Tensor.t;
  alpha_w : Tensor.t;
  answer : Tensor.t;
  delta : Tensor.t;
  score : A.comp;
  update : A.comp;
}

let bank ~heads ~features =
  let matrix = input ~b:[ heads ] [ features ] and column = input ~b:[ heads ] [] in
  let theta = matrix "theta" and w = matrix "w" and e = matrix "e" in
  let x = matrix "x" and next = matrix "next" and c = column "c" in
  let decay = column "decay" and gamma_next = column "gamma_next" in
  let active = column "active" and correct = column "correct" in
  let alpha = matrix "alpha" and alpha_w = matrix "alpha_w" in
  let open NTDSL.O in
  let dot a b = einsum "h|f;h|f=>h|" a b in
  let answer = dot theta x in
  let score = Train.forward answer in
  let trace = where active (x + (decay *. e)) e in
  let advance = Train.forward trace in
  let delta = c + (gamma_next *. dot theta next) - dot theta x in
  let error = Train.forward delta in
  let change = delta *. trace in
  let correction = correct *. dot w trace *. next in
  let primary = where active (theta + (alpha *. (change - correction))) theta in
  let primary_code = Train.forward primary in
  let auxiliary = where active (w + (alpha_w *. (change - (dot w x *. x)))) w in
  let auxiliary_code = Train.forward auxiliary in
  let update =
    A.sequence
      [
        advance;
        error;
        primary_code;
        auxiliary_code;
        store theta primary;
        store w auxiliary;
        store e trace;
      ]
  in
  {
    theta;
    w;
    e;
    x;
    next;
    c;
    decay;
    gamma_next;
    correct;
    active;
    alpha;
    alpha_w;
    answer;
    delta;
    score;
    update;
  }

type cell = {
  candidate : Tensor.t;
  gate : Tensor.t;
  event : Tensor.t;
  h : Tensor.t;
  pc : Tensor.t;
  pg : Tensor.t;
  step : A.comp;
}

let cell ~width ~columns =
  let matrix = input [ width; columns ] in
  let candidate = matrix "candidate" and gate = matrix "gate" in
  let pc = matrix "pc" and pg = matrix "pg" in
  let event = input [ columns ] "event" and h = input [ width ] "h" in
  let open NTDSL.O in
  (* On cc the built-in approximate tanh calls tanhf even for doubles.
     Use a nonpositive exponent to avoid overflow. *)
  let z = einsum "ij;j=>i" candidate event in
  let below = z < !.0. in
  let q = exp (!.2. *. where below z (neg z)) in
  let magnitude = (!.1. - q) /. (!.1. + q) in
  let u = where below (neg magnitude) magnitude in
  let a = einsum "ij;j=>i" gate event in
  (* Even when the larger value rounds to one the smaller one survives. *)
  let negative = a < !.0. in
  let tail = exp (where negative a (neg a)) in
  let denominator = !.1. + tail in
  let small = tail /. denominator and large = !.1. /. denominator in
  let g = where negative small large and keep = where negative large small in
  let next = (keep *. h) + (g *. u) in
  let forward = Train.forward next in
  let carry p local = einsum "i;ij=>ij" keep p + einsum "i;j=>ij" local event in
  let dc = carry pc (g *. (!.1. - (u *. u))) in
  let candidate_code = Train.forward dc in
  let dg = carry pg (g *. keep *. (u - h)) in
  let gate_code = Train.forward dg in
  let step =
    A.sequence
      [ forward; candidate_code; gate_code; store h next; store pc dc; store pg dg ]
  in
  { candidate; gate; event; h; pc; pg; step }

(* Independent reverse-mode oracle for moderate logits. All prefixes share
   the same two differentiable leaves. Each launch selects one readout.
   Use recip because scalar / vector on this revision broadcasts the
   first denominator derivative across channels. *)
let unroll ~width ~columns ~length =
  let weights = input ~grad_spec:Tensor.Require_grad [ width; columns ] in
  let candidate = weights "candidate" and gate = weights "gate" in
  let initial = input [ width ] "initial" and dh = input [ width ] "dh" in
  let events = Array.init length (fun i -> input [ columns ] (Printf.sprintf "x%d" i)) in
  let picks = Array.init length (fun i -> input [] (Printf.sprintf "pick%d" i)) in
  let open TDSL.O in
  let h = ref initial in
  let losses =
    Array.mapi
      (fun i x ->
        let z = einsum "ij;j=>i" candidate x in
        let u = (!.2. *. recip (!.1. + exp (neg (z + z)))) - !.1. in
        let g = recip (!.1. + exp (neg (einsum "ij;j=>i" gate x))) in
        h := !h + (g *. (u - !h));
        picks.(i) *. einsum "i;i=>" dh !h)
      events
  in
  let loss = Array.fold_left (fun sum v -> sum + v) !.0. losses in
  (candidate, gate, initial, dh, events, picks, loss, Train.grad_update loss)
