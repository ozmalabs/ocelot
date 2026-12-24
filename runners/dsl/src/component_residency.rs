//! G4-G5: Rust component residency group selection.
//!
//! `plan` consumes a JSON residency snapshot and chooses a bounded set of
//! eligible native components to select.  Selecting a component costs its
//! `native_kib`; a non-retained host releases its `kib` only when every
//! component placed on that host is selected.  Dependencies declared in
//! `requires` must also be selected (and must themselves be selectable).
//!
//! The objective is to maximize `released host kib - selected native costs`.
//! Ties prefer fewer selected components, then lexicographically smaller
//! selected component IDs.  Malformed input and integer overflow are rejected
//! rather than guessed at.

use serde_json::{json, Value};
use std::collections::BTreeMap;

type Result<T> = std::result::Result<T, String>;

/// Upper bound on the number of selectable components (2^20 subsets).
const MAX_SELECTABLE: usize = 20;
/// Upper bound on total input components (including unselectable ones).
const MAX_COMPONENTS: usize = 4096;
/// Upper bound on input hosts.
const MAX_HOSTS: usize = 4096;
/// Upper bound on identifier length.
const MAX_ID_LEN: usize = 512;

struct Host {
    id: String,
    kib: i64,
    retained: bool,
    /// Component indices (into the full component list) on this host.
    components: Vec<usize>,
}

struct Component {
    id: String,
    host: usize,
    native_kib: i64,
    eligible: bool,
    requires: Vec<usize>,
}

fn parse_id(value: &Value, what: &str) -> Result<String> {
    let s = value
        .as_str()
        .ok_or_else(|| format!("{what} must be a string"))?;
    if s.is_empty() {
        return Err(format!("{what} must not be empty"));
    }
    if s.len() > MAX_ID_LEN {
        return Err(format!("{what} is too long"));
    }
    Ok(s.to_string())
}

fn parse_kib(value: &Value, what: &str) -> Result<i64> {
    let n = value
        .as_i64()
        .ok_or_else(|| format!("{what} must be an integer"))?;
    if n < 0 {
        return Err(format!("{what} must be non-negative"));
    }
    Ok(n)
}

fn parse_bool(value: &Value, what: &str) -> Result<bool> {
    value
        .as_bool()
        .ok_or_else(|| format!("{what} must be a boolean"))
}

fn parse_array<'a>(value: &'a Value, what: &str) -> Result<&'a Vec<Value>> {
    value
        .as_array()
        .ok_or_else(|| format!("{what} must be an array"))
}

