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

The profile also accepts minimum bounds, `alternative_for` candidates,
`conflicts_with` declarations and `assumes`/`supported_by` dependencies.
`native_graph` is the substrate persistence representation including ordered
premise edges on OzmaFinding nodes. `domains.ozma_reasoning.restore` loads
trusted snapshots. `analogies(left, right)` compares up to 64 findings per
assessment using the shape vocabulary and analogy search seeds in an isolated
graph. Its results are hypotheses; the graph snapshot omits process state,
compiled caches and the runtime grammar. Never run rules from untrusted graphs.
