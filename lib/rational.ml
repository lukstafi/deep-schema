(** Linear algebra over the rationals, by Gauss-Jordan elimination.

    The worlds here have a handful of states, so exact arithmetic costs nothing and leaves
    no tolerance to tune. *)

(** Reduce [rows] in place to reduced row echelon form, looking for pivots in the first
    [columns] columns. Returns the pivot columns in order. *)
let reduce ~columns (rows : Q.t array array) =
  let n = Array.length rows in
  let pivots = ref [] in
  let r = ref 0 in
  for c = 0 to columns - 1 do
    if !r < n then begin
      let pivot = ref (-1) in
      for i = n - 1 downto !r do
        if not (Q.equal rows.(i).(c) Q.zero) then pivot := i
      done;
      if !pivot >= 0 then begin
        let row = rows.(!pivot) in
        rows.(!pivot) <- rows.(!r);
        let lead = row.(c) in
        let row = Array.map (fun x -> Q.div x lead) row in
        rows.(!r) <- row;
        for i = 0 to n - 1 do
          if i <> !r && not (Q.equal rows.(i).(c) Q.zero) then begin
            let f = rows.(i).(c) in
            rows.(i) <- Array.mapi (fun j x -> Q.sub x (Q.mul f row.(j))) rows.(i)
          end
        done;
        pivots := c :: !pivots;
        incr r
      end
    end
  done;
  List.rev !pivots

let rank (rows : Q.t array array) =
  if Array.length rows = 0 then 0
  else
    let rows = Array.map Array.copy rows in
    List.length (reduce ~columns:(Array.length rows.(0)) rows)

(** The unique [x] with [a x = b]. Raises [Invalid_argument] when the system has no
    solution or more than one. *)
let solve (a : Q.t array array) (b : Q.t array) =
  let n = Array.length b in
  let columns = if n = 0 then 0 else Array.length a.(0) in
  let rows = Array.mapi (fun i row -> Array.append row [| b.(i) |]) a in
  let pivots = reduce ~columns rows in
  if List.length pivots <> columns then
    invalid_arg "Rational.solve: more than one solution";
  Array.iteri
    (fun i row ->
      if i >= columns && not (Q.equal row.(columns) Q.zero) then
        invalid_arg "Rational.solve: no solution")
    rows;
  Array.init columns (fun i -> rows.(i).(columns))

let sum (xs : Q.t array) = Array.fold_left Q.add Q.zero xs
