(** Shared by the test executables: print each check and count the failures. *)

let failures = ref []

let report label ok detail =
  Printf.printf "  %s: %s%s\n" label detail (if ok then "ok" else "MISMATCH");
  if not ok then failures := label :: !failures

(** Compare [value] with the documented value for [key]. *)
let check label value key =
  let text, documented, tolerance = Expected.find key in
  let ok = Q.leq (Q.abs (Q.sub value documented)) tolerance in
  report label ok (Printf.sprintf "%.6g   documented %s   " (Q.to_float value) text)

let check_float label value key = check label (Q.of_float value) key

(** Record a yes or no fact the documents state. *)
let require label ok = report label ok ""

(** Exit with status 1 if any check failed. *)
let finish () =
  match !failures with
  | [] -> print_endline "\nall checks passed"
  | failed ->
      Printf.printf "\n%d mismatch(es): %s\n" (List.length failed)
        (String.concat "; " (List.rev failed));
      exit 1