pub fn plan(input: &Value) -> Result<Value> {
    let obj = input
        .as_object()
        .ok_or_else(|| "input must be an object".to_string())?;
    let hosts_v = obj
        .get("hosts")
        .ok_or_else(|| "missing hosts".to_string())?;
    let comps_v = obj
        .get("components")
        .ok_or_else(|| "missing components".to_string())?;
    let hosts_arr = parse_array(hosts_v, "hosts")?;
    let comps_arr = parse_array(comps_v, "components")?;
    if hosts_arr.len() > MAX_HOSTS {
        return Err("too many hosts".to_string());
    }
    if comps_arr.len() > MAX_COMPONENTS {
        return Err("too many components".to_string());
    }

    let mut hosts: Vec<Host> = Vec::with_capacity(hosts_arr.len());
    let mut host_index: BTreeMap<String, usize> = BTreeMap::new();
    let mut total_host_kib: i64 = 0;
    for (i, h) in hosts_arr.iter().enumerate() {
        let ho = h
            .as_object()
            .ok_or_else(|| format!("host {i} must be an object"))?;
        let id = parse_id(
            ho.get("id").ok_or_else(|| format!("host {i} missing id"))?,
            "host id",
        )?;
        let kib = parse_kib(
            ho.get("kib")
                .ok_or_else(|| format!("host {i} missing kib"))?,
            "host kib",
        )?;
        let retained = parse_bool(
            ho.get("retained")
                .ok_or_else(|| format!("host {i} missing retained"))?,
            "host retained",
        )?;
        if host_index.contains_key(&id) {
            return Err(format!("duplicate host id: {id}"));
        }
        total_host_kib = total_host_kib
            .checked_add(kib)
            .ok_or_else(|| "host kib total overflow".to_string())?;
        host_index.insert(id.clone(), hosts.len());
        hosts.push(Host {
            id,
            kib,
            retained,
            components: Vec::new(),
        });
    }

    // First pass: validate component fields and gather IDs so `requires`
    // references can be resolved in a second pass.
    struct RawComponent {
        id: String,
        host: usize,
        native_kib: i64,
        eligible: bool,
        requires: Vec<String>,
    }
    let mut raws: Vec<RawComponent> = Vec::with_capacity(comps_arr.len());
    let mut comp_index: BTreeMap<String, usize> = BTreeMap::new();
    for (i, c) in comps_arr.iter().enumerate() {
        let co = c
            .as_object()
            .ok_or_else(|| format!("component {i} must be an object"))?;
        let id = parse_id(
            co.get("id")
                .ok_or_else(|| format!("component {i} missing id"))?,
            "component id",
        )?;
        let host_id = parse_id(
            co.get("host")
                .ok_or_else(|| format!("component {i} missing host"))?,
            "component host",
        )?;
        let host = *host_index
            .get(&host_id)
            .ok_or_else(|| format!("component {id} references unknown host {host_id}"))?;
        let native_kib = parse_kib(
            co.get("native_kib")
                .ok_or_else(|| format!("component {i} missing native_kib"))?,
            "component native_kib",
        )?;
        let eligible = parse_bool(
            co.get("eligible")
                .ok_or_else(|| format!("component {i} missing eligible"))?,
            "component eligible",
        )?;
        let req_v = co
            .get("requires")
            .ok_or_else(|| format!("component {i} missing requires"))?;
        let req_arr = parse_array(req_v, "component requires")?;
        let mut requires = Vec::with_capacity(req_arr.len());
        for r in req_arr {
            requires.push(parse_id(r, "requires entry")?);
        }
        if comp_index.contains_key(&id) {
            return Err(format!("duplicate component id: {id}"));
        }
        comp_index.insert(id.clone(), raws.len());
        raws.push(RawComponent {
            id,
            host,
            native_kib,
            eligible,
            requires,
        });
    }

    let mut components: Vec<Component> = Vec::with_capacity(raws.len());
    for raw in raws {
        let mut req = Vec::with_capacity(raw.requires.len());
        for r in &raw.requires {
            let idx = *comp_index
                .get(r)
                .ok_or_else(|| format!("component {} requires unknown component {r}", raw.id))?;
            req.push(idx);
        }
        components.push(Component {
            id: raw.id,
            host: raw.host,
            native_kib: raw.native_kib,
            eligible: raw.eligible,
            requires: req,
        });
    }

    for (i, c) in components.iter().enumerate() {
        hosts[c.host].components.push(i);
    }

    // Determine which components can ever be selected: eligible components
    // whose entire transitive dependency fan-in is also selectable.  Cycles
    // are allowed when every member is eligible.
    let mut live: Vec<bool> = components.iter().map(|c| c.eligible).collect();
    loop {
        let mut changed = false;
        for i in 0..components.len() {
            if live[i] && components[i].requires.iter().any(|&r| !live[r]) {
                live[i] = false;
                changed = true;
            }
        }
        if !changed {
            break;
        }
    }

    // Candidate indices in lexical ID order so subset bit order is stable.
    let mut candidates: Vec<usize> = (0..components.len()).filter(|&i| live[i]).collect();
    candidates.sort_by(|&a, &b| components[a].id.cmp(&components[b].id));
    let n = candidates.len();
    if n > MAX_SELECTABLE {
        return Err(format!(
            "too many selectable components ({n} > {MAX_SELECTABLE})"
        ));
    }

    // Map full component index -> candidate bit index.
    let mut cand_pos: Vec<Option<usize>> = vec![None; components.len()];
    for (bit, &ci) in candidates.iter().enumerate() {
        cand_pos[ci] = Some(bit);
    }

    // Transitive requirement mask for each candidate (includes itself only
    // if there is a self/cycle edge; checking selected requirements directly
    // is sufficient, but transitive masks make the validity test cheap).
    let mut req_masks: Vec<u64> = vec![0; n];
    for bit in 0..n {
        let mut stack = vec![candidates[bit]];
        let mut seen = vec![false; components.len()];
        let mut mask = 0u64;
        while let Some(cur) = stack.pop() {
            if seen[cur] {
                continue;
            }
            seen[cur] = true;
            if let Some(req_bit) = cand_pos[cur] {
                mask |= 1u64 << req_bit;
            }
            for &r in &components[cur].requires {
                stack.push(r);
            }
        }
        req_masks[bit] = mask;
    }

    // Releasable hosts: non-retained hosts that have at least one component
    // and every component on them is live (hence representable in the mask).
    struct ReleaseHost {
        id: String,
        kib: i64,
        mask: u64,
    }
    let mut release_hosts: Vec<ReleaseHost> = Vec::new();
    for h in &hosts {
        if h.retained || h.components.is_empty() {
            continue;
        }
        let mut mask = 0u64;
        let mut possible = true;
        for &ci in &h.components {
            match cand_pos[ci] {
                Some(bit) => mask |= 1u64 << bit,
                None => {
                    possible = false;
                    break;
                }
            }
        }
        if possible && mask != 0 {
            release_hosts.push(ReleaseHost {
                id: h.id.clone(),
                kib: h.kib,
                mask,
            });
        }
    }

    let cand_kib: Vec<i64> = candidates
        .iter()
        .map(|&ci| components[ci].native_kib)
        .collect();

    let total_masks: u64 = 1u64 << n;
    let mut best_score: Option<i128> = None;
    let mut best_count: usize = usize::MAX;
    let mut best_ids: Vec<String> = Vec::new();
    let mut best_mask: u64 = 0;

    for mask in 0..total_masks {
        // Honor dependencies: every selected component must have all of its
        // required candidates selected.
        let mut valid = true;
        let mut m = mask;
        while m != 0 {
            let bit = m.trailing_zeros() as usize;
            m &= m - 1;
            if (mask & req_masks[bit]) != req_masks[bit] {
                valid = false;
                break;
            }
        }
        if !valid {
            continue;
        }

        let mut cost: i128 = 0;
        let mut count: usize = 0;
        let mut m = mask;
        while m != 0 {
            let bit = m.trailing_zeros() as usize;
            m &= m - 1;
            cost += cand_kib[bit] as i128;
            count += 1;
        }

        let mut released: i128 = 0;
        for rh in &release_hosts {
            if (mask & rh.mask) == rh.mask {
                released += rh.kib as i128;
            }
        }
        let score = released - cost;

        let better = match best_score {
            None => true,
            Some(bs) => {
                if score != bs {
                    score > bs
                } else if count != best_count {
                    count < best_count
                } else {
                    best_ids_for(mask, count, &candidates, &components) < best_ids
                }
            }
        };

        if better {
            best_ids = best_ids_for(mask, count, &candidates, &components);
            best_score = Some(score);
            best_count = count;
            best_mask = mask;
        }
    }

    let best_score = best_score.unwrap_or(0);
    if best_score > i64::MAX as i128 || best_score < i64::MIN as i128 {
        return Err("saved_kib overflow".to_string());
    }

    let mut selected: Vec<String> = Vec::with_capacity(best_count);
    for (bit, &ci) in candidates.iter().enumerate() {
        if best_mask & (1u64 << bit) != 0 {
            selected.push(components[ci].id.clone());
        }
    }
    selected.sort();
    let mut released: Vec<String> = release_hosts
        .iter()
        .filter(|rh| (best_mask & rh.mask) == rh.mask)
        .map(|rh| rh.id.clone())
        .collect();
    released.sort();

    Ok(json!({
        "selected": selected,
        "released": released,
        "saved_kib": best_score as i64,
    }))
}

