//! Bounded, deterministic dependency and constraint profile over Ocelot TypedGraph.
//! Only asserted graph facts enter the graph. Inferences never authorize effects.
use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use substrate_rs::graph::{Attrs, NodeID, TypedGraph};
use substrate_rs::persist::graph_to_value;
use substrate_rs::sym::Interner;
use substrate_rs::value::Value as Native;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Fact {
    id: String,
    kind: String,
    revision: String,
    #[serde(default)]
    value: Option<i64>,
    #[serde(default)]
    maximum: Option<i64>,
    #[serde(default)]
    minimum: Option<i64>,
    #[serde(default)]
    unit: Option<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    schema: String,
    nodes: Vec<Fact>,
    edges: Vec<[String; 3]>,
    focus: Vec<String>,
    depth: usize,
}

fn valid(s: &str) -> bool {
    !s.trim().is_empty() && s.len() <= 1024
}

fn reason(req: Request) -> Result<Value, &'static str> {
    if req.schema != "org.ozma.reasoning.request/1"
        || req.nodes.len() > 512
        || req.edges.len() > 2048
        || req.depth > 6
        || req.focus.is_empty()
        || req.focus.len() > 32
    {
        return Err("invalid request limits or schema");
    }
    let mut g = TypedGraph::new();
    let mut symbols = Interner::new();
    let mut ids = BTreeMap::new();
    let mut facts = BTreeMap::new();
    for n in &req.nodes {
        if !valid(&n.id)
            || !valid(&n.kind)
            || n.kind == "OzmaFinding"
            || !valid(&n.revision)
            || ids.contains_key(&n.id)
        {
            return Err("invalid or duplicate node");
        }
        let mut attrs = Attrs::new();
        for (key, text) in [
            ("resource", Some(&n.id)),
            ("revision", Some(&n.revision)),
            ("unit", n.unit.as_ref()),
        ] {
            if let Some(v) = text {
                attrs.insert(symbols.intern(key), Native::Str(symbols.intern(v)));
            }
        }
        for (key, val) in [
            ("value", n.value),
            ("maximum", n.maximum),
            ("minimum", n.minimum),
        ] {
            if let Some(v) = val {
                attrs.insert(symbols.intern(key), Native::Int(v));
            }
        }
        let node = g.insert_node(symbols.intern(&n.kind), attrs);
        ids.insert(n.id.clone(), node);
        facts.insert(node.0, n);
    }
    let lookup = |id: &String| ids.get(id).copied().ok_or("unknown node");
    let mut triples = BTreeSet::new();
    for [a, r, b] in &req.edges {
        if !valid(r) || !triples.insert((a, r, b)) {
            return Err("invalid or duplicate edge");
        }
        g.insert_edge(lookup(a)?, symbols.intern(r), lookup(b)?, Attrs::new())
            .map_err(|_| "invalid edge")?;
    }
    let mut findings = vec![];
    let mut seen = BTreeSet::new();
    let mut todo = VecDeque::new();
    for id in &req.focus {
        let n = lookup(id)?;
        if seen.insert(n.0) {
            todo.push_back((n, vec![id.clone()], Vec::<String>::new()));
        }
    }
    // Reverse propagation along dependency edges, forward along explicit inverse relations.
    // A witness is one shortest path, never an exhaustive explanation of all causes.
    let mut conflicts = BTreeMap::new();
    while let Some((node, path, relations)) = todo.pop_front() {
        let fact = facts[&node.0];
        if !relations.is_empty() {
            let kind = if matches!(fact.kind.as_str(), "Test" | "Evidence") {
                "recheck"
            } else {
                "may_affect"
            };
            findings.push(json!({"kind":kind,"subject":fact.id,"premises":path,"relations":relations,"status":"inferred"}));
        }
        let mut neighbours = vec![];
        for incoming in [true, false] {
            let indices = if incoming {
                g.in_edges_slice(node, None)
            } else {
                g.out_edges_slice(node, None)
            };
            for &idx in indices {
                let edge = g.edge(idx);
                let rel = symbols.resolve(edge.edge_type);
                if matches!(rel, "constrained_by" | "alternative_for" | "conflicts_with") {
                    let actual = facts[&edge.src.0];
                    let rule = facts[&edge.tgt.0];
                    let outcome = match (actual.value, &actual.unit, &rule.unit) {
                        _ if rel == "conflicts_with" => "declared_conflict",
                        _ if matches!((rule.minimum,rule.maximum),(Some(l),Some(h)) if l>h) => {
                            "inconsistent_bounds"
                        }
                        (Some(v), Some(u), Some(t))
                            if u == t
                                && valid(u)
                                && (rule.minimum.is_some() || rule.maximum.is_some()) =>
                        {
                            if rule.maximum.is_some_and(|m| v > m)
                                || rule.minimum.is_some_and(|m| v < m)
                            {
                                "contradiction"
                            } else {
                                "within_bound"
                            }
                        }
                        _ => "unknown",
                    };
                    conflicts.insert((actual.id.clone(),rule.id.clone(),rel.to_owned()),json!({"kind":outcome,"subject":actual.id,"premises":[actual.id,rule.id],"relations":[rel],"status":if outcome=="unknown"{"unknown"}else if rel=="conflicts_with"{"declared"}else{"derived"}}));
                }
                let follows = if incoming {
                    matches!(
                        rel,
                        "imports"
                            | "calls"
                            | "depends_on"
                            | "consumes"
                            | "implements"
                            | "tests_module"
                            | "mentions_file"
                            | "documents"
                            | "constrained_by"
                            | "requires"
                            | "verifies"
                            | "assumes"
                            | "supported_by"
                    )
                } else {
                    matches!(
                        rel,
                        "defined_in"
                            | "defines"
                            | "verified_by"
                            | "documented_by"
                            | "implemented_by"
                    )
                };
                if follows && relations.len() < req.depth {
                    let other = if incoming { edge.src } else { edge.tgt };
                    neighbours.push((facts[&other.0].id.clone(), rel, other.0));
                }
            }
        }
        neighbours.sort();
        for (id, rel, n) in neighbours {
            if seen.insert(n) {
                let mut p = path.clone();
                p.push(id);
                let mut r = relations.clone();
                r.push(rel.to_owned());
                todo.push_back((NodeID(n), p, r));
            }
        }
    }
    findings.extend(conflicts.into_values());
    for (index, f) in findings.iter().enumerate() {
        let mut attrs = Attrs::new();
        for key in ["kind", "status"] {
            attrs.insert(
                symbols.intern(key),
                Native::Str(symbols.intern(f[key].as_str().unwrap())),
            );
        }
        attrs.insert(symbols.intern("ordinal"), Native::Int(index as i64));
        let node = g.insert_node(symbols.intern("OzmaFinding"), attrs);
        for (pos, id) in f["premises"].as_array().unwrap().iter().enumerate() {
            g.insert_edge(
                node,
                symbols.intern(&format!("premise_{pos}")),
                ids[id.as_str().unwrap()],
                Attrs::new(),
            )
            .map_err(|_| "invalid witness")?;
        }
    }
    Ok(
        json!({"engine":"ocelot:ozma/1","findings":findings,"visited":seen.len(),"native_graph":graph_to_value(&g,&symbols)}),
    )
}

