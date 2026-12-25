(** Weighted least squares and a line search, in floating point. Used for the best linear
    head over given features. *)

(** Minimise the weighted squared residual of [targets] against linear combinations of the
    [rows]. Returns the residual and the coefficients. Raises [Invalid_argument] when the
    features are linearly dependent on the rows of positive weight, since the coefficients
    are then not determined. *)
let least_squares ~rows ~weights ~targets =
  let n = Array.length (List.hd rows) in
  let m = Array.make_matrix n (n + 1) 0.0 in
  let rec fill rows weights targets =
    match (rows, weights, targets) with
    | r :: rows, w :: weights, t :: targets ->
        for i = 0 to n - 1 do
          for j = 0 to n - 1 do
            m.(i).(j) <- m.(i).(j) +. (w *. r.(i) *. r.(j))
          done;
          m.(i).(n) <- m.(i).(n) +. (w *. r.(i) *. t)
        done;
        fill rows weights targets
    | [], [], [] -> ()
    | _ -> invalid_arg "Linear.least_squares: lengths differ"
  in
  fill rows weights targets;
  let scale = ref 0.0 in
  for i = 0 to n - 1 do
    scale := Float.max !scale (abs_float m.(i).(i))
  done;
  let scale = !scale in
  for c = 0 to n - 1 do
    let pivot = ref c in
    for i = c + 1 to n - 1 do
      if abs_float m.(i).(c) > abs_float m.(!pivot).(c) then pivot := i
    done;
    let row = m.(!pivot) in
    if abs_float row.(c) <= 1e-12 *. scale then
      invalid_arg "Linear.least_squares: the features are linearly dependent";
    m.(!pivot) <- m.(c);
    m.(c) <- row;
    for i = 0 to n - 1 do
      if i <> c then begin
        let f = m.(i).(c) /. row.(c) in
        m.(i) <- Array.mapi (fun j x -> x -. (f *. row.(j))) m.(i)
      end
    done
  done;
  let coef = Array.init n (fun i -> m.(i).(n) /. m.(i).(i)) in
  let residual = ref 0.0 in
  let rec score rows weights targets =
    match (rows, weights, targets) with
    | r :: rows, w :: weights, t :: targets ->
        let y = ref 0.0 in
        Array.iteri (fun i x -> y := !y +. (coef.(i) *. x)) r;
        residual := !residual +. (w *. ((!y -. t) ** 2.0));
        score rows weights targets
    | _ -> ()
  in
  score rows weights targets;
  (!residual, coef)

(** The [x] with [a x = b], by elimination with pivoting. [a] must be square, with as many
    rows as [b] has entries. Raises [Invalid_argument] otherwise, and when the system does
    not fix [x]. *)
let solve (a : float array array) (b : float array) =
  let n = Array.length b in
  if Array.length a <> n || Array.exists (fun row -> Array.length row <> n) a then
    invalid_arg "Linear.solve: the matrix must be square and match the right-hand side";
  let m = Array.mapi (fun i row -> Array.append row [| b.(i) |]) a in
  let scale =
    Array.fold_left
      (fun s row -> Array.fold_left (fun s v -> Float.max s (abs_float v)) s row)
      0.0 a
  in
  for c = 0 to n - 1 do
    let pivot = ref c in
    for i = c + 1 to n - 1 do
      if abs_float m.(i).(c) > abs_float m.(!pivot).(c) then pivot := i
    done;
    let row = m.(!pivot) in
    if abs_float row.(c) <= 1e-12 *. scale then
      invalid_arg "Linear.solve: the equations do not fix the unknowns";
    m.(!pivot) <- m.(c);
    m.(c) <- row;
    for i = 0 to n - 1 do
      if i <> c then begin
        let f = m.(i).(c) /. row.(c) in
        if f <> 0.0 then m.(i) <- Array.mapi (fun j v -> v -. (f *. row.(j))) m.(i)
      end
    done
  done;
  Array.init n (fun i -> m.(i).(n) /. m.(i).(i))

(** The minimiser of a function with one minimum on [lo, hi], by golden-section search. *)
let minimise f ~lo ~hi =
  let g = (sqrt 5.0 -. 1.0) /. 2.0 in
  let lo = ref lo and hi = ref hi in
  for _ = 1 to 80 do
    let m1 = !hi -. (g *. (!hi -. !lo)) and m2 = !lo +. (g *. (!hi -. !lo)) in
    if f m1 < f m2 then hi := m2 else lo := m1
  done;
  (!lo +. !hi) /. 2.0
