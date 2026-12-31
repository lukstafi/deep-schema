(** Online E1 tests. Only a completed action string supplies a label. Its head and
    residual guesses are snapshots from before the first action. Growth is serial. Each
    live path is permanently retired from testing. No filter enters a decision.

    [create] uses Frozen, the original E1 rule. Every feature change clears evidence and
    partial matches. Frozen restarts the fits and counts from the first match. Discard w
    trains for w completed matches after each restart before starting the evidence window.
    Delayed w waits as long but leaves both fits cold. Carry w pays the training period
    only at birth. Survivors retain both fits, decay clock and last result, with zero
    weights for added features. They finish any remaining warm-up and refill the window. A
    prediction begun before warm-up ends cannot enter evidence, even if its label arrives
    later. Carry_restart w differs from Carry w in the decay clock alone. Its steps shrink
    with the matches since the last feature change, not with all fits. The two counts are
    equal until the first change. Carry_window w goes further and starts the clock again
    after each full window of these matches too.

    By default age saturates at 16 steps. A longer history can set its own limit and
    append extra averages. Reserve one residual weight per extra input. *)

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

type protocol =
  | Frozen
  | Discard of int
  | Carry of int
  | Carry_restart of int
  | Carry_window of int
  | Delayed of int

let warm = function
  | Frozen -> 0
  | Discard w | Carry w | Carry_restart w | Carry_window w | Delayed w -> w

type sample = { ready : bool; x : float array; psi : float array; y : float; r : float }

type candidate = {
  protocol : protocol;
  mutable filled : int;
  mutable fits : int;
  mutable matches : int;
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

let candidate ?(protocol = Frozen) ?(extra = 0) ~actions ~dim path =
  if warm protocol < 0 then invalid_arg "negative warm-up";
  {
    protocol;
    filled = 0;
    fits = 0;
    matches = 0;
    path;
    head = Array.init dim (fun i -> if i < 2 then 0.5 else 0.);
    u = Array.make ((7 * actions) + 2 + extra) 0.;
    pending = [];
    last = -1;
    outcome = 0;
    updates = 0;
    successes = 0;
    ring = Array.make window (0, 0., 0.);
  }

let snapshot ?(age_limit = 16.) ?(extra = [||]) c ~step ~x ~history ~previous =
  let actions = Array.length history / 6 in
  let age = if c.last < 0 then 1. else min 1. (float (step - c.last) /. age_limit) in
  let psi =
    Array.concat
      [ [| float c.outcome; age |]; Context.one_hot actions previous; history; extra ]
  in
  {
    ready = c.updates >= warm c.protocol;
    x;
    psi;
    y = Gq.dot c.head x;
    r = Gq.dot c.u psi;
  }

let fit w x error alpha =
  Array.iteri (fun i v -> w.(i) <- v +. (alpha *. error *. x.(i))) w

let label c s ~step ~obs =
  let d = float obs -. s.y in
  let e = d -. s.r in
  if s.ready then (
    let i = c.filled mod window in
    let z, _, _ = c.ring.(i) in
    c.successes <- c.successes - z + obs;
    c.ring.(i) <- (obs, d *. d, e *. e);
    c.filled <- c.filled + 1);
  c.matches <- c.matches + 1;
  c.updates <- c.updates + 1;
  c.last <- step;
  c.outcome <- obs;
  match c.protocol with
  | Delayed _ when not s.ready -> ()
  | _ ->
      c.fits <- c.fits + 1;
      let clock =
        match c.protocol with
        | Carry_restart _ -> c.matches
        | Carry_window _ -> ((c.matches - 1) mod window) + 1
        | _ -> c.fits
      in
      let rate = Items.rate 0.1 clock in
      fit c.head s.x d (rate /. max 1. (Gq.dot s.x s.x));
      fit c.u s.psi e (rate /. max 1. (Gq.dot s.psi s.psi))

let update ?age_limit ?extra c ~step ~x ~history ~previous ~action ~obs =
  let pending = c.pending in
  c.pending <- [];
  let follow rest sample =
    match rest with
    | [] -> label c sample ~step ~obs
    | _ -> c.pending <- (rest, sample) :: c.pending
  in
  (* A new start can coincide with an older completion. *)
  if List.hd c.path = action then
    follow (List.tl c.path) (snapshot ?age_limit ?extra c ~step ~x ~history ~previous);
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
  c.filled >= window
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
  mutable retired_fits : int;
}

let create_with protocol ~policy ~cap ~threshold =
  let actions = Array.length policy in
  let chain =
    Chain.create ~policy ~capacity:cap ~lambda:0. ~step:(fun _ -> growth_step)
  in
  {
    setting = { Items.reference with share = Q.of_string (Record.exactly threshold) };
    chain;
    candidates = List.init actions (fun a -> candidate ~protocol ~actions ~dim:2 [ a ]);
    events = [];
    refused = 0;
    retired_updates = 0;
    retired_fits = 0;
  }

let create ~policy ~cap ~threshold = create_with Frozen ~policy ~cap ~threshold
let fits t = t.retired_fits + List.fold_left (fun n c -> n + c.fits) 0 t.candidates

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
      let dim = 2 + Array.length t.chain.rows in
      let fresh = candidate ~protocol:winner.protocol ~actions ~dim in
      let retire c =
        t.retired_updates <- t.retired_updates + c.updates;
        t.retired_fits <- t.retired_fits + c.fits
      in
      let keep c =
        if c.path = winner.path then (
          retire c;
          None)
        else
          match c.protocol with
          | Carry _ | Carry_restart _ | Carry_window _ ->
              let head =
                Array.init dim (fun i ->
                    if i < Array.length c.head then c.head.(i) else 0.)
              in
              Some
                {
                  c with
                  head;
                  pending = [];
                  matches = 0;
                  filled = 0;
                  successes = 0;
                  ring = Array.make window (0, 0., 0.);
                }
          | _ ->
              retire c;
              Some (fresh c.path)
      in
      t.candidates <- List.filter_map keep t.candidates @ List.map fresh new_paths

let advance t ~step ~x ~history ~previous ~action ~obs =
  let x = Array.sub x 0 (2 + Array.length t.chain.rows) in
  List.iter (fun c -> update c ~step ~x ~history ~previous ~action ~obs) t.candidates;
  Chain.advance t.chain ~action ~obs;
  if (step + 1) mod cadence = 0 then decide t (step + 1)

let arrival means threshold =
  let after = ref 0 in
  Array.iteri (fun i d -> if not (d < threshold) then after := i + 1) means;
  if !after = Array.length means then None else Some ((!after + 1) * cadence)
