(** What a run saves: a manifest in JSON, per-block records in CSV, and a summary.

    The writers here exist so that every experiment's records are well formed in the same
    way: a number that does not exist is written as null and not as nan, a setting reads
    back as the float it was, and a string cannot break out of its quotes. *)

(** The shortest decimal that reads back as the same float, so that a recorded setting
    replays the run it came from. *)
let exactly f =
  let rec go digits =
    let text = Printf.sprintf "%.*g" digits f in
    if digits >= 17 || float_of_string text = f then text else go (digits + 1)
  in
  go 1

type json =
  | Null
  | Bool of bool
  | Int of int
  | Float of float  (** written by {!exactly}; null when not finite *)
  | String of string
  | List of json list
  | Object of (string * json) list

let escape s =
  let b = Buffer.create (String.length s + 2) in
  Buffer.add_char b '"';
  String.iter
    (fun c ->
      match c with
      | '"' -> Buffer.add_string b "\\\""
      | '\\' -> Buffer.add_string b "\\\\"
      | '\n' -> Buffer.add_string b "\\n"
      | '\r' -> Buffer.add_string b "\\r"
      | '\t' -> Buffer.add_string b "\\t"
      | c when Char.code c < 0x20 ->
          Buffer.add_string b (Printf.sprintf "\\u%04x" (Char.code c))
      | c -> Buffer.add_char b c)
    s;
  Buffer.add_char b '"';
  Buffer.contents b

(** JSON text, indented by two spaces. An object whose values are all scalars is written
    on one line. *)
let rec to_string ?(indent = 0) json =
  let pad n = String.make n ' ' in
  let scalar = function List _ | Object _ -> false | _ -> true in
  match json with
  | Null -> "null"
  | Bool b -> string_of_bool b
  | Int i -> string_of_int i
  | Float f -> if Float.is_finite f then exactly f else "null"
  | String s -> escape s
  | List [] -> "[]"
  | Object [] -> "{}"
  | List items ->
      let inner = indent + 2 in
      "[\n"
      ^ String.concat ",\n"
          (List.map (fun item -> pad inner ^ to_string ~indent:inner item) items)
      ^ "\n" ^ pad indent ^ "]"
  | Object fields when List.for_all (fun (_, v) -> scalar v) fields && indent > 0 ->
      "{"
      ^ String.concat ", " (List.map (fun (k, v) -> escape k ^ ": " ^ to_string v) fields)
      ^ "}"
  | Object fields ->
      let inner = indent + 2 in
      "{\n"
      ^ String.concat ",\n"
          (List.map
             (fun (k, v) -> pad inner ^ escape k ^ ": " ^ to_string ~indent:inner v)
             fields)
      ^ "\n" ^ pad indent ^ "}"

(** One line of CSV. A field holding a comma, a quote or a line break is quoted. *)
let csv_line fields =
  let field s =
    if String.exists (fun c -> c = ',' || c = '"' || c = '\n' || c = '\r') s then
      "\"" ^ String.concat "\"\"" (String.split_on_char '"' s) ^ "\""
    else s
  in
  String.concat "," (List.map field fields) ^ "\n"

(** A measured value for a CSV cell, to nine significant digits. *)
let measure f = Printf.sprintf "%.9g" f

(** Open the file [name] in [dir] for writing, creating [dir] if it is missing, and close
    it when [f] returns or raises. *)
let with_file ~dir name f =
  if not (Sys.file_exists dir) then Sys.mkdir dir 0o755;
  let oc = open_out (Filename.concat dir name) in
  Fun.protect ~finally:(fun () -> close_out oc) (fun () -> f oc)

(** Write [contents] to the file [name] in [dir]. *)
let write ~dir name contents = with_file ~dir name (fun oc -> output_string oc contents)
