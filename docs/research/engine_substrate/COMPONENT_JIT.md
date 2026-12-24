# Component JIT — existing Rust JIT for JS graph-derived arithmetic

**Question.** Can arithmetic expressions represented in an
`ozagia.js-component/2` syntax graph be executed natively through Ocelot's
existing Rust JIT, without adding a new machine-code emitter, and where is the
safe integration point?

**Scope.** Targeted inspection of `ocelot/runners/dsl/src` plus one bounded
probe binary (`src/bin/component_jit_probe.rs`). No runtime, seed, Python
binding, or JIT emitter code was changed. The probe reuses existing public
APIs: `component_aperture::project`, `jit::compile`, `JittedFn::call_pure`,
`jit::CompiledWhere::try_compile`, and `term::evaluate` (as the reference
interpreter).

## Existing JIT substrate (evidence)

- `jit.rs:1-30` documents the available kernel: i64-only Term compilation with
  SysV-64 calling convention (up to 5 i64 var arguments), `Lit(Int/Bool/Str/Node)`,
  `Var`, `Plus` (binary), `Minus`, `Times` (binary), `Neg`, `Abs`, comparisons,
  boolean ops, `IfThenElse`, and graph access `TypeOf`, `Attr`, fused
  `Count(Neighbours)`.
- Public standalone entry point: `jit::compile(&TermArena, TermIdx,
  &FxHashMap<Sym,u32>) -> Option<JittedFn>` at `jit.rs:199`; call via
  `JittedFn::call_pure` (`jit.rs:134`) or `call_with_ctx` with a `JitCtx`
  (`jit.rs:144-146`).
- Compile bounds: `MAX_DEPTH = 32`, `MAX_NODES = 256` (`jit.rs:618-619`), and
  at most 5 variables.
- Production integration today is the rule where-clause fast path:
  `Substrate::add_rule` calls `CompiledWhere::try_compile` (`substrate.rs:4250`,
  `jit.rs:89`), and `rewrite.rs:2121` calls the compiled predicate for each
  binding, falling back to `term::evaluate` otherwise. The L2
  `CodeCache`/`AdaptiveDispatcher` composition is tested in
  `l2_jit_integration.rs`; `JittedFn` implements `code_cache::CodeSize`
  (`jit.rs:180`) and `l2_adaptive.rs:383,398` exposes cached install/get.
- Platform gate: the real `jit` module is only compiled for
  `x86_64` + Linux (`lib.rs:290-291`); the non-x86 fallback stub
  (`lib.rs:293-308`) has no `compile`/`call_pure`.

## Bounded working probe

`src/bin/component_jit_probe.rs` accepts stdin JSON (≤ 2 MiB):

```json
{"graph": <ozagia.js-component/2 graph>,
 "root": <optional node id>,
 "args": {"base": 4, "rate": 5},
 "ranges": {"base": [0, 10], "rate": [-5, 5]}}
```

`ranges` is optional. When supplied, it must give an inclusive `[lo, hi]`
interval for every expression variable (no missing/unknown variables, integer
bounds with `lo <= hi`). The probe runs checked Rust interval propagation over
the translated Term arithmetic (`+`, `-`, `*`, unary `-`, literals, variables),
requiring every declared input, literal, and intermediate interval bound to
stay inside the JS safe integer range `[-(2^53-1), 2^53-1]`
(`[-9007199254740991, 9007199254740991]`). Declared args must also lie inside
their ranges. Unsafe intervals—including bound arithmetic overflow and
out-of-safe-range bounds/args—are refused before standalone `jit::compile` is
called; successful reports include a `range_verification` object with the
verified variable intervals and root interval. Without `ranges`, the existing
standalone compile path is unchanged, and production `CompiledWhere` is never
loosened.

It validates the graph with `component_aperture::project(graph, false)`, then
translates one integer arithmetic subtree into a substrate `TermArena` term:

| JS component-graph node | Term |
|---|---|
| `binary_expression` `+` | `Plus([l, r])` |
| `binary_expression` `-` | `Minus { a: l, b: r }` |
| `binary_expression` `*` | `Times([l, r])` |
| `unary_expression` `-` / `+` | `Neg { arg }` / operand |
| `parenthesized_expression` | inner expression |
| `number` with an i64 token | `Lit(Int)` |
| `identifier` | `Var` (name from `attrs.token`, else `slot:<symbol>`); up to 5 vars |

When `root` is omitted, the probe requires exactly one maximal arithmetic
expression root. It compiles the term with `jit::compile`, runs it with
`JittedFn::call_pure`, independently evaluates the same term with
`term::evaluate`, requires equal results, and also reports whether
`CompiledWhere::try_compile` accepts the same term (diagnostic only). Any
unsupported node/operator/literal, graph validation failure, unknown/missing
arg, or mismatch exits non-zero with a specific message.

Captured run against the isolated build
(`/tmp/opencode/ozma-bundle-repro/target/debug/component_jit_probe`, built with
`--no-default-features` from `/tmp/opencode/ozma-bundle-repro/src-tree`):

| Expression in JS graph | JIT result | Interpreter | `code_bytes` | `rule_where_jit_accepted` |
|---|---:|---:|---:|---|
| `(base + 2) * (3 - rate)`, `base=4, rate=5` | `-12` | `-12` | 123 | **false** |
| `-(2 * 3)` | `-6` | `-6` | 78 | **true** (constant) |
| `(2 + 3) * 4` | `20` | `20` | 99 | **true** (constant) |

