(** Full-history success for always-right at λ = 0. Only the terminal update can switch
    clocks. The first transition (including its GQ correction to the pull weight) always
    uses E3's global schedule. Both readouts see the same weights before the next episode.
*)

open Drawer
open Drawer_log

type clock = Global | Visits

let create ~correction =
  Bank.create_for_actions ~n_actions:(Array.length actions)
    (question Success right_target)
    ~dim ~lambda:0. ~rule:schedule ~correction ()

let train clock (head : Bank.t) e =
  let o = e.outcome in
  let cell = pull_cell History e.history o.first in
  let context = cells.(cell) and action = pull_id o.handle in
  let head = { head with rule = schedule } in
  Bank.learn head ~context:(mark e.history) ~action:(first_id o.first)
    ~behaviour:(Q.to_float e.p_first) ~obs:0 ~next_context:context;
  let rule =
    match (clock, schedule) with
    | Global, _ -> schedule
    | Visits, Bank.Decay { initial; half_life } ->
        let updates = head.visits.((action * dim) + cell) + 1 in
        Bank.Constant (Bank.decay ~initial ~half_life ~updates)
    | Visits, _ -> invalid_arg "E3 requires decay"
  in
  let head = { head with rule } in
  Bank.learn head ~context ~action ~behaviour:(Q.to_float e.p_pull)
    ~obs:(Bool.to_int o.success) ~next_context:terminal;
  head

let read head h first =
  ( Bank.answer head (mark h) ~action:(first_id first),
    Bank.answer head cells.(pull_cell History h first) ~action:(pull_id Right) )