fn best_ids_for(
    mask: u64,
    count: usize,
    candidates: &[usize],
    components: &[Component],
) -> Vec<String> {
    let mut v = Vec::with_capacity(count);
    for (bit, &ci) in candidates.iter().enumerate() {
        if mask & (1u64 << bit) != 0 {
            v.push(components[ci].id.clone());
        }
    }
    v
}

#[cfg(test)]
mod tests {
    use super::plan;
    use serde_json::json;

    fn ok(input: serde_json::Value) -> (Vec<String>, Vec<String>, i64) {
        let out = plan(&input).expect("expected valid plan");
        let o = out.as_object().unwrap();
        let sel = o["selected"]
            .as_array()
            .unwrap()
            .iter()
            .map(|v| v.as_str().unwrap().to_string())
            .collect();
        let rel = o["released"]
            .as_array()
            .unwrap()
            .iter()
            .map(|v| v.as_str().unwrap().to_string())
            .collect();
        (sel, rel, o["saved_kib"].as_i64().unwrap())
    }

    #[test]
    fn selects_dependencies_and_releases_host() {
        let input = json!({
            "hosts": [{"id": "node", "kib": 44473, "retained": false}],
            "components": [
                {"id": "worker", "host": "node", "native_kib": 555, "eligible": true, "requires": ["reducer"]},
                {"id": "reducer", "host": "node", "native_kib": 100, "eligible": true, "requires": []}
            ]
        });
        let (sel, rel, saved) = ok(input);
        assert_eq!(sel, vec!["reducer", "worker"]);
        assert_eq!(rel, vec!["node"]);
        assert_eq!(saved, 44473 - 655);
    }

