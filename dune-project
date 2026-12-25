(lang dune 3.0)

(name deep_schema)

(generate_opam_files true)

(package
 (name deep_schema)
 (synopsis "Small worlds with exact filters, for a study of where a predictive learner's questions come from")
 (depends
  (ocaml
   (>= 5.0))
  dune
  zarith))
