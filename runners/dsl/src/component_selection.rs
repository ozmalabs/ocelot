//! Offline worker admission. Pins come from the reviewed catalog, observations
//! from immutable input snapshots. No file names or command lines are executed here.
use serde_json::{json, Value};
use std::collections::BTreeSet;

// Only direct, unshadowed, single-literal CommonJS imports are modeled here.
pub fn imports(graph: &Value) -> Result<BTreeSet<String>, String> {
    let nodes = graph["nodes"].as_array().ok_or("missing nodes")?;
    if nodes
        .first()
        .is_none_or(|n| n["type"] != "program" || n["attrs"]["schema"] != "ozagia.js-component/2")
    {
        return Err("unsupported module graph".into());
    }
    let mut children = vec![vec![]; nodes.len()];
    let mut parent = vec![None; nodes.len()];
    for e in graph["edges"].as_array().ok_or("missing edges")? {
        if e["type"] == "binds_to" {
            continue;
        }
        let s = e["src"].as_u64().ok_or("source")? as usize;
        let t = e["tgt"].as_u64().ok_or("target")? as usize;
        if s >= t || t >= nodes.len() || parent[t].replace(s).is_some() {
            return Err("invalid module graph".into());
        }
        children[s].push(t);
    }
    if parent.iter().skip(1).any(Option::is_none)
        || nodes
            .iter()
            .enumerate()
            .any(|(id, n)| n["id"].as_u64() != Some(id as u64))
    {
        return Err("disconnected module graph".into());
    }
    let mut result = BTreeSet::new();
    for (i, n) in nodes.iter().enumerate() {
        if n["type"] == "import" || n["type"] == "import_statement" {
            return Err("unsupported import".into());
        }
        if n["type"] != "identifier" || n["attrs"]["token"] != "require" {
            continue;
        }
        let call = parent[i].ok_or("orphan require")?;
        if nodes[call]["type"] != "call_expression"
            || n["attrs"]["field"] != "function"
            || !n["attrs"]["symbol"].is_null()
        {
            return Err("indirect require".into());
        }
        let args = children[call]
            .iter()
            .copied()
            .find(|&j| nodes[j]["type"] == "arguments")
            .ok_or("arguments")?;
        let named = |k: usize| {
            children[k]
                .iter()
                .copied()
                .filter(|&j| nodes[j]["attrs"]["named"] == true)
                .collect::<Vec<_>>()
        };
        let [literal] = named(args)[..] else {
            return Err("ambiguous import".into());
        };
        let [fragment] = named(literal)[..] else {
            return Err("dynamic import".into());
        };
        if nodes[literal]["type"] != "string" || nodes[fragment]["type"] != "string_fragment" {
            return Err("nonliteral import".into());
        }
        result.insert(
            nodes[fragment]["attrs"]["token"]
                .as_str()
                .ok_or("module name")?
                .to_owned(),
        );
    }
    Ok(result)
}

fn matches_pin(pin: &Value, observed: &Value) -> bool {
    pin.as_str()
        .is_some_and(|s| s.len() == 64 && s.bytes().all(|b| b.is_ascii_hexdigit()))
        && pin == observed
}

pub fn select(input: &Value) -> Result<Value, String> {
    let catalog = &input["catalog"];
    let actual = &input["observed"];
    let modules = imports(&input["graph"])?;
    let mut blocked = vec![];
    if !matches_pin(
        &catalog["extractor"],
        &input["graph"]["nodes"][0]["attrs"]["extractor"],
    ) {
        blocked.push("extractor");
    }
    if catalog["schema"] != "ozma.worker/1" || input["enabled"] != true {
        blocked.push("disabled")
    }
    if json!(modules) != catalog["imports"] {
        blocked.push("imports")
    }
    let mut components = Vec::new();
    let mut verified = BTreeSet::new();
    let mut ids = BTreeSet::new();
    let enabled = blocked.is_empty();
    for pack in catalog["packs"].as_array().ok_or("missing packs")? {
        let id = pack["id"].as_str().ok_or("missing pack id")?;
        ids.insert(id);
        let mut eligible = enabled;
        for pin in pack["pins"].as_array().ok_or("missing pack pins")? {
            let key = pin.as_str().ok_or("invalid pin name")?;
            if !verified.insert(key) {
                return Err("duplicate pin".into());
            }
            if !matches_pin(&catalog["pins"][key], &actual[key]) {
                eligible = false;
                blocked.push(key);
            }
        }
        let cost = if id == "worker" {
            input["costs"]["native"].clone()
        } else {
            json!(0)
        };
        components.push(json!({"id":id,"host":"node","eligible":eligible,"native_kib":cost,"requires":pack["requires"]}));
    }
    if ids != BTreeSet::from(["worker", "reducer"])
        || verified != BTreeSet::from(["worker", "reducer", "binary", "native_source", "workload"])
    {
        return Err("incomplete worker catalog".into());
    }
    let costs = &input["costs"];
    // The native binary includes the reducer. Charge the combined PSS once.
    let problem = json!({"hosts":[{"id":"node","kib":costs["node"],"retained":input["retained"]}],
        "components":components});
    let plan = crate::component_residency::plan(&problem)?;
    let native = blocked.is_empty()
        && plan["released"] == json!(["node"])
        && plan["selected"].as_array().is_some_and(|v| v.len() == 2);
    Ok(
        json!({"mode":if native {"native"}else{"engine"},"plan":plan,"blocked":blocked,"imports":modules,"components":components}),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn disconnected_or_unknown_graph_rejected() {
        let mut graph = json!({"nodes":[{"id":0,"type":"program","attrs":{"schema":"ozagia.js-component/2"}},
            {"id":1,"type":"identifier","attrs":{"token":"require"}}], "edges":[]});
        assert!(imports(&graph).is_err());
        graph["nodes"].as_array_mut().unwrap().pop();
        assert!(imports(&graph).unwrap().is_empty());
        graph["nodes"][0]["attrs"]["schema"] = json!("unknown");
        assert!(imports(&graph).is_err());
    }

    #[test]
    fn missing_or_malformed_pins_do_not_match() {
        for value in [
            Value::Null,
            json!(""),
            json!("x".repeat(64)),
            json!("0".repeat(63)),
        ] {
            assert!(!matches_pin(&value, &value));
        }
        assert!(matches_pin(&json!("a".repeat(64)), &json!("a".repeat(64))));
    }
}
