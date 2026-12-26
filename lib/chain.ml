(** Questions are nonempty action strings ending in "see 1". A graded row reads the
    previous item values and an offset, with separate weights per action and observation.
    Add suffixes first. Slots beyond the live prefix stay zero. Learning reads only the
    observed stream. The kernel functions below are for scoring and accounting after the
    fact. *)

type path = int list

let rec vector (world : World.t) = function
  | [] -> invalid_arg "empty path"
  | a :: tail ->
      let later = if tail = [] then None else Some (vector world tail) in
      Array.init world.n_states (fun s ->
          List.fold_left
            (fun sum (next, obs, p) ->
              let y =
                match later with None -> Question.shows_one obs | Some v -> v.(next)
              in
              Q.add sum (Q.mul p y))
            Q.zero (world.kernel s a))

type contribution = Constant | Dependent | Independent

let contribution world have path =
  let ones = Array.make world.World.n_states Q.one in
  let v = vector world path in
  let rank rows = Rational.rank (Array.of_list (ones :: rows)) in
  let previous = List.map (vector world) have in
  if rank [ v ] = 1 then Constant
  else if rank (v :: previous) = rank previous then Dependent
  else Independent

type row = {
  path : path;
  suffix : int option;
  models : Gq.t array;
  mutable updates : int;
}

type input = { pair : int; x : float array }
type trace = { origin : row; next : int; input : input; weight : float }

type t = {
  policy : float array;
  lambda : float;
  step : int -> float;
  mutable rows : row array;
  values : float array;
  mutable previous : input option;
  mutable traces : trace list;
  mutable inherited : int;
}

let create ~policy ~capacity ~lambda ~step =
  {
    policy;
    lambda;
    step;
    rows = [||];
    values = Array.make capacity 0.;
    previous = None;
    traces = [];
    inherited = 0;
  }

let add t path =
  let i = Array.length t.rows in
  if
    path = []
    || i >= Array.length t.values
    || Array.exists (fun r -> r.path = path) t.rows
  then invalid_arg "Chain.add";
  let suffix =
    match List.tl path with
    | [] -> None
    | tail -> Some (Option.get (Array.find_index (fun r -> r.path = tail) t.rows))
  in
  let models =
    Array.init
      (2 * Array.length t.policy)
      (fun _ ->
        let h = Gq.create ~theta:0. (1 + Array.length t.values) in
        h.theta.(0) <- 0.5;
        h)
  in
  t.rows <- Array.append t.rows [| { path; suffix; models; updates = 0 } |];
  t.values.(i) <- 0.5;
  t.traces <- []

let parameters r =
  let join f = Array.concat (List.map f (Array.to_list r.models)) in
  Array.append (join (fun h -> h.Gq.theta)) (join (fun h -> h.Gq.w))

let predict r input = Gq.answer r.models.(input.pair) input.x

let advance t ~action ~obs =
  let next = { pair = (2 * action) + obs; x = Array.append [| 1. |] t.values } in
  Option.iter
    (fun previous ->
      (* Freeze every target and error before any row moves. A suffix can
     supply a target and itself train on this same transition. *)
      let targets =
        Array.map
          (fun r ->
            match r.suffix with None -> float obs | Some j -> predict t.rows.(j) next)
          t.rows
      in
      let errors = Array.mapi (fun i r -> targets.(i) -. predict r previous) t.rows in
      let pending = ref [] in
      let extend origin input weight r =
        match r.suffix with
        | Some j when t.lambda <> 0. ->
            pending := { origin; next = j; input; weight } :: !pending
        | _ -> ()
      in
      Array.iteri
        (fun i r ->
          if List.hd r.path = action then (
            r.updates <- r.updates + 1;
            let alpha = t.step r.updates in
            ignore
              (Gq.one_step r.models.(previous.pair) ~x:previous.x ~c:targets.(i) ~alpha
                 ~alpha_w:alpha);
            extend r previous 1. r))
        t.rows;
      List.iter
        (fun tr ->
          let suffix = t.rows.(tr.next) in
          if List.hd suffix.path = action then (
            t.inherited <- t.inherited + 1;
            let weight = tr.weight *. t.lambda /. t.policy.(action) in
            let r = tr.origin in
            let theta = r.models.(tr.input.pair).theta in
            let change = t.step r.updates *. weight *. errors.(tr.next) in
            Array.iteri (fun k x -> theta.(k) <- theta.(k) +. (change *. x)) tr.input.x;
            extend r tr.input weight suffix))
        t.traces;
      t.traces <- !pending)
    t.previous;
  Array.iteri (fun i r -> t.values.(i) <- predict r next) t.rows;
  t.previous <- Some next
