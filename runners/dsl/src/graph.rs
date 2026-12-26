//! Typed graph G — paper Axioms 1 + 3.
//!
//! Memory layout (the "custom efficient" part of the project brief):
//!
//! * Nodes live in a paged `CowPagedVec<Option<NodeData>>` slab with a freelist —
//!   O(1) deref by `NodeID`, no per-node allocation, deletes leave a
//!   tombstone (Option::None) so existing NodeID handles stay valid until
//!   their slot is recycled by the freelist.
//! * Edges live in a parallel paged `CowPagedVec<Option<EdgeData>>` slab + freelist.
//! * Adjacency lives in `SmallVec`, not `HashSet`. Typical out-degrees in
//!   the substrate's actual workloads are 1–8 (Conway cells, chess
//!   squares, Doom percepts), so an inline SmallVec dominates a hash
//!   set both on memory (a HashSet of 4 entries is ~150 bytes; a
//!   SmallVec<[EdgeIdx; 4]> is 36 bytes) and on iteration speed
//!   (linear scan of contiguous u32s beats pointer-chasing).
//! * The `(node, edge_type)` index uses a finer SmallVec (cap 4) since
//!   per-edge-type degrees are usually even smaller. High-degree buckets
//!   acquire a target lookup map once scans become more expensive than
//!   the extra index memory.
//!
//! Snapshot iterators: the Python version `tuple()`-copies the key set
//! at iter start so concurrent mutation doesn't blow up the iterator.
//! Here we just clone the SmallVec (cheap: usually inline). New edges
//! appear on the *next* iteration call, matching Python semantics.

use crate::cow_paged_vec::CowPagedVec;
use crate::cow_sharded_map::{CowShardKey, CowShardedMap};
use crate::sym::Sym;
use crate::value::Value;
use roaring::RoaringBitmap;
use rustc_hash::{FxHashMap, FxHashSet};
use smallvec::SmallVec;

/// Keep the compact linear lookup for ordinary low-degree adjacency
/// buckets; switch to a target hash map for buckets whose scans would be
/// costly. This threshold is intentionally a small constant and is
/// measured by the high-fanout construction probe.
const OUT_BY_TYPE_HASH_THRESHOLD: usize = 16;

/// Dense node index. 4 bytes — fits next to `Sym` in EdgeKey without
/// growing the struct, and 4G nodes is plenty for any plausible
/// substrate workload.
#[derive(Copy, Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct NodeID(pub u32);

impl NodeID {
    #[inline]
    pub fn value(self) -> u32 {
        self.0
    }
}

impl CowShardKey for (NodeID, Sym) {
    #[inline]
    fn cow_shard(&self) -> usize {
        (self.0 .0 as usize).wrapping_mul(0x9E37_79B1) ^ self.1 .0 as usize
    }
}

impl CowShardKey for (Sym, Sym) {
    #[inline]
    fn cow_shard(&self) -> usize {
        (self.0 .0 as usize).wrapping_mul(0x9E37_79B1) ^ self.1 .0 as usize
    }
}

impl CowShardKey for Value {
    #[inline]
    fn cow_shard(&self) -> usize {
        use std::hash::{Hash, Hasher};
        let mut hasher = rustc_hash::FxHasher::default();
        self.hash(&mut hasher);
        hasher.finish() as usize
    }
}

/// Dense edge index — same shape and rationale as NodeID. Used as the
/// SmallVec payload for adjacency lists; resolving to the actual
/// EdgeKey / EdgeData goes through `TypedGraph::_edges[idx]`.
#[derive(Copy, Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct EdgeIdx(pub u32);

/// Undo record for one temporary search assignment. Visible caller-owned
/// edges are left untouched; hidden edges retain their slot and attributes.
#[derive(Debug)]
pub enum TemporaryEdgeUndo {
    Existing,
    Revealed { key: EdgeKey, attrs: Attrs },
    Inserted(EdgeIdx),
}

/// (src, edge_type, tgt) triple — the structural key of an edge.
/// `Sym` for edge_type so look-ups are u32 compares on the hot path.
#[derive(Copy, Clone, Debug, PartialEq, Eq, Hash)]
pub struct EdgeKey {
    pub src: NodeID,
    pub edge_type: Sym,
    pub tgt: NodeID,
}

const NO_TYPE_POSITION: u32 = u32::MAX;

/// Order-preserving typed-node population with O(1) removal. Vacant ordered
/// slots are compacted only after at least 64 tombstones occupy half the
/// vector, bounding scan overhead while amortizing compaction work.
#[derive(Clone)]
struct TypeNodeIndex {
    ordered: CowPagedVec<Option<NodeID>>,
    live_len: usize,
    tombstones: usize,
}

impl Default for TypeNodeIndex {
    fn default() -> Self {
        Self { ordered: CowPagedVec::new(), live_len: 0, tombstones: 0 }
    }
}

impl TypeNodeIndex {
    fn insert(&mut self, node: NodeID) -> u32 {
        let pos = self.ordered.len() as u32;
        self.ordered.push(Some(node));
        self.live_len += 1;
        pos
    }

    fn remove(&mut self, pos: u32, node: NodeID) -> Option<Vec<(NodeID, u32)>> {
        let slot = self.ordered.get_mut(pos as usize)?;
        if slot.take()? != node { return None; }
        self.live_len -= 1;
        self.tombstones += 1;
        if self.tombstones < 64 || self.tombstones * 2 < self.ordered.len() {
            return None;
        }
        let live: Vec<NodeID> = self.ordered.iter().filter_map(|slot| *slot).collect();
        let mut compacted = CowPagedVec::new();
        let mut positions = Vec::with_capacity(live.len());
        for (pos, node) in live.into_iter().enumerate() {
            compacted.push(Some(node));
            positions.push((node, pos as u32));
        }
        self.ordered = compacted;
        self.tombstones = 0;
        Some(positions)
    }

    fn nodes(&self) -> Vec<NodeID> {
        self.ordered.iter().filter_map(|slot| *slot).collect()
    }

    fn deep_copy(&self) -> Self {
        Self { ordered: self.ordered.deep_copy(), live_len: self.live_len, tombstones: self.tombstones }
    }
}

/// Opt-in set of graph locations touched through TypedGraph mutation APIs.
/// It intentionally over-approximates no-op mutable accesses, while keeping
/// node and edge identities deduplicated during one observed operation.
#[derive(Clone, Debug, Default)]
pub struct GraphMutationLog {
    pub changed_nodes: FxHashSet<NodeID>,
    pub changed_edges: FxHashSet<EdgeKey>,
    /// Type observed before the first mutation access in this log. Retained
    /// across deletion/retyping so callers can route nodes that no longer
    /// have a live graph record (for example a deleted Microtheory root).
    pub node_types: FxHashMap<NodeID, Sym>,
    /// Optional first-seen semantic state for exact thoughtexperiment deltas.
    /// `None` means the ordinary notification-only logger is active.
    pub before_nodes: Option<FxHashMap<NodeID, Option<NodeData>>>,
    pub before_edges: Option<FxHashMap<EdgeKey, Option<Attrs>>>,
    /// State at the injection/collapse boundary and first writes after it.
    pub phase_before_nodes: Option<FxHashMap<NodeID, Option<NodeData>>>,
    pub phase_before_edges: Option<FxHashMap<EdgeKey, Option<Attrs>>>,
    phase_active: bool,
    /// Enabled only by the explicit rule-delta observer. Records per-rule
    /// mutation targets without adding work to ordinary graph execution.
    rule_attribution_enabled: bool,
    /// Adds intermediate effect-boundary value snapshots to rule events.
    /// Kept separate because copying these values can be materially costly.
    rule_effect_attribution_enabled: bool,
    /// Retains only effect-index to graph-location attribution, without values.
    rule_effect_target_attribution_enabled: bool,
    /// Opt-in provenance from a queued ApplyRulePatch node to its source effect.
    deferred_rule_patch_effect_origins: FxHashMap<NodeID, Vec<(Sym, u32)>>,
    deferred_rule_patch_effect_origin_objects: usize,
    /// Opt-in enqueue-effect identity keyed by stable position in the pending
    /// rule-edit batch; the queue is drained in this same order.
    deferred_rule_edit_effect_origins: FxHashMap<usize, (Sym, u32)>,
    current_rule: Option<Sym>,
    current_rule_origins: Vec<Sym>,
    current_rule_deferred: bool,
    current_rule_deferred_effect_origins: Vec<(Sym, u32)>,
    current_rule_deferred_rule_changes: Vec<RuleClauseMutationSnapshot>,
    current_rule_nodes: FxHashSet<NodeID>,
    current_rule_edges: FxHashSet<EdgeKey>,
    current_rule_before_nodes: FxHashMap<NodeID, Option<NodeData>>,
    current_rule_before_edges: FxHashMap<EdgeKey, Option<Attrs>>,
    current_rule_snapshot_bytes: usize,
    current_rule_values_truncated: bool,
    current_rule_effect_index: Option<u32>,
    current_rule_effect_before_nodes: FxHashMap<NodeID, Option<NodeData>>,
    current_rule_effect_before_edges: FxHashMap<EdgeKey, Option<Attrs>>,
    current_rule_effect_node_targets: FxHashSet<NodeID>,
    current_rule_effect_edge_targets: FxHashSet<EdgeKey>,
    current_rule_effect_target_event_objects: usize,
    current_rule_effect_snapshot_bytes: usize,
    current_rule_effect_total_bytes: usize,
    current_rule_effect_total_objects: usize,
    current_rule_effect_values_truncated: bool,
    current_rule_effect_touched: bool,
    current_rule_effect_snapshots: Vec<RuleEffectWriteSnapshot>,
    pub rule_write_events: Vec<RuleWriteEvent>,
    pub rule_write_events_dropped: usize,
    pub rule_write_snapshots_truncated: usize,
    pub rule_write_snapshot_bytes: usize,
    pub rule_write_snapshot_objects: usize,
    pub rule_write_effect_snapshot_bytes: usize,
    pub rule_write_effect_snapshot_objects: usize,
    pub rule_write_effect_snapshots_truncated: usize,
}

/// Conservative mutation targets observed during one rule invocation. These
/// are write attempts, so an API that exposes mutable state may report a
/// target whose final fact is unchanged.
#[derive(Clone, Debug)]
pub struct RuleWriteEvent {
    pub rule_name: Sym,
    /// All producer rules when a deduplicated deferred operation had more
    /// than one producer. `rule_name` is the first for legacy consumers.
    pub origin_rules: Vec<Sym>,
    pub deferred: bool,
    /// Source rule/effect pairs for queued work drained into this event.
    /// More than one pair means the deferred write has convergent causes.
    pub deferred_effect_origins: Vec<(Sym, u32)>,
    /// Non-graph rule-table mutations performed during a deferred clause edit.
    pub deferred_rule_changes: Vec<RuleClauseMutationSnapshot>,
    pub progressed: bool,
    pub node_ids: Vec<NodeID>,
    pub edges: Vec<EdgeKey>,
    pub node_values: Vec<RuleNodeValueSnapshot>,
    pub edge_values: Vec<RuleEdgeValueSnapshot>,
    pub effect_snapshots: Vec<RuleEffectWriteSnapshot>,
    pub values_truncated: bool,
}

#[derive(Clone, Debug)]
pub struct RuleClauseMutationSnapshot {
    pub target_rule_uid: u64,
    pub field: Sym,
    pub previous_revision: u64,
    pub revision: u64,
    pub previous_content_hash: u64,
    pub content_hash: u64,
    pub committed: bool,
    pub error_code: Option<String>,
}

#[derive(Clone, Debug)]
pub struct RuleEffectWriteSnapshot {
    pub effect_index: u32,
    pub node_ids: Vec<NodeID>,
    pub edges: Vec<EdgeKey>,
    pub node_values: Vec<RuleNodeValueSnapshot>,
    pub edge_values: Vec<RuleEdgeValueSnapshot>,
    pub values_truncated: bool,
}

#[derive(Clone, Debug)]
pub struct RuleNodeValueSnapshot {
    pub node_id: NodeID,
    pub before: Option<NodeData>,
    pub after: Option<NodeData>,
}

#[derive(Clone, Debug)]
pub struct RuleEdgeValueSnapshot {
    pub edge: EdgeKey,
    pub before: Option<Attrs>,
    pub after: Option<Attrs>,
}

const MAX_RULE_WRITE_EVENTS: usize = 100_000;
const MAX_RULE_EVENT_SNAPSHOT_BYTES: usize = 64 * 1024;
const MAX_RULE_SNAPSHOT_BYTES: usize = 4 * 1024 * 1024;
const MAX_RULE_EVENT_SNAPSHOT_OBJECTS: usize = 512;
const MAX_RULE_SNAPSHOT_OBJECTS: usize = 16_384;
const MAX_RULE_EFFECT_EVENT_SNAPSHOT_BYTES: usize = 64 * 1024;
const MAX_RULE_EFFECT_SNAPSHOT_BYTES: usize = 4 * 1024 * 1024;
const MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS: usize = 512;
const MAX_RULE_EFFECT_SNAPSHOT_OBJECTS: usize = 16_384;

/// Bounded, allocation-free estimate of the value payload reachable from a
/// snapshot. Arc-backed collection contents are traversed because retaining
/// a shallow Arc clone can keep a large payload alive. This is a structural
/// payload budget, not an encoded JSON size or complete RSS bound.
#[inline]
fn add_bounded_payload_bytes(used: &mut usize, additional: usize, limit: usize) -> Option<()> {
    *used = used.checked_add(additional)?;
    (*used <= limit).then_some(())
}

fn bounded_value_payload_bytes(value: &Value, depth: usize, limit: usize) -> Option<usize> {
    if depth > 128 { return None; }
    let mut used = 0usize;
    match value {
        Value::Tuple(items) | Value::List(items) => {
            add_bounded_payload_bytes(&mut used, items.len().checked_mul(std::mem::size_of::<Value>())?, limit)?;
            for child in items.iter() {
                let child_bytes = bounded_value_payload_bytes(child, depth + 1, limit.saturating_sub(used))?;
                add_bounded_payload_bytes(&mut used, child_bytes, limit)?;
            }
        }
        Value::Set(items) | Value::FrozenSet(items) => {
            add_bounded_payload_bytes(&mut used, items.len().checked_mul(std::mem::size_of::<Value>())?, limit)?;
            for child in items.iter() {
                let child_bytes = bounded_value_payload_bytes(child, depth + 1, limit.saturating_sub(used))?;
                add_bounded_payload_bytes(&mut used, child_bytes, limit)?;
            }
        }
        Value::Dict(items) => {
            add_bounded_payload_bytes(&mut used, items.len().checked_mul(std::mem::size_of::<(Value, Value)>())?, limit)?;
            for (key, val) in items.iter() {
                let key_bytes = bounded_value_payload_bytes(key, depth + 1, limit.saturating_sub(used))?;
                add_bounded_payload_bytes(&mut used, key_bytes, limit)?;
                let val_bytes = bounded_value_payload_bytes(val, depth + 1, limit.saturating_sub(used))?;
                add_bounded_payload_bytes(&mut used, val_bytes, limit)?;
            }
        }
        Value::Surface(_, bytes) => add_bounded_payload_bytes(&mut used, bytes.len(), limit)?,
        _ => {}
    }
    Some(used)
}

fn attrs_snapshot_payload_bytes(attrs: Option<&Attrs>, limit: usize) -> Option<usize> {
    let Some(attrs) = attrs else { return Some(0); };
    let mut used = attrs.len().checked_mul(std::mem::size_of::<(Sym, Value)>())?;
    if used > limit { return None; }
    for (_, value) in attrs.iter() {
        let child = bounded_value_payload_bytes(value, 0, limit.saturating_sub(used))?;
        used = used.checked_add(child)?;
        if used > limit { return None; }
    }
    Some(used)
}

fn node_snapshot_payload_bytes(node: Option<&NodeData>, limit: usize) -> Option<usize> {
    attrs_snapshot_payload_bytes(node.map(|node| &node.attrs), limit)
}

/// Branch-local edge aperture used by thoughtexperiments. The base graph and
/// its indexes stay intact; reads route through these sparse, frame-local
/// indexes. New branch edges are inserted into the scope indexes as they are
/// created, matching the semantics of physically pruning the base edges once.
#[derive(Clone, Debug, Default)]
struct EdgeReadScope {
    nodes: FxHashSet<NodeID>,
    visible_edge_set: FxHashSet<EdgeIdx>,
    visible_edges: Vec<EdgeIdx>,
    out: FxHashMap<NodeID, SmallVec<[EdgeIdx; 4]>>,
    in_: FxHashMap<NodeID, SmallVec<[EdgeIdx; 4]>>,
    out_by_type: FxHashMap<(NodeID, Sym), SmallVec<[EdgeIdx; 4]>>,
    in_by_type: FxHashMap<(NodeID, Sym), SmallVec<[EdgeIdx; 4]>>,
    edges_by_type: FxHashMap<Sym, Vec<EdgeIdx>>,
}

impl EdgeReadScope {
    fn insert(&mut self, idx: EdgeIdx, edge: EdgeKey) {
        if !self.visible_edge_set.insert(idx) {
            return;
        }
        // Persistence iteration follows the edge slab order. Query indexes
        // retain adjacency insertion order independently.
        let at = self.visible_edges.binary_search(&idx).unwrap_or_else(|i| i);
        self.visible_edges.insert(at, idx);
        self.out.entry(edge.src).or_default().push(idx);
        self.in_.entry(edge.tgt).or_default().push(idx);
        self.out_by_type
            .entry((edge.src, edge.edge_type))
            .or_default()
            .push(idx);
        self.in_by_type
            .entry((edge.tgt, edge.edge_type))
            .or_default()
            .push(idx);
        self.edges_by_type
            .entry(edge.edge_type)
            .or_default()
            .push(idx);
    }

    fn remove(&mut self, idx: EdgeIdx, edge: EdgeKey) {
        if !self.visible_edge_set.remove(&idx) {
            return;
        }
        self.visible_edges.retain(|item| *item != idx);
        for bucket in [
            self.out.get_mut(&edge.src),
            self.in_.get_mut(&edge.tgt),
            self.out_by_type.get_mut(&(edge.src, edge.edge_type)),
            self.in_by_type.get_mut(&(edge.tgt, edge.edge_type)),
        ] {
            if let Some(bucket) = bucket {
                bucket.retain(|item| *item != idx);
            }
        }
        if let Some(bucket) = self.edges_by_type.get_mut(&edge.edge_type) {
            bucket.retain(|item| *item != idx);
        }
    }
}

/// Attribute store — `Vec`-backed, linear-scan lookup. Replaces the
/// per-node/per-edge `FxHashMap<Sym, Value>` that was eating ~32 bytes
/// header per slot regardless of attr count. For the substrate's typical
/// attr counts (0-5 per node, 0-1 per edge), a linear scan over u32
/// `Sym` comparisons beats the hashmap probe + key hash. Memory: empty
/// Attrs = 24 bytes (lazy heap allocation); populated = 24 + 32*N.
#[derive(Clone, Debug, Default)]
pub struct Attrs(pub Vec<(Sym, Value)>);

