(** The documented values and higher-precision pins from reference/expected.txt, which the
    Python reference scripts read too. *)

let path = "../reference/expected.txt"

let table =
  lazy
    (let table = Hashtbl.create 64 in
     let ic = open_in path in
     (try
        while true do
          let line = input_line ic in
          let line =
            match String.index_opt line '#' with
            | Some i -> String.sub line 0 i
            | None -> line
          in
          match String.index_opt line '=' with
          | Some i ->
              let key = String.trim (String.sub line 0 i) in
              let value =
                String.trim (String.sub line (i + 1) (String.length line - i - 1))
              in
              Hashtbl.replace table key value
          | None -> ()
        done
      with End_of_file -> close_in ic);
     table)

let exact_tolerance = Q.of_string "1/1000000000000"

(** The text of the reference value, the value, and the difference its notation allows: an
    integer or a fraction is exact, a decimal is good to half a unit in its last printed
    place. *)
let find ?(pinned = false) key =
  let text =
    match Hashtbl.find_opt (Lazy.force table) key with
    | Some text -> text
    | None -> failwith (Printf.sprintf "%s has no entry for %s" path key)
  in
  match String.index_opt text '.' with
  | None -> (text, Q.of_string text, exact_tolerance)
  | Some i ->
      let places = String.length text - i - 1 in
      let digits = String.sub text 0 i ^ String.sub text (i + 1) places in
      let scale = Z.pow (Z.of_int 10) places in
      let value = Q.make (Z.of_string digits) scale in
      let half_unit = Q.make Z.one (Z.mul (Z.of_int 2) scale) in
      (text, value, if pinned then half_unit else Q.add exact_tolerance half_unit)
