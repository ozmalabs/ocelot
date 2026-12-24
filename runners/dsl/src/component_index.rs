//! Canonical component indexing and dependency invalidation.
//!
//! This is the native Rust implementation of the offline evidence protocol.
//! A typed graph is canonicalized into a structure that discards ephemeral
//! node IDs, rejects duplicate descriptors and malformed inputs, preserves
//! edge multiplicity, and compares exact strict JSON data plus strict
//! dependency sets.  Lookups with more than one matching component are
//! ambiguous and return `None`.

use serde::Serialize;
use serde_json::{Map, Value};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fmt;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ComponentIndexError(String);

impl ComponentIndexError {
    fn new(message: impl Into<String>) -> Self {
        Self(message.into())
    }
}

impl fmt::Display for ComponentIndexError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for ComponentIndexError {}

type Result<T> = std::result::Result<T, ComponentIndexError>;

/// Exact canonical serialization of a strict JSON value (object keys sorted,
/// compact separators, original list order preserved).
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct CanonicalJson(String);

/// A node's identity: `(type, attrs)`.  Its ephemeral graph ID is discarded.
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct NodeDescriptor {
    pub node_type: String,
    pub attrs: CanonicalJson,
}

/// Endpoints are positions in the sorted, unique descriptor vector.
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct EdgeRecord {
    pub src: usize,
    pub edge_type: String,
    pub tgt: usize,
    pub attrs: CanonicalJson,
}

/// Canonical typed graph: sorted unique node descriptors plus a sorted edge
/// multiset (duplicate edge multiplicity is retained).
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct CanonicalGraph {
    pub nodes: Vec<NodeDescriptor>,
    pub edges: Vec<EdgeRecord>,
}

impl CanonicalGraph {
    pub fn from_value(value: &Value) -> Result<Self> {
        let root = require_exact_object(value, "graph", &["nodes", "edges"])?;
        let raw_nodes = require_array(&root["nodes"], "graph.nodes")?;
        let raw_edges = require_array(&root["edges"], "graph.edges")?;
        if raw_nodes.is_empty() {
            return Err(ComponentIndexError::new(
                "graph.nodes: empty graph is not comparable",
            ));
        }

        let mut id_to_descriptor: BTreeMap<String, NodeDescriptor> = BTreeMap::new();
        let mut descriptors: BTreeSet<NodeDescriptor> = BTreeSet::new();
        for (index, raw_node) in raw_nodes.iter().enumerate() {
            let path = format!("graph.nodes[{index}]");
            let node = require_exact_object(raw_node, &path, &["id", "type", "attrs"])?;
            let node_id = require_int_key(&node["id"], &format!("{path}.id"))?;
            let node_type = require_nonempty_str(&node["type"], &format!("{path}.type"))?;
            let attrs_value = require_object(&node["attrs"], &format!("{path}.attrs"))?;
            let attrs = canonical_json(
                &Value::Object(attrs_value.clone()),
                &format!("{path}.attrs"),
            )?;
            if id_to_descriptor.contains_key(&node_id) {
                return Err(ComponentIndexError::new(format!(
                    "{path}.id: duplicate node id"
                )));
            }
            let descriptor = NodeDescriptor {
                node_type: node_type.to_owned(),
                attrs,
            };
            if !descriptors.insert(descriptor.clone()) {
                return Err(ComponentIndexError::new(format!(
                    "{path}: ambiguous duplicate node descriptor"
                )));
            }
            id_to_descriptor.insert(node_id, descriptor);
        }

        let nodes: Vec<NodeDescriptor> = descriptors.into_iter().collect();
        let positions: BTreeMap<_, _> = id_to_descriptor
            .into_iter()
            .map(|(id, descriptor)| {
                (
                    id,
                    nodes
                        .binary_search(&descriptor)
                        .expect("inserted descriptor"),
                )
            })
            .collect();
        let mut edge_records = Vec::with_capacity(raw_edges.len());
        for (index, raw_edge) in raw_edges.iter().enumerate() {
            let path = format!("graph.edges[{index}]");
            let edge = require_exact_object(raw_edge, &path, &["src", "type", "tgt", "attrs"])?;
            let src_key = require_int_key(&edge["src"], &format!("{path}.src"))?;
            let tgt_key = require_int_key(&edge["tgt"], &format!("{path}.tgt"))?;
            let edge_type = require_nonempty_str(&edge["type"], &format!("{path}.type"))?;
            let attrs_value = require_object(&edge["attrs"], &format!("{path}.attrs"))?;
            let attrs = canonical_json(
                &Value::Object(attrs_value.clone()),
                &format!("{path}.attrs"),
            )?;
            let src = positions.get(&src_key).ok_or_else(|| {
                ComponentIndexError::new(format!("{path}.src: dangling edge endpoint"))
            })?;
            let tgt = positions.get(&tgt_key).ok_or_else(|| {
                ComponentIndexError::new(format!("{path}.tgt: dangling edge endpoint"))
            })?;
            edge_records.push(EdgeRecord {
                src: *src,
                edge_type: edge_type.to_owned(),
                tgt: *tgt,
                attrs,
            });
        }

        edge_records.sort();
        Ok(Self {
            nodes,
            edges: edge_records,
        })
    }
}