impl Attrs {
    #[inline]
    pub fn new() -> Self {
        Self(Vec::new())
    }
    #[inline]
    pub fn with_capacity(c: usize) -> Self {
        Self(Vec::with_capacity(c))
    }
    #[inline]
    pub fn len(&self) -> usize {
        self.0.len()
    }
    #[inline]
    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }
    pub fn get(&self, key: &Sym) -> Option<&Value> {
        self.0.iter().find(|(k, _)| k == key).map(|(_, v)| v)
    }
    pub fn contains_key(&self, key: &Sym) -> bool {
        self.0.iter().any(|(k, _)| k == key)
    }
    pub fn insert(&mut self, key: Sym, value: Value) -> Option<Value> {
        if let Some(pos) = self.0.iter().position(|(k, _)| *k == key) {
            Some(std::mem::replace(&mut self.0[pos].1, value))
        } else {
            self.0.push((key, value));
            None
        }
    }
    pub fn remove(&mut self, key: &Sym) -> Option<Value> {
        if let Some(pos) = self.0.iter().position(|(k, _)| k == key) {
            Some(self.0.swap_remove(pos).1)
        } else {
            None
        }
    }
    pub fn values(&self) -> impl Iterator<Item = &Value> {
        self.0.iter().map(|(_, v)| v)
    }
    pub fn iter(&self) -> impl Iterator<Item = (&Sym, &Value)> {
        self.0.iter().map(|(k, v)| (k, v))
    }
}

impl From<FxHashMap<Sym, Value>> for Attrs {
    fn from(map: FxHashMap<Sym, Value>) -> Self {
        let mut v = Vec::with_capacity(map.len());
        v.extend(map.into_iter());
        Self(v)
    }
}

impl<'a> IntoIterator for &'a Attrs {
    type Item = (&'a Sym, &'a Value);
    type IntoIter = std::iter::Map<
        std::slice::Iter<'a, (Sym, Value)>,
        fn(&'a (Sym, Value)) -> (&'a Sym, &'a Value),
    >;
    fn into_iter(self) -> Self::IntoIter {
        fn pair<'b>(p: &'b (Sym, Value)) -> (&'b Sym, &'b Value) {
            (&p.0, &p.1)
        }
        self.0.iter().map(pair)
    }
}

/// Per-node payload — type + Attrs.
#[derive(Clone, Debug)]
pub struct NodeData {
    pub type_: Sym,
    pub attrs: Attrs,
}

/// Per-edge payload — src + edge_type + tgt, no inline attrs.
///
/// Edges with attributes are RARE in the substrate's typical workloads:
/// Conway / chess / Doom graphs have zero, audio pipelines have a few
/// per-stage. So storing attrs INLINE in every EdgeData (even an empty
/// 24-byte Vec header) was wasted bytes on the dominant case. Edge attrs
/// now live in `TypedGraph::edge_attrs`, a sparse `FxHashMap<EdgeIdx,
/// Attrs>` — only populated entries cost memory. For 4M Conway edges
/// with zero attrs, that's a 24-bytes-per-edge saving (96 MiB). For
/// audio edges with attrs, the cost is a hashmap entry (~48 bytes total)
/// vs the old inline Vec header (24 bytes) + heap — net wash.
#[derive(Clone, Debug)]
pub struct EdgeData {
    pub src: NodeID,
    pub edge_type: Sym,
    pub tgt: NodeID,
}

impl EdgeData {
    /// Recover the `EdgeKey` for callers that want the structural triple.
    /// Cheap — just packs three fields.
    #[inline]
    pub fn key(&self) -> EdgeKey {
        EdgeKey {
            src: self.src,
            edge_type: self.edge_type,
            tgt: self.tgt,
        }
    }
}

/// Lookup-table view of an edge's attrs that callers can use anywhere
/// the old `edge.attrs` field worked. Returns `&Attrs` (possibly empty
/// — a static reference to a never-populated Attrs so the .get / .iter
/// path is uniform whether the edge has attrs or not).
fn empty_attrs_ref() -> &'static Attrs {
    use std::sync::OnceLock;
    static EMPTY: OnceLock<Attrs> = OnceLock::new();
    EMPTY.get_or_init(Attrs::new)
}

/// The typed graph itself. All mutation goes through `_insert_node` /
/// `_insert_edge` / `_delete_*`; public mutation flows through
/// `Substrate` (Π) so the admissibility check fires.
#[derive(Clone)]
pub struct TypedGraph {
    /// Monotonic content revision. Every mutable graph access or successful
    /// structural mutation advances this counter, allowing pure native
    /// analyses to validate memoized results in O(1). The counter is
    /// deliberately conservative: a mutation outside an analysis' read set
    /// may cause a miss, but no mutation can leave a stale hit.
    mutation_version: u64,
    /// Allocated only for an explicitly observed operation. Mutation methods
    /// append their targets here; the normal graph path retains `None`.
    mutation_log: Option<GraphMutationLog>,
    /// Optional branch-local read view. `None` is the production graph path
    /// and carries no per-query filtering cost.
    edge_read_scope: Option<EdgeReadScope>,
    /// Slab of nodes — Option so freed slots can be reused without
    /// invalidating existing NodeID handles that nobody holds anymore.
    nodes: CowPagedVec<Option<NodeData>>,
    /// Reusable NodeID indices. LIFO so the most-recently-freed slot
    /// is the next to be reused — keeps the arena dense.
    node_freelist: Vec<u32>,

    /// Edge slab + freelist, same structure.
    edges: CowPagedVec<Option<EdgeData>>,
    edge_freelist: Vec<u32>,
    /// Monotone generation for any edge deletion. Scoped local-candidate
    /// ordering uses EdgeIdx as insertion order only while this is zero; the
    /// freelist can otherwise reuse an index across edge types.
    edge_delete_generation: u64,

    /// Sparse edge attributes — only populated entries cost memory.
    /// Typical substrate edges have zero attrs (Conway, chess, Doom),
    /// so this map stays tiny in the dominant case. Audio pipeline
    /// edges with carry-along scalars pay one entry each.
    edge_attrs: FxHashMap<EdgeIdx, Attrs>,

    /// Ordered, tombstone-backed typed-node populations. Stable order
    /// preserves first-witness semantics while position slots enable O(1)
    /// removal and periodic compaction bounds iteration overhead.
    by_type: FxHashMap<Sym, TypeNodeIndex>,
    /// Current `by_type` position for each live NodeID; vacant/deleted nodes
    /// carry `NO_TYPE_POSITION`. COW pages keep branch-local position writes
    /// sparse.
    by_type_positions: CowPagedVec<u32>,

    /// Per-node full out-edge list (any edge_type).
    out: CowPagedVec<SmallVec<[EdgeIdx; 4]>>,
    /// Per-node full in-edge list.
    in_: CowPagedVec<SmallVec<[EdgeIdx; 4]>>,
    /// Per-(node, edge_type) out-edges. The hot path:
    /// `Neighbours(node, edge_type="adjacent_to")` resolves here in
    /// one hash lookup.
    out_by_type: CowShardedMap<(NodeID, Sym), SmallVec<[EdgeIdx; 4]>>,
    /// Target-to-edge lookup for only high-degree `(source, edge type)`
    /// buckets. Keeps duplicate detection expected O(1) for hubs without
    /// paying a global per-edge index on sparse graphs.
    out_by_type_target_index: FxHashMap<(NodeID, Sym), FxHashMap<NodeID, EdgeIdx>>,
    /// Same for in-edges; powers `InNeighbours`.
    in_by_type: CowShardedMap<(NodeID, Sym), SmallVec<[EdgeIdx; 4]>>,

    /// Edge-type → all EdgeIdx of that type. The rule engine's
    /// double-unbound match clause `[a, edge_type, b]` reads this to
    /// get O(matches) lookup instead of scanning every edge in the
    /// graph. Maintained automatically across edge insert/delete.
    edges_by_type: FxHashMap<Sym, Vec<EdgeIdx>>,

    /// PER-EDGE-TYPE DELETE VERSION (block 192000 — incremental match, ladder
    /// rung A). Bumped by `delete_edge` (the single deletion choke point;
    /// `delete_node` cascades through it, so node-delete and effect-delete are
    /// covered too) each time an edge of a given type is removed. A per-rule
    /// semi-naive cursor over `edges_by_type[et]` stays VALID across a delete of
    /// a DIFFERENT edge type — that type's `Vec` is untouched, so the cursor
    /// position is still meaningful — but is INVALIDATED by a delete of ITS OWN
    /// type (which `retain`s the array and shifts indices). This replaces the
    /// engine's single GLOBAL `edge_delete_version` sledgehammer (which any
    /// delete anywhere bumps, invalidating every cursor) with type-local
    /// retraction. Always maintained (one hashmap increment per delete; invisible
    /// to `graph_to_dict`); READ only when `Substrate::incremental_match` is on,
    /// so the default engine is byte-unchanged. A type never deleted has version
    /// 0 (absent ⇒ 0).
    edge_delete_version_by_type: FxHashMap<Sym, u64>,

    /// Declared attribute indices (Phase 7b). Maps `(node_type,
    /// attr_key) → value → RoaringBitmap<NodeID>`. Maintained automatically
    /// across `insert_node` / `delete_node` / `set_node_attr` /
    /// `set_node_type` so queries against an indexed (type, key) pair
    /// return in O(1+result). Closes the "Filter(nodes(t), Eq(Attr...))
    /// is O(N)" gap from the gap analysis — declaring an index turns
    /// that into a B-tree-style lookup.
    /// Declared attribute indices, payload as `RoaringBitmap` rather
    /// than `SmallVec<[NodeID; 4]>` so dense sets (e.g. "every AliveCell
    /// in a 1M-node graph") compress ~30× vs a flat Vec and AND/OR/NOT/
    /// popcount run in SIMD. Sparse sets stay efficient via Roaring's
    /// adaptive container choice (array / bitset / run-length).
    /// Both levels are sharded COW maps: a graph fork shares their roots;
    /// an index mutation copies only the affected outer and value shard.
    attr_indices: CowShardedMap<(Sym, Sym), CowShardedMap<Value, RoaringBitmap>>,

    /// INTRINSIC SELF-REPAIR queue. A `SetRuleClause` effect cannot mutate the
    /// rule list from inside `apply_rule_full` (it only holds `&mut graph`), so it
    /// QUEUES the edit here as `(rule_name, field, new_clause_value, producer)`; `Substrate::
    /// run_rules` drains this between passes, where it holds `&mut self.rules`
    /// cleanly, and swaps the named rule's `where`/`effect`. Transient (drained to
    /// empty within run_rules); not part of the persisted graph.
    pub pending_rule_edits: Vec<(String, String, Value, Sym)>,

    /// Transactional self-modification queue. `ApplyRulePatch` effects push
    /// the bound graph-resident `RulePatch` node here; `Substrate` drains the
    /// queue between passes, where it can stage and atomically replace the
    /// corresponding live rule without borrowing the matcher.
    pub pending_rule_patches: Vec<(NodeID, Vec<Sym>)>,

    /// PERCEPTION-AS-ACTION queue. An `Effect::FbSample` cannot call
    /// `Substrate::fb_sample` from inside `apply_rule_full` (it only
    /// holds `&mut graph`, not `&mut Substrate` — which owns the
    /// attached-framebuffer registry and the dirty-tracking node/edge
    /// mutation helpers `segment_and_track` needs), so it QUEUES
    /// `(fb_id, game, grid_w, grid_h, producer)` here; `Substrate::run_rules`
    /// drains this each pass (where `&mut self` is free) by calling
    /// `Substrate::fb_sample` — the same fn the PyO3 `fb_sample` method
    /// calls. Transient (drained to empty within `run_rules`); not
    /// part of the persisted graph. Mirrors `pending_rule_edits` above.
    pub pending_fb_samples: Vec<(u32, NodeID, usize, usize, Sym)>,

    /// GRAPH LAW #6 queue. An `Effect::TrackIdentity` cannot call
    /// `Substrate::track_identity` from inside `apply_rule_full` (it
    /// only holds `&mut graph`, not `&mut Substrate`), so it QUEUES
    /// `(prev_ids, cur_ids, feature_key, category_key, extent_key,
    /// identity_key, radius, producer)` here; `Substrate::run_rules` drains this
    /// each pass by calling `Substrate::track_identity` — the same fn
    /// a direct/PyO3 call uses. Transient; not part of the persisted
    /// graph. Mirrors `pending_fb_samples` above.
    #[allow(clippy::type_complexity)]
    pub pending_track_identity: Vec<(
        Vec<NodeID>,
        Vec<NodeID>,
        Sym,
        Option<Sym>,
        Option<Sym>,
        Sym,
        f64,
        Sym,
    )>,

    /// SELF-TRAINING queue. An `Effect::NetCollapse` cannot mutate a net's
    /// `WeightTensor` data from inside `apply_rule_full` (it only holds
    /// `&mut graph`, and the collapse reads+writes across the assemblage),
    /// so it QUEUES `(reflex_net, input_vec, target_vec, eta, producer)` here;
    /// `Substrate::run_rules` drains this each pass by calling
    /// `net_forward::net_collapse_step` on the net's assemblage and
    /// recording the surprise back onto the reflex net. Transient; not part
    /// of the persisted graph. Mirrors `pending_fb_samples` above — this is
    /// how "collapse and surprise within the net" runs INSIDE the engine's
    /// run_rules loop rather than a Python observation loop.
    pub pending_net_collapses: Vec<(NodeID, Vec<f64>, Vec<f64>, f64, Sym)>,
    /// block 292000 — rule-effect attr-write log for frontier-incremental
    /// predicate retraction. Every rule-effect `SetAttr` (via `set_node_attr`)
    /// pushes `(node, key)` here, but ONLY when `log_attr_writes` is on (a mirror
    /// of `Substrate::predicate_retraction`). The Substrate drains it in
    /// `dirty_by_writeset` to seed `rule_dirty_nodes` for covered consumers,
    /// KEEPING their cursor (re-evaluate only the frontier) instead of clearing it.
    /// Default-off ⇒ the push is gated ⇒ byte- and cost-identical.
    pub attr_write_log: Vec<(NodeID, Sym)>,
    pub log_attr_writes: bool,
    /// Write-frontier twin of `attr_write_log` (`Substrate::write_frontier`):
    /// every edge that BECOMES present, as (src, type, tgt). Pushed only while
    /// `log_edge_writes` is on; drained by the owning Substrate.
    pub edge_write_log: Vec<(NodeID, Sym, NodeID)>,
    pub log_edge_writes: bool,
    /// Delete twin of `edge_write_log` (`Substrate::delete_frontier`): every edge
    /// REMOVED, as (src, type, tgt). Pushed only while `log_edge_deletes` is on;
    /// drained by the owning Substrate.
    pub edge_delete_log: Vec<(NodeID, Sym, NodeID)>,
    pub log_edge_deletes: bool,
}

/// Per-index clone profile used by the source-locked CoW representation probe.
#[doc(hidden)]
#[derive(Clone, Debug)]
pub struct GraphIndexCloneCost {
    pub component: &'static str,
    pub entries: usize,
    pub median_shared_fork_ns: u128,
    pub median_eager_clone_ns: u128,
}

#[doc(hidden)]
#[derive(Clone, Debug)]
pub struct GraphIndexReadCost {
    pub component: &'static str,
    pub lookups: usize,
    pub cow_sharded_median_ns_per_lookup: f64,
    pub fx_hash_median_ns_per_lookup: f64,
    pub checksums_match: bool,
}

impl TypedGraph {
    pub fn new() -> Self {
        Self {
            mutation_version: 0,
            mutation_log: None,
            edge_read_scope: None,
            nodes: CowPagedVec::new(),
            node_freelist: Vec::new(),
            edges: CowPagedVec::new(),
            edge_freelist: Vec::new(),
            edge_delete_generation: 0,
            edge_attrs: FxHashMap::default(),
            by_type: FxHashMap::default(),
            by_type_positions: CowPagedVec::new(),
            out: CowPagedVec::new(),
            in_: CowPagedVec::new(),
            out_by_type: CowShardedMap::default(),
            out_by_type_target_index: FxHashMap::default(),
            in_by_type: CowShardedMap::default(),
            edges_by_type: FxHashMap::default(),
            edge_delete_version_by_type: FxHashMap::default(),
            attr_indices: CowShardedMap::default(),
            pending_rule_edits: Vec::new(),
            pending_rule_patches: Vec::new(),
            pending_fb_samples: Vec::new(),
            pending_track_identity: Vec::new(),
            pending_net_collapses: Vec::new(),
            attr_write_log: Vec::new(),
            log_attr_writes: false,
            edge_write_log: Vec::new(),
            log_edge_writes: false,
            edge_delete_log: Vec::new(),
            log_edge_deletes: false,
        }
    }

    /// Eagerly materialize node, edge, and adjacency pages and clone every
    /// query index, including attribute-index value bitmaps. This remains the
    /// semantic/performance control branch.
    pub fn clone_eager(&self) -> Self {
        let mut clone = self.clone();
        clone.nodes = self.nodes.deep_copy();
        clone.edges = self.edges.deep_copy();
        clone.out = self.out.deep_copy();
        clone.in_ = self.in_.deep_copy();
        clone.out_by_type = self.out_by_type.deep_copy();
        clone.in_by_type = self.in_by_type.deep_copy();
        clone.by_type = self.deep_copy_by_type();
        clone.by_type_positions = self.by_type_positions.deep_copy();
        clone.attr_indices = self.deep_copy_attr_indices();
        clone
    }

    /// Clone the indexes while sharing immutable node/edge slab pages until a
    /// branch writes. The top-level per-node adjacency pages are copied;
    /// attribute-index shards remain COW-shared while other hash query indexes
    /// are copied eagerly on this control route.
    pub fn clone_sharing_slabs(&self) -> Self {
        let mut clone = self.clone();
        clone.out = self.out.deep_copy();
        clone.in_ = self.in_.deep_copy();
        clone.out_by_type = self.out_by_type.deep_copy();
        clone.in_by_type = self.in_by_type.deep_copy();
        clone
    }

    /// Share node/edge records, per-node adjacency pages, typed-adjacency
    /// indexes, and attribute-index shards. Other hash-based query indexes and
    /// remaining graph state are still eager copies.
    pub fn clone_sharing_graph_pages(&self) -> Self {
        self.clone()
    }

    /// Measure independent eager clones of each hash-backed graph index.
    /// This is diagnostic instrumentation for choosing the next persistent
    /// storage surface; it neither mutates the graph nor profiles the total
    /// clone path. Callers must report it as one-host microbenchmark evidence.
    #[doc(hidden)]
    pub fn profile_index_clone_cost(&self, repeats: usize) -> Vec<GraphIndexCloneCost> {
        use std::hint::black_box;
        use std::time::Instant;

        fn median(samples: &mut [u128]) -> u128 {
            samples.sort_unstable();
            let n = samples.len();
            if n % 2 == 0 {
                (samples[n / 2 - 1] + samples[n / 2]) / 2
            } else {
                samples[n / 2]
            }
        }

        let repeats = repeats.max(1);
        let mut rows = Vec::new();
        macro_rules! profile {
            ($name:literal, $entries:expr, $shared:expr, $eager:expr) => {{
                let mut shared_samples = Vec::with_capacity(repeats);
                let mut eager_samples = Vec::with_capacity(repeats);
                for _ in 0..repeats {
                    let started = Instant::now();
                    let shared_copy = $shared;
                    black_box(&shared_copy);
                    shared_samples.push(started.elapsed().as_nanos());
                    drop(shared_copy);

                    let started = Instant::now();
                    let eager_copy = $eager;
                    black_box(&eager_copy);
                    eager_samples.push(started.elapsed().as_nanos());
                    drop(eager_copy);
                }
                rows.push(GraphIndexCloneCost {
                    component: $name,
                    entries: $entries,
                    median_shared_fork_ns: median(&mut shared_samples),
                    median_eager_clone_ns: median(&mut eager_samples),
                });
            }};
        }

        profile!(
            "edge_attrs",
            self.edge_attrs.len(),
            self.edge_attrs.clone(),
            self.edge_attrs.clone()
        );
        profile!(
            "by_type",
            self.by_type.values().map(|index| index.live_len).sum(),
            self.by_type.clone(),
            self.deep_copy_by_type()
        );
        profile!(
            "out_by_type",
            self.out_by_type.values().map(SmallVec::len).sum(),
            self.out_by_type.clone(),
            self.out_by_type.deep_copy()
        );
        profile!(
            "out_by_type_target_index",
            self.out_by_type_target_index
                .values()
                .map(FxHashMap::len)
                .sum(),
            self.out_by_type_target_index.clone(),
            self.out_by_type_target_index.clone()
        );
        profile!(
            "in_by_type",
            self.in_by_type.values().map(SmallVec::len).sum(),
            self.in_by_type.clone(),
            self.in_by_type.deep_copy()
        );
        profile!(
            "edges_by_type",
            self.edges_by_type.values().map(Vec::len).sum(),
            self.edges_by_type.clone(),
            self.edges_by_type.clone()
        );
        profile!(
            "edge_delete_version_by_type",
            self.edge_delete_version_by_type.len(),
            self.edge_delete_version_by_type.clone(),
            self.edge_delete_version_by_type.clone()
        );
        profile!(
            "attr_indices",
            self.attr_indices
                .values()
                .map(|values| values.values().map(RoaringBitmap::len).sum::<u64>() as usize)
                .sum(),
            self.attr_indices.clone(),
            self.deep_copy_attr_indices()
        );
        rows
    }

