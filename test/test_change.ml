(* The workshop across a change of structure. The filter is held against an enumeration of
   hidden states that knows drawers only: which group and mark each has, which stick, and
   what E2 says a pull and a step do. It uses no part, route or kernel of [Workshop]. *)
open Deep_schema
open Workshop
open Check
module C = Workshop_change

type drawer = Follows of int * int | Sticks | Tosses

let old_drawer ~drawers ~group d =
  if d < drawers / 2 then Follows (d / group, d mod 2)
  else if d < 3 * drawers / 4 then Sticks
  else Tosses

(* A joint state is a bit for each group and, for each drawer, whether it is armed. *)
type joint = ((bool list * bool list) * Q.t) list

let merge (rows : joint) : joint =
  let table = Hashtbl.create 64 in
  List.iter
    (fun (s, p) ->
      Hashtbl.replace table s
        (Q.add p (Option.value (Hashtbl.find_opt table s) ~default:Q.zero)))
    rows;
  Hashtbl.fold (fun s p acc -> (s, p) :: acc) table []

(* Every way that independent events, each with its own chances, can turn out. *)
let rec outcomes = function
  | [] -> [ ([], Q.one) ]
  | row :: rest ->
      let tail = outcomes rest in
      List.concat_map
        (fun (x, p) ->
          if Q.equal p Q.zero then []
          else List.map (fun (xs, q) -> (x :: xs, Q.mul p q)) tail)
        row

let even = [ (false, Q.of_ints 1 2); (true, Q.of_ints 1 2) ]
let sure x = [ (x, Q.one) ]

let bind rows f =
  merge
    (List.concat_map (fun (s, p) -> List.map (fun (t, q) -> (t, Q.mul p q)) (f s)) rows)

let pairs bits armed =
  List.concat_map
    (fun (b, p) -> List.map (fun (a, q) -> ((b, a), Q.mul p q)) (outcomes armed))
    (outcomes bits)

let opens layout (bits, armed) action =
  match layout.(action / 2) with
  | Follows (g, mark) ->
      (* The handle that opens is the mark xor the bit. *)
      if action mod 2 = 1 = (mark = 1 <> List.nth bits g) then Q.one else Q.zero
  | Sticks -> if List.nth armed (action / 2) then Q.one else Q.zero
  | Tosses -> Q.of_ints 1 2

let chance layout joint action =
  Rational.sum
    (Array.of_list (List.map (fun (s, p) -> Q.mul p (opens layout s action)) joint))

let pull ~drawers ~group layout joint action obs =
  let flip = Q.of_ints group (25 * drawers) and rearm = Q.of_ints 1 drawers in
  let seen =
    bind joint (fun ((bits, armed) as s) ->
        let p = opens layout s action in
        let p = if obs = 1 then p else Q.sub Q.one p in
        if Q.equal p Q.zero then []
        else
          let armed = List.mapi (fun d a -> a && d <> action / 2) armed in
          let bit b = [ (b, Q.sub Q.one flip); (not b, flip) ] in
          let arm d a =
            if a || layout.(d) <> Sticks then sure a
            else [ (true, rearm); (false, Q.sub Q.one rearm) ]
          in
          List.map
            (fun (t, q) -> (t, Q.mul p q))
            (pairs (List.map bit bits) (List.mapi arm armed)))
  in
  let total = Rational.sum (Array.of_list (List.map snd seen)) in
  List.map (fun (s, p) -> (s, Q.div p total)) seen

let first ~groups layout =
  pairs
    (List.init groups (fun _ -> even))
    (Array.to_list (Array.map (fun k -> sure (k = Sticks)) layout))

(* New bits are fair and a new sticking drawer is armed. One that stuck before keeps what it
   was. Drawers that do not stick are kept unarmed. *)
let across ~groups old layout joint =
  bind joint (fun (_, armed) ->
      let arm d a = sure (layout.(d) = Sticks && (old.(d) <> Sticks || a)) in
      pairs (List.init groups (fun _ -> even)) (List.mapi arm armed))

let agrees w belief layout joint =
  List.for_all
    (fun action -> Q.equal (predict w belief ~action) (chance layout joint action))
    (List.init (n_actions w) Fun.id)

let layouts w (c : C.t) ~group =
  let drawers = n_actions w / 2 in
  let old = Array.init drawers (old_drawer ~drawers ~group) in
  (old, Array.map (fun p -> old.(p)) c.places)