pub fn evaluate(bytes: &[u8]) -> Value {
    serde_json::from_slice(bytes)
        .map_err(|_| "invalid JSON request")
        .and_then(reason)
        .unwrap_or_else(|error| json!({"error":error}))
}

// A fresh Wasm instance owns both buffers. No host pointers or ambient I/O.
#[cfg(target_arch = "wasm32")]
mod abi {
    use std::cell::RefCell;
    thread_local! {static INPUT:RefCell<Vec<u8>>=const {RefCell::new(Vec::new())};static OUTPUT:RefCell<Vec<u8>>=const {RefCell::new(Vec::new())};}
    #[no_mangle]
    pub extern "C" fn reserve(len: usize) -> usize {
        if len > 2_097_152 {
            return 0;
        }
        INPUT.with(|buf| {
            let mut b = buf.borrow_mut();
            b.resize(len, 0);
            b.as_mut_ptr() as usize
        })
    }
    #[no_mangle]
    pub extern "C" fn run() -> usize {
        let value = INPUT.with(|buf| super::evaluate(&buf.borrow()));
        OUTPUT.with(|buf| {
            let mut b = buf.borrow_mut();
            *b = serde_json::to_vec(&value).unwrap();
            b.as_ptr() as usize
        })
    }
    #[no_mangle]
    pub extern "C" fn output_len() -> usize {
        OUTPUT.with(|buf| buf.borrow().len())
    }
}

#[test]
fn native_snapshot_and_alternatives() {
    let q = json!({"schema":"org.ozma.reasoning.request/1","nodes":[{"id":"r","kind":"Requirement","revision":"1","minimum":10,"maximum":15,"unit":"s"},{"id":"p","kind":"Proposal","revision":"1","value":9,"unit":"s"}],"edges":[["p","alternative_for","r"]],"focus":["r"],"depth":1});
    let result = evaluate(&serde_json::to_vec(&q).unwrap());
    assert_eq!(result["findings"][0]["kind"], "contradiction");
    let snapshot = &result["native_graph"];
    let mut symbols = Interner::new();
    let g = substrate_rs::persist::graph_from_value(snapshot, &mut symbols).unwrap();
    assert_eq!(graph_to_value(&g, &symbols), *snapshot);
}

#[test]
fn directions_units_cycles_and_missing_premises() {
    let mut req = json!({"schema":"org.ozma.reasoning.request/1","nodes":[{"id":"r","kind":"Requirement","revision":"1","maximum":900,"unit":"s"},{"id":"c","kind":"Config","revision":"2","value":1800,"unit":"s"},{"id":"t","kind":"Test","revision":"1"}],"edges":[["c","constrained_by","r"],["t","verifies","c"],["c","depends_on","t"]],"focus":["r"],"depth":2});
    let check = |q: &Value| evaluate(&serde_json::to_vec(q).unwrap());
    let out = check(&req);
    assert_eq!(out["findings"][1]["kind"], "recheck");
    assert_eq!(out["findings"][2]["kind"], "contradiction");
    req["nodes"][1]["unit"] = json!("ms");
    assert_eq!(check(&req)["findings"][2]["kind"], "unknown");
    req["focus"] = json!(["absent"]);
    assert!(check(&req)["error"].is_string());
}