    fn deep_copy_attr_indices(
        &self,
    ) -> CowShardedMap<(Sym, Sym), CowShardedMap<Value, RoaringBitmap>> {
        let mut copied = CowShardedMap::default();
        for (key, values) in self.attr_indices.iter() {
            let mut copied_values = CowShardedMap::default();
            for (value, bitmap) in values.iter() {
                copied_values.insert(value.clone(), bitmap.clone());
            }
            copied.insert(*key, copied_values);
        }
        copied
    }

    fn deep_copy_by_type(&self) -> FxHashMap<Sym, TypeNodeIndex> {
        self.by_type
            .iter()
            .map(|(type_, index)| (*type_, index.deep_copy()))
            .collect()
    }

    /// Compare typed-adjacency lookup cost with ordinary FxHashMap lookup.
    /// Uses a fixed 50/50 hit/miss stream, built outside the timed region.
    #[doc(hidden)]
    pub fn profile_typed_adjacency_read_cost(
        &self,
        lookups: usize,
        repeats: usize,
    ) -> Vec<GraphIndexReadCost> {
        use std::hint::black_box;
        use std::time::Instant;

        fn median(samples: &mut [f64]) -> f64 {
            samples.sort_by(f64::total_cmp);
            let n = samples.len();
            if n % 2 == 0 {
                (samples[n / 2 - 1] + samples[n / 2]) / 2.0
            } else {
                samples[n / 2]
            }
        }
        fn measure<F>(keys: &[(NodeID, Sym)], repeats: usize, mut lookup: F) -> (f64, usize)
        where
            F: FnMut(&(NodeID, Sym)) -> usize,
        {
            let mut samples = Vec::with_capacity(repeats);
            let mut checksum = 0usize;
            for _ in 0..repeats {
                let started = Instant::now();
                let mut subtotal = 0usize;
                for key in keys {
                    subtotal = subtotal.wrapping_add(lookup(key));
                }
                samples.push(started.elapsed().as_nanos() as f64 / keys.len().max(1) as f64);
                checksum ^= black_box(subtotal);
            }
            (median(&mut samples), checksum)
        }

        let repeats = repeats.max(1);
        let lookups = lookups.max(2);
        let mut rows = Vec::new();
        macro_rules! compare {
            ($name:literal, $sharded:expr) => {{
                let flat: FxHashMap<(NodeID, Sym), SmallVec<[EdgeIdx; 4]>> = $sharded
                    .iter()
                    .map(|(key, value)| (*key, value.clone()))
                    .collect();
                let hits: Vec<(NodeID, Sym)> = flat.keys().copied().collect();
                let keys: Vec<(NodeID, Sym)> = (0..lookups)
                    .map(|i| {
                        if i % 2 == 0 {
                            hits[i / 2 % hits.len()]
                        } else {
                            (NodeID(u32::MAX.wrapping_sub(i as u32)), Sym(u32::MAX))
                        }
                    })
                    .collect();
                let (sharded_ns, sharded_sum) = measure(&keys, repeats, |key| {
                    $sharded.get(key).map(SmallVec::len).unwrap_or(0)
                });
                let (flat_ns, flat_sum) = measure(&keys, repeats, |key| {
                    flat.get(key).map(SmallVec::len).unwrap_or(0)
                });
                rows.push(GraphIndexReadCost {
                    component: $name,
                    lookups,
                    cow_sharded_median_ns_per_lookup: sharded_ns,
                    fx_hash_median_ns_per_lookup: flat_ns,
                    checksums_match: sharded_sum == flat_sum,
                });
            }};
        }
        if !self.out_by_type.is_empty() {
            compare!("out_by_type", self.out_by_type);
        }
        if !self.in_by_type.is_empty() {
            compare!("in_by_type", self.in_by_type);
        }
        rows
    }

    /// Remove branch-external observation bookkeeping from a detached
    /// experiment copy. Deferred work must be checked by the owning
    /// Substrate before this is called; this helper does not discard it.
    pub(crate) fn clear_experiment_observers(&mut self) {
        self.mutation_log = None;
        self.attr_write_log.clear();
        self.edge_write_log.clear();
        self.edge_delete_log.clear();
    }

    /// Edge IDs of `edge_type`. O(1) hash lookup. Used by the rule
    /// engine's double-unbound match path so it doesn't iterate the
    /// entire edge list each time. Returns a slice the caller can
    /// iterate without copying.
    /// PER-EDGE-TYPE DELETE VERSION (block 192000). See the field doc. Absent ⇒
    /// 0 (a type never deleted). O(1) hash lookup; READ only by the incremental
    /// matcher when `Substrate::incremental_match` is on.
    pub fn edge_delete_version_by_type(&self, edge_type: Sym) -> u64 {
        self.edge_delete_version_by_type
            .get(&edge_type)
            .copied()
            .unwrap_or(0)
    }

    /// Snapshot the per-edge-type deletion epochs used by incremental matcher
    /// cursors. Names are resolved by the owning Substrate at its persistence
    /// boundary; this graph layer preserves compact symbols internally.
    pub fn edge_delete_versions_by_type_snapshot(&self) -> Vec<(Sym, u64)> {
        self.edge_delete_version_by_type
            .iter()
            .map(|(edge_type, version)| (*edge_type, *version))
            .collect()
    }

    /// Restore per-edge-type deletion epochs after graph materialization. This
    /// is runtime index state: the semantic edge set alone cannot reconstruct
    /// how many deletions occurred before a saved cursor.
    pub fn restore_edge_delete_versions_by_type(&mut self, versions: Vec<(Sym, u64)>) {
        self.edge_delete_version_by_type = versions.into_iter().collect();
    }

    /// Global edge-deletion generation, used by algorithms whose ordering
    /// proof depends on the edge freelist never having been used.
    pub fn edge_delete_generation(&self) -> u64 {
        self.edge_delete_generation
    }

    pub fn edges_by_type(&self, edge_type: Sym) -> &[EdgeIdx] {
        if let Some(scope) = &self.edge_read_scope {
            return scope
                .edges_by_type
                .get(&edge_type)
                .map(Vec::as_slice)
                .unwrap_or(&[]);
        }
        self.edges_by_type
            .get(&edge_type)
            .map(|v| v.as_slice())
            .unwrap_or(&[])
    }

    // --- attribute indices (Phase 7b) ---

    /// Declare an attribute index on `(node_type, attr_key)`. Indexes
    /// any existing nodes of `node_type` whose attrs include `attr_key`.
    /// Idempotent — re-declaring is a no-op.
    pub fn declare_attr_index(&mut self, node_type: Sym, attr_key: Sym) {
        if self.attr_indices.contains_key(&(node_type, attr_key)) {
            return;
        }
        let mut bucket: CowShardedMap<Value, RoaringBitmap> = CowShardedMap::default();
        // Back-fill: walk every node of this type that already has the
        // attr so the index is consistent the moment it's declared.
        if let Some(nids) = self.by_type.get(&node_type) {
            for nid in nids.nodes() {
                if let Some(slot) = self.nodes.get(nid.0 as usize) {
                    if let Some(node) = slot.as_ref() {
                        if let Some(v) = node.attrs.get(&attr_key) {
                            bucket.get_or_default_mut(v.clone()).insert(nid.0);
                        }
                    }
                }
            }
        }
        self.attr_indices.insert((node_type, attr_key), bucket);
    }

    /// O(1) lookup: NodeIDs of nodes typed `node_type` whose
    /// `attr_key` attribute equals `value`. Returns an empty Vec if
    /// the index hasn't been declared (caller falls back to Filter).
    pub fn nodes_where(&self, node_type: Sym, attr_key: Sym, value: &Value) -> Vec<NodeID> {
        self.attr_indices
            .get(&(node_type, attr_key))
            .and_then(|b| b.get(value))
            .map(|bm| bm.iter().map(NodeID).collect())
            .unwrap_or_default()
    }

    /// Direct bitmap access to a declared attr index. Returns the
    /// Roaring bitmap for `(node_type, attr_key) == value` or `None`
    /// if the index hasn't been declared. Bitmap callers do their own
    /// AND/OR/NOT/popcount — much faster than materialising a Vec.
    pub fn nodes_where_bitmap(
        &self,
        node_type: Sym,
        attr_key: Sym,
        value: &Value,
    ) -> Option<&RoaringBitmap> {
        self.attr_indices
            .get(&(node_type, attr_key))
            .and_then(|b| b.get(value))
    }

    /// True iff `(node_type, attr_key)` has a declared index. Lets
    /// callers know whether `nodes_where` is going to be O(1) vs
    /// always-empty.
    pub fn has_attr_index(&self, node_type: Sym, attr_key: Sym) -> bool {
        self.attr_indices.contains_key(&(node_type, attr_key))
    }

    /// Bitmap intersection across multiple declared indexes. Each input
    /// is a `(node_type, attr_key, value)` triple resolving to a Roaring
    /// bitmap; the result is their AND. Indexes that aren't declared
    /// return `None`. SIMD-accelerated intersection — for the canonical
    /// "all alive cells whose state is `excited`" multi-condition query,
    /// this is microseconds vs the previous quadratic Filter-of-Filter.
    pub fn intersect_attr_indexes(
        &self,
        conditions: &[(Sym, Sym, &Value)],
    ) -> Option<RoaringBitmap> {
        let first = conditions.first()?;
        // Validate declaration separately from value-bucket presence. A
        // declared index with no entries for a value is a proven empty result,
        // not an unavailable index; callers may safely avoid a reference scan.
        if conditions
            .iter()
            .any(|(node_type, attr_key, _)| !self.has_attr_index(*node_type, *attr_key))
        {
            return None;
        }
        let mut acc = self
            .nodes_where_bitmap(first.0, first.1, first.2)
            .cloned()
            .unwrap_or_default();
        for cond in &conditions[1..] {
            let Some(bm) = self.nodes_where_bitmap(cond.0, cond.1, cond.2) else {
                return Some(RoaringBitmap::new());
            };
            acc &= bm;
            if acc.is_empty() {
                return Some(acc);
            }
        }
        Some(acc)
    }

    /// Internal: add `nid` (typed `node_type`, with attrs `attrs`) to
    /// every applicable declared index.
    fn index_node(&mut self, nid: NodeID, node_type: Sym, attrs: &Attrs) {
        // Collect the (key, value) pairs to insert first so we don't
        // alias the borrow on self.attr_indices while iterating.
        let mut additions: SmallVec<[(Sym, Sym, Value); 4]> = SmallVec::new();
        for (k, v) in attrs {
            if self.attr_indices.contains_key(&(node_type, *k)) {
                additions.push((node_type, *k, v.clone()));
            }
        }
        for (t, k, v) in additions {
            self.attr_indices
                .get_or_default_mut((t, k))
                .get_or_default_mut(v)
                .insert(nid.0);
        }
    }

    fn add_node_to_type(&mut self, node_type: Sym, nid: NodeID) {
        while self.by_type_positions.len() <= nid.0 as usize {
            self.by_type_positions.push(NO_TYPE_POSITION);
        }
        let pos = self.by_type.entry(node_type).or_default().insert(nid);
        self.by_type_positions[nid.0 as usize] = pos;
    }

    fn remove_node_from_type(&mut self, node_type: Sym, nid: NodeID) {
        let Some(&pos) = self.by_type_positions.get(nid.0 as usize) else {
            return;
        };
        if pos == NO_TYPE_POSITION {
            return;
        }
        let remapped = self.by_type
            .get_mut(&node_type)
            .and_then(|index| index.remove(pos, nid));
        self.by_type_positions[nid.0 as usize] = NO_TYPE_POSITION;
        if let Some(remapped) = remapped {
            for (node, new_pos) in remapped {
                self.by_type_positions[node.0 as usize] = new_pos;
            }
        }
    }

    /// Internal: remove `nid` from the value buckets named by its before-image.
    /// This is proportional to the node's indexed attributes, not the total
    /// cardinality of every declared value map for its type.
    fn unindex_node(&mut self, nid: NodeID, node_type: Sym, attrs: &Attrs) {
        for (attr_key, value) in attrs {
            let Some(bucket) = self.attr_indices.get_mut(&(node_type, *attr_key)) else {
                continue;
            };
            let empty = if let Some(bitmap) = bucket.get_mut(value) {
                bitmap.remove(nid.0);
                bitmap.is_empty()
            } else {
                false
            };
            if empty {
                bucket.remove(value);
            }
        }
    }

    // --- queries ---

    /// Current graph-content revision for conservative native memoization.
    #[inline]
    pub fn mutation_version(&self) -> u64 {
        self.mutation_version
    }

    #[inline]
    fn bump_mutation_version(&mut self) {
        self.mutation_version = self.mutation_version.wrapping_add(1);
    }

    /// Begin opt-in write-target collection. Nested collection is a caller
    /// error because each report must have one unambiguous closure boundary.
    /// Temporarily remove the active observer log while speculative graph
    /// writes are applied and rolled back. The exact log (including nested
    /// rule/effect attribution state and budgets) must be restored afterward.
    pub fn take_mutation_log(&mut self) -> Option<GraphMutationLog> {
        self.mutation_log.take()
    }

    /// Restore a log previously returned by `take_mutation_log`.
    pub fn restore_mutation_log(&mut self, log: Option<GraphMutationLog>) {
        assert!(self.mutation_log.is_none(), "cannot restore over an active mutation log");
        self.mutation_log = log;
    }

    pub fn begin_mutation_log(&mut self) {
        assert!(
            self.mutation_log.is_none(),
            "graph mutation log already active"
        );
        self.mutation_log = Some(GraphMutationLog::default());
    }

    pub fn enable_rule_write_attribution(&mut self) {
        let log = self
            .mutation_log
            .as_mut()
            .expect("mutation log must be active");
        log.rule_attribution_enabled = true;
    }

    pub fn enable_rule_write_effect_attribution(&mut self) {
        let log = self.mutation_log.as_mut().expect("mutation log must be active");
        log.rule_attribution_enabled = true;
        log.rule_effect_attribution_enabled = true;
    }

    pub fn enable_rule_write_effect_target_attribution(&mut self) {
        let log = self.mutation_log.as_mut().expect("mutation log must be active");
        log.rule_attribution_enabled = true;
        log.rule_effect_target_attribution_enabled = true;
    }

    pub fn rule_write_attribution_enabled(&self) -> bool {
        self.mutation_log
            .as_ref()
            .is_some_and(|log| log.rule_attribution_enabled)
    }

    pub fn rule_write_effect_attribution_enabled(&self) -> bool {
        self.mutation_log.as_ref().is_some_and(|log| log.rule_effect_attribution_enabled)
    }

    pub fn rule_write_effect_tracking_enabled(&self) -> bool {
        self.mutation_log.as_ref().is_some_and(|log| log.rule_effect_attribution_enabled || log.rule_effect_target_attribution_enabled)
    }

    pub fn record_deferred_rule_patch_effect_origin(&mut self, patch: NodeID, rule: Sym, effect_index: u32) {
        let Some(log) = self.mutation_log.as_mut().filter(|log| log.rule_effect_attribution_enabled || log.rule_effect_target_attribution_enabled) else { return; };
        let origins = log.deferred_rule_patch_effect_origins.entry(patch).or_default();
        let origin = (rule, effect_index);
        if origins.contains(&origin) { return; }
        if origins.len() < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
            && log.deferred_rule_patch_effect_origin_objects < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS {
            origins.push(origin);
            log.deferred_rule_patch_effect_origin_objects += 1;
        } else {
            log.rule_write_effect_snapshots_truncated = log.rule_write_effect_snapshots_truncated.saturating_add(1);
        }
    }

    pub fn take_deferred_rule_patch_effect_origins(&mut self, patch: NodeID) -> Vec<(Sym, u32)> {
        self.mutation_log.as_mut().and_then(|log| log.deferred_rule_patch_effect_origins.remove(&patch)).unwrap_or_default()
    }

    pub fn record_deferred_rule_edit_effect_origin(&mut self, queue_index: usize, rule: Sym, effect_index: u32) {
        let Some(log) = self.mutation_log.as_mut().filter(|log| log.rule_effect_attribution_enabled || log.rule_effect_target_attribution_enabled) else { return; };
        if log.deferred_rule_edit_effect_origins.contains_key(&queue_index) { return; }
        if log.deferred_rule_edit_effect_origins.len() < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS {
            log.deferred_rule_edit_effect_origins.insert(queue_index, (rule, effect_index));
        } else {
            log.rule_write_effect_snapshots_truncated = log.rule_write_effect_snapshots_truncated.saturating_add(1);
        }
    }

    pub fn take_deferred_rule_edit_effect_origin(&mut self, queue_index: usize) -> Option<(Sym, u32)> {
        self.mutation_log.as_mut().and_then(|log| log.deferred_rule_edit_effect_origins.remove(&queue_index))
    }

    pub fn record_current_deferred_rule_change(&mut self, change: RuleClauseMutationSnapshot) {
        let Some(log) = self.mutation_log.as_mut().filter(|log| log.rule_attribution_enabled && log.current_rule.is_some()) else { return; };
        if log.current_rule_deferred_rule_changes.len() < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS {
            log.current_rule_deferred_rule_changes.push(change);
        } else {
            log.rule_write_effect_snapshots_truncated = log.rule_write_effect_snapshots_truncated.saturating_add(1);
        }
    }

    pub fn set_current_rule_deferred_effect_origins(&mut self, origins: &[(Sym, u32)]) {
        if let Some(log) = self.mutation_log.as_mut().filter(|log| log.rule_attribution_enabled && log.current_rule.is_some()) {
            log.current_rule_deferred_effect_origins.clear();
            log.current_rule_deferred_rule_changes.clear();
            log.current_rule_deferred_effect_origins.extend_from_slice(origins);
        }
    }

    pub fn begin_rule_write_event(&mut self, rule_name: Sym, deferred: bool) {
        self.begin_rule_write_event_origins(&[rule_name], deferred);
    }