(* One pull before the change and one after it, whichever they are and whatever they show. *)
let short seed =
  let drawers = 8 and group = 2 in
  let groups = drawers / 2 / group in
  let w = make ~drawers ~group () in
  let c = C.draw w seed in
  let old, layout = layouts w c ~group in
  let each w belief layout joint next =
    agrees w belief layout joint
    && List.for_all
         (fun action ->
           List.for_all
             (fun obs ->
               let p = chance layout joint action in
               Q.equal p (Q.of_int (1 - obs))
               || next
                    (update w belief ~action ~obs)
                    (pull ~drawers ~group layout joint action obs))
             [ 0; 1 ])
         (List.init (n_actions w) Fun.id)
  in
  require
    (Printf.sprintf "every short history across change %d" seed)
    (each w (prior w) old (first ~groups old) (fun belief joint ->
         each c.after (C.belief c belief) layout (across ~groups old layout joint)
           (fun belief joint -> agrees c.after belief layout joint)))

(* Forty pulls at 16 drawers with a change after twenty. The last two before it show a group
   and disarm a drawer that goes on sticking. *)
let long seed =
  let drawers = 16 and group = 4 in
  let groups = drawers / 2 / group in
  let w = make ~drawers () in
  let c = C.draw w seed in
  let old, layout = layouts w c ~group in
  let stays =
    List.find (fun d -> old.(d) = Sticks && c.places.(d) = d) (List.init drawers Fun.id)
  in
  let rng = Random.State.make [| seed; 7 |] in
  let state = ref (start rng w) and belief = ref (prior w) in
  let joint = ref (first ~groups old) and tracker = ref (Workshop_stream.tracker w) in
  let ok = ref true and near = ref true in
  let compare_all w layout =
    ok := !ok && agrees w !belief layout !joint;
    near :=
      !near
      && List.for_all
           (fun action ->
             abs_float
               (Workshop_stream.answer !tracker action
               -. Q.to_float (predict w !belief ~action))
             < 1e-12)
           (List.init (n_actions w) Fun.id)
  in
  let step w layout action =
    let next, obs = sample rng w ~state:!state ~action in
    state := next;
    belief := update w !belief ~action ~obs;
    joint := pull ~drawers ~group layout !joint action obs;
    Workshop_stream.advance !tracker ~action ~obs;
    compare_all w layout
  in
  compare_all w old;
  for i = 1 to 20 do
    step w old (match i with 19 -> 0 | 20 -> 2 * stays | _ -> sample_action rng w)
  done;
  let shown = predict w !belief ~action:0 in
  state := C.state rng c !state;
  belief := C.belief c !belief;
  joint := across ~groups old layout !joint;
  tracker := C.tracker c !tracker;
  compare_all c.after layout;
  let at action = predict c.after !belief ~action in
  let kind d k = layout.(d) = k in
  require
    (Printf.sprintf "what change %d leaves known" seed)
    (Q.gt (Q.abs (Q.sub shown half)) (Q.of_ints 2 5)
    && Q.equal (at (2 * stays)) (Q.of_ints 1 16)
    && List.for_all
         (fun d ->
           match layout.(d) with
           | Follows _ | Tosses -> Q.equal (at (2 * d)) half
           | Sticks -> kind d old.(d) || Q.equal (at (2 * d)) Q.one)
         (List.init drawers Fun.id));
  for _ = 1 to 20 do
    step c.after layout (sample_action rng c.after)
  done;
  require (Printf.sprintf "filter and enumeration across change %d" seed) !ok;
  require (Printf.sprintf "tracker and filter across change %d" seed) !near

let count f a = Array.fold_left (fun n x -> n + Bool.to_int (f x)) 0 a

