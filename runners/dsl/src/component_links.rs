//! Static factory-call and callback links in a single lexical snapshot.
//! Public member labels identify required ports, not trusted implementations.
use serde_json::{json, Value};
use std::collections::HashMap;

pub fn links(graph: &Value) -> Result<Value, String> {
    let nodes = graph["nodes"].as_array().ok_or("nodes")?;
    let mut children = vec![Vec::new(); nodes.len()];
    let mut parent = vec![None; nodes.len()];
    for e in graph["edges"].as_array().ok_or("edges")? {
        if e["type"] == "binds_to" {
            continue;
        }
        let s = e["src"].as_u64().ok_or("source")? as usize;
        let t = e["tgt"].as_u64().ok_or("target")? as usize;
        if s >= t || t >= nodes.len() || parent[t].replace(s).is_some() {
            return Err("invalid tree".into());
        }
        children[s].push(t);
    }
    for c in &mut children {
        c.sort_unstable()
    }
    let field = |i: usize, f: &str| {
        children[i]
            .iter()
            .copied()
            .find(|&n| nodes[n]["attrs"]["field"] == f)
    };
    let symbol = |i: usize| nodes[i]["attrs"]["symbol"].as_u64();
    let prop = |i: usize| field(i, "property").and_then(|p| nodes[p]["attrs"]["token"].as_str());
    let mut functions = HashMap::new();
    let mut written = std::collections::HashSet::new();
    for (i, node) in nodes.iter().enumerate() {
        match node["type"].as_str() {
            Some("function_declaration") => {
                if let Some(k) = field(i, "name").and_then(symbol) {
                    functions.insert(k, i);
                }
            }
            Some(
                "assignment_expression" | "augmented_assignment_expression" | "update_expression",
            ) => {
                if let Some(k) = field(i, "left")
                    .or_else(|| field(i, "argument"))
                    .and_then(symbol)
                {
                    written.insert(k);
                }
            }
            _ => {}
        }
    }
    let mut factories = HashMap::new();
    let mut outputs = vec![];
    for (i, node) in nodes.iter().enumerate() {
        if node["type"] != "call_expression" {
            continue;
        }
        let Some(callee) = field(i, "function") else {
            continue;
        };
        let (Some(receiver), Some(method)) = (field(callee, "object"), prop(callee)) else {
            continue;
        };
        let mut enclosing = parent[i];
        while let Some(id) = enclosing {
            if matches!(
                nodes[id]["type"].as_str(),
                Some("function_declaration" | "function_expression" | "arrow_function")
            ) {
                break;
            }
            enclosing = parent[id];
        }
        if let Some(export) = prop(receiver) {
            let Some(decl) = parent[i].filter(|&p| nodes[p]["type"] == "variable_declarator")
            else {
                continue;
            };
            let Some(binding) = field(decl, "name").and_then(symbol) else {
                continue;
            };
            if written.contains(&binding) {
                continue;
            }
            let Some(base) = field(receiver, "object").and_then(symbol) else {
                continue;
            };
            let Some(args) = field(i, "arguments") else {
                continue;
            };
            let mut callbacks = vec![];
            for (index, &arg) in children[args]
                .iter()
                .filter(|&&a| nodes[a]["attrs"]["named"] == true)
                .enumerate()
            {
                if let Some(target) = symbol(arg)
                    .filter(|s| !written.contains(s))
                    .and_then(|s| functions.get(&s))
                {
                    callbacks.push(json!({"argument":index,"target":target}));
                }
            }
            factories.insert(binding, i);
            outputs.push(json!({"site":i,"host_binding":base,"export":export,"method":method,"callbacks":callbacks,"enclosing":enclosing}));
        } else if let Some(factory) = symbol(receiver).and_then(|s| factories.get(&s)) {
            outputs.push(json!({"site":i,"factory":factory,"method":method,"enclosing":enclosing}));
        }
    }
    Ok(Value::Array(outputs))
}