    pub fn begin_rule_write_event_origins(&mut self, origins: &[Sym], deferred: bool) {
        if let Some(log) = self
            .mutation_log
            .as_mut()
            .filter(|log| log.rule_attribution_enabled)
        {
            debug_assert!(log.current_rule.is_none());
            let Some(&rule_name) = origins.first() else {
                return;
            };
            log.current_rule = Some(rule_name);
            log.current_rule_origins.clear();
            log.current_rule_origins.extend_from_slice(origins);
            log.current_rule_deferred = deferred;
            log.current_rule_deferred_effect_origins.clear();
            log.current_rule_nodes.clear();
            log.current_rule_edges.clear();
            log.current_rule_before_nodes.clear();
            log.current_rule_before_edges.clear();
            log.current_rule_snapshot_bytes = 0;
            log.current_rule_values_truncated = false;
            log.current_rule_effect_index = None;
            log.current_rule_effect_before_nodes.clear();
            log.current_rule_effect_before_edges.clear();
            log.current_rule_effect_node_targets.clear();
            log.current_rule_effect_edge_targets.clear();
            log.current_rule_effect_target_event_objects = 0;
            log.current_rule_effect_snapshot_bytes = 0;
            log.current_rule_effect_total_bytes = 0;
            log.current_rule_effect_total_objects = 0;
            log.current_rule_effect_values_truncated = false;
            log.current_rule_effect_touched = false;
            log.current_rule_effect_snapshots.clear();
        }
    }

    /// Mark the start of one effect within the active rule invocation. Effect
    /// snapshots are opt-in and independently budgeted from event endpoints.
    pub fn begin_rule_write_effect(&mut self, effect_index: u32) {
        if let Some(log) = self.mutation_log.as_mut().filter(|log| log.rule_effect_attribution_enabled || log.rule_effect_target_attribution_enabled) {
            log.current_rule_effect_index = Some(effect_index);
            log.current_rule_effect_before_nodes.clear();
            log.current_rule_effect_before_edges.clear();
            log.current_rule_effect_node_targets.clear();
            log.current_rule_effect_edge_targets.clear();
            log.current_rule_effect_snapshot_bytes = 0;
            log.current_rule_effect_values_truncated = false;
            log.current_rule_effect_touched = false;
        }
    }

    /// Seal the current effect's before/after values. The rule loop calls
    /// this at the next effect boundary and after its final effect, including
    /// paths where an effect arm continues early.
    pub fn finish_rule_write_effect(&mut self) {
        let (effect_index, node_targets, edge_targets, before_nodes, before_edges, mut truncated, event_bytes, event_objects, prior_bytes, prior_objects, touched) = {
            let Some(log) = self.mutation_log.as_mut().filter(|log| log.rule_effect_attribution_enabled || log.rule_effect_target_attribution_enabled) else {
                return;
            };
            let Some(effect_index) = log.current_rule_effect_index.take() else { return; };
            let touched = log.current_rule_effect_touched;
            let node_targets = std::mem::take(&mut log.current_rule_effect_node_targets);
            let edge_targets = std::mem::take(&mut log.current_rule_effect_edge_targets);
            let before_nodes = std::mem::take(&mut log.current_rule_effect_before_nodes);
            let before_edges = std::mem::take(&mut log.current_rule_effect_before_edges);
            let truncated = log.current_rule_effect_values_truncated;
            (effect_index, node_targets, edge_targets, before_nodes, before_edges, truncated,
                log.current_rule_effect_total_bytes.saturating_add(log.current_rule_effect_snapshot_bytes),
                log.current_rule_effect_total_objects, log.rule_write_effect_snapshot_bytes,
                log.rule_write_effect_snapshot_objects, touched)
        };
        if !touched { return; }
        let target_only = self.mutation_log.as_ref().is_some_and(|log| log.rule_effect_target_attribution_enabled && !log.rule_effect_attribution_enabled);
        if target_only {
            let mut node_ids: Vec<NodeID> = node_targets.into_iter().collect();
            let mut edges: Vec<EdgeKey> = edge_targets.into_iter().collect();
            node_ids.sort_unstable();
            edges.sort_unstable_by_key(|edge| (edge.src, edge.edge_type, edge.tgt));
            if let Some(log) = self.mutation_log.as_mut() {
                if truncated { log.rule_write_effect_snapshots_truncated = log.rule_write_effect_snapshots_truncated.saturating_add(1); }
                log.current_rule_effect_snapshots.push(RuleEffectWriteSnapshot { effect_index, node_ids, edges, node_values: Vec::new(), edge_values: Vec::new(), values_truncated: truncated });
            }
            return;
        }
        let mut node_values = Vec::new();
        let mut edge_values = Vec::new();
        let mut retained_bytes = 0usize;
        let mut retained_objects = 0usize;
        for (node_id, before) in before_nodes {
            let after_ref = self.nodes.get(node_id.0 as usize).and_then(Option::as_ref);
            let pair_limit = MAX_RULE_EFFECT_EVENT_SNAPSHOT_BYTES.saturating_sub(event_bytes.saturating_add(retained_bytes))
                .min(MAX_RULE_EFFECT_SNAPSHOT_BYTES.saturating_sub(prior_bytes.saturating_add(event_bytes).saturating_add(retained_bytes)));
            let pair_bytes = node_snapshot_payload_bytes(before.as_ref(), pair_limit)
                .and_then(|before_bytes| node_snapshot_payload_bytes(after_ref, pair_limit.saturating_sub(before_bytes))
                    .and_then(|after_bytes| before_bytes.checked_add(after_bytes)));
            if retained_objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                && event_objects.saturating_add(retained_objects) < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                && prior_objects.saturating_add(event_objects).saturating_add(retained_objects) < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS
                && pair_bytes.is_some()
            {
                retained_bytes += pair_bytes.unwrap();
                retained_objects += 1;
                node_values.push(RuleNodeValueSnapshot { node_id, before, after: after_ref.cloned() });
            } else { truncated = true; }
        }
        for (edge, before) in before_edges {
            let after_ref = self.edge_idx_unscoped(edge.src, edge.edge_type, edge.tgt)
                .map(|idx| self.edge_attrs(idx));
            let pair_limit = MAX_RULE_EFFECT_EVENT_SNAPSHOT_BYTES.saturating_sub(event_bytes.saturating_add(retained_bytes))
                .min(MAX_RULE_EFFECT_SNAPSHOT_BYTES.saturating_sub(prior_bytes.saturating_add(event_bytes).saturating_add(retained_bytes)));
            let pair_bytes = attrs_snapshot_payload_bytes(before.as_ref(), pair_limit)
                .and_then(|before_bytes| attrs_snapshot_payload_bytes(after_ref, pair_limit.saturating_sub(before_bytes))
                    .and_then(|after_bytes| before_bytes.checked_add(after_bytes)));
            if retained_objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                && event_objects.saturating_add(retained_objects) < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                && prior_objects.saturating_add(event_objects).saturating_add(retained_objects) < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS
                && pair_bytes.is_some()
            {
                retained_bytes += pair_bytes.unwrap();
                retained_objects += 1;
                edge_values.push(RuleEdgeValueSnapshot { edge, before, after: after_ref.cloned() });
            } else { truncated = true; }
        }
        node_values.sort_unstable_by_key(|value| value.node_id);
        edge_values.sort_unstable_by_key(|value| (value.edge.src, value.edge.edge_type, value.edge.tgt));
        if let Some(log) = self.mutation_log.as_mut().filter(|log| log.rule_effect_attribution_enabled) {
            log.rule_write_effect_snapshot_bytes = log.rule_write_effect_snapshot_bytes.saturating_add(retained_bytes);
            log.rule_write_effect_snapshot_objects = log.rule_write_effect_snapshot_objects.saturating_add(retained_objects);
            log.current_rule_effect_total_bytes = log.current_rule_effect_total_bytes.saturating_add(retained_bytes);
            log.current_rule_effect_total_objects = log.current_rule_effect_total_objects.saturating_add(retained_objects);
            if truncated { log.rule_write_effect_snapshots_truncated = log.rule_write_effect_snapshots_truncated.saturating_add(1); }
            log.current_rule_effect_snapshots.push(RuleEffectWriteSnapshot {
                effect_index, node_ids: Vec::new(), edges: Vec::new(), node_values, edge_values, values_truncated: truncated,
            });
        }
    }

    pub fn finish_rule_write_event(&mut self, progressed: bool) {
        let (rule_name, origin_rules, deferred, deferred_effect_origins, deferred_rule_changes, mut node_ids, mut edges, before_nodes, before_edges, mut values_truncated, prior_bytes, prior_objects) = {
            let Some(log) = self.mutation_log.as_mut().filter(|log| log.rule_attribution_enabled) else {
                return;
            };
            let Some(rule_name) = log.current_rule.take() else {
                return;
            };
            if log.rule_write_events.len() >= MAX_RULE_WRITE_EVENTS {
                log.rule_write_events_dropped = log.rule_write_events_dropped.saturating_add(1);
                log.rule_write_snapshots_truncated = log.rule_write_snapshots_truncated.saturating_add(1);
                return;
            }
            let node_ids: Vec<NodeID> = std::mem::take(&mut log.current_rule_nodes).into_iter().collect();
            let edges: Vec<EdgeKey> = std::mem::take(&mut log.current_rule_edges).into_iter().collect();
            let before_nodes = std::mem::take(&mut log.current_rule_before_nodes);
            let before_edges = std::mem::take(&mut log.current_rule_before_edges);
            let values_truncated = log.current_rule_values_truncated;
            (rule_name, std::mem::take(&mut log.current_rule_origins), log.current_rule_deferred,
                std::mem::take(&mut log.current_rule_deferred_effect_origins),
                std::mem::take(&mut log.current_rule_deferred_rule_changes),
                node_ids, edges, before_nodes, before_edges, values_truncated,
                log.rule_write_snapshot_bytes, log.rule_write_snapshot_objects)
        };
        node_ids.sort_unstable();
        edges.sort_unstable_by_key(|key| (key.src, key.edge_type, key.tgt));
        let mut node_values = Vec::new();
        let mut edge_values = Vec::new();
        let mut estimated_event_bytes = 0usize;
        for (node_id, before) in before_nodes {
            let after_ref = self.nodes.get(node_id.0 as usize).and_then(Option::as_ref);
            let pair_limit = MAX_RULE_EVENT_SNAPSHOT_BYTES
                .saturating_sub(estimated_event_bytes)
                .min(MAX_RULE_SNAPSHOT_BYTES.saturating_sub(prior_bytes.saturating_add(estimated_event_bytes)));
            let pair_bytes = node_snapshot_payload_bytes(before.as_ref(), pair_limit)
                .and_then(|before_bytes| {
                    node_snapshot_payload_bytes(after_ref, pair_limit.saturating_sub(before_bytes))
                        .and_then(|after_bytes| before_bytes.checked_add(after_bytes))
                });
            let event_objects = node_values.len() + edge_values.len();
            if event_objects < MAX_RULE_EVENT_SNAPSHOT_OBJECTS
                && prior_objects.saturating_add(event_objects) < MAX_RULE_SNAPSHOT_OBJECTS
                && pair_bytes.is_some()
            {
                estimated_event_bytes += pair_bytes.unwrap();
                node_values.push(RuleNodeValueSnapshot {
                    node_id,
                    before,
                    after: after_ref.cloned(),
                });
            } else {
                values_truncated = true;
            }
        }
        for (edge, before) in before_edges {
            let after_ref = self.edge_idx_unscoped(edge.src, edge.edge_type, edge.tgt)
                .map(|idx| self.edge_attrs(idx));
            let pair_limit = MAX_RULE_EVENT_SNAPSHOT_BYTES
                .saturating_sub(estimated_event_bytes)
                .min(MAX_RULE_SNAPSHOT_BYTES.saturating_sub(prior_bytes.saturating_add(estimated_event_bytes)));
            let pair_bytes = attrs_snapshot_payload_bytes(before.as_ref(), pair_limit)
                .and_then(|before_bytes| {
                    attrs_snapshot_payload_bytes(after_ref, pair_limit.saturating_sub(before_bytes))
                        .and_then(|after_bytes| before_bytes.checked_add(after_bytes))
                });
            let event_objects = node_values.len() + edge_values.len();
            if event_objects < MAX_RULE_EVENT_SNAPSHOT_OBJECTS
                && prior_objects.saturating_add(event_objects) < MAX_RULE_SNAPSHOT_OBJECTS
                && pair_bytes.is_some()
            {
                estimated_event_bytes += pair_bytes.unwrap();
                edge_values.push(RuleEdgeValueSnapshot {
                    edge,
                    before,
                    after: after_ref.cloned(),
                });
            } else {
                values_truncated = true;
            }
        }
        if let Some(log) = self.mutation_log.as_mut().filter(|log| log.rule_attribution_enabled) {
            log.rule_write_snapshot_bytes = log.rule_write_snapshot_bytes.saturating_add(estimated_event_bytes);
            log.rule_write_snapshot_objects = log.rule_write_snapshot_objects.saturating_add(node_values.len() + edge_values.len());
            if values_truncated {
                log.rule_write_snapshots_truncated = log.rule_write_snapshots_truncated.saturating_add(1);
            }
        }
        let effect_snapshots = self.mutation_log.as_mut()
            .filter(|log| log.rule_effect_attribution_enabled || log.rule_effect_target_attribution_enabled)
            .map(|log| std::mem::take(&mut log.current_rule_effect_snapshots))
            .unwrap_or_default();
        let event = RuleWriteEvent {
            rule_name,
            origin_rules,
            deferred,
            deferred_effect_origins,
            deferred_rule_changes,
            progressed,
            node_ids,
            edges,
            node_values,
            edge_values,
            effect_snapshots,
            values_truncated,
        };
        if let Some(log) = self.mutation_log.as_mut().filter(|log| log.rule_attribution_enabled) {
            log.rule_write_events.push(event);
        }
    }

    /// Begin the notification log plus the first-seen state of every touched
    /// EDGE (no node before-images): enough to report the exact net edge
    /// change of one observed operation at O(touched edges) cost.
    pub fn begin_edge_before_log(&mut self) {
        assert!(self.mutation_log.is_none(), "graph mutation log already active");
        self.mutation_log = Some(GraphMutationLog {
            before_edges: Some(FxHashMap::default()),
            ..GraphMutationLog::default()
        });
    }

    /// Begin an opt-in semantic before-image journal for branch residuals.
    /// Unlike the notification-only logger, this retains only the first state
    /// of touched nodes/edges and scales with the branch write set.
    pub fn begin_experiment_delta_log(&mut self) {
        assert!(
            self.mutation_log.is_none(),
            "graph mutation log already active"
        );
        self.mutation_log = Some(GraphMutationLog {
            before_nodes: Some(FxHashMap::default()),
            before_edges: Some(FxHashMap::default()),
            phase_before_nodes: Some(FxHashMap::default()),
            phase_before_edges: Some(FxHashMap::default()),
            ..GraphMutationLog::default()
        });
    }

    /// Begin sparse experiment residual tracking and opt-in per-rule event
    /// attribution in the same mutation log. Ordinary experiment journals
    /// remain unchanged unless callers explicitly select this mode.
    pub fn begin_experiment_delta_log_with_rule_attribution(&mut self) {
        self.begin_experiment_delta_log();
        self.enable_rule_write_attribution();
    }

    /// Begin an experiment residual journal with event endpoints and the more
    /// expensive per-effect value trace explicitly enabled.
    pub fn begin_experiment_delta_log_with_rule_effect_attribution(&mut self) {
        self.begin_experiment_delta_log();
        self.enable_rule_write_effect_attribution();
    }

    /// Mark the post-hypothesis state as the baseline for `derived_only`.
    /// Existing touched objects are sampled locally; future first writes are
    /// captured by the mutation hooks without a whole-graph traversal.
    pub fn checkpoint_experiment_delta_log(&mut self) {
        let nodes: Vec<NodeID> = self
            .mutation_log
            .as_ref()
            .and_then(|log| log.before_nodes.as_ref())
            .expect("experiment delta journal is not active")
            .keys()
            .copied()
            .collect();
        let edges: Vec<EdgeKey> = self
            .mutation_log
            .as_ref()
            .and_then(|log| log.before_edges.as_ref())
            .expect("experiment delta journal is not active")
            .keys()
            .copied()
            .collect();
        let node_snapshots: Vec<(NodeID, Option<NodeData>)> = nodes
            .into_iter()
            .map(|nid| {
                (
                    nid,
                    self.nodes
                        .get(nid.0 as usize)
                        .and_then(Option::as_ref)
                        .cloned(),
                )
            })
            .collect();
        let edge_snapshots: Vec<(EdgeKey, Option<Attrs>)> = edges
            .into_iter()
            .map(|key| {
                (
                    key,
                    self.edge_idx(key.src, key.edge_type, key.tgt)
                        .map(|idx| self.edge_attrs(idx).clone()),
                )
            })
            .collect();
        let log = self
            .mutation_log
            .as_mut()
            .expect("experiment delta journal is not active");
        assert!(!log.phase_active, "experiment delta checkpoint already set");
        let phase_nodes = log
            .phase_before_nodes
            .as_mut()
            .expect("detailed journal required");
        for (nid, state) in node_snapshots {
            phase_nodes.entry(nid).or_insert(state);
        }
        let phase_edges = log
            .phase_before_edges
            .as_mut()
            .expect("detailed journal required");
        for (key, state) in edge_snapshots {
            phase_edges.entry(key).or_insert(state);
        }
        log.phase_active = true;
    }

    /// Finish collection and return the deduplicated targets. Returns an
    /// empty log when collection was not active.
    pub fn finish_mutation_log(&mut self) -> GraphMutationLog {
        self.mutation_log.take().unwrap_or_default()
    }

    /// Install a sparse edge-read aperture around `focus_nodes`. All node
    /// identities remain visible; only edges whose endpoints are both in the
    /// `hops`-closure are visible from the inherited graph revision. Future
    /// branch-local edges are visible and are added to these indexes.
    pub fn set_focus_edge_scope(&mut self, focus_nodes: &[NodeID], hops: usize) -> usize {
        if focus_nodes.is_empty() {
            self.edge_read_scope = None;
            return self.edge_count();
        }
        let mut nodes: FxHashSet<NodeID> = focus_nodes
            .iter()
            .copied()
            .filter(|nid| self.has_node(*nid))
            .collect();
        let mut frontier: Vec<NodeID> = nodes.iter().copied().collect();
        for _ in 0..hops {
            let mut next = Vec::new();
            for nid in frontier {
                for idx in self
                    .out_edges_idx(nid, None)
                    .into_iter()
                    .chain(self.in_edges_idx(nid, None))
                {
                    let edge = self.edge(idx);
                    let other = if edge.src == nid { edge.tgt } else { edge.src };
                    if nodes.insert(other) {
                        next.push(other);
                    }
                }
            }
            if next.is_empty() {
                break;
            }
            frontier = next;
        }

        let mut scope = EdgeReadScope {
            nodes,
            ..EdgeReadScope::default()
        };
        let scope_nodes: Vec<NodeID> = scope.nodes.iter().copied().collect();
        for src in scope_nodes {
            for idx in self.out_edges_idx(src, None) {
                let edge = self.edge(idx);
                if scope.nodes.contains(&edge.tgt) {
                    scope.insert(idx, edge.key());
                }
            }
        }
        scope.visible_edges.sort_unstable();

        // Hash-set iteration above is only used to discover source buckets;
        // rebuild incoming buckets in their original per-target order so a
        // scoped read is observationally equivalent to physical edge deletion.
        scope.in_.clear();
        scope.in_by_type.clear();
        let targets: Vec<NodeID> = scope.nodes.iter().copied().collect();
        for tgt in targets {
            for idx in self.in_edges_idx(tgt, None) {
                if !scope.visible_edge_set.contains(&idx) {
                    continue;
                }
                let edge = self.edge(idx);
                scope.in_.entry(tgt).or_default().push(idx);
                scope
                    .in_by_type
                    .entry((tgt, edge.edge_type))
                    .or_default()
                    .push(idx);
            }
        }

        // Preserve the substrate's established per-type matching order.
        let edge_types: FxHashSet<Sym> = scope
            .visible_edge_set
            .iter()
            .map(|idx| self.edge(*idx).edge_type)
            .collect();
        for edge_type in edge_types {
            let ordered: Vec<EdgeIdx> = self
                .edges_by_type(edge_type)
                .iter()
                .copied()
                .filter(|idx| scope.visible_edge_set.contains(idx))
                .collect();
            if !ordered.is_empty() {
                scope.edges_by_type.insert(edge_type, ordered);
            }
        }
        // A read aperture changes which edge facts a matcher can observe.
        // Invalidate graph and semi-naive cursors as a scope transition.
        self.bump_mutation_version();
        self.edge_delete_generation = self.edge_delete_generation.saturating_add(1);
        for version in self.edge_delete_version_by_type.values_mut() {
            *version = version.saturating_add(1);
        }
        self.edge_read_scope = Some(scope);
        self.edge_count()
    }