    #[test]
    fn shared_host_requires_all_selected() {
        let input = json!({
            "hosts": [{"id": "node", "kib": 250, "retained": false}],
            "components": [
                {"id": "b", "host": "node", "native_kib": 100, "eligible": true, "requires": []},
                {"id": "a", "host": "node", "native_kib": 100, "eligible": true, "requires": []}
            ]
        });
        // Only selecting both frees the host; one alone loses 100.
        let (sel, rel, saved) = ok(input);
        assert_eq!(sel, vec!["a", "b"]);
        assert_eq!(rel, vec!["node"]);
        assert_eq!(saved, 50);

        let unprofitable = json!({
            "hosts": [{"id": "node", "kib": 100, "retained": false}],
            "components": [
                {"id": "a", "host": "node", "native_kib": 100, "eligible": true, "requires": []},
                {"id": "b", "host": "node", "native_kib": 100, "eligible": true, "requires": []}
            ]
        });
        let (sel2, rel2, saved2) = ok(unprofitable);
        assert!(sel2.is_empty());
        assert!(rel2.is_empty());
        assert_eq!(saved2, 0);
    }

    #[test]
    fn retained_host_never_released() {
        let input = json!({
            "hosts": [{"id": "pin", "kib": 9000, "retained": true}],
            "components": [
                {"id": "w", "host": "pin", "native_kib": 10, "eligible": true, "requires": []}
            ]
        });
        let (sel, rel, saved) = ok(input);
        assert!(sel.is_empty());
        assert!(rel.is_empty());
        assert_eq!(saved, 0);
    }

    #[test]
    fn chooses_profitable_component_on_retained_host_shared_release() {
        let input = json!({
            "hosts": [
                {"id": "h1", "kib": 500, "retained": false},
                {"id": "h2", "kib": 300, "retained": false},
                {"id": "hr", "kib": 10000, "retained": true}
            ],
            "components": [
                {"id": "big", "host": "h1", "native_kib": 600, "eligible": true, "requires": []},
                {"id": "small", "host": "h2", "native_kib": 50, "eligible": true, "requires": []}
            ]
        });
        let (sel, rel, saved) = ok(input);
        assert_eq!(sel, vec!["small"]);
        assert_eq!(rel, vec!["h2"]);
        assert_eq!(saved, 250);
    }

