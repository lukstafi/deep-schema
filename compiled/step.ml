(** Compile once and thread each returned CPU context through all subsequent uploads,
    launches and reads. *)

open Ocannl

let compile ctx code =
  let next, routine = Train.to_routine !ctx Train.IDX.empty code in
  ctx := next;
  fun () -> ctx := Context.run !ctx routine

let set ctx t a = ctx := Context.set_values !ctx t.Tensor.value a
let get ctx t = Context.get_values !ctx t.Tensor.value

open Deep_schema

let flat rows = Array.concat (Array.to_list rows)
let split n a = Array.init (Array.length a / n) (fun i -> Array.sub a (i * n) n)

type transition = {
  x : float array;
  next : float array;
  c : float;
  decay : float;
  gamma_next : float;
  correct : float;
  active : bool;
  alpha : float array;
  alpha_w : float array;
}

let transition ?(active = true) ?(correction = true) ~x ~next ~c ~gamma ~gamma_next
    ~lambda ~rho ~alpha ~alpha_w () =
  let decay = gamma *. lambda *. rho in
  let correct = if correction then gamma_next *. (1. -. lambda) else 0. in
  { x; next; c; decay; gamma_next; correct; active; alpha; alpha_w }

let bank ctx (initial : Gq.t array) =
  let heads = Array.length initial and features = Array.length initial.(0).theta in
  let m = Model.bank ~heads ~features in
  let score = compile ctx m.score in
  let update = compile ctx m.update in
  let load t f = set ctx t (flat (Array.map f initial)) in
  load m.theta (fun h -> h.theta);
  load m.w (fun h -> h.w);
  load m.e (fun h -> h.e);
  let read () =
    let rows t = split features (get ctx t) in
    let theta = rows m.theta and w = rows m.w and e = rows m.e in
    Array.init heads (fun i -> { Gq.theta = theta.(i); w = w.(i); e = e.(i) })
  in
  let step inputs =
    let vector t f = set ctx t (Array.map f inputs) in
    let matrix t f = set ctx t (flat (Array.map f inputs)) in
    matrix m.x (fun r -> r.x);
    score ();
    let answers = get ctx m.answer and scored = read () in
    matrix m.next (fun r -> r.next);
    matrix m.alpha (fun r -> r.alpha);
    matrix m.alpha_w (fun r -> r.alpha_w);
    vector m.c (fun r -> r.c);
    vector m.decay (fun r -> r.decay);
    vector m.gamma_next (fun r -> r.gamma_next);
    vector m.correct (fun r -> r.correct);
    vector m.active (fun r -> if r.active then 1. else 0.);
    update ();
    (answers, scored, get ctx m.delta, read ())
  in
  (read, step)