    fn log_node_mutation(&mut self, nid: NodeID) {
        let node_ref = self.nodes.get(nid.0 as usize).and_then(Option::as_ref);
        let node_type = node_ref.map(|node| node.type_);
        // Admit attribution's before-image using a bounded, non-allocating
        // estimate before cloning NodeData. Other delta observers retain
        // their existing full before-image contract independently.
        let (rule_needs_before, rule_admitted, rule_estimate) = self
            .mutation_log
            .as_ref()
            .filter(|log| log.current_rule.is_some())
            .map(|log| {
                let needs = !log.current_rule_before_nodes.contains_key(&nid);
                let objects = log.current_rule_before_nodes.len() + log.current_rule_before_edges.len();
                let report_bytes = log.rule_write_snapshot_bytes.saturating_add(log.current_rule_snapshot_bytes);
                let byte_limit = (MAX_RULE_EVENT_SNAPSHOT_BYTES / 2)
                    .saturating_sub(log.current_rule_snapshot_bytes)
                    .min((MAX_RULE_SNAPSHOT_BYTES / 2).saturating_sub(report_bytes));
                let estimate = node_snapshot_payload_bytes(node_ref, byte_limit);
                let admitted = needs
                    && objects < MAX_RULE_EVENT_SNAPSHOT_OBJECTS
                    && log.rule_write_snapshot_objects.saturating_add(objects) < MAX_RULE_SNAPSHOT_OBJECTS
                    && estimate.is_some();
                (needs, admitted, estimate.unwrap_or(0))
            })
            .unwrap_or((false, false, 0));
        let (effect_needs_before, effect_admitted, effect_estimate) = self
            .mutation_log
            .as_ref()
            .filter(|log| log.rule_effect_attribution_enabled && log.current_rule_effect_index.is_some())
            .map(|log| {
                let needs = !log.current_rule_effect_before_nodes.contains_key(&nid);
                let objects = log.current_rule_effect_before_nodes.len() + log.current_rule_effect_before_edges.len();
                let event_bytes = log.current_rule_effect_total_bytes.saturating_add(log.current_rule_effect_snapshot_bytes);
                let report_bytes = log.rule_write_effect_snapshot_bytes.saturating_add(event_bytes);
                let byte_limit = (MAX_RULE_EFFECT_EVENT_SNAPSHOT_BYTES / 2)
                    .saturating_sub(event_bytes)
                    .min((MAX_RULE_EFFECT_SNAPSHOT_BYTES / 2).saturating_sub(report_bytes));
                let estimate = node_snapshot_payload_bytes(node_ref, byte_limit);
                let admitted = needs
                    && objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                    && log.current_rule_effect_total_objects.saturating_add(objects) < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                    && log.rule_write_effect_snapshot_objects.saturating_add(log.current_rule_effect_total_objects).saturating_add(objects) < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS
                    && estimate.is_some();
                (needs, admitted, estimate.unwrap_or(0))
            })
            .unwrap_or((false, false, 0));
        let needs_other_before = self.mutation_log.as_ref().is_some_and(|log| {
            log.before_nodes.is_some() || log.phase_active
        });
        let node = (needs_other_before || rule_admitted || effect_admitted)
            .then(|| node_ref.cloned())
            .flatten();
        if let Some(log) = self.mutation_log.as_mut() {
            if log.current_rule.is_some() {
                log.current_rule_nodes.insert(nid);
                if rule_needs_before {
                    if rule_admitted {
                        log.current_rule_snapshot_bytes += rule_estimate;
                        log.current_rule_before_nodes.insert(nid, node.clone());
                    } else {
                        log.current_rule_values_truncated = true;
                    }
                }
            }
            if log.current_rule_effect_index.is_some() {
                log.current_rule_effect_touched = true;
                if log.rule_effect_target_attribution_enabled && !log.current_rule_effect_node_targets.contains(&nid) {
                    let effect_objects = log.current_rule_effect_node_targets.len() + log.current_rule_effect_edge_targets.len();
                    if effect_objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                        && log.current_rule_effect_target_event_objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                        && log.rule_write_effect_snapshot_objects < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS {
                        log.current_rule_effect_node_targets.insert(nid);
                        log.current_rule_effect_target_event_objects += 1;
                        log.rule_write_effect_snapshot_objects += 1;
                    } else { log.current_rule_effect_values_truncated = true; }
                }
                if effect_needs_before {
                    if effect_admitted {
                        log.current_rule_effect_snapshot_bytes += effect_estimate;
                        log.current_rule_effect_before_nodes.insert(nid, node.clone());
                    } else {
                        log.current_rule_effect_values_truncated = true;
                    }
                }
            }
            log.changed_nodes.insert(nid);
            if let Some(node_type) = node_type {
                log.node_types.entry(nid).or_insert(node_type);
            }
            if let (Some(before), Some(node)) = (log.before_nodes.as_mut(), node.as_ref()) {
                before.entry(nid).or_insert_with(|| Some(node.clone()));
            }
            if log.phase_active {
                if let Some(phase) = log.phase_before_nodes.as_mut() {
                    phase.entry(nid).or_insert_with(|| node.clone());
                }
            }
        }
    }

    fn log_node_added(&mut self, nid: NodeID) {
        let node_type = self
            .nodes
            .get(nid.0 as usize)
            .and_then(|slot| slot.as_ref())
            .map(|node| node.type_);
        if let Some(log) = self.mutation_log.as_mut() {
            if log.current_rule_effect_index.is_some() {
                log.current_rule_effect_touched = true;
                if log.rule_effect_target_attribution_enabled && !log.current_rule_effect_node_targets.contains(&nid) {
                    let effect_objects = log.current_rule_effect_node_targets.len() + log.current_rule_effect_edge_targets.len();
                    if effect_objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                        && log.current_rule_effect_target_event_objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                        && log.rule_write_effect_snapshot_objects < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS {
                        log.current_rule_effect_node_targets.insert(nid);
                        log.current_rule_effect_target_event_objects += 1;
                        log.rule_write_effect_snapshot_objects += 1;
                    } else { log.current_rule_effect_values_truncated = true; }
                }
                if log.rule_effect_attribution_enabled && !log.current_rule_effect_before_nodes.contains_key(&nid) {
                    let objects = log.current_rule_effect_before_nodes.len() + log.current_rule_effect_before_edges.len();
                    if objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                        && log.current_rule_effect_total_objects.saturating_add(objects) < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                        && log.rule_write_effect_snapshot_objects.saturating_add(log.current_rule_effect_total_objects).saturating_add(objects) < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS
                    { log.current_rule_effect_before_nodes.insert(nid, None); }
                    else { log.current_rule_effect_values_truncated = true; }
                }
            }
            if log.current_rule.is_some() {
                log.current_rule_nodes.insert(nid);
                if !log.current_rule_before_nodes.contains_key(&nid) {
                    let objects = log.current_rule_before_nodes.len() + log.current_rule_before_edges.len();
                    if objects < MAX_RULE_EVENT_SNAPSHOT_OBJECTS
                        && log.rule_write_snapshot_objects.saturating_add(objects) < MAX_RULE_SNAPSHOT_OBJECTS
                    {
                        log.current_rule_before_nodes.insert(nid, None);
                    } else {
                        log.current_rule_values_truncated = true;
                    }
                }
            }
            log.changed_nodes.insert(nid);
            if let Some(node_type) = node_type {
                log.node_types.entry(nid).or_insert(node_type);
            }
            if let Some(before) = log.before_nodes.as_mut() {
                before.entry(nid).or_insert(None);
            }
            if log.phase_active {
                if let Some(phase) = log.phase_before_nodes.as_mut() {
                    phase.entry(nid).or_insert(None);
                }
            }
        }
    }

    fn log_edge_before(&mut self, key: EdgeKey) {
        let before_ref = self.edge_idx_unscoped(key.src, key.edge_type, key.tgt)
            .map(|idx| self.edge_attrs(idx));
        let (rule_needs_before, rule_admitted, rule_estimate) = self
            .mutation_log
            .as_ref()
            .filter(|log| log.current_rule.is_some())
            .map(|log| {
                let needs = !log.current_rule_before_edges.contains_key(&key);
                let objects = log.current_rule_before_nodes.len() + log.current_rule_before_edges.len();
                let report_bytes = log.rule_write_snapshot_bytes.saturating_add(log.current_rule_snapshot_bytes);
                let byte_limit = (MAX_RULE_EVENT_SNAPSHOT_BYTES / 2)
                    .saturating_sub(log.current_rule_snapshot_bytes)
                    .min((MAX_RULE_SNAPSHOT_BYTES / 2).saturating_sub(report_bytes));
                let estimate = attrs_snapshot_payload_bytes(before_ref, byte_limit);
                let admitted = needs
                    && objects < MAX_RULE_EVENT_SNAPSHOT_OBJECTS
                    && log.rule_write_snapshot_objects.saturating_add(objects) < MAX_RULE_SNAPSHOT_OBJECTS
                    && estimate.is_some();
                (needs, admitted, estimate.unwrap_or(0))
            })
            .unwrap_or((false, false, 0));
        let (effect_needs_before, effect_admitted, effect_estimate) = self
            .mutation_log
            .as_ref()
            .filter(|log| log.rule_effect_attribution_enabled && log.current_rule_effect_index.is_some())
            .map(|log| {
                let needs = !log.current_rule_effect_before_edges.contains_key(&key);
                let objects = log.current_rule_effect_before_nodes.len() + log.current_rule_effect_before_edges.len();
                let event_bytes = log.current_rule_effect_total_bytes.saturating_add(log.current_rule_effect_snapshot_bytes);
                let report_bytes = log.rule_write_effect_snapshot_bytes.saturating_add(event_bytes);
                let byte_limit = (MAX_RULE_EFFECT_EVENT_SNAPSHOT_BYTES / 2).saturating_sub(event_bytes)
                    .min((MAX_RULE_EFFECT_SNAPSHOT_BYTES / 2).saturating_sub(report_bytes));
                let estimate = attrs_snapshot_payload_bytes(before_ref, byte_limit);
                let admitted = needs && objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                    && log.current_rule_effect_total_objects.saturating_add(objects) < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                    && log.rule_write_effect_snapshot_objects.saturating_add(log.current_rule_effect_total_objects).saturating_add(objects) < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS
                    && estimate.is_some();
                (needs, admitted, estimate.unwrap_or(0))
            })
            .unwrap_or((false, false, 0));
        let needs_other_before = self.mutation_log.as_ref().is_some_and(|log| {
            log.before_edges.is_some() || log.phase_active
        });
        let before_state = (needs_other_before || rule_admitted || effect_admitted)
            .then(|| before_ref.cloned())
            .flatten();
        if let Some(log) = self.mutation_log.as_mut() {
            if log.current_rule_effect_index.is_some() {
                log.current_rule_effect_touched = true;
                if log.rule_effect_target_attribution_enabled && !log.current_rule_effect_edge_targets.contains(&key) {
                    let effect_objects = log.current_rule_effect_node_targets.len() + log.current_rule_effect_edge_targets.len();
                    if effect_objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                        && log.current_rule_effect_target_event_objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                        && log.rule_write_effect_snapshot_objects < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS {
                        log.current_rule_effect_edge_targets.insert(key);
                        log.current_rule_effect_target_event_objects += 1;
                        log.rule_write_effect_snapshot_objects += 1;
                    } else { log.current_rule_effect_values_truncated = true; }
                }
                if effect_needs_before {
                    if effect_admitted {
                        log.current_rule_effect_snapshot_bytes += effect_estimate;
                        log.current_rule_effect_before_edges.insert(key, before_state.clone());
                    } else { log.current_rule_effect_values_truncated = true; }
                }
            }
            if log.current_rule.is_some() {
                log.current_rule_edges.insert(key);
                log.current_rule_nodes.insert(key.src);
                log.current_rule_nodes.insert(key.tgt);
                if rule_needs_before {
                    if rule_admitted {
                        log.current_rule_snapshot_bytes += rule_estimate;
                        log.current_rule_before_edges.insert(key, before_state.clone());
                    } else {
                        log.current_rule_values_truncated = true;
                    }
                }
            }
            if let Some(before) = log.before_edges.as_mut() {
                before.entry(key).or_insert_with(|| before_state.clone());
            }
            if log.phase_active {
                if let Some(phase) = log.phase_before_edges.as_mut() {
                    phase.entry(key).or_insert(before_state);
                }
            }
        }
    }

    fn log_edge_mutation(&mut self, key: EdgeKey) {
        if let Some(log) = self.mutation_log.as_mut() {
            if log.current_rule_effect_index.is_some() {
                log.current_rule_effect_touched = true;
                if log.rule_effect_target_attribution_enabled && !log.current_rule_effect_edge_targets.contains(&key) {
                    let effect_objects = log.current_rule_effect_node_targets.len() + log.current_rule_effect_edge_targets.len();
                    if effect_objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                        && log.current_rule_effect_target_event_objects < MAX_RULE_EFFECT_EVENT_SNAPSHOT_OBJECTS
                        && log.rule_write_effect_snapshot_objects < MAX_RULE_EFFECT_SNAPSHOT_OBJECTS {
                        log.current_rule_effect_edge_targets.insert(key);
                        log.current_rule_effect_target_event_objects += 1;
                        log.rule_write_effect_snapshot_objects += 1;
                    } else { log.current_rule_effect_values_truncated = true; }
                }
            }
            if log.current_rule.is_some() {
                log.current_rule_edges.insert(key);
                log.current_rule_nodes.insert(key.src);
                log.current_rule_nodes.insert(key.tgt);
            }
            log.changed_edges.insert(key);
            log.changed_nodes.insert(key.src);
            log.changed_nodes.insert(key.tgt);
        }
    }

    pub fn node(&self, nid: NodeID) -> &NodeData {
        self.nodes[nid.0 as usize]
            .as_ref()
            .expect("node id refers to a freed slot")
    }

    pub fn node_mut(&mut self, nid: NodeID) -> &mut NodeData {
        self.bump_mutation_version();
        self.log_node_mutation(nid);
        self.nodes[nid.0 as usize]
            .as_mut()
            .expect("node id refers to a freed slot")
    }

    pub fn has_node(&self, nid: NodeID) -> bool {
        self.nodes
            .get(nid.0 as usize)
            .map(|s| s.is_some())
            .unwrap_or(false)
    }

    pub fn edge(&self, idx: EdgeIdx) -> &EdgeData {
        assert!(
            self.edge_read_scope
                .as_ref()
                .map_or(true, |scope| scope.visible_edge_set.contains(&idx)),
            "edge idx is outside the active experiment read scope"
        );
        self.edges[idx.0 as usize]
            .as_ref()
            .expect("edge idx refers to a freed slot")
    }

    pub fn has_edge(&self, src: NodeID, edge_type: Sym, tgt: NodeID) -> bool {
        self.edge_idx(src, edge_type, tgt).is_some()
    }

    /// Low-degree buckets use a contiguous scan; high-degree buckets use
    /// their target index. This preserves the sparse-graph memory profile
    /// while avoiding quadratic duplicate checks on hubs.
    pub fn edge_idx(&self, src: NodeID, edge_type: Sym, tgt: NodeID) -> Option<EdgeIdx> {
        if let Some(scope) = &self.edge_read_scope {
            let candidates = scope.out_by_type.get(&(src, edge_type))?;
            return candidates.iter().find_map(|idx| {
                self.edges
                    .get(idx.0 as usize)
                    .and_then(Option::as_ref)
                    .filter(|edge| edge.tgt == tgt)
                    .map(|_| *idx)
            });
        }
        self.edge_idx_unscoped(src, edge_type, tgt)
    }

    fn edge_idx_unscoped(&self, src: NodeID, edge_type: Sym, tgt: NodeID) -> Option<EdgeIdx> {
        if let Some(index) = self.out_by_type_target_index.get(&(src, edge_type)) {
            return index.get(&tgt).copied();
        }
        let candidates = self.out_by_type.get(&(src, edge_type))?;
        for idx in candidates {
            if let Some(ed) = self.edges.get(idx.0 as usize).and_then(|s| s.as_ref()) {
                if ed.tgt == tgt {
                    return Some(*idx);
                }
            }
        }
        None
    }

    /// Iterate nodes (all, or of a specific type). Snapshot-style:
    /// the index Vec is cloned at iter start so concurrent inserts
    /// don't invalidate iteration (matches Python's tuple-snapshot
    /// behaviour).
    pub fn nodes_of_type(&self, type_: Sym) -> Vec<NodeID> {
        self.by_type.get(&type_).map(TypeNodeIndex::nodes).unwrap_or_default()
    }

    /// Count live members without allocating or visiting tombstones.
    pub fn node_count_of_type(&self, type_: Sym) -> usize {
        self.by_type.get(&type_).map_or(0, |index| index.live_len)
    }

    pub fn all_nodes(&self) -> Vec<NodeID> {
        let mut out = Vec::with_capacity(self.node_count());
        for (i, slot) in self.nodes.iter().enumerate() {
            if slot.is_some() {
                out.push(NodeID(i as u32));
            }
        }
        out
    }

    /// Out-edges, optionally restricted to `edge_type`. Returns the
    /// snapshot Vec of EdgeIdx; deleted edges (whose slot has been
    /// recycled) are filtered by `edge()`-lookup at the call site.
    pub fn out_edges_idx(&self, nid: NodeID, edge_type: Option<Sym>) -> Vec<EdgeIdx> {
        self.out_edges_slice(nid, edge_type).to_vec()
    }

    pub fn in_edges_idx(&self, nid: NodeID, edge_type: Option<Sym>) -> Vec<EdgeIdx> {
        self.in_edges_slice(nid, edge_type).to_vec()
    }

    /// Zero-alloc slice into the adjacency table. The previous
    /// `out_edges_idx` cloned the SmallVec into a fresh Vec on every
    /// `Neighbours` call (millions of times per Conway tick); the
    /// slice form skips that. Returns `&[]` if the (node, edge_type)
    /// has no entry. The slice is borrowed from `out_by_type` /
    /// `out`; the borrow's lifetime is the graph's. Iteration paths
    /// that don't mutate the graph between read and use take the
    /// slice; paths that may mutate (rule effects) take the owned Vec.
    pub fn out_edges_slice(&self, nid: NodeID, edge_type: Option<Sym>) -> &[EdgeIdx] {
        if let Some(scope) = &self.edge_read_scope {
            return match edge_type {
                Some(et) => scope
                    .out_by_type
                    .get(&(nid, et))
                    .map(|v| v.as_slice())
                    .unwrap_or(&[]),
                None => scope.out.get(&nid).map(|v| v.as_slice()).unwrap_or(&[]),
            };
        }
        match edge_type {
            Some(et) => self
                .out_by_type
                .get(&(nid, et))
                .map(|v| v.as_slice())
                .unwrap_or(&[]),
            None => self
                .out
                .get(nid.0 as usize)
                .map(|v| v.as_slice())
                .unwrap_or(&[]),
        }
    }

