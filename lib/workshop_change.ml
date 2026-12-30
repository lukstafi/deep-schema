(** The workshop when its hidden structure changes once, between two pulls. Each part of
    [Workshop.t] has a fixed set of places, and a place fixes a drawer's kind, group and
    mark. A change moves the drawers to other places. A drawer keeps its two handles, and
    the parts, their kernels and the behaviour stay as they are. A cause is new if any of
    its places gets another drawer.

    [draw] deals the convention drawers at random onto the places of the groups and swaps
    half of the sticking drawers with as many coins. It deals again while a new group has
    the same members as any old one. The draw has its own generator, so the stream before
    the change is the one [Workshop_stream.generate] gives for the same seed.

    {b The belief at the change.} A cause that the change makes starts as every cause of
    the workshop starts, by [part.initial]: the bit of a new group is drawn afresh with
    even odds, and a drawer that starts to stick is armed. A sticking drawer that did not
    move keeps its state, and the filter keeps its belief. Nothing else is assumed. The
    change takes no step of its own. The filter knows its moment and the new places. *)

open Workshop

type t = {
  before : Workshop.t;
  after : Workshop.t;
  places : int array;  (** for each drawer, whose old place it takes *)
  made : bool array;  (** for each part, whether it gets a drawer from elsewhere *)
}

let apply w places =
  let drawers = n_actions w / 2 in
  if List.sort compare (Array.to_list places) <> List.init drawers Fun.id then
    invalid_arg "Workshop_change.apply: not a permutation";
  let routes =
    Array.init (2 * drawers) (fun a -> w.routes.((2 * places.(a / 2)) + (a mod 2)))
  in
  let made = Array.make (Array.length w.parts) false in
  Array.iteri (fun d p -> if d <> p then made.(fst routes.(2 * d)) <- true) places;
  { before = w; after = { w with routes }; places; made }

(** The members of each convention group, in order. *)
let groups w =
  let members = Array.make (Array.length w.parts) [] in
  for d = (n_actions w / 2) - 1 downto 0 do
    let i = fst w.routes.(2 * d) in
    members.(i) <- d :: members.(i)
  done;
  List.filteri (fun i _ -> w.parts.(i).kind = Convention) (Array.to_list members)

let shuffle rng a =
  let a = Array.copy a in
  for i = Array.length a - 1 downto 1 do
    let j = Random.State.int rng (i + 1) in
    let x = a.(i) in
    a.(i) <- a.(j);
    a.(j) <- x
  done;
  a

let draw w seed =
  let rng = Random.State.make [| seed; 95 |] in
  let drawers = n_actions w / 2 in
  let of_kind kind =
    List.init drawers Fun.id
    |> List.filter (fun d -> w.parts.(fst w.routes.(2 * d)).kind = kind)
    |> Array.of_list
  in
  let convention = of_kind Convention in
  let old = groups w in
  (* With one group, or groups of one, every deal gives the old members again. *)
  if List.length old < 2 || List.exists (fun g -> List.length g < 2) old then
    invalid_arg "Workshop_change.draw: these groups cannot change";
  let rec deal () =
    let places = Array.init drawers Fun.id in
    Array.iteri (fun i p -> places.(convention.(i)) <- p) (shuffle rng convention);
    let again = List.exists (fun g -> List.mem g old) (groups (apply w places).after) in
    if again then deal () else places
  in
  let places = deal () in
  let sticking = shuffle rng (of_kind Sticking) and coins = shuffle rng (of_kind Coin) in
  for i = 0 to (Array.length sticking / 2) - 1 do
    places.(sticking.(i)) <- coins.(i);
    places.(coins.(i)) <- sticking.(i)
  done;
  apply w places

(* The one transition, for states and beliefs alike. *)
let carry c ~start old = Array.mapi (fun i x -> if c.made.(i) then start i else x) old
let belief c = carry c ~start:(fun i -> Array.copy c.after.parts.(i).initial)

let tracker c (old : Workshop_stream.tracker) =
  let fresh = Workshop_stream.tracker c.after in
  { fresh with belief = carry c ~start:(fun i -> fresh.belief.(i)) old.belief }

let state rng c old =
  let fresh = start rng c.after in
  carry c ~start:(fun i -> fresh.(i)) old

(** An unscored pull and [before] more, then the change, then again an unscored pull and
    [after] more. The change comes after a scored pull, so [before] is at least 1. *)
let generate c seed ~before ~after =
  if before < 1 || after < 0 then invalid_arg "Workshop_change.generate: lengths";
  let rng = Random.State.make [| seed |] in
  let state_before = start rng c.before in
  let segment next length = Workshop_stream.pack c.before next (length + 1) in
  let first = segment (Workshop_stream.sampler_from rng c.before state_before) before in
  let next = Workshop_stream.sampler_from rng c.after (state rng c state_before) in
  first ^ segment next after

(** One handle for each cause that the change makes, the first in the cause's own order
    that is not in [taken]. *)
let handles c ~taken =
  let free i =
    let best = ref None in
    Array.iteri
      (fun a (j, local) ->
        if j = i && not (List.mem a taken) then
          match !best with
          | Some (_, l) when l < local -> ()
          | _ -> best := Some (a, local))
      c.after.routes;
    Option.map fst !best
  in
  List.init (Array.length c.made) Fun.id
  |> List.filter (fun i -> c.made.(i) && c.after.parts.(i).kind <> Coin)
  |> List.filter_map free
