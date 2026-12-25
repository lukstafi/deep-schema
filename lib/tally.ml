(** Sums of named quantities over the steps of a run, kept three ways at once: by block,
    over the whole run, and over its last half.

    The last half is the steps from [steps / 2] on. It is counted in steps, so it does not
    move when the block size changes. *)

type sums = { mutable n : int; totals : float array }

type t = {
  columns : string array;
  steps : int;
  block : int;
  blocks : sums array;
  whole : sums;
  last_half : sums;
}

let create ~columns ~steps ~block =
  if steps <= 0 || block <= 0 then
    invalid_arg "Tally.create: steps and block must be positive";
  let fresh () = { n = 0; totals = Array.make (Array.length columns) 0.0 } in
  {
    columns;
    steps;
    block;
    blocks = Array.init ((steps + block - 1) / block) (fun _ -> fresh ());
    whole = fresh ();
    last_half = fresh ();
  }

(** The first step of the last half. *)
let last_half_from t = t.steps / 2

(** Add one step's values, in the order of the columns. *)
let add t ~step values =
  if step < 0 || step >= t.steps then invalid_arg "Tally.add: step outside the run";
  if Array.length values <> Array.length t.columns then
    invalid_arg "Tally.add: one value for each column";
  let into sums =
    sums.n <- sums.n + 1;
    Array.iteri (fun i v -> sums.totals.(i) <- sums.totals.(i) +. v) values
  in
  into t.blocks.(step / t.block);
  into t.whole;
  if step >= last_half_from t then into t.last_half

let index t column =
  let rec go i =
    if i >= Array.length t.columns then invalid_arg ("Tally: no column " ^ column)
    else if t.columns.(i) = column then i
    else go (i + 1)
  in
  go 0

let mean sums i = if sums.n = 0 then nan else sums.totals.(i) /. float_of_int sums.n

(** The mean of a column over the whole run. *)
let whole t column = mean t.whole (index t column)

(** The mean of a column over the last half of the run. *)
let last_half t column = mean t.last_half (index t column)

(** How many steps the last half has had added. *)
let last_half_steps t = t.last_half.n

(** Call [f] for each block in order with the block's number, its first step, how many
    steps were added to it, and the mean of each column. *)
let iter_blocks t f =
  Array.iteri
    (fun b sums ->
      f b (b * t.block) sums.n (Array.mapi (fun i _ -> mean sums i) t.columns))
    t.blocks