    pub fn in_edges_slice(&self, nid: NodeID, edge_type: Option<Sym>) -> &[EdgeIdx] {
        if let Some(scope) = &self.edge_read_scope {
            return match edge_type {
                Some(et) => scope
                    .in_by_type
                    .get(&(nid, et))
                    .map(|v| v.as_slice())
                    .unwrap_or(&[]),
                None => scope.in_.get(&nid).map(|v| v.as_slice()).unwrap_or(&[]),
            };
        }
        match edge_type {
            Some(et) => self
                .in_by_type
                .get(&(nid, et))
                .map(|v| v.as_slice())
                .unwrap_or(&[]),
            None => self
                .in_
                .get(nid.0 as usize)
                .map(|v| v.as_slice())
                .unwrap_or(&[]),
        }
    }

    /// Convenience: out-neighbours (tgt of each out-edge), optionally
    /// restricted to `edge_type`. Yields NodeIDs directly — no
    /// intermediate Edge struct, which is what `Neighbours`-Term wants.
    pub fn neighbours(&self, nid: NodeID, edge_type: Option<Sym>) -> Vec<NodeID> {
        self.out_edges_slice(nid, edge_type)
            .iter()
            .filter_map(|idx| self.edges[idx.0 as usize].as_ref().map(|e| e.tgt))
            .collect()
    }

    pub fn in_neighbours(&self, nid: NodeID, edge_type: Option<Sym>) -> Vec<NodeID> {
        self.in_edges_slice(nid, edge_type)
            .iter()
            .filter_map(|idx| self.edges[idx.0 as usize].as_ref().map(|e| e.src))
            .collect()
    }

    // --- mutation (gated through Substrate / Π) ---

    pub fn insert_node(&mut self, type_: Sym, attrs: impl Into<Attrs>) -> NodeID {
        self.bump_mutation_version();
        let attrs: Attrs = attrs.into();
        // Snapshot attrs for indexing before we move them into the slab.
        let attrs_for_index = attrs.clone();
        let data = NodeData { type_, attrs };
        let nid = if let Some(slot) = self.node_freelist.pop() {
            self.nodes[slot as usize] = Some(data);
            NodeID(slot)
        } else {
            let idx = self.nodes.len() as u32;
            self.nodes.push(Some(data));
            self.out.push(SmallVec::new());
            self.in_.push(SmallVec::new());
            NodeID(idx)
        };
        // Grow out/in slabs if we recycled a slot at the high-water mark.
        while self.out.len() <= nid.0 as usize {
            self.out.push(SmallVec::new());
        }
        while self.in_.len() <= nid.0 as usize {
            self.in_.push(SmallVec::new());
        }
        self.add_node_to_type(type_, nid);
        // Maintain declared attr indices — Phase 7b. No-op if no index
        // is declared for any (type_, attr_key) on this node.
        if !self.attr_indices.is_empty() {
            self.index_node(nid, type_, &attrs_for_index);
        }
        self.log_node_added(nid);
        nid
    }

    pub fn insert_edge(
        &mut self,
        src: NodeID,
        edge_type: Sym,
        tgt: NodeID,
        attrs: impl Into<Attrs>,
    ) -> Result<EdgeIdx, EdgeInsertError> {
        let attrs: Attrs = attrs.into();
        if !self.has_node(src) {
            return Err(EdgeInsertError::MissingSrc(src));
        }
        if !self.has_node(tgt) {
            return Err(EdgeInsertError::MissingTgt(tgt));
        }
        let key = EdgeKey {
            src,
            edge_type,
            tgt,
        };
        if self
            .mutation_log
            .as_ref()
            .is_some_and(|log| log.before_edges.is_some() || log.current_rule.is_some())
        {
            self.log_edge_before(key);
        }
        self.bump_mutation_version();
        let store_attrs = |idx: EdgeIdx, this: &mut Self, attrs: Attrs| {
            if attrs.is_empty() {
                this.edge_attrs.remove(&idx);
            } else {
                this.edge_attrs.insert(idx, attrs);
            }
        };
        if let Some(existing) = self.edge_idx(src, edge_type, tgt) {
            // Python's `_insert_edge` overwrites attrs silently; replicate.
            self.edges[existing.0 as usize] = Some(EdgeData {
                src,
                edge_type,
                tgt,
            });
            store_attrs(existing, self, attrs);
            self.log_edge_mutation(EdgeKey {
                src,
                edge_type,
                tgt,
            });
            return Ok(existing);
        }
        // An edge hidden by the inherited aperture can be recreated by a
        // branch rule. Reuse its underlying slot/index instead of storing a
        // duplicate triple, but make it visible in the branch-local view.
        if self.edge_read_scope.is_some() {
            if let Some(existing) = self.edge_idx_unscoped(src, edge_type, tgt) {
                self.bump_mutation_version();
                self.edges[existing.0 as usize] = Some(EdgeData {
                    src,
                    edge_type,
                    tgt,
                });
                store_attrs(existing, self, attrs);
                self.edge_read_scope.as_mut().expect("scope checked")
                    .insert(existing, EdgeKey { src, edge_type, tgt });
                self.log_edge_mutation(EdgeKey { src, edge_type, tgt });
                if self.log_edge_writes {
                    self.edge_write_log.push((src, edge_type, tgt));
                }
                return Ok(existing);
            }
        }
        if self.log_edge_writes {
            self.edge_write_log.push((src, edge_type, tgt));
        }
        let data = EdgeData {
            src,
            edge_type,
            tgt,
        };
        let idx = if let Some(slot) = self.edge_freelist.pop() {
            self.edges[slot as usize] = Some(data);
            EdgeIdx(slot)
        } else {
            let i = self.edges.len() as u32;
            self.edges.push(Some(data));
            EdgeIdx(i)
        };
        self.out[src.0 as usize].push(idx);
        self.in_[tgt.0 as usize].push(idx);
        self.out_by_type
            .get_or_default_mut((src, edge_type))
            .push(idx);
        let bucket_key = (src, edge_type);
        let bucket = self
            .out_by_type
            .get(&bucket_key)
            .expect("inserted out-by-type bucket");
        if bucket.len() == OUT_BY_TYPE_HASH_THRESHOLD {
            let targets: Vec<(NodeID, EdgeIdx)> = bucket
                .iter()
                .filter_map(|edge_idx| {
                    self.edges
                        .get(edge_idx.0 as usize)
                        .and_then(Option::as_ref)
                        .map(|edge| (edge.tgt, *edge_idx))
                })
                .collect();
            self.out_by_type_target_index
                .insert(bucket_key, targets.into_iter().collect());
        } else if bucket.len() > OUT_BY_TYPE_HASH_THRESHOLD {
            self.out_by_type_target_index
                .get_mut(&bucket_key)
                .expect("high-degree bucket has target index")
                .insert(tgt, idx);
        }
        self.in_by_type
            .get_or_default_mut((tgt, edge_type))
            .push(idx);
        self.edges_by_type.entry(edge_type).or_default().push(idx);
        if let Some(scope) = self.edge_read_scope.as_mut() {
            scope.insert(
                idx,
                EdgeKey {
                    src,
                    edge_type,
                    tgt,
                },
            );
        }
        store_attrs(idx, self, attrs);
        self.log_edge_mutation(EdgeKey {
            src,
            edge_type,
            tgt,
        });
        Ok(idx)
    }

    /// Add an edge for a search branch and return the exact operation needed
    /// to restore caller state. An edge hidden by the active read scope is
    /// revealed for the branch, with its prior attributes retained in undo.
    pub fn insert_temporary_edge(
        &mut self,
        src: NodeID,
        edge_type: Sym,
        tgt: NodeID,
    ) -> Result<TemporaryEdgeUndo, EdgeInsertError> {
        self.insert_temporary_edge_with_attrs(src, edge_type, tgt, Attrs::default())
    }

    /// Add or reveal an edge for a temporary branch, writing `attrs` while
    /// retaining the exact prior visibility and attributes for rollback.
    pub fn insert_temporary_edge_with_attrs(
        &mut self,
        src: NodeID,
        edge_type: Sym,
        tgt: NodeID,
        attrs: impl Into<Attrs>,
    ) -> Result<TemporaryEdgeUndo, EdgeInsertError> {
        let attrs = attrs.into();
        if !self.has_node(src) {
            return Err(EdgeInsertError::MissingSrc(src));
        }
        if !self.has_node(tgt) {
            return Err(EdgeInsertError::MissingTgt(tgt));
        }
        if self.edge_idx(src, edge_type, tgt).is_some() {
            return Ok(TemporaryEdgeUndo::Existing);
        }
        if let Some(idx) = self.edge_idx_unscoped(src, edge_type, tgt) {
            let old_attrs = self.edge_attrs(idx).clone();
            let key = EdgeKey { src, edge_type, tgt };
            self.log_edge_before(key);
            self.edge_read_scope.as_mut().expect("hidden edge requires scope")
                .insert(idx, key);
            if attrs.is_empty() { self.edge_attrs.remove(&idx); }
            else { self.edge_attrs.insert(idx, attrs); }
            self.bump_mutation_version();
            if self.log_edge_writes {
                self.edge_write_log.push((src, edge_type, tgt));
            }
            self.log_edge_mutation(key);
            return Ok(TemporaryEdgeUndo::Revealed { key, attrs: old_attrs });
        }
        let idx = self.insert_edge(src, edge_type, tgt, attrs)?;
        Ok(TemporaryEdgeUndo::Inserted(idx))
    }

    /// Restore a temporary search branch edge. Caller-visible edges remain
    /// untouched; a revealed edge is hidden again with its original attrs.
    pub fn undo_temporary_edge(&mut self, undo: TemporaryEdgeUndo) {
        match undo {
            TemporaryEdgeUndo::Existing => {}
            TemporaryEdgeUndo::Inserted(idx) => { self.delete_edge(idx); }
            TemporaryEdgeUndo::Revealed { key, attrs } => {
                // A later rule effect may delete this revealed edge. During
                // reverse replay that deletion is restored first, potentially
                // at a different slot, so resolve the structural key again.
                let Some(idx) = self.edge_idx_unscoped(key.src, key.edge_type, key.tgt) else {
                    return;
                };
                self.log_edge_before(key);
                self.edge_read_scope.as_mut().expect("revealed edge scope remains active")
                    .remove(idx, key);
                if attrs.is_empty() { self.edge_attrs.remove(&idx); }
                else { self.edge_attrs.insert(idx, attrs); }
                self.bump_mutation_version();
                self.log_edge_mutation(key);
            }
        }
    }

    pub fn delete_edge(&mut self, idx: EdgeIdx) -> Option<EdgeData> {
        if self
            .mutation_log
            .as_ref()
            .is_some_and(|log| log.before_edges.is_some() || log.current_rule.is_some())
        {
            if let Some(data) = self.edges.get(idx.0 as usize).and_then(Option::as_ref) {
                self.log_edge_before(data.key());
            }
        }
        let slot = self.edges.get_mut(idx.0 as usize)?;
        let data = slot.take()?;
        self.bump_mutation_version();
        let key = data.key();
        if self.log_edge_deletes {
            self.edge_delete_log.push((key.src, key.edge_type, key.tgt));
        }
        if let Some(scope) = self.edge_read_scope.as_mut() {
            scope.remove(idx, key);
        }
        self.log_edge_mutation(key);
        // Remove from every index. SmallVec.retain is O(n) but n is tiny;
        // for the giant-adjacency edge case a swap_remove pattern would
        // help, but profile first.
        if let Some(v) = self.out.get_mut(key.src.0 as usize) {
            v.retain(|e| *e != idx);
        }
        if let Some(v) = self.in_.get_mut(key.tgt.0 as usize) {
            v.retain(|e| *e != idx);
        }
        let out_bucket_key = (key.src, key.edge_type);
        if let Some(index) = self.out_by_type_target_index.get_mut(&out_bucket_key) {
            index.remove(&key.tgt);
        }
        let mut out_bucket_len = None;
        if let Some(v) = self.out_by_type.get_mut(&out_bucket_key) {
            v.retain(|e| *e != idx);
            out_bucket_len = Some(v.len());
        }
        if out_bucket_len.is_some_and(|len| len < OUT_BY_TYPE_HASH_THRESHOLD) {
            self.out_by_type_target_index.remove(&out_bucket_key);
        }
        if let Some(v) = self.in_by_type.get_mut(&(key.tgt, key.edge_type)) {
            v.retain(|e| *e != idx);
        }
        if let Some(v) = self.edges_by_type.get_mut(&key.edge_type) {
            v.retain(|e| *e != idx);
        }
        // Block 192000: the `edges_by_type[et]` array just shifted, so every
        // semi-naive cursor over `et` is now stale. Bump THIS type's delete
        // version (not a global counter) so only cursors reading `et` invalidate.
        *self
            .edge_delete_version_by_type
            .entry(key.edge_type)
            .or_insert(0) += 1;
        self.edge_delete_generation = self.edge_delete_generation.saturating_add(1);
        self.edge_attrs.remove(&idx);
        self.edge_freelist.push(idx.0);
        Some(data)
    }

    /// Delete a batch of edges while preserving the stable order of every
    /// adjacency vector. Each touched vector is compacted once, rather than
    /// once per edge. This is intended for bulk teardown (for example, node
    /// deletion or a caller-supplied edge batch); single-edge mutation keeps
    /// using `delete_edge`.
    pub fn delete_edges_batch(&mut self, indices: &[EdgeIdx]) -> Vec<EdgeData> {
        let mut visited = FxHashSet::default();
        let mut removed_ids = FxHashSet::default();
        let mut removed = Vec::with_capacity(indices.len());
        for &idx in indices {
            if !visited.insert(idx) {
                continue;
            }
            if self
                .mutation_log
                .as_ref()
                .is_some_and(|log| log.before_edges.is_some() || log.current_rule.is_some())
            {
                if let Some(data_ref) = self.edges.get(idx.0 as usize).and_then(Option::as_ref) {
                    let key = data_ref.key();
                    self.log_edge_before(key);
                }
            }
            let Some(data) = self.edges.get_mut(idx.0 as usize).and_then(Option::take) else {
                continue;
            };
            self.bump_mutation_version();
            if let Some(scope) = self.edge_read_scope.as_mut() {
                scope.remove(idx, data.key());
            }
            self.log_edge_mutation(data.key());
            self.edge_attrs.remove(&idx);
            self.edge_freelist.push(idx.0);
            removed_ids.insert(idx);
            removed.push((idx, data));
        }
        if removed.is_empty() {
            return Vec::new();
        }

        let mut out_nodes = FxHashSet::default();
        let mut in_nodes = FxHashSet::default();
        let mut out_buckets = FxHashSet::default();
        let mut in_buckets = FxHashSet::default();
        let mut edge_types = FxHashSet::default();
        for (_, edge) in &removed {
            out_nodes.insert(edge.src);
            in_nodes.insert(edge.tgt);
            out_buckets.insert((edge.src, edge.edge_type));
            in_buckets.insert((edge.tgt, edge.edge_type));
            edge_types.insert(edge.edge_type);
            if let Some(index) = self
                .out_by_type_target_index
                .get_mut(&(edge.src, edge.edge_type))
            {
                index.remove(&edge.tgt);
            }
        }

        for node in out_nodes {
            if let Some(edges) = self.out.get_mut(node.0 as usize) {
                edges.retain(|edge| !removed_ids.contains(edge));
            }
        }
        for node in in_nodes {
            if let Some(edges) = self.in_.get_mut(node.0 as usize) {
                edges.retain(|edge| !removed_ids.contains(edge));
            }
        }
        for bucket_key in out_buckets {
            let remaining = if let Some(edges) = self.out_by_type.get_mut(&bucket_key) {
                edges.retain(|edge| !removed_ids.contains(edge));
                Some(edges.len())
            } else {
                None
            };
            if remaining.is_some_and(|len| len < OUT_BY_TYPE_HASH_THRESHOLD) {
                self.out_by_type_target_index.remove(&bucket_key);
            }
        }
        for bucket_key in in_buckets {
            if let Some(edges) = self.in_by_type.get_mut(&bucket_key) {
                edges.retain(|edge| !removed_ids.contains(edge));
            }
        }
        for edge_type in edge_types {
            if let Some(edges) = self.edges_by_type.get_mut(&edge_type) {
                edges.retain(|edge| !removed_ids.contains(edge));
            }
        }

        for (_, edge) in &removed {
            *self
                .edge_delete_version_by_type
                .entry(edge.edge_type)
                .or_insert(0) += 1;
        }
        self.edge_delete_generation = self
            .edge_delete_generation
            .saturating_add(removed.len() as u64);
        removed.into_iter().map(|(_, edge)| edge).collect()
    }

    /// Read-only view of an edge's attributes. Returns a reference to a
    /// static empty `Attrs` when the edge has no attrs stored, so callers
    /// don't need to handle the "edge has zero attrs" path specially.
    /// O(1) — single hashmap lookup.
    pub fn edge_attrs(&self, idx: EdgeIdx) -> &Attrs {
        self.edge_attrs
            .get(&idx)
            .unwrap_or_else(|| empty_attrs_ref())
    }

    /// Mutable access to an edge's attributes. Creates an empty `Attrs`
    /// entry if none exists yet — call `set_edge_attr_clear` after
    /// removing all attrs if you want to free the entry.
    pub fn edge_attrs_mut(&mut self, idx: EdgeIdx) -> &mut Attrs {
        assert!(
            self.edge_read_scope
                .as_ref()
                .map_or(true, |scope| scope.visible_edge_set.contains(&idx)),
            "edge idx is outside the active experiment read scope"
        );
        self.bump_mutation_version();
        if let Some(edge) = self
            .edges
            .get(idx.0 as usize)
            .and_then(|slot| slot.as_ref())
        {
            let key = edge.key();
            self.log_edge_before(key);
            self.log_edge_mutation(key);
        }
        self.edge_attrs.entry(idx).or_default()
    }

    pub fn delete_node(&mut self, nid: NodeID) -> Option<NodeData> {
        if !self.has_node(nid) {
            return None;
        }
        self.log_node_mutation(nid);
        // Cascade: delete every adjacent edge first so the indices stay
        // consistent.
        let mut incident: Vec<EdgeIdx> = self.out[nid.0 as usize].iter().copied().collect();
        incident.extend(self.in_[nid.0 as usize].iter().copied());
        self.delete_edges_batch(&incident);
        let data = self.nodes[nid.0 as usize].take()?;
        self.bump_mutation_version();
        // Remove from the by_type index. Same retain rationale.
        self.remove_node_from_type(data.type_, nid);
        // Phase 7b: drop from any declared attr indices.
        if !self.attr_indices.is_empty() {
            self.unindex_node(nid, data.type_, &data.attrs);
        }
        self.node_freelist.push(nid.0);
        Some(data)
    }

