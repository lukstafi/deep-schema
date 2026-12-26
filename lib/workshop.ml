(** The workshop of E2. Action [2 * drawer + handle] pulls left (0) or right (1). Each
    group, sticking drawer and coin has a local kernel. Only the selected part reports an
    observation. All others take their silent last action, so they still flip or re-arm.
    From the independent E2 start the posterior given the actions and observations
    therefore remains a product. The unconditional stationary distribution need not be
    one, since only one drawer is pulled per step.

    Behaviour is fixed at uniform over all handles. [sample_action] draws a uniform index
    directly. The global policy and each local policy describe that same draw for the bank
    and stationary calculations.

    [answers] gives every one-step target before the next pull. Pass only the action and
    observation to [update], never the sampled state. *)

type kind = Convention | Sticking | Coin
type part = { kind : kind; world : World.t; initial : Filter.belief }
type t = { parts : part array; routes : (int * int) array; policy : Q.t array }

let elsewhere p = World.n_actions p.world - 1
let half = Q.of_ints 1 2
let mark drawer = drawer mod 2

let make ?(group = 4) ~drawers () =
  if
    (not (List.mem drawers [ 8; 16; 64; 256 ]))
    || (not (List.mem group [ 2; 4; 8; 16 ]))
    || drawers / 2 mod group <> 0
  then invalid_arg "Workshop.make: invalid layout";
  let actions = 2 * drawers in
  let h = Q.of_ints group (25 * drawers) and u = Q.of_ints 1 drawers in
  let part kind name size initial step =
    let idle = 2 * size in
    let world =
      {
        World.name;
        n_states = Array.length initial;
        actions =
          Array.init (idle + 1) (fun a ->
              if a = idle then "elsewhere" else string_of_int a);
        policy =
          Array.init (idle + 1) (fun a ->
              Q.of_ints (if a = idle then actions - idle else 1) actions);
        kernel = (fun state a -> step state (if a = idle then None else Some a));
      }
    in
    { kind; world; initial }
  in
  let convention =
    part Convention "convention" group [| half; half |] (fun bit pull ->
        let obs =
          match pull with
          | None -> 0
          | Some a -> Bool.to_int (a mod 2 = mark (a / 2) lxor bit)
        in
        [ (bit, obs, Q.sub Q.one h); (1 - bit, obs, h) ])
  in
  let sticking =
    part Sticking "sticking" 1 [| Q.zero; Q.one |] (fun armed pull ->
        match (pull, armed) with
        | None, 1 -> [ (1, 0, Q.one) ]
        | _ ->
            let obs = if Option.is_some pull then armed else 0 in
            [ (0, obs, Q.sub Q.one u); (1, obs, u) ])
  in
  let coin =
    part Coin "coin" 1 [| Q.one |] (fun _ -> function
      | None -> [ (0, 0, Q.one) ]
      | Some _ -> [ (0, 0, half); (0, 1, half) ])
  in
  let parts =
    Array.concat
      [
        Array.make (drawers / 2 / group) convention;
        Array.make (drawers / 4) sticking;
        Array.make (drawers / 4) coin;
      ]
  in
  let routes =
    Array.concat
      (Array.to_list
         (Array.mapi (fun i p -> Array.init (elsewhere p) (fun a -> (i, a))) parts))
  in
  { parts; routes; policy = World.uniform actions }

let n_actions w = Array.length w.routes

let causes w =
  Array.fold_left (fun n p -> n + Bool.to_int (p.world.n_states > 1)) 0 w.parts

let prior w = Array.map (fun p -> Array.copy p.initial) w.parts

let predict w belief ~action =
  let i, local = w.routes.(action) in
  Filter.predict w.parts.(i).world belief.(i) ~action:local ~obs:1

let answers w belief =
  Array.init (n_actions w) (fun action -> Q.to_float (predict w belief ~action))

let update w belief ~action ~obs =
  let selected, local = w.routes.(action) in
  Array.mapi
    (fun i p ->
      if i = selected then Filter.update p.world belief.(i) ~action:local ~obs
      else Filter.update p.world belief.(i) ~action:(elsewhere p) ~obs:0)
    w.parts

let start rng w =
  Array.map
    (fun p ->
      World.pick rng (Array.to_list (Array.mapi (fun s prob -> (s, prob)) p.initial)))
    w.parts

let sample_action rng w = Random.State.int rng (n_actions w)

let sample rng w ~state ~action =
  let selected, local = w.routes.(action) in
  let observation = ref 0 in
  let next =
    Array.mapi
      (fun i p ->
        let action = if i = selected then local else elsewhere p in
        let s, obs = World.sample rng p.world ~state:state.(i) ~action in
        if i = selected then observation := obs;
        s)
      w.parts
  in
  (next, !observation)