The working example produced the expected Term
`Times(Plus(Var(base), Lit(2)), Minus(Lit(3), Var(rate)))` (7 term nodes,
arity 2, `needs_ctx=false`) and exact JIT/interpreter agreement. Rejections
verified by the same probe:

- `2.5` → `unsupported non-i64 number literal "2.5"`;
- `/` → `unsupported binary operator "/"`;
- 6 distinct identifiers → `expression exceeds JIT variable budget (5)`.

## Findings and concrete blockers

1. **Standalone native execution works for the admitted i64 arithmetic subset.**
   No new emitter is needed. The probe is a real compile-and-call path using
   only public Rust APIs; it works for `+`, `-`, `*`, unary `-`, parentheses,
   integer literals, and up to five integer inputs.
2. **The production where-clause integration rejects this general case.**
   `CompiledWhere::try_compile` calls `known_overflow` (`jit.rs:101`), which
   returns `true` for any arithmetic node that is not a compile-time integer
   constant (`jit.rs:350-360`). Hence every arithmetic expression over
   variables (and graph-derived `Attr`/`Count` values) is declined by the rule
   where JIT and runs in the interpreter. The probe confirms this:
   `rule_where_jit_accepted` is `false` for the variable expression and `true`
   only for constant expressions. Additionally, `try_compile` rejects every
   subtree containing `Attr` (`jit.rs:105`, `559-567`), and where clauses are
   predicates (0/1 truthiness), not value-producing arithmetic.
3. **JS numeric domain does not match the JIT domain.** JS numbers are
   IEEE-754 doubles; the JIT is untagged i64 and `emit_lit` accepts only
   `Int/Bool/Str/Node`, not `Float`. JS `/`, `%`, `**`, bitwise operators, and
   floating-point literals are not in the JIT emitter and would need explicit
   admission/rejection or remain interpreted. The probe intentionally admits
   only exact i64 literals and the three emitted arithmetic operators; any
   broader claim would overstate coverage.
4. **No production JS-graph → Term adapter exists in `src`.** The existing
   `component_*` Rust modules consume the same `ozagia.js-component/2` graph
   for diagnostics/planning; none translates arithmetic AST nodes to `Term`
   or invokes the JIT. The probe implements only a bounded translation for
   evidence, not a runtime path.
5. **Graph-derived operand values require the context path.** For values held
   on a `TypedGraph`, standalone `jit::compile` supports `Attr`, `TypeOf`, and
   fused `Count(Neighbours)` through `JitCtx` (`jit.rs:505-565`, `719-769`;
   tests `922-969`, `1296-1400`), and arithmetic over them compiles via
   `jit::compile` — but as noted the where-clause path declines both
   non-constant arithmetic and `Attr`.

## Safe integration point

- Keep JS component-graph parsing/validation in the graph layer (the probe's
  use of `component_aperture::project` is a safe bounded validator).
- Translate only an explicitly admitted integer arithmetic AST subset to
  existing `TermNode` variants; reject floats, `/`, `%`, `**`, bitwise ops,
  and expressions exceeding the JIT's 5-var / 32-depth / 256-node bounds.
- Execute via `jit::compile` + `call_pure` for argument-passed values, or
  `JitCtx::from_graph` + `call_with_ctx` when operands live in a `TypedGraph`
  (with the graph immutable for the call duration).
- If caching is needed, reuse `CodeCache`/`AdaptiveDispatcher` (`JittedFn`
  already implements `CodeSize`), keyed by expression identity and invalidated
  on graph/Γ epoch changes.
- Do not relax `known_overflow` or `subtree_has_attr` to force JS arithmetic
  into rule where clauses: those checks preserve interpreter semantics for
  overflow, floats, and dynamic attr coercion. A future rule integration for
  non-constant arithmetic would need an explicit checked/typed contract and
  fallback, which is separate work.

## Reproduction

From the workspace root (isolated build):

```bash
cp ocelot/runners/dsl/src/bin/component_jit_probe.rs \
  /tmp/opencode/ozma-bundle-repro/src-tree/src/bin/component_jit_probe.rs
CARGO_TARGET_DIR=/tmp/opencode/ozma-bundle-repro/target \
  cargo build --manifest-path /tmp/opencode/ozma-bundle-repro/src-tree/Cargo.toml \
  --bin component_jit_probe --offline --no-default-features
```

Then pipe a graph/root/args request as shown above into
`/tmp/opencode/ozma-bundle-repro/target/debug/component_jit_probe`; the output
is a single JSON report with `term`, `variables`, `args`, `jit` results, and
`rule_where_jit_accepted`. The graph must be a valid
`ozagia.js-component/2` syntax graph (root `program` with `schema` and
`extractor`, ordered syntax edges with matching `attrs.ordered`/edge
`attrs.ordinal`, and leaf tokens), as enforced by
`component_aperture::project`.

### Range-gated verification tests

`component_jit_probe.rs` includes unit tests for checked interval propagation
(`+`, `-`, `*`, `-x`, literals), rejection of unsafe intermediates and
bound overflow, and complete/safe range parsing:

```bash
CARGO_TARGET_DIR=/tmp/opencode/ozma-bundle-repro/target \
  cargo test --manifest-path /tmp/opencode/ozma-bundle-repro/src-tree/Cargo.toml \
  --bin component_jit_probe --offline --no-default-features
```

## Limits

- Synthetic minimal JS graph fixtures only; no claim about extractor coverage
  of all JavaScript syntax or real component graphs.
- Probes the existing JIT's public standalone and where-clause compile surfaces
  only; does not measure speed, cache hit rates, or multi-thread behavior.
- No floating-point, division, modulo, exponentiation, bitwise, or full JS
  coercion semantics are supported or claimed.
