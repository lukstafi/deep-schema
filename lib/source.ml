(** A live feature source for one stream. Advance once on the unscored transition, then
    once per outcome, regardless of reader count. Reads are snapshots that stay valid
    across advances. [constant] initializes one action block of a head. Unlike an Exact
    observer, a source may learn as it advances. *)

type t = {
  dim : int;
  constant : float -> float array;
  read : unit -> float array;
  advance : action:int -> obs:int -> unit;
}

let of_context context =
  let live = ref None in
  let read () = Context.read (Option.get !live) in
  let advance ~action ~obs =
    match !live with
    | None -> live := Some (Context.start context ~action ~obs)
    | Some l -> Context.advance l ~action ~obs
  in
  { dim = Context.dim context; constant = Context.constant context; read; advance }

(** The added scalar starts with zero weight, so no initial answer changes. *)
let append source ~value ~advance =
  {
    dim = source.dim + 1;
    constant = (fun p -> Array.append (source.constant p) [| 0. |]);
    read = (fun () -> Array.append (source.read ()) [| value () |]);
    advance =
      (fun ~action ~obs ->
        source.advance ~action ~obs;
        advance ~action ~obs);
  }
