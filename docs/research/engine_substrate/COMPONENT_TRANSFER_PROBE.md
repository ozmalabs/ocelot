# Component transfer probe — bounded offline acquisition over ordered effects

**Question.** Can an ordered-effects transformation be acquired from a small set
of graph-resident examples and reused on unseen ordered-effects examples using
the existing Rust `AntiUnifyWitness` / `Substitute` Terms?

**Scope.** Bounded offline probe only. One script was added
(`scripts/component_transfer_probe.py`); no runtime, seed, or engine code was
modified. Python is a mechanical fixture/term-JSON builder and exact-match
scorer. The acquisition and transfer steps execute inside the Rust evaluator.

## Fixture and method

Each graph node `EffectExample` carries `{case_id, family, group, source,
target}`, where `source`/`target` are ordered traces of effect components
`[category, operation, target_resource]`. Seen nodes use `group=train:<family>`
and held-out nodes use `group=heldout:<family>`. There are 35 nodes: 20 seen
(4 per family) and 15 held-out (3 per family) across five families.

The script builds one Term tree per held-out case and runs it with
`substrate_rs._NativeSubstrate().evaluate`:

1. `srcs = MapList(NodesWhere(group=train:<family>), Attr(source))`
2. `tgts = MapList(NodesWhere(group=train:<family>), Attr(target))`
3. `gs = IndexAt(AntiUnifyWitness(srcs), 0)` — acquired source template
4. `gt = IndexAt(AntiUnifyWitness(tgts), 0)` — acquired target template
5. `al = AntiUnifyWitness(Vec(gs, unseen_source))`; take `sigmas[1]` — the
   unseen source's witness relative to the acquired source template
6. `pred = Substitute(gt, sigmas[1])` — path-keyed component transfer

All template generalization and substitution are performed by the Rust
`AntiUnifyWitness` and `Substitute` Terms; Python only constructs graph nodes,
builds Term JSON, calls `evaluate`, normalizes tuples to lists, and scores exact
matches against authored fixture targets.

### Families and results (captured run)

| Family | Transformation in fixture | Held-out exact |
|---|---|---:|
| `relabel_category` | `[dom, …, …], [network, …], [dom, …]` → category at slot 1 becomes `network_guarded` | **3/3** |
| `varying_category` | Slot 0 category varies across seen examples (`dom`, `input`, `storage`, `form`); held-out uses unseen categories (`clipboard`, `audio`, `sensor`); slot 1 becomes `network_guarded` | **3/3** |
| `append_audit` | Append fixed `[audit, log, /audit]` at trace end | **3/3** |
| `middle_insert` | Insert `[audit, log, /audit]` after slot 0, shifting later slots | **0/3 — honest null** |
| `reorder_pair` | Swap slots 0 and 1 | **0/3 — honest null** |

Overall: **9/15** held-out exact matches. All held-out operations/resources and
the unseen categories in `varying_category` differ from seen examples.

**Positive evidence is bounded to path-preserving schema transfer.** The
acquired template pair `(gs, gt)` transfers when target changes keep
wildcard paths aligned with the source witness paths (same-position field
changes, fixed suffix append, and unseen leaf values at positions already
wildcarded during acquisition).

**Unsupported cases are preserved as nulls, not patched.** `middle_insert` and
`reorder_pair` fail because `Substitute` is position-path-keyed: inserting in
the middle or reordering moves target wildcard paths relative to source paths,
so `sigma_unseen` either misses them (leaving `WILD`) or substitutes the wrong
source component into a target slot. In `middle_insert`, predictions retain
explicit `["·?·"]` holes at the shifted network slots; in `reorder_pair`,
values are substituted at the wrong paths. A general reordering/insertion
acquisition mechanism would need path correspondence or an explicit permutation,
which this probe does not claim or build.

### Negative controls

| Control | Exact matches |
|---|---:|
| Identity baseline (`prediction = source`) | 0/15 |
| Target-template-only baseline (acquired `gt` without unseen substitution) | 0/15 |
| Scrambled-target acquisition (training targets rotated and each component reversed) | 0/15 |
| Wrong held-out target pairing (prediction matched to next held-out target) | 0/15 |

The controls reject fixed-template memorization, source copy, and accidental
target association as explanations for the 9 successes.

## Environment and reproduction

Captured run used the isolated extension:

- Python 3.12.3, Linux x86_64 glibc 2.39
- `substrate_rs` init: `/tmp/opencode/ozma-bundle-repro/py/substrate_rs/__init__.py`
- Native extension: `/tmp/opencode/ozma-bundle-repro/py/substrate_rs/_native.abi3.so`
- Native SHA-256: `41568a20da72ac202b900a9800fe352c080c2fe89b297f913cc6348bc092afc5`

From the workspace root:

```bash
PYTHONPATH=/tmp/opencode/ozma-bundle-repro/py \
  python3 ocelot/scripts/component_transfer_probe.py
```

or from the Ocelot root:

```bash
PYTHONPATH=/tmp/opencode/ozma-bundle-repro/py \
  python3 scripts/component_transfer_probe.py
```

The script prints one JSON report containing per-case predictions, family
counts, negative-control counts, and native provenance; it writes no other
files.

## Limits

- Synthetic authored fixture only; no claim about natural task prevalence or
  broad generalization.
- Tests one fixed acquisition mechanism over ordered effect lists; not arbitrary
  transformation discovery. Unsupported reordering/middle-insertion families
  are reported as honest nulls rather than assumed to work.
- `ShapeDecode` was not exercised; only `AntiUnifyWitness` and `Substitute` were
  reused.
- Successes hold for transformations whose target wildcard paths stay aligned
  with the seen source template; unseen structural topology, moved paths, or
  new target categories at seen-constant slots are expected to fail.
- No speed or latency claim is made; no runtime or seed changes were made.