    pub fn set_node_attr(&mut self, nid: NodeID, key: Sym, value: Value) {
        let node_type = self.node(nid).type_;
        // Phase 7b: index maintenance. If `(type, key)` is indexed, we
        // need to remove the node from the old-value bucket before
        // overwriting the attr, then add to the new bucket.
        let indexed = self.attr_indices.contains_key(&(node_type, key));
        let old_value = if indexed {
            self.node(nid).attrs.get(&key).cloned()
        } else {
            None
        };
        self.node_mut(nid).attrs.insert(key, value.clone());
        // block 292000: log rule-effect attr writes for frontier-incremental
        // predicate retraction — gated, so default (flag off) is byte/cost-identical.
        if self.log_attr_writes {
            self.attr_write_log.push((nid, key));
        }
        if indexed {
            if let Some(ov) = old_value {
                if let Some(bucket) = self.attr_indices.get_mut(&(node_type, key)) {
                    if let Some(bm) = bucket.get_mut(&ov) {
                        bm.remove(nid.0);
                        if bm.is_empty() {
                            bucket.remove(&ov);
                        }
                    }
                }
            }
            self.attr_indices
                .get_or_default_mut((node_type, key))
                .get_or_default_mut(value)
                .insert(nid.0);
        }
    }

    /// Remove an attribute key entirely from a node (vs `set_node_attr`
    /// which writes a new value). Updates declared attr indices to
    /// drop the node from the value-bucket. Used by the rewrite-rule
    /// undo path so a rolled-back `SetAttr` on a previously-absent
    /// attr leaves the node identical to its pre-rule state.
    pub fn remove_node_attr(&mut self, nid: NodeID, key: Sym) {
        let node_type = self.node(nid).type_;
        let indexed = self.attr_indices.contains_key(&(node_type, key));
        let old = self.node_mut(nid).attrs.remove(&key);
        if indexed {
            if let Some(ov) = old {
                if let Some(bucket) = self.attr_indices.get_mut(&(node_type, key)) {
                    if let Some(bm) = bucket.get_mut(&ov) {
                        bm.remove(nid.0);
                        if bm.is_empty() {
                            bucket.remove(&ov);
                        }
                    }
                }
            }
        }
    }

    pub fn set_node_type(&mut self, nid: NodeID, new_type: Sym) {
        let old = self.node(nid).type_;
        if old == new_type {
            return;
        }
        let attrs = if self.attr_indices.is_empty() {
            None
        } else {
            Some(self.node(nid).attrs.clone())
        };
        self.remove_node_from_type(old, nid);
        // Use the node's before-image to remove only its old-value buckets,
        // then re-index the unchanged attributes under the new type.
        if let Some(attrs) = &attrs {
            self.unindex_node(nid, old, attrs);
        }
        self.node_mut(nid).type_ = new_type;
        self.add_node_to_type(new_type, nid);
        if let Some(attrs) = &attrs {
            self.index_node(nid, new_type, attrs);
        }
    }

    // --- diagnostics ---

    pub fn node_count(&self) -> usize {
        self.nodes.iter().filter(|s| s.is_some()).count()
    }

    /// Next identifier under experiment adoption's current allocation policy:
    /// one greater than the greatest live NodeID (zero for an empty graph).
    /// This scans node slots without serializing attributes or any edges.
    pub fn next_live_node_id(&self) -> u64 {
        self.iter_nodes()
            .map(|(nid, _)| u64::from(nid.0) + 1)
            .max()
            .unwrap_or(0)
    }

    pub fn edge_count(&self) -> usize {
        if let Some(scope) = &self.edge_read_scope {
            return scope.visible_edge_set.len();
        }
        self.edges.iter().filter(|s| s.is_some()).count()
    }

    /// Internal accessor for persistence — yields (NodeID, &NodeData)
    /// over the live slabs, skipping tombstones.
    pub fn iter_nodes(&self) -> impl Iterator<Item = (NodeID, &NodeData)> {
        self.nodes
            .iter()
            .enumerate()
            .filter_map(|(i, slot)| slot.as_ref().map(|d| (NodeID(i as u32), d)))
    }

    pub fn iter_edges(&self) -> Box<dyn Iterator<Item = (EdgeIdx, &EdgeData)> + '_> {
        if let Some(scope) = &self.edge_read_scope {
            Box::new(scope.visible_edges.iter().filter_map(|idx| {
                self.edges
                    .get(idx.0 as usize)
                    .and_then(Option::as_ref)
                    .map(|edge| (*idx, edge))
            }))
        } else {
            Box::new(
                self.edges
                    .iter()
                    .enumerate()
                    .filter_map(|(i, slot)| slot.as_ref().map(|edge| (EdgeIdx(i as u32), edge))),
            )
        }
    }

    /// A hash of the graph's ENTIRE mutable state — every live node
    /// (id, type, attrs) and every live edge (src, type, tgt, attrs).
    ///
    /// WHY THIS EXISTS: `run_rules` terminates on EXACT value equality,
    /// which a float relaxation generically cannot reach — a contraction's
    /// fixed point is usually not representable in float64, so the iteration
    /// lands in a PERIOD-2 orbit between the two nearest floats and dithers
    /// there forever (measured: 4.0 ULP at connectivity 4, 1.0 ULP at 8, on
    /// a sheet settled to 1e-16). A period-2 orbit IS a fixed point of the
    /// 2-step map, and a repeated state under a DETERMINISTIC map proves the
    /// trajectory can never reach anything new. So the honest termination
    /// test is not "did the state stop changing" (unsatisfiable) but "has
    /// this exact state been seen before" — which needs EXACT equality and
    /// NO TOLERANCE, hence no epsilon and no magic number (PROTOCOL §13).
    ///
    /// ORDER-INDEPENDENCE IS LOAD-BEARING, NOT A STYLE CHOICE. `Attrs` is a
    /// `Vec` whose `remove` is a `swap_remove`, so two LOGICALLY IDENTICAL
    /// attr sets can be stored in different orders; node/edge slab order can
    /// likewise differ after freelist reuse. Hashing in iteration order would
    /// therefore hash equal states differently and MISS the cycle. Every fold
    /// below is `wrapping_add` over a per-entry hash that already includes its
    /// own key/id, so the combine is commutative and the fingerprint depends
    /// only on the state's CONTENT.
    ///
    /// A hash collision would end a run early; at 64 bits over the ~1e5
    /// states a settling loop visits, that is ~2.7e-10 by birthday bound.
    /// The property is probabilistic, and that is stated rather than hidden.
    pub fn state_fingerprint(&self) -> u64 {
        use std::hash::{Hash, Hasher};

        fn attrs_hash(attrs: &Attrs) -> u64 {
            // XOR-fold: commutative, so Vec order cannot change the result.
            let mut acc: u64 = 0;
            for (k, v) in attrs.iter() {
                let mut h = rustc_hash::FxHasher::default();
                k.hash(&mut h);
                v.hash(&mut h);
                acc ^= h.finish();
            }
            acc
        }

        let mut total: u64 = 0;
        for (nid, data) in self.iter_nodes() {
            let mut h = rustc_hash::FxHasher::default();
            0u8.hash(&mut h);
            nid.0.hash(&mut h);
            data.type_.hash(&mut h);
            attrs_hash(&data.attrs).hash(&mut h);
            total = total.wrapping_add(h.finish());
        }
        for (idx, e) in self.iter_edges() {
            let mut h = rustc_hash::FxHasher::default();
            1u8.hash(&mut h);
            e.src.0.hash(&mut h);
            e.edge_type.hash(&mut h);
            e.tgt.0.hash(&mut h);
            // Edge attrs are sparse — only hash the populated ones.
            if let Some(a) = self.edge_attrs.get(&idx) {
                attrs_hash(a).hash(&mut h);
            }
            total = total.wrapping_add(h.finish());
        }
        total
    }

    /// Restore from persistence with explicit NodeID preservation —
    /// callers must hand pre-existing ids back in monotonic order, and
    /// freed slots in between become tombstones (matches Python's
    /// `graph_from_dict` which keeps the original `_next_id` counter).
    pub fn restore_node(&mut self, nid: NodeID, type_: Sym, attrs: impl Into<Attrs>) {
        self.bump_mutation_version();
        let idx = nid.0 as usize;
        let attrs: Attrs = attrs.into();
        // Restoring a live identity replaces its semantic record. Preserve
        // that record as the journal's before-image; treating every restore
        // as an insertion would make a later residual claim the old node was
        // absent. Fresh or tombstoned identities remain additions.
        let replacing_live_node = self.nodes.get(idx).is_some_and(|slot| slot.is_some());
        if replacing_live_node {
            self.log_node_mutation(nid);
        }
        // A restored identity may have been deleted earlier in this graph
        // lifetime. Remove it from the reuse stack before making the slot live,
        // otherwise the next insert_node could pop the same ID and overwrite
        // the restored node. Persistence restores into a fresh graph today, but
        // residual adoption restores into a live graph and needs this invariant.
        self.node_freelist.retain(|slot| *slot != nid.0);
        while self.nodes.len() <= idx {
            self.nodes.push(None);
            self.out.push(SmallVec::new());
            self.in_.push(SmallVec::new());
        }
        if let Some(old) = self.nodes[idx].take() {
            self.remove_node_from_type(old.type_, nid);
            if !self.attr_indices.is_empty() {
                self.unindex_node(nid, old.type_, &old.attrs);
            }
        }
        let attrs_for_index = attrs.clone();
        self.nodes[idx] = Some(NodeData { type_, attrs });
        self.add_node_to_type(type_, nid);
        if !self.attr_indices.is_empty() {
            self.index_node(nid, type_, &attrs_for_index);
        }
        if !replacing_live_node {
            self.log_node_added(nid);
        }
    }

    pub fn restore_edge(
        &mut self,
        src: NodeID,
        edge_type: Sym,
        tgt: NodeID,
        attrs: impl Into<Attrs>,
    ) {
        let _ = self.insert_edge(src, edge_type, tgt, attrs);
    }
}

