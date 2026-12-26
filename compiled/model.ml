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