    #[test]
    fn tie_prefers_fewer_selected() {
        // Selecting alpha breaks even (saved 0), tying the empty plan, which
        // has fewer selected components and must win deterministically.
        let input = json!({
            "hosts": [{"id": "h1", "kib": 100, "retained": false}],
            "components": [
                {"id": "zeta", "host": "h1", "native_kib": 50, "eligible": true, "requires": []},
                {"id": "alpha", "host": "h1", "native_kib": 50, "eligible": true, "requires": []}
            ]
        });
        let (sel, rel, saved) = ok(input);
        assert!(sel.is_empty());
        assert!(rel.is_empty());
        assert_eq!(saved, 0);
    }

    #[test]
    fn ineligible_dependency_blocks_selection() {
        let input = json!({
            "hosts": [{"id": "h", "kib": 1000, "retained": false}],
            "components": [
                {"id": "a", "host": "h", "native_kib": 10, "eligible": true, "requires": ["b"]},
                {"id": "b", "host": "h", "native_kib": 10, "eligible": false, "requires": []}
            ]
        });
        let (sel, rel, saved) = ok(input);
        assert!(sel.is_empty());
        assert!(rel.is_empty());
        assert_eq!(saved, 0);
    }

    #[test]
    fn cyclic_dependencies_can_be_selected_together() {
        let input = json!({
            "hosts": [{"id": "h", "kib": 500, "retained": false}],
            "components": [
                {"id": "a", "host": "h", "native_kib": 50, "eligible": true, "requires": ["b"]},
                {"id": "b", "host": "h", "native_kib": 50, "eligible": true, "requires": ["a"]}
            ]
        });
        let (sel, rel, saved) = ok(input);
        assert_eq!(sel, vec!["a", "b"]);
        assert_eq!(rel, vec!["h"]);
        assert_eq!(saved, 400);
    }

    #[test]
    fn malformed_inputs_error() {
        assert!(plan(&json!(null)).is_err());
        assert!(plan(&json!({"hosts": []})).is_err());
        assert!(plan(&json!({
            "hosts": [{"id": "h", "kib": -1, "retained": false}],
            "components": []
        }))
        .is_err());
        assert!(plan(&json!({
            "hosts": [{"id": "h", "kib": 1, "retained": false}],
            "components": [
                {"id": "a", "host": "h", "native_kib": 1, "eligible": true, "requires": ["missing"]}
            ]
        }))
        .is_err());
        assert!(plan(&json!({
            "hosts": [{"id": "h", "kib": 1, "retained": false}],
            "components": [
                {"id": "a", "host": "h", "native_kib": 1, "eligible": true, "requires": []},
                {"id": "a", "host": "h", "native_kib": 1, "eligible": true, "requires": []}
            ]
        }))
        .is_err());
        assert!(plan(&json!({
            "hosts": [{"id": "h", "kib": 1.5, "retained": false}],
            "components": []
        }))
        .is_err());
    }

    #[test]
    fn overflow_and_bounds_rejected() {
        let big = i64::MAX;
        let input = json!({
            "hosts": [
                {"id": "a", "kib": big, "retained": false},
                {"id": "b", "kib": 1, "retained": false}
            ],
            "components": []
        });
        assert!(plan(&input).is_err());

        let comps: Vec<_> = (0..21)
            .map(|i| {
                json!({
                    "id": format!("c{i:02}"),
                    "host": "h",
                    "native_kib": 1,
                    "eligible": true,
                    "requires": []
                })
            })
            .collect();
        let input = json!({
            "hosts": [{"id": "h", "kib": 1000, "retained": false}],
            "components": comps
        });
        assert!(plan(&input).is_err());
    }

    #[test]
    fn empty_plan_is_valid() {
        let (sel, rel, saved) = ok(json!({"hosts": [], "components": []}));
        assert!(sel.is_empty());
        assert!(rel.is_empty());
        assert_eq!(saved, 0);
    }
}