impl Default for TypedGraph {
    fn default() -> Self {
        Self::new()
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum EdgeInsertError {
    MissingSrc(NodeID),
    MissingTgt(NodeID),
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sym::Interner;

    fn setup() -> (TypedGraph, Interner) {
        (TypedGraph::new(), Interner::new())
    }

    #[test]
    fn temporary_edge_reveals_hidden_edge_then_restores_attributes_and_scope() {
        let (mut g, mut i) = setup();
        let ty = i.intern("edge");
        let attr = i.intern("state");
        let src = g.insert_node(i.intern("N"), Attrs::default());
        let tgt = g.insert_node(i.intern("N"), Attrs::default());
        let idx = g.insert_edge(src, ty, tgt, Attrs(vec![(attr, Value::Int(7))])).unwrap();

        assert_eq!(g.set_focus_edge_scope(&[src], 0), 0);
        assert_eq!(g.edge_idx(src, ty, tgt), None);
        let undo = g.insert_temporary_edge(src, ty, tgt).unwrap();
        assert_eq!(g.edge_idx(src, ty, tgt), Some(idx));
        assert!(g.edge_attrs(idx).is_empty());
        g.undo_temporary_edge(undo);
        assert_eq!(g.edge_idx(src, ty, tgt), None);
        assert_eq!(g.edge_count(), 0);

        g.set_focus_edge_scope(&[], 0);
        assert_eq!(g.edge_idx(src, ty, tgt), Some(idx));
        assert_eq!(g.edge_attrs(idx).get(&attr), Some(&Value::Int(7)));
    }

    #[test]
    fn temporary_edge_with_attrs_restores_hidden_edge_attrs() {
        let (mut g, mut i) = setup();
        let ty = i.intern("edge");
        let attr = i.intern("state");
        let src = g.insert_node(i.intern("N"), Attrs::default());
        let tgt = g.insert_node(i.intern("N"), Attrs::default());
        let idx = g.insert_edge(src, ty, tgt, Attrs(vec![(attr, Value::Int(7))])).unwrap();

        g.set_focus_edge_scope(&[src], 0);
        let undo = g.insert_temporary_edge_with_attrs(
            src, ty, tgt, Attrs(vec![(attr, Value::Int(9))]),
        ).unwrap();
        assert_eq!(g.edge_idx(src, ty, tgt), Some(idx));
        assert_eq!(g.edge_attrs(idx).get(&attr), Some(&Value::Int(9)));
        g.undo_temporary_edge(undo);
        assert_eq!(g.edge_idx(src, ty, tgt), None);

        g.set_focus_edge_scope(&[], 0);
        assert_eq!(g.edge_idx(src, ty, tgt), Some(idx));
        assert_eq!(g.edge_attrs(idx).get(&attr), Some(&Value::Int(7)));
    }

    #[test]
    fn temporary_edge_preserves_visible_existing_and_removes_new_edge() {
        let (mut g, mut i) = setup();
        let ty = i.intern("edge");
        let attr = i.intern("state");
        let src = g.insert_node(i.intern("N"), Attrs::default());
        let tgt = g.insert_node(i.intern("N"), Attrs::default());
        let idx = g.insert_edge(src, ty, tgt, Attrs(vec![(attr, Value::Int(9))])).unwrap();

        let undo = g.insert_temporary_edge(src, ty, tgt).unwrap();
        assert!(matches!(&undo, TemporaryEdgeUndo::Existing));
        g.undo_temporary_edge(undo);
        assert_eq!(g.edge_idx(src, ty, tgt), Some(idx));
        assert_eq!(g.edge_attrs(idx).get(&attr), Some(&Value::Int(9)));

        let other = i.intern("other");
        let undo = g.insert_temporary_edge(src, other, tgt).unwrap();
        assert_eq!(g.edge_count(), 2);
        g.undo_temporary_edge(undo);
        assert_eq!(g.edge_count(), 1);
        assert_eq!(g.edge_idx(src, other, tgt), None);
    }

    #[test]
    fn suspended_mutation_log_preserves_open_rule_effect_metadata_without_speculative_targets() {
        let (mut g, mut i) = setup();
        let nt = i.intern("N");
        let key = i.intern("value");
        let rule = i.intern("observed_rule");
        let speculative = g.insert_node(nt, Attrs::default());
        let committed = g.insert_node(nt, Attrs::default());
        g.begin_mutation_log();
        g.enable_rule_write_attribution();
        g.enable_rule_write_effect_attribution();
        g.begin_rule_write_event(rule, false);
        g.begin_rule_write_effect(7);

        let suspended = g.take_mutation_log();
        g.set_node_attr(speculative, key, Value::Int(1));
        g.restore_mutation_log(suspended);

        // The in-progress event and effect index survived exactly, so the real
        // write is still attributed to its original rule/effect.
        g.set_node_attr(committed, key, Value::Int(2));
        g.finish_rule_write_effect();
        g.finish_rule_write_event(true);
        let log = g.finish_mutation_log();
        assert!(!log.changed_nodes.contains(&speculative));
        assert!(log.changed_nodes.contains(&committed));
        assert_eq!(log.rule_write_events.len(), 1);
        let event = &log.rule_write_events[0];
        assert_eq!(event.rule_name, rule);
        assert_eq!(event.node_ids, vec![committed]);
        assert_eq!(event.effect_snapshots.len(), 1);
        assert_eq!(event.effect_snapshots[0].effect_index, 7);
        assert_eq!(event.effect_snapshots[0].node_values[0].node_id, committed);
    }

    #[test]
    fn insert_node_and_query() {
        let (mut g, mut i) = setup();
        let alive = i.intern("AliveCell");
        let nid = g.insert_node(alive, FxHashMap::default());
        assert!(g.has_node(nid));
        assert_eq!(g.node(nid).type_, alive);
        assert_eq!(g.nodes_of_type(alive), vec![nid]);
        assert_eq!(g.node_count(), 1);
    }

    #[test]
    fn mutation_version_is_stable_on_reads_and_advances_on_writes() {
        let (mut g, mut i) = setup();
        let cell = i.intern("Cell");
        let state = i.intern("state");
        let edge = i.intern("next");
        let initial = g.mutation_version();
        let a = g.insert_node(cell, FxHashMap::default());
        let after_insert = g.mutation_version();
        assert!(after_insert > initial);
        let _ = g.node(a);
        assert_eq!(g.mutation_version(), after_insert);
        g.set_node_attr(a, state, Value::Int(1));
        let after_attr = g.mutation_version();
        assert!(after_attr > after_insert);
        let b = g.insert_node(cell, FxHashMap::default());
        g.insert_edge(a, edge, b, FxHashMap::default()).unwrap();
        assert!(g.mutation_version() > after_attr);
    }

    #[test]
    fn edges_indexed_by_type() {
        let (mut g, mut i) = setup();
        let t = i.intern("Cell");
        let adj = i.intern("adjacent_to");
        let next = i.intern("transitions_to");
        let a = g.insert_node(t, FxHashMap::default());
        let b = g.insert_node(t, FxHashMap::default());
        g.insert_edge(a, adj, b, FxHashMap::default()).unwrap();
        g.insert_edge(a, next, b, FxHashMap::default()).unwrap();
        assert_eq!(g.neighbours(a, Some(adj)), vec![b]);
        assert_eq!(g.neighbours(a, Some(next)), vec![b]);
        assert_eq!(g.neighbours(a, None).len(), 2);
        assert!(g.has_edge(a, adj, b));
        assert!(!g.has_edge(b, adj, a));
    }

    #[test]
    fn delete_node_cascades_edges() {
        let (mut g, mut i) = setup();
        let t = i.intern("X");
        let e = i.intern("e");
        let a = g.insert_node(t, FxHashMap::default());
        let b = g.insert_node(t, FxHashMap::default());
        g.insert_edge(a, e, b, FxHashMap::default()).unwrap();
        g.delete_node(a);
        assert!(!g.has_node(a));
        assert_eq!(g.edge_count(), 0);
        // b still alive
        assert!(g.has_node(b));
    }

    #[test]
    fn nodeid_recycled_after_delete() {
        let (mut g, mut i) = setup();
        let t = i.intern("X");
        let a = g.insert_node(t, FxHashMap::default());
        g.delete_node(a);
        let b = g.insert_node(t, FxHashMap::default());
        // freelist gave us back the same slot
        assert_eq!(a, b);
    }

    #[test]
    fn set_node_type_rewrites_index() {
        let (mut g, mut i) = setup();
        let alive = i.intern("Alive");
        let dead = i.intern("Dead");
        let n = g.insert_node(alive, FxHashMap::default());
        assert_eq!(g.node_count_of_type(alive), 1);
        assert_eq!(g.node_count_of_type(dead), 0);
        assert_eq!(g.nodes_of_type(alive), vec![n]);
        g.set_node_type(n, dead);
        assert_eq!(g.node_count_of_type(alive), 0);
        assert_eq!(g.node_count_of_type(dead), 1);
        assert_eq!(g.nodes_of_type(alive), vec![]);
        assert_eq!(g.nodes_of_type(dead), vec![n]);
    }

    #[test]
    fn attr_index_lookup_returns_indexed_nodes() {
        let (mut g, mut i) = setup();
        let cell = i.intern("Cell");
        let state = i.intern("state");
        let alive = i.intern("alive");
        let dead = i.intern("dead");
        // Pre-existing nodes — index back-fills them on declaration.
        let mut a_attrs = FxHashMap::default();
        a_attrs.insert(state, Value::Str(alive));
        let a = g.insert_node(cell, a_attrs);
        let mut b_attrs = FxHashMap::default();
        b_attrs.insert(state, Value::Str(dead));
        let b = g.insert_node(cell, b_attrs);
        g.declare_attr_index(cell, state);
        // New post-declaration node also gets indexed.
        let mut c_attrs = FxHashMap::default();
        c_attrs.insert(state, Value::Str(alive));
        let c = g.insert_node(cell, c_attrs);
        let mut alive_nodes = g.nodes_where(cell, state, &Value::Str(alive));
        alive_nodes.sort();
        let mut expected = vec![a, c];
        expected.sort();
        assert_eq!(alive_nodes, expected);
        assert_eq!(g.nodes_where(cell, state, &Value::Str(dead)), vec![b]);
    }

    #[test]
    fn attr_index_updated_on_set_attr() {
        let (mut g, mut i) = setup();
        let cell = i.intern("Cell");
        let state = i.intern("state");
        let alive = i.intern("alive");
        let dead = i.intern("dead");
        g.declare_attr_index(cell, state);
        let mut attrs = FxHashMap::default();
        attrs.insert(state, Value::Str(alive));
        let nid = g.insert_node(cell, attrs);
        assert_eq!(g.nodes_where(cell, state, &Value::Str(alive)), vec![nid]);
        // Flip state alive → dead; the index should re-route.
        g.set_node_attr(nid, state, Value::Str(dead));
        assert!(g.nodes_where(cell, state, &Value::Str(alive)).is_empty());
        assert_eq!(g.nodes_where(cell, state, &Value::Str(dead)), vec![nid]);
    }

    #[test]
    fn attr_index_drops_node_on_delete() {
        let (mut g, mut i) = setup();
        let cell = i.intern("Cell");
        let state = i.intern("state");
        let alive = i.intern("alive");
        g.declare_attr_index(cell, state);
        let mut attrs = FxHashMap::default();
        attrs.insert(state, Value::Str(alive));
        let nid = g.insert_node(cell, attrs);
        assert_eq!(g.nodes_where(cell, state, &Value::Str(alive)), vec![nid]);
        g.delete_node(nid);
        assert!(g.nodes_where(cell, state, &Value::Str(alive)).is_empty());
    }

    #[test]
    fn attr_index_handles_type_change() {
        let (mut g, mut i) = setup();
        let live = i.intern("LiveCell");
        let dead = i.intern("DeadCell");
        let state = i.intern("state");
        let val = i.intern("x");
        g.declare_attr_index(live, state);
        g.declare_attr_index(dead, state);
        let mut attrs = FxHashMap::default();
        attrs.insert(state, Value::Str(val));
        let nid = g.insert_node(live, attrs);
        assert_eq!(g.nodes_where(live, state, &Value::Str(val)), vec![nid]);
        g.set_node_type(nid, dead);
        assert!(g.nodes_where(live, state, &Value::Str(val)).is_empty());
        assert_eq!(g.nodes_where(dead, state, &Value::Str(val)), vec![nid]);
    }

    #[test]
    fn attr_index_returns_roaring_bitmap() {
        let (mut g, mut i) = setup();
        let cell = i.intern("Cell");
        let state = i.intern("state");
        let alive = i.intern("alive");
        let dead = i.intern("dead");
        g.declare_attr_index(cell, state);
        // 100 alive cells, 50 dead.
        for _ in 0..100 {
            let mut attrs: FxHashMap<Sym, Value> = Default::default();
            attrs.insert(state, Value::Str(alive));
            g.insert_node(cell, attrs);
        }
        for _ in 0..50 {
            let mut attrs: FxHashMap<Sym, Value> = Default::default();
            attrs.insert(state, Value::Str(dead));
            g.insert_node(cell, attrs);
        }
        let bm_alive = g
            .nodes_where_bitmap(cell, state, &Value::Str(alive))
            .unwrap();
        let bm_dead = g
            .nodes_where_bitmap(cell, state, &Value::Str(dead))
            .unwrap();
        assert_eq!(bm_alive.len(), 100);
        assert_eq!(bm_dead.len(), 50);
        // No NodeID is both alive and dead.
        assert!((bm_alive & bm_dead).is_empty());
    }

    #[test]
    fn intersect_attr_indexes_finds_common_nodes() {
        // Two attrs, two indexes, intersection finds nodes matching both.
        let (mut g, mut i) = setup();
        let cell = i.intern("Cell");
        let state = i.intern("state");
        let region = i.intern("region");
        let alive = i.intern("alive");
        let dead = i.intern("dead");
        let r1 = i.intern("r1");
        let r2 = i.intern("r2");
        g.declare_attr_index(cell, state);
        g.declare_attr_index(cell, region);
        // 4 cells: (alive,r1), (alive,r2), (dead,r1), (dead,r2)
        let mk = |s, r, g: &mut TypedGraph| {
            let mut a: FxHashMap<Sym, Value> = Default::default();
            a.insert(state, Value::Str(s));
            a.insert(region, Value::Str(r));
            g.insert_node(cell, a)
        };
        let ar1 = mk(alive, r1, &mut g);
        let _ar2 = mk(alive, r2, &mut g);
        let _dr1 = mk(dead, r1, &mut g);
        let _dr2 = mk(dead, r2, &mut g);
        // Query: alive AND r1 → should be just ar1.
        let result = g
            .intersect_attr_indexes(&[
                (cell, state, &Value::Str(alive)),
                (cell, region, &Value::Str(r1)),
            ])
            .unwrap();
        assert_eq!(result.len(), 1);
        assert!(result.contains(ar1.0));
    }

    #[test]
    fn in_neighbours_finds_predecessors() {
        let (mut g, mut i) = setup();
        let t = i.intern("X");
        let e = i.intern("points_at");
        let a = g.insert_node(t, FxHashMap::default());
        let b = g.insert_node(t, FxHashMap::default());
        let c = g.insert_node(t, FxHashMap::default());
        g.insert_edge(a, e, c, FxHashMap::default()).unwrap();
        g.insert_edge(b, e, c, FxHashMap::default()).unwrap();
        let mut preds = g.in_neighbours(c, Some(e));
        preds.sort();
        assert_eq!(preds, vec![a, b]);
    }

    /// Layout measurement — run with `cargo test --lib graph::tests::measure_layout -- --nocapture`.
    /// Prints sizeof for every relevant type + counts on representative
    /// loaded seeds. Numbers feed the memory-efficiency decision.
    #[test]
    fn measure_layout() {
        use crate::sym::Sym;
        use crate::value::{SurfaceKind, Value};
        use std::mem::size_of;

        eprintln!("\n=== sizeof (bytes) ===");
        eprintln!("Sym                  {:>4}", size_of::<Sym>());
        eprintln!("NodeID               {:>4}", size_of::<NodeID>());
        eprintln!("EdgeIdx              {:>4}", size_of::<EdgeIdx>());
        eprintln!("EdgeKey              {:>4}", size_of::<EdgeKey>());
        eprintln!("SurfaceKind          {:>4}", size_of::<SurfaceKind>());
        eprintln!("Value                {:>4}", size_of::<Value>());
        eprintln!("Option<Value>        {:>4}", size_of::<Option<Value>>());
        eprintln!("(Sym, Value)         {:>4}", size_of::<(Sym, Value)>());
        eprintln!("NodeData             {:>4}", size_of::<NodeData>());
        eprintln!("Option<NodeData>     {:>4}", size_of::<Option<NodeData>>());
        eprintln!("EdgeData             {:>4}", size_of::<EdgeData>());
        eprintln!("Option<EdgeData>     {:>4}", size_of::<Option<EdgeData>>());
        eprintln!(
            "FxHashMap<Sym,Value> {:>4} (empty header)",
            size_of::<FxHashMap<Sym, Value>>()
        );
        eprintln!(
            "SmallVec<[EdgeIdx;8]>{:>4}",
            size_of::<SmallVec<[EdgeIdx; 4]>>()
        );
        eprintln!(
            "SmallVec<[EdgeIdx;4]>{:>4}",
            size_of::<SmallVec<[EdgeIdx; 4]>>()
        );
        eprintln!(
            "SmallVec<[NodeID;4]> {:>4}",
            size_of::<SmallVec<[NodeID; 4]>>()
        );

        // Load relations.json — the biggest seed at 88K.
        let path = concat!(env!("CARGO_MANIFEST_DIR"), "/../../seeds/relations.json");
        let Ok(text) = std::fs::read_to_string(path) else {
            eprintln!("\n(could not read {}; skipping seed measurement)", path);
            return;
        };
        let json: serde_json::Value = match serde_json::from_str(&text) {
            Ok(v) => v,
            Err(e) => {
                eprintln!("(JSON parse failed: {}; skipping)", e);
                return;
            }
        };
        // Minimal seed-manifest loader (matches py.rs load_seed_manifest).
        let mut interner = crate::sym::Interner::new();
        let mut g = TypedGraph::new();
        let mut local_to_global: FxHashMap<u64, NodeID> = Default::default();
        let m = json.as_object().unwrap();
        if let Some(arr) = m.get("nodes").and_then(|n| n.as_array()) {
            for n in arr {
                let local_id = n.get("local_id").and_then(|v| v.as_u64()).unwrap();
                let type_str = n.get("type").and_then(|v| v.as_str()).unwrap();
                let type_sym = interner.intern(type_str);
                let mut attrs: FxHashMap<Sym, Value> = Default::default();
                if let Some(obj) = n.get("attrs").and_then(|a| a.as_object()) {
                    for (k, av) in obj {
                        let key = interner.intern(k);
                        attrs.insert(key, crate::persist::decode_value(av, &mut interner));
                    }
                }
                let nid = g.insert_node(type_sym, attrs);
                local_to_global.insert(local_id, nid);
            }
        }
        if let Some(arr) = m.get("edges").and_then(|e| e.as_array()) {
            for e in arr {
                let resolve = |v: &serde_json::Value| -> Option<NodeID> {
                    if let Some(obj) = v.as_object() {
                        if let Some(lid) = obj.get("local_id").and_then(|x| x.as_u64()) {
                            return local_to_global.get(&lid).copied();
                        }
                    }
                    None
                };
                let src = match e.get("src").and_then(resolve) {
                    Some(s) => s,
                    None => continue,
                };
                let tgt = match e.get("tgt").and_then(resolve) {
                    Some(t) => t,
                    None => continue,
                };
                let et_str = e.get("type").and_then(|v| v.as_str()).unwrap_or("?");
                let et_sym = interner.intern(et_str);
                let mut attrs: FxHashMap<Sym, Value> = Default::default();
                if let Some(obj) = e.get("attrs").and_then(|a| a.as_object()) {
                    for (k, av) in obj {
                        let key = interner.intern(k);
                        attrs.insert(key, crate::persist::decode_value(av, &mut interner));
                    }
                }
                let _ = g.insert_edge(src, et_sym, tgt, attrs);
            }
        }

        eprintln!("\n=== relations.json loaded ===");
        eprintln!("nodes (slab len)   {}", g.nodes.len());
        let live_nodes = g.nodes.iter().filter(|s| s.is_some()).count();
        eprintln!("nodes (live)       {}", live_nodes);
        eprintln!("edges (slab len)   {}", g.edges.len());
        let live_edges = g.edges.iter().filter(|s| s.is_some()).count();
        eprintln!("edges (live)       {}", live_edges);

        // Attr-count distribution + Value-variant distribution on nodes.
        let mut node_attr_hist: std::collections::BTreeMap<usize, usize> = Default::default();
        let mut total_node_attrs: usize = 0;
        let mut value_variants: std::collections::BTreeMap<&'static str, usize> =
            Default::default();
        let mut str_byte_total: usize = 0;
        for slot in &g.nodes {
            if let Some(nd) = slot {
                let n = nd.attrs.len();
                *node_attr_hist.entry(n).or_default() += 1;
                total_node_attrs += n;
                for v in nd.attrs.values() {
                    let tag = match v {
                        Value::None => "None",
                        Value::Bool(_) => "Bool",
                        Value::Int(_) => "Int",
                        Value::Float(_) => "Float",
                        Value::Str(s) => {
                            str_byte_total += interner.resolve(*s).len();
                            "Str"
                        }
                        Value::Node(_) => "Node",
                        Value::Tuple(_) | Value::List(_) => "Tuple",
                        Value::Set(_) => "Set",
                        Value::FrozenSet(_) => "FrozenSet",
                        Value::Dict(_) => "Dict",
                        Value::Surface(_, _) => "Surface",
                        Value::Rational(_, _) => "Rational",
                    };
                    *value_variants.entry(tag).or_default() += 1;
                }
            }
        }
        let mut edge_attr_hist: std::collections::BTreeMap<usize, usize> = Default::default();
        let mut total_edge_attrs: usize = 0;
        for (i, slot) in g.edges.iter().enumerate() {
            if slot.is_some() {
                let n = g.edge_attrs(EdgeIdx(i as u32)).len();
                *edge_attr_hist.entry(n).or_default() += 1;
                total_edge_attrs += n;
            }
        }
        eprintln!("\n=== node attr-count histogram ===");
        for (k, v) in &node_attr_hist {
            eprintln!("  {:>2} attrs: {:>5} nodes", k, v);
        }
        eprintln!("total node attrs   {}", total_node_attrs);
        eprintln!(
            "avg attrs/node     {:.2}",
            if live_nodes > 0 {
                total_node_attrs as f64 / live_nodes as f64
            } else {
                0.0
            }
        );
        eprintln!("\n=== Value-variant distribution (node attrs only) ===");
        for (tag, n) in &value_variants {
            eprintln!("  {:>10}: {:>5}", tag, n);
        }
        eprintln!(
            "Str payload bytes (sum of interned lengths): {}",
            str_byte_total
        );
        eprintln!("\n=== edge attr-count histogram ===");
        for (k, v) in &edge_attr_hist {
            eprintln!("  {:>2} attrs: {:>5} edges", k, v);
        }
        eprintln!("total edge attrs   {}", total_edge_attrs);
        eprintln!(
            "avg attrs/edge     {:.2}",
            if live_edges > 0 {
                total_edge_attrs as f64 / live_edges as f64
            } else {
                0.0
            }
        );

        // Adjacency stats.
        let mut out_inline: usize = 0;
        let mut out_spilled: usize = 0;
        let mut total_out_edges: usize = 0;
        for sv in &g.out {
            total_out_edges += sv.len();
            if sv.spilled() {
                out_spilled += 1;
            } else {
                out_inline += 1;
            }
        }
        eprintln!("\n=== adjacency ===");
        eprintln!(
            "out lists: {} (inline) + {} (heap)",
            out_inline, out_spilled
        );
        eprintln!("total out edges across lists: {}", total_out_edges);

        // Memory estimate.
        let node_slab_bytes = g.nodes.len() * size_of::<Option<NodeData>>();
        let edge_slab_bytes = g.edges.len() * size_of::<Option<EdgeData>>();
        // hashmap overhead estimate: ~22 bytes per entry (control byte +
        // bucket slot, ~0.75 load factor → 1.33 slots per entry).
        let attr_heap_estimate =
            (total_node_attrs + total_edge_attrs) * (size_of::<(Sym, Value)>() + 8);
        // out + in_ CowPagedVec<SmallVec> — only count spilled lists'
        // heap (inline lists are already in node_slab_bytes-adjacent
        // memory via the Vec itself).
        let out_vec_bytes = g.out.len() * size_of::<SmallVec<[EdgeIdx; 4]>>();
        let in_vec_bytes = g.in_.len() * size_of::<SmallVec<[EdgeIdx; 4]>>();
        eprintln!("\n=== memory estimate ===");
        eprintln!("node slab           {:>10} bytes", node_slab_bytes);
        eprintln!("edge slab           {:>10} bytes", edge_slab_bytes);
        eprintln!("attr heap (est)     {:>10} bytes", attr_heap_estimate);
        eprintln!("out adjacency slots {:>10} bytes", out_vec_bytes);
        eprintln!("in_ adjacency slots {:>10} bytes", in_vec_bytes);
        eprintln!("------");
        let total =
            node_slab_bytes + edge_slab_bytes + attr_heap_estimate + out_vec_bytes + in_vec_bytes;
        eprintln!(
            "approx total        {:>10} bytes  ({:.1} KiB)",
            total,
            total as f64 / 1024.0
        );

        // Per-node + per-edge ratio.
        if live_nodes > 0 {
            eprintln!(
                "\nbytes per live node ({} live, total est): {:.1}",
                live_nodes,
                total as f64 / live_nodes as f64
            );
        }
        eprintln!();

        // --- Synthetic edge-heavy graph: 10K Conway-style cells, 4 edges each ---
        eprintln!("\n=== synthetic Conway 100x100 grid ===");
        let mut g2 = TypedGraph::new();
        let mut ir2 = crate::sym::Interner::new();
        let cell_ty = ir2.intern("Cell");
        let alive_ty = ir2.intern("AliveCell");
        let adj = ir2.intern("adjacent_to");
        let state_key = ir2.intern("state");
        let alive_val = ir2.intern("alive");
        let n = 100usize;
        let mut grid: Vec<Vec<NodeID>> = Vec::with_capacity(n);
        for i in 0..n {
            let mut row = Vec::with_capacity(n);
            for _ in 0..n {
                let mut attrs: FxHashMap<Sym, Value> = Default::default();
                attrs.insert(state_key, Value::Str(alive_val));
                let ty = if i % 2 == 0 { alive_ty } else { cell_ty };
                row.push(g2.insert_node(ty, attrs));
            }
            grid.push(row);
        }
        // 4-neighbour edges (toroidal).
        for i in 0..n {
            for j in 0..n {
                let me = grid[i][j];
                for (di, dj) in [(-1i32, 0), (1, 0), (0, -1), (0, 1)] {
                    let ni = ((i as i32 + di).rem_euclid(n as i32)) as usize;
                    let nj = ((j as i32 + dj).rem_euclid(n as i32)) as usize;
                    let _ = g2.insert_edge(me, adj, grid[ni][nj], FxHashMap::default());
                }
            }
        }
        let nodes2 = g2.nodes.iter().filter(|s| s.is_some()).count();
        let edges2 = g2.edges.iter().filter(|s| s.is_some()).count();
        let mut out_spilled2 = 0;
        let mut out_max2 = 0;
        for sv in &g2.out {
            if sv.spilled() {
                out_spilled2 += 1;
            }
            out_max2 = out_max2.max(sv.len());
        }
        let node_slab2 = g2.nodes.len() * size_of::<Option<NodeData>>();
        let edge_slab2 = g2.edges.len() * size_of::<Option<EdgeData>>();
        let total_attrs2 = nodes2; // 1 attr per node, 0 per edge
        let attr_heap2 = total_attrs2 * (size_of::<(Sym, Value)>() + 8);
        let out_vec2 = g2.out.len() * size_of::<SmallVec<[EdgeIdx; 4]>>();
        let in_vec2 = g2.in_.len() * size_of::<SmallVec<[EdgeIdx; 4]>>();
        let hashmap_overhead2 = (g2.out_by_type.len() + g2.in_by_type.len())
            * (size_of::<(NodeID, Sym)>() + size_of::<SmallVec<[EdgeIdx; 4]>>() + 16);
        let total2 = node_slab2 + edge_slab2 + attr_heap2 + out_vec2 + in_vec2 + hashmap_overhead2;
        eprintln!("nodes (live)        {}", nodes2);
        eprintln!("edges (live)        {}", edges2);
        eprintln!("out spilled         {} / {}", out_spilled2, g2.out.len());
        eprintln!("out max len         {}", out_max2);
        eprintln!("node slab           {:>10} bytes", node_slab2);
        eprintln!("edge slab           {:>10} bytes", edge_slab2);
        eprintln!("attr heap (est)     {:>10} bytes", attr_heap2);
        eprintln!("out adjacency slots {:>10} bytes", out_vec2);
        eprintln!("in_ adjacency slots {:>10} bytes", in_vec2);
        eprintln!(
            "out/in_by_type maps {:>10} bytes (estimate)",
            hashmap_overhead2
        );
        eprintln!(
            "approx total        {:>10} bytes  ({:.1} KiB, {:.2} MiB)",
            total2,
            total2 as f64 / 1024.0,
            total2 as f64 / (1024.0 * 1024.0)
        );
        eprintln!("bytes per live node {:.1}", total2 as f64 / nodes2 as f64);
        eprintln!("bytes per live edge {:.1}", total2 as f64 / edges2 as f64);
        eprintln!();
    }
}