let drawn drawers group =
  let w = make ~drawers ~group () in
  let good seed =
    let c = C.draw w seed in
    let old, layout = layouts w c ~group in
    let members layout =
      List.init
        (drawers / 2 / group)
        (fun g ->
          List.filter
            (fun d -> match layout.(d) with Follows (h, _) -> h = g | _ -> false)
            (List.init drawers Fun.id))
    in
    let marks g m = count (fun k -> k = Follows (g, m)) layout in
    let moved from into =
      count Fun.id (Array.map2 (fun a b -> a = from && b = into) old layout)
    in
    let handle a =
      let i, local = c.after.routes.(a) in
      let twin, other = c.after.routes.(a lxor 1) in
      i = twin && local lxor 1 = other && local mod 2 = a mod 2
    in
    c.places = (C.draw w seed).places
    && Array.for_all Fun.id (Array.init (2 * drawers) handle)
    && List.for_all
         (fun g -> marks g 0 = group / 2 && marks g 1 = group / 2)
         (List.init (drawers / 2 / group) Fun.id)
    && List.for_all (fun g -> not (List.mem g (members old))) (members layout)
    && moved Sticks Tosses = drawers / 8
    && moved Tosses Sticks = drawers / 8
    && moved Sticks Sticks = drawers / 8
    && count
         (fun k -> match k with Follows _ -> true | _ -> false)
         (Array.sub layout 0 (drawers / 2))
       = drawers / 2
  in
  require
    (Printf.sprintf "changes drawn at %d drawers in groups of %d" drawers group)
    (List.for_all good (List.init 300 Fun.id));
  require
    (Printf.sprintf "seeds draw different changes at %d in groups of %d" drawers group)
    ((C.draw w 1).places <> (C.draw w 2).places
    || (C.draw w 2).places <> (C.draw w 3).places)

(* A handed item never lands on a handle that has one, and it sits on its own cause. *)
let handed drawers =
  let w = make ~drawers () in
  let taken = Workshop_stream.hosts w in
  let good seed =
    let c = C.draw w seed in
    let hosts = C.handles c ~taken in
    let part a = fst c.after.routes.(a) in
    let own = List.map part hosts in
    let made =
      List.filter
        (fun i -> c.made.(i) && w.parts.(i).kind <> Coin)
        (List.init (Array.length w.parts) Fun.id)
    in
    own = made
    && List.length made = drawers / 4
    && List.for_all (fun a -> not (List.mem a taken)) hosts
    && List.for_all
         (fun a ->
           Array.for_all Fun.id
             (Array.mapi
                (fun b (i, local) ->
                  i <> part a || local >= snd c.after.routes.(a) || List.mem b taken)
                c.after.routes))
         hosts
  in
  require
    (Printf.sprintf "items handed over at %d drawers" drawers)
    (List.for_all good (List.init 300 Fun.id))

(* A pull drawn from the wrong side of the change can show what the filter rules out, but
   few do, so many short streams are needed to see a change that comes a pull off. *)
let streams drawers length seeds =
  let w = make ~drawers () in
  let before = length and after = length in
  let good seed =
    let c = C.draw w seed in
    let s = C.generate c seed ~before ~after in
    let read = Workshop_stream.reader w s and width = Workshop_stream.bytes_per_pull w in
    let tracker = ref (Workshop_stream.tracker w) in
    let possible = ref true in
    for i = 0 to before + after + 1 do
      if i = before + 1 then tracker := C.tracker c !tracker;
      let action = read i / 2 and obs = read i mod 2 in
      let p = Workshop_stream.answer !tracker action in
      if (if obs = 1 then p else 1. -. p) < 1e-9 then possible := false;
      Workshop_stream.advance !tracker ~action ~obs
    done;
    String.length s = width * (before + after + 2)
    && String.sub s 0 (width * (before + 1)) = Workshop_stream.generate w seed (before + 1)
    && !possible
  in
  require
    (Printf.sprintf "streams of %d pulls across a change at %d drawers" length drawers)
    (List.for_all good (List.init seeds Fun.id))

let () =
  List.iter (fun (n, g) -> drawn n g) [ (8, 2); (16, 4); (64, 4); (64, 8) ];
  List.iter handed [ 16; 64 ];
  List.iter short [ 1; 2; 3; 4; 5; 6 ];
  List.iter long [ 1; 2; 3; 4 ];
  List.iter (fun drawers -> streams drawers 3000 5) [ 16; 64; 256 ];
  streams 16 40 200;
  List.iter
    (fun (label, f) ->
      report
        (Printf.sprintf "refuses %s" label)
        (match f () with exception Invalid_argument _ -> true | _ -> false)
        "")
    [
      ( "one group",
        fun () -> ignore (Workshop_change.draw (make ~drawers:16 ~group:8 ()) 1) );
      ( "a change before the first scored pull",
        fun () ->
          ignore
            (Workshop_change.generate
               (Workshop_change.draw (make ~drawers:16 ()) 1)
               1 ~before:0 ~after:9) );
    ];
  finish ()