/// Canonical strict dependency set (non-empty strings, sorted, no duplicates).
pub fn parse_dependencies(value: &Value, path: &str) -> Result<Vec<String>> {
    let items = require_array(value, path)?;
    let mut seen = BTreeSet::new();
    for (index, item) in items.iter().enumerate() {
        let item = require_nonempty_str(item, &format!("{path}[{index}]"))?;
        if !seen.insert(item.to_owned()) {
            return Err(ComponentIndexError::new(format!(
                "{path}[{index}]: duplicate dependency {item:?}"
            )));
        }
    }
    Ok(seen.into_iter().collect())
}

#[derive(Debug, Clone)]
pub struct IndexEntry {
    pub name: String,
    pub graph: CanonicalGraph,
    pub dependencies: Vec<String>,
}

/// A bounded-by-input set of named canonical components.  Queries are
/// matched by exact graph data and exact dependency set; more than one match
/// is ambiguous and yields `None`.
#[derive(Debug, Default)]
pub struct ComponentIndex {
    // Hashing narrows lookup; HashMap still compares complete canonical keys.
    entries: HashMap<CanonicalGraph, HashMap<Vec<String>, Option<String>>>,
    names: BTreeSet<String>,
}

impl ComponentIndex {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn register(&mut self, entry: IndexEntry) -> Result<()> {
        if !self.names.insert(entry.name.clone()) {
            return Err(ComponentIndexError::new(format!(
                "duplicate component name {:?}",
                entry.name
            )));
        }
        self.entries
            .entry(entry.graph)
            .or_default()
            .entry(entry.dependencies)
            .and_modify(|name| *name = None)
            .or_insert(Some(entry.name));
        Ok(())
    }

    pub fn len(&self) -> usize {
        self.names.len()
    }

    pub fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }

    pub fn lookup(&self, graph: &CanonicalGraph, dependencies: &[String]) -> Option<String> {
        self.entries.get(graph)?.get(dependencies)?.clone()
    }
}

