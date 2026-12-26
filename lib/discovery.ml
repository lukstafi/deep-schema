(** Online E1 tests. Only a completed action string supplies a label. Its head and
    residual guesses are snapshots from before the first action. Growth is serial. Each
    live path is permanently retired from testing. Candidates restart on a change of
    features. No filter enters a decision. *)

let evidence n k : Items.evidence = { trials = Q.of_int n; successes = Q.of_int k }

type count = { mutable n : int; mutable k : int }

let empty () = { n = 0; k = 0 }

let add c z =
  c.n <- c.n + 1;
  c.k <- c.k + z

let seen c = evidence c.n c.k

type counts = {
  host : int;
  all : count;
  recent : count;
  cells : count array;
  mutable success : bool;
}

let counts host =
  {
    host;
    all = empty ();
    recent = empty ();
    cells = [| empty (); empty () |];
    success = false;
  }

let count c ~previous ~action ~obs =
  if action = c.host then (
    add c.all obs;
    add c.cells.(previous) obs;
    if c.success then add c.recent obs);
  c.success <- action = c.host && obs = 1

let local c = Items.local_consistency Items.reference (seen c.all) ~recent:(seen c.recent)

let exhausted c ~refine =
  let cells = Array.to_list (Array.map seen c.cells) in
  if refine then
    Items.exhausted_context Items.reference (List.hd cells) ~cells:[ List.hd cells ]
  else Items.exhausted_context Items.reference (seen c.all) ~cells

let cadence = 1000
let window = 512
let depth = 5
let capacity = 12
let growth_step = 0.005

(* Decayed averages keep the scale independent of the trace length. *)
let traces actions = Array.make (6 * actions) 0.

let observe a ~action ~obs =
  let n = Array.length a / 6 in
  let pair = Items.pair_index ~action ~obs in
  Array.iteri
    (fun i v ->
      let j = i mod (3 * n) and rate = if i < 3 * n then 0.5 else 0.9 in
      a.(i) <- ((rate *. v) +. if j = action || j = n + pair then 1. -. rate else 0.))
    a

type sample = { x : float array; psi : float array; y : float; r : float }

type candidate = {
  path : Chain.path;
  head : float array;
  u : float array;
  mutable pending : (Chain.path * sample) list;
  mutable last : int;
  mutable outcome : int;
  mutable updates : int;
  mutable successes : int;
  ring : (int * float * float) array;
}

let candidate ~actions ~dim path =
  {
    path;
    head = Array.init dim (fun i -> if i < 2 then 0.5 else 0.);
    u = Array.make ((7 * actions) + 2) 0.;
    pending = [];
    last = -1;
    outcome = 0;
    updates = 0;
    successes = 0;
    ring = Array.make window (0, 0., 0.);
  }

let snapshot c ~step ~x ~history ~previous =
  let actions = Array.length history / 6 in
  let age = if c.last < 0 then 1. else min 1. (float (step - c.last) /. 16.) in
  let psi =
    Array.concat [ [| float c.outcome; age |]; Context.one_hot actions previous; history ]
  in
  { x; psi; y = Gq.dot c.head x; r = Gq.dot c.u psi }

let fit w x error alpha =
  Array.iteri (fun i v -> w.(i) <- v +. (alpha *. error *. x.(i))) w

let label c s ~step ~obs =
  let d = float obs -. s.y in
  let e = d -. s.r in
  let i = c.updates mod window in
  let z, _, _ = c.ring.(i) in
  c.successes <- c.successes - z + obs;
  c.ring.(i) <- (obs, d *. d, e *. e);
  c.updates <- c.updates + 1;
  c.last <- step;
  c.outcome <- obs;
  let rate = Items.rate 0.1 c.updates in
  fit c.head s.x d (rate /. max 1. (Gq.dot s.x s.x));
  fit c.u s.psi e (rate /. max 1. (Gq.dot s.psi s.psi))

let update c ~step ~x ~history ~previous ~action ~obs =
  let pending = c.pending in
  c.pending <- [];
  let follow rest sample =
    match rest with
    | [] -> label c sample ~step ~obs
    | _ -> c.pending <- (rest, sample) :: c.pending
  in
  (* A new start can coincide with an older completion. *)
  if List.hd c.path = action then
    follow (List.tl c.path) (snapshot c ~step ~x ~history ~previous);
  List.iter
    (fun (tail, s) -> if List.hd tail = action then follow (List.tl tail) s)
    pending

(* Sum the window at decision time. Subtracting expired errors from a
   running sum can erase the much smaller errors of a nearly exact head. *)
let errors c =
  Array.fold_left (fun (total, left) (_, a, b) -> (total +. a, left +. b)) (0., 0.) c.ring

let share c =
  let total, left = errors c in
  if total > 0. then 1. -. (left /. total) else 0.

let qualifies setting c =
  c.updates >= window
  &&
  let total, left = errors c in
  Items.predictable_residual setting (evidence window c.successes)
    ~total:(Q.of_float total) ~unexplained:(Q.of_float left)

type event = { at : int; winner : candidate; requests : int }

type t = {
  setting : Items.setting;
  chain : Chain.t;
  mutable candidates : candidate list;
  mutable events : event list;
  mutable refused : int;
  mutable retired_updates : int;
}

let create ~policy ~cap ~threshold =
  let actions = Array.length policy in
  let chain =
    Chain.create ~policy ~capacity:cap ~lambda:0. ~step:(fun _ -> growth_step)
  in
  {
    setting = { Items.reference with share = Q.of_string (Record.exactly threshold) };
    chain;
    candidates = List.init actions (fun a -> candidate ~actions ~dim:2 [ a ]);
    events = [];
    refused = 0;
    retired_updates = 0;
  }

let updates t =
  t.retired_updates + List.fold_left (fun n c -> n + c.updates) 0 t.candidates

let decide t at =
  let eligible = List.filter (qualifies t.setting) t.candidates in
  let order a b =
    match Float.compare (share b) (share a) with 0 -> compare a.path b.path | n -> n
  in
  let requests = List.length eligible in
  match List.sort order eligible with
  | [] -> ()
  | _ when Array.length t.chain.rows = Array.length t.chain.values ->
      t.refused <- t.refused + requests
  | winner :: _ ->
      Chain.add t.chain winner.path;
      t.events <- { at; winner; requests } :: t.events;
      let actions = Array.length t.chain.policy in
      let new_paths =
        if List.length winner.path >= depth then []
        else List.init actions (fun a -> a :: winner.path)
      in
      let others =
        List.filter_map
          (fun c -> if c.path = winner.path then None else Some c.path)
          t.candidates
      in
      t.retired_updates <- updates t;
      t.candidates <-
        List.map
          (candidate ~actions ~dim:(2 + Array.length t.chain.rows))
          (others @ new_paths)

let advance t ~step ~x ~history ~previous ~action ~obs =
  let x = Array.sub x 0 (2 + Array.length t.chain.rows) in
  List.iter (fun c -> update c ~step ~x ~history ~previous ~action ~obs) t.candidates;
  Chain.advance t.chain ~action ~obs;
  if (step + 1) mod cadence = 0 then decide t (step + 1)

let arrival means threshold =
  let after = ref 0 in
  Array.iteri (fun i d -> if not (d < threshold) then after := i + 1) means;
  if !after = Array.length means then None else Some ((!after + 1) * cadence)
