(** Weighted least squares and a line search, in floating point. Used for the best linear
    head over given features. *)

(** Minimise the weighted squared residual of [targets] against linear combinations of the
    [rows]. Returns the residual and the coefficients. *)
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
  for c = 0 to n - 1 do
    let pivot = ref c in
    for i = c + 1 to n - 1 do
      if abs_float m.(i).(c) > abs_float m.(!pivot).(c) then pivot := i
    done;
    let row = m.(!pivot) in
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

(** The minimiser of a function with one minimum on [lo, hi], by golden-section search. *)
let minimise f ~lo ~hi =
  let g = (sqrt 5.0 -. 1.0) /. 2.0 in
  let lo = ref lo and hi = ref hi in
  for _ = 1 to 80 do
    let m1 = !hi -. (g *. (!hi -. !lo)) and m2 = !lo +. (g *. (!hi -. !lo)) in
    if f m1 < f m2 then hi := m2 else lo := m1
  done;
  (!lo +. !hi) /. 2.0