/// Return `changed` plus all transitive reverse dependents.  Cycles, self
/// dependencies and changed nodes absent from the map are handled.
pub fn affected(
    changed: &BTreeSet<String>,
    dependencies: &BTreeMap<String, Vec<String>>,
) -> Vec<String> {
    let mut reverse: BTreeMap<&str, BTreeSet<&str>> = BTreeMap::new();
    for (node, deps) in dependencies {
        for dep in deps {
            reverse
                .entry(dep.as_str())
                .or_default()
                .insert(node.as_str());
        }
    }

    let mut result: BTreeSet<String> = changed.iter().cloned().collect();
    let mut stack: Vec<String> = changed.iter().cloned().collect();
    while let Some(node) = stack.pop() {
        if let Some(dependents) = reverse.get(node.as_str()) {
            for dependent in dependents {
                if result.insert((*dependent).to_owned()) {
                    stack.push((*dependent).to_owned());
                }
            }
        }
    }
    result.into_iter().collect()
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Response {
    pub matches: Vec<Option<String>>,
    pub affected: Vec<Vec<String>>,
}

/// Evaluate one protocol request value.
pub fn evaluate_request(value: &Value) -> Result<Response> {
    let root = require_exact_object(
        value,
        "input",
        &["entries", "queries", "dependencies", "changes"],
    )?;
    let raw_entries = require_array(&root["entries"], "entries")?;
    let raw_queries = require_array(&root["queries"], "queries")?;

    let mut index = ComponentIndex::new();
    for (index_pos, raw_entry) in raw_entries.iter().enumerate() {
        let path = format!("entries[{index_pos}]");
        let entry = require_exact_object(raw_entry, &path, &["name", "graph", "dependencies"])?;
        let name = require_nonempty_str(&entry["name"], &format!("{path}.name"))?;
        let graph = CanonicalGraph::from_value(&entry["graph"])?;
        let dependencies =
            parse_dependencies(&entry["dependencies"], &format!("{path}.dependencies"))?;
        index.register(IndexEntry {
            name: name.to_owned(),
            graph,
            dependencies,
        })?;
    }

    let mut parsed_queries = Vec::with_capacity(raw_queries.len());
    for (query_pos, raw_query) in raw_queries.iter().enumerate() {
        let path = format!("queries[{query_pos}]");
        let query = require_exact_object(raw_query, &path, &["graph", "dependencies"])?;
        let graph = CanonicalGraph::from_value(&query["graph"])?;
        let dependencies =
            parse_dependencies(&query["dependencies"], &format!("{path}.dependencies"))?;
        parsed_queries.push((graph, dependencies));
    }

    let raw_dependencies = require_object(&root["dependencies"], "dependencies")?;
    let mut dependencies: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for (node, deps) in raw_dependencies {
        if node.is_empty() {
            return Err(ComponentIndexError::new(
                "dependencies: keys must be non-empty str",
            ));
        }
        let items = require_array(deps, &format!("dependencies[{node:?}]"))?;
        let mut parsed = Vec::with_capacity(items.len());
        for (dep_pos, dep) in items.iter().enumerate() {
            let dep = require_nonempty_str(dep, &format!("dependencies[{node:?}][{dep_pos}]"))?;
            parsed.push(dep.to_owned());
        }
        dependencies.insert(node.clone(), parsed);
    }

    let raw_changes = require_array(&root["changes"], "changes")?;
    let mut changes = Vec::with_capacity(raw_changes.len());
    for (change_pos, raw_change) in raw_changes.iter().enumerate() {
        let items = require_array(raw_change, &format!("changes[{change_pos}]"))?;
        let mut changed = BTreeSet::new();
        for (item_pos, item) in items.iter().enumerate() {
            let item = require_nonempty_str(item, &format!("changes[{change_pos}][{item_pos}]"))?;
            changed.insert(item.to_owned());
        }
        changes.push(changed);
    }

    let matches = parsed_queries
        .iter()
        .map(|(graph, deps)| index.lookup(graph, deps))
        .collect();
    let affected_lists = changes
        .iter()
        .map(|changed| affected(changed, &dependencies))
        .collect();

    Ok(Response {
        matches,
        affected: affected_lists,
    })
}

fn canonical_json(value: &Value, path: &str) -> Result<CanonicalJson> {
    let mut out = String::new();
    write_canonical_json(value, path, &mut out)?;
    Ok(CanonicalJson(out))
}

fn write_canonical_json(value: &Value, path: &str, out: &mut String) -> Result<()> {
    match value {
        Value::Null => out.push_str("null"),
        Value::Bool(true) => out.push_str("true"),
        Value::Bool(false) => out.push_str("false"),
        Value::Number(number) => {
            if number.is_f64() {
                let float = number.as_f64().unwrap_or(f64::NAN);
                if !float.is_finite() {
                    return Err(ComponentIndexError::new(format!(
                        "{path}: non-finite float is not strict JSON"
                    )));
                }
            }
            out.push_str(&number.to_string());
        }
        Value::String(text) => {
            let escaped = serde_json::to_string(text)
                .map_err(|err| ComponentIndexError::new(format!("{path}: {err}")))?;
            out.push_str(&escaped);
        }
        Value::Array(items) => {
            out.push('[');
            for (index, item) in items.iter().enumerate() {
                if index > 0 {
                    out.push(',');
                }
                write_canonical_json(item, &format!("{path}[{index}]"), out)?;
            }
            out.push(']');
        }
        Value::Object(map) => {
            let mut keys: Vec<&String> = map.keys().collect();
            keys.sort();
            out.push('{');
            for (index, key) in keys.iter().enumerate() {
                if index > 0 {
                    out.push(',');
                }
                let escaped_key = serde_json::to_string(key)
                    .map_err(|err| ComponentIndexError::new(format!("{path}: {err}")))?;
                out.push_str(&escaped_key);
                out.push(':');
                write_canonical_json(
                    map.get(*key).expect("object key came from this map"),
                    &format!("{path}[{key:?}]"),
                    out,
                )?;
            }
            out.push('}');
        }
    }
    Ok(())
}

fn require_object<'a>(value: &'a Value, path: &str) -> Result<&'a Map<String, Value>> {
    value
        .as_object()
        .ok_or_else(|| ComponentIndexError::new(format!("{path}: expected object")))
}

