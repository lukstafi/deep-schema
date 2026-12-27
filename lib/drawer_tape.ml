(** The two drawer studies share one workshop and the same sampling order. The second
    uniform tape is reserved for the goal change. It still consumes draws before the
    biased tapes in a study that only scores first answers. *)

open Drawer

let episodes = 10000

type t = {
  convention : convention;
  calibration : calibration;
  game : game;
  rng : Random.State.t;
}

let make seed =
  let rng = Random.State.make [| seed |] in
  let convention = World.pick rng workshops in
  let calibration = if convention = Normal then Opened else Shut in
  let q = if seed mod 2 = 0 then 1 else 9 in
  let game = { fair with q_left = Q.of_ints q 10; q_right = Q.of_ints (10 - q) 10 } in
  { convention; calibration; game; rng }

let iter t ~uniform ~biased =
  let tape p =
    let policy = policy p (Random_left p) in
    Array.init episodes (fun _ -> sample t.rng t.game t.convention policy)
  in
  let old = tape half in
  let fresh = tape half in
  uniform old fresh;
  List.iter
    (fun (name, p) -> biased name p (tape p))
    [ ("90", Q.of_ints 9 10); ("99", Q.of_ints 99 100); ("100", Q.one) ]

(* With calibration and behaviour fixed on a tape, these five flags
   recover the sampled episode and both action propensities. *)
let packed log =
  String.init (Array.length log) (fun i ->
      let e = log.(i) in
      let o = e.outcome in
      "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".[Bool.to_int (e.history.mark = Blue)
                                          + (2 * Drawer_log.first_id o.first)
                                          + (4 * Bool.to_int (o.handle = Right))
                                          + (8 * Bool.to_int o.success)
                                          + (16 * Bool.to_int o.noise)])

let calibration_label = function Opened -> "opened" | Shut -> "shut"
