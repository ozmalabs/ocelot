# Ozma reasoning profile v1

Ocelot owns inference. OzmaDS supplies typed facts and revision identities,
OzmaDelta records evidence and changes, OzmaFS supplies projections, and
Ozagia selects actions. Python adapters translate requests and read results.

Build with `cargo build --locked --release --target wasm32-unknown-unknown`
from this directory. Run `cargo test --locked` for the host test. The ABI is
one request per fresh instance: `reserve(length)`, write JSON bytes to that
offset, call `run()`, read `output_len()` bytes from the returned offset.
The host must limit memory, instructions and input bytes. The linked graph
runtime uses entropy for table seeding; ordering is deterministic.

`org.ozma.reasoning.request/1` contains nodes with string id, kind and revision,
triples [subject, predicate, object], focus IDs and depth. At most 512 nodes,
2048 edges, 32 roots and six hops. Directed typed dependency propagation reports
one shortest witness for potential impacts and evidence to recheck. Explicit
`constrained_by` comparisons require an integer value, an integer maximum and
identical nonempty unit labels. Missing or incompatible units yield unknown.
No text parsing, inference of units, unrestricted logical entailment, or
permission to act is implied. This bounded profile uses the Rust TypedGraph;
the separate seeded analogy engine retains its own runtime and semantics.