fn require_array<'a>(value: &'a Value, path: &str) -> Result<&'a Vec<Value>> {
    value
        .as_array()
        .ok_or_else(|| ComponentIndexError::new(format!("{path}: expected list")))
}

fn require_nonempty_str<'a>(value: &'a Value, path: &str) -> Result<&'a str> {
    match value {
        Value::String(text) if !text.is_empty() => Ok(text),
        _ => Err(ComponentIndexError::new(format!(
            "{path}: expected non-empty str"
        ))),
    }
}

fn require_int_key(value: &Value, path: &str) -> Result<String> {
    match value {
        Value::Number(number) if !number.is_f64() => {
            if let Some(signed) = number.as_i64() {
                Ok(format!("i:{signed}"))
            } else if let Some(unsigned) = number.as_u64() {
                Ok(format!("u:{unsigned}"))
            } else {
                Err(ComponentIndexError::new(format!("{path}: expected int")))
            }
        }
        _ => Err(ComponentIndexError::new(format!("{path}: expected int"))),
    }
}

fn require_exact_object<'a>(
    value: &'a Value,
    path: &str,
    expected: &[&str],
) -> Result<&'a Map<String, Value>> {
    let object = require_object(value, path)?;
    let actual: BTreeSet<&str> = object.keys().map(String::as_str).collect();
    let expected_set: BTreeSet<&str> = expected.iter().copied().collect();
    if actual != expected_set {
        let missing: Vec<&str> = expected_set.difference(&actual).copied().collect();
        let extra: Vec<&str> = actual.difference(&expected_set).copied().collect();
        return Err(ComponentIndexError::new(format!(
            "{path}: expected keys {expected:?}; missing={missing:?}, extra={extra:?}"
        )));
    }
    Ok(object)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn graph(label: &str) -> Value {
        json!({
            "nodes": [
                {"id": 1, "type": "Module", "attrs": {"name": "m", "position": [0]}},
                {
                    "id": 2,
                    "type": "Function",
                    "attrs": {"name": label, "flags": ["async", "public"]}
                },
                {"id": 3, "type": "Identifier", "attrs": {"text": label}}
            ],
            "edges": [
                {"src": 1, "type": "defines", "tgt": 2, "attrs": {"slot": 0}},
                {"src": 2, "type": "param", "tgt": 3, "attrs": {"position": [0, 1]}}
            ]
        })
    }

    fn request(entries: Value, queries: Value) -> Value {
        json!({
            "entries": entries,
            "queries": queries,
            "dependencies": {},
            "changes": []
        })
    }

    fn error_text(value: &Value) -> String {
        evaluate_request(value).unwrap_err().to_string()
    }

    #[test]
    fn canonical_graph_discards_ids_and_order() {
        let original = graph("x");
        let remapped = json!({
            "edges": [
                {"tgt": 16, "attrs": {"slot": 0}, "type": "defines", "src": 11},
                {"tgt": 27, "attrs": {"position": [0, 1]}, "type": "param", "src": 16}
            ],
            "nodes": [
                {"attrs": {"position": [0], "name": "m"}, "type": "Module", "id": 11},
                {
                    "attrs": {"flags": ["async", "public"], "name": "x"},
                    "type": "Function",
                    "id": 16
                },
                {"attrs": {"text": "x"}, "type": "Identifier", "id": 27}
            ]
        });
        let left = CanonicalGraph::from_value(&original).unwrap();
        let right = CanonicalGraph::from_value(&remapped).unwrap();
        assert_eq!(left, right);

        let response = evaluate_request(&request(
            json!([{"name": "Widget", "graph": original, "dependencies": ["react", "dom"]}]),
            json!([{"graph": remapped, "dependencies": ["dom", "react"]}]),
        ))
        .unwrap();
        assert_eq!(response.matches, vec![Some("Widget".to_owned())]);
    }

    #[test]
    fn exact_data_and_strict_dependencies_are_required() {
        let a = graph("a");
        let b = graph("b");
        let response = evaluate_request(&request(
            json!([{"name": "A", "graph": a, "dependencies": ["react", "dom"]}]),
            json!([
                {"graph": a, "dependencies": ["react"]},
                {"graph": a, "dependencies": ["react", "dom", "extra"]},
                {"graph": a, "dependencies": ["react", "other"]},
                {"graph": a, "dependencies": []},
                {"graph": b, "dependencies": ["react", "dom"]}
            ]),
        ))
        .unwrap();
        assert_eq!(response.matches, vec![None, None, None, None, None]);

        let list_order_changed = json!({
            "nodes": [
                {"id": 1, "type": "T", "attrs": {"flags": ["b", "a"]}},
                {"id": 2, "type": "T", "attrs": {"flags": ["a", "b"]}}
            ],
            "edges": []
        });
        let ok = CanonicalGraph::from_value(&list_order_changed).unwrap();
        let reordered = json!({
            "nodes": [
                {"id": 9, "type": "T", "attrs": {"flags": ["a", "b"]}},
                {"id": 4, "type": "T", "attrs": {"flags": ["b", "a"]}}
            ],
            "edges": []
        });
        assert_eq!(ok, CanonicalGraph::from_value(&reordered).unwrap());
    }

    #[test]
    fn duplicate_names_and_ambiguous_components_reject_or_yield_null() {
        let x = graph("x");
        let duplicate_name = request(
            json!([
                {"name": "A", "graph": x, "dependencies": []},
                {"name": "A", "graph": graph("y"), "dependencies": []}
            ]),
            json!([]),
        );
        assert!(error_text(&duplicate_name).contains("duplicate component name"));

        let ambiguous = request(
            json!([
                {"name": "A", "graph": x, "dependencies": ["dep"]},
                {"name": "B", "graph": x, "dependencies": ["dep"]}
            ]),
            json!([{"graph": graph("x"), "dependencies": ["dep"]}]),
        );
        let response = evaluate_request(&ambiguous).unwrap();
        assert_eq!(response.matches, vec![None]);

        let distinct = request(
            json!([
                {"name": "A", "graph": graph("a"), "dependencies": ["dep"]},
                {"name": "B", "graph": graph("b"), "dependencies": ["dep"]}
            ]),
            json!([
                {"graph": graph("a"), "dependencies": ["dep"]},
                {"graph": graph("b"), "dependencies": ["dep"]},
                {"graph": graph("c"), "dependencies": ["dep"]},
                {"graph": graph("a"), "dependencies": ["other"]}
            ]),
        );
        assert_eq!(
            evaluate_request(&distinct).unwrap().matches,
            vec![Some("A".to_owned()), Some("B".to_owned()), None, None]
        );
    }

    #[test]
    fn graph_validation_rejects_malformed_and_duplicate_descriptors() {
        let bad_graphs = vec![
            Value::Null,
            json!([]),
            json!({}),
            json!({"nodes": [], "edges": []}),
            json!({
                "nodes": [{"id": 1, "type": "T", "attrs": {}}],
                "edges": [{"src": 1, "type": "e", "tgt": 9, "attrs": {}}]
            }),
            json!({
                "nodes": [
                    {"id": 1, "type": "T", "attrs": {}},
                    {"id": 2, "type": "T", "attrs": {}}
                ],
                "edges": []
            }),
            json!({
                "nodes": [
                    {"id": 1, "type": "T", "attrs": {}},
                    {"id": 1, "type": "U", "attrs": {}}
                ],
                "edges": []
            }),
            json!({
                "nodes": [{"id": 1.0, "type": "T", "attrs": {}}],
                "edges": []
            }),
            json!({
                "nodes": [{"id": 1, "type": "", "attrs": {}}],
                "edges": []
            }),
            json!({
                "nodes": [{"id": 1, "type": "T", "attrs": []}],
                "edges": []
            }),
            json!({
                "nodes": [{"id": 1, "type": "T", "attrs": {}, "extra": 1}],
                "edges": []
            }),
        ];

        for graph in bad_graphs {
            assert!(CanonicalGraph::from_value(&graph).is_err());
            let mut entries = vec![];
            entries.push(json!({"name": "Bad", "graph": graph, "dependencies": []}));
            assert!(evaluate_request(&request(Value::Array(entries), json!([]))).is_err());
        }

        let bad_dependencies = vec![
            json!(null),
            json!({}),
            json!("dep"),
            json!([""]),
            json!([1]),
            json!(["a", "a"]),
        ];
        for deps in bad_dependencies {
            let malformed = request(
                json!([{"name": "BadDeps", "graph": graph("x"), "dependencies": deps}]),
                json!([]),
            );
            assert!(evaluate_request(&malformed).is_err());
        }

        let bad_queries = [
            json!([{"graph": graph("x"), "dependencies": [1]}]),
            json!([{"graph": {}, "dependencies": []}]),
            json!([{"graph": graph("x")}]),
        ];
        for queries in bad_queries {
            let malformed = request(json!([]), queries);
            assert!(evaluate_request(&malformed).is_err());
        }

        let malformed_roots = [
            json!({}),
            json!({
                "entries": [], "queries": [], "dependencies": {}, "changes": [], "extra": 1
            }),
            json!({
                "entries": {}, "queries": [], "dependencies": {}, "changes": []
            }),
            json!({
                "entries": [], "queries": [], "dependencies": [], "changes": []
            }),
            json!({
                "entries": [], "queries": [], "dependencies": {"a": "b"}, "changes": []
            }),
            json!({
                "entries": [], "queries": [], "dependencies": {}, "changes": [[""]]
            }),
        ];
        for root in malformed_roots {
            assert!(evaluate_request(&root).is_err());
        }
    }

    #[test]
    fn affected_is_transitive_cycle_safe_and_sorted() {
        let deps_value = json!({
            "app": ["ui", "api"],
            "ui": ["button"],
            "api": ["db"],
            "button": ["theme"],
            "db": ["theme"],
            "unrelated": ["other"],
            "cycle_a": ["cycle_b"],
            "cycle_b": ["cycle_a"],
            "self": ["self"]
        });
        let deps_obj = deps_value.as_object().unwrap();
        let mut dependencies = BTreeMap::new();
        for (node, values) in deps_obj {
            let parsed: Vec<String> = values
                .as_array()
                .unwrap()
                .iter()
                .map(|item| item.as_str().unwrap().to_owned())
                .collect();
            dependencies.insert(node.clone(), parsed);
        }

        let changed = |items: &[&str]| -> BTreeSet<String> {
            items.iter().map(|item| (*item).to_owned()).collect()
        };
        assert_eq!(
            affected(&changed(&["theme"]), &dependencies),
            vec!["api", "app", "button", "db", "theme", "ui"]
        );
        assert_eq!(
            affected(&changed(&["ui"]), &dependencies),
            vec!["app", "ui"]
        );
        assert_eq!(
            affected(&changed(&["missing"]), &dependencies),
            vec!["missing"]
        );
        assert_eq!(
            affected(&changed(&["cycle_a"]), &dependencies),
            vec!["cycle_a", "cycle_b"]
        );
        assert_eq!(affected(&changed(&["self"]), &dependencies), vec!["self"]);
        assert!(affected(&changed(&[]), &dependencies).is_empty());

        let response = evaluate_request(&json!({
            "entries": [],
            "queries": [],
            "dependencies": {
                "a": ["b"],
                "b": ["c"],
                "c": ["a"],
                "d": ["a", "d"]
            },
            "changes": [["a"], ["d"], ["missing"], []]
        }))
        .unwrap();
        let names = |items: &[&str]| -> Vec<String> {
            items.iter().map(|item| (*item).to_owned()).collect()
        };
        assert_eq!(
            response.affected,
            vec![
                names(&["a", "b", "c", "d"]),
                names(&["d"]),
                names(&["missing"]),
                names(&[])
            ]
        );
    }
}
