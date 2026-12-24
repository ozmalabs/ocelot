//! H4/H5: component placement planning over independently optimisable groups.
//!
//! The input has the same `hosts` / `components` shape as residency planning,
//! with four additional non-negative integer fields per component:
//! `js_us`, `native_us`, `bridge_us` and `calls`.  A selected component saves
//!
//! ```text
//! calls * (js_us - native_us - bridge_us)
//! ```
//!
//! microseconds of execution time.  Memory is saved when every component on a
//! non-retained host is selected: `saved_kib = released host kib - sum of
//! selected native_kib`.
//!
//! Components are partitioned into connected regions using undirected edges
//! for "shares a host" and "declared in `requires`".  Each region is solved
//! independently.  A region's chosen group must have strictly positive net
//! time savings and non-negative memory savings.  The objective is to
//! maximise total `saved_us`, then total `saved_kib`; remaining ties prefer
//! fewer selected components and then lexicographically smaller IDs.
//!
//! Regions larger than [`MAX_REGION`] are conservatively left unselected
//! (the rest of the plan still proceeds).  Malformed inputs and arithmetic
//! overflow are rejected rather than guessed at.

use serde_json::{json, Value};
use std::collections::{BTreeMap, VecDeque};

type Result<T> = std::result::Result<T, String>;

/// Maximum exhaustive region size (2^20 subsets).
const MAX_REGION: usize = 20;
/// Upper bound on total input components.
const MAX_COMPONENTS: usize = 4096;
/// Upper bound on input hosts.
const MAX_HOSTS: usize = 4096;
/// Upper bound on identifier length.
const MAX_ID_LEN: usize = 512;

struct Host {
    id: String,
    kib: i64,
    retained: bool,
    components: Vec<usize>,
    /// Every component on this host is live and there is at least one.
    releasable: bool,
}

struct Component {
    id: String,
    host: usize,
    native_kib: i64,
    live: bool,
    requires: Vec<usize>,
    /// Net time saved if selected (already includes bridge costs), checked
    /// so aggregate subset sums cannot overflow i128.
    net_us: i128,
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

fn parse_nonneg_i64(value: &Value, what: &str) -> Result<i64> {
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

struct Dsu {
    parent: Vec<usize>,
}

impl Dsu {
    fn new(n: usize) -> Self {
        Self {
            parent: (0..n).collect(),
        }
    }

    fn find(&mut self, mut x: usize) -> usize {
        while self.parent[x] != x {
            self.parent[x] = self.parent[self.parent[x]];
            x = self.parent[x];
        }
        x
    }

    fn union(&mut self, a: usize, b: usize) {
        let ra = self.find(a);
        let rb = self.find(b);
        if ra != rb {
            self.parent[rb] = ra;
        }
    }
}

fn parse_time_savings(co: &serde_json::Map<String, Value>, index: usize) -> Result<i128> {
    let js_us = parse_nonneg_i64(
        co.get("js_us")
            .ok_or_else(|| format!("component {index} missing js_us"))?,
        "component js_us",
    )?;
    let native_us = parse_nonneg_i64(
        co.get("native_us")
            .ok_or_else(|| format!("component {index} missing native_us"))?,
        "component native_us",
    )?;
    let bridge_us = parse_nonneg_i64(
        co.get("bridge_us")
            .ok_or_else(|| format!("component {index} missing bridge_us"))?,
        "component bridge_us",
    )?;
    let calls = parse_nonneg_i64(
        co.get("calls")
            .ok_or_else(|| format!("component {index} missing calls"))?,
        "component calls",
    )?;

    let per_call = (js_us as i128)
        .checked_sub(native_us as i128)
        .and_then(|v| v.checked_sub(bridge_us as i128))
        .ok_or_else(|| "component time delta overflow".to_string())?;
    per_call
        .checked_mul(calls as i128)
        .ok_or_else(|| "component time savings overflow".to_string())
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
        let kib = parse_nonneg_i64(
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
            releasable: false,
        });
    }

    struct RawComponent {
        id: String,
        host: usize,
        native_kib: i64,
        eligible: bool,
        requires: Vec<String>,
        net_us: i128,
    }
    let mut raws: Vec<RawComponent> = Vec::with_capacity(comps_arr.len());
    let mut comp_index: BTreeMap<String, usize> = BTreeMap::new();
    let mut positive_time: i128 = 0;
    let mut negative_time: i128 = 0;
    let mut total_native_kib: i128 = 0;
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
        let native_kib = parse_nonneg_i64(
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
        let net_us = parse_time_savings(co, i)?;
        if net_us >= 0 {
            positive_time = positive_time
                .checked_add(net_us)
                .ok_or_else(|| "time savings total overflow".to_string())?;
        } else {
            negative_time = negative_time
                .checked_add(net_us)
                .ok_or_else(|| "time savings total overflow".to_string())?;
        }
        total_native_kib = total_native_kib
            .checked_add(native_kib as i128)
            .ok_or_else(|| "native_kib total overflow".to_string())?;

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
            net_us,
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
            live: raw.eligible,
            requires: req,
            net_us: raw.net_us,
        });
    }

    for (i, c) in components.iter().enumerate() {
        hosts[c.host].components.push(i);
    }

    // A component is live iff it is eligible and every transitive dependency
    // is live as well.  Propagate deadness along reverse dependency edges.
    let mut reverse: Vec<Vec<usize>> = vec![Vec::new(); components.len()];
    for (i, c) in components.iter().enumerate() {
        for &r in &c.requires {
            reverse[r].push(i);
        }
    }
    let mut queue: VecDeque<usize> = VecDeque::new();
    for (i, c) in components.iter().enumerate() {
        if !c.live {
            queue.push_back(i);
        }
    }
    while let Some(dead) = queue.pop_front() {
        for &dependent in &reverse[dead] {
            if components[dependent].live {
                components[dependent].live = false;
                queue.push_back(dependent);
            }
        }
    }

    for h in &mut hosts {
        h.releasable = !h.retained
            && !h.components.is_empty()
            && h.components.iter().all(|&ci| components[ci].live);
    }

    let candidates: Vec<usize> = (0..components.len())
        .filter(|&i| components[i].live)
        .collect();
    if candidates.is_empty() {
        return Ok(json!({
            "selected": [],
            "released": [],
            "saved_kib": 0,
            "saved_us": 0,
            "partitions": 0,
        }));
    }

    // Partition live components by shared host or undirected dependency.
    let mut dsu = Dsu::new(components.len());
    for h in &hosts {
        let live_on_host: Vec<usize> = h
            .components
            .iter()
            .copied()
            .filter(|&ci| components[ci].live)
            .collect();
        for pair in live_on_host.windows(2) {
            dsu.union(pair[0], pair[1]);
        }
    }
    for &ci in &candidates {
        for &r in &components[ci].requires {
            // `ci` is live, therefore every requirement is live too.
            dsu.union(ci, r);
        }
    }

    let mut regions: BTreeMap<usize, Vec<usize>> = BTreeMap::new();
    for &ci in &candidates {
        let root = dsu.find(ci);
        regions.entry(root).or_default().push(ci);
    }

    let mut total_saved_us: i128 = 0;
    let mut total_saved_kib: i128 = 0;
    let mut selected_ids: Vec<String> = Vec::new();
    let mut released_ids: Vec<String> = Vec::new();
    let mut partition_count: usize = 0;

    for (_, mut region) in regions {
        // Deterministic bit order: lexical component ID.
        region.sort_by(|&a, &b| components[a].id.cmp(&components[b].id));
        let n = region.len();
        if n > MAX_REGION {
            // Conservative bound: leave an oversize connected region empty.
            continue;
        }
        let size = 1usize << n;

        let mut full_to_bit: BTreeMap<usize, usize> = BTreeMap::new();
        for (bit, &ci) in region.iter().enumerate() {
            full_to_bit.insert(ci, bit);
        }

        let mut req_masks: Vec<usize> = vec![0; n];
        let mut comp_time: Vec<i128> = Vec::with_capacity(n);
        let mut comp_kib: Vec<i128> = Vec::with_capacity(n);
        let mut host_masks: BTreeMap<usize, usize> = BTreeMap::new();
        for (bit, &ci) in region.iter().enumerate() {
            let c = &components[ci];
            let mut mask = 0usize;
            for &r in &c.requires {
                if let Some(&rbit) = full_to_bit.get(&r) {
                    mask |= 1usize << rbit;
                }
            }
            req_masks[bit] = mask;
            comp_time.push(c.net_us);
            comp_kib.push(c.native_kib as i128);
            if hosts[c.host].releasable {
                *host_masks.entry(c.host).or_insert(0) |= 1usize << bit;
            }
        }

        let mut release_hosts: Vec<(String, i128, usize)> = Vec::new();
        for (hidx, hmask) in host_masks {
            let h = &hosts[hidx];
            if hmask != 0 {
                release_hosts.push((h.id.clone(), h.kib as i128, hmask));
            }
        }

        // Incremental subset sums and dependency-validity flags.
        let mut subset_time: Vec<i128> = vec![0; size];
        let mut subset_native: Vec<i128> = vec![0; size];
        let mut required = vec![0usize; size];
        let mut best: Option<(i128, i128, usize, usize)> = None;

        for mask in 1..size {
            let lb = mask.isolate_lowest_one();
            let bit = lb.trailing_zeros() as usize;
            let prev = mask ^ lb;
            subset_time[mask] = subset_time[prev] + comp_time[bit];
            subset_native[mask] = subset_native[prev] + comp_kib[bit];
            // A larger set can satisfy a dependency missing from the smaller
            // subset, including back-edges and cycles. Keep the union instead.
            required[mask] = required[prev] | req_masks[bit];
            if required[mask] & !mask != 0 {
                continue;
            }
            let saved_us = subset_time[mask];
            if saved_us <= 0 {
                continue;
            }
            let mut released_kib: i128 = 0;
            for (_, kib, hmask) in &release_hosts {
                if (mask & hmask) == *hmask {
                    released_kib += *kib;
                }
            }
            let saved_kib = released_kib - subset_native[mask];
            if saved_kib < 0 {
                continue;
            }
            let count = mask.count_ones() as usize;
            let better = match best {
                None => true,
                Some((bu, bk, bc, bm)) => {
                    if saved_us != bu {
                        saved_us > bu
                    } else if saved_kib != bk {
                        saved_kib > bk
                    } else if count != bc {
                        count < bc
                    } else {
                        lex_mask_less(mask, bm)
                    }
                }
            };
            if better {
                best = Some((saved_us, saved_kib, count, mask));
            }
        }

        let Some((saved_us, saved_kib, _, best_mask)) = best else {
            continue;
        };

        total_saved_us = total_saved_us
            .checked_add(saved_us)
            .ok_or_else(|| "saved_us overflow".to_string())?;
        total_saved_kib = total_saved_kib
            .checked_add(saved_kib)
            .ok_or_else(|| "saved_kib overflow".to_string())?;
        partition_count += 1;

        for (bit, &ci) in region.iter().enumerate() {
            if best_mask & (1usize << bit) != 0 {
                selected_ids.push(components[ci].id.clone());
            }
        }
        for (hid, _, hmask) in &release_hosts {
            if (best_mask & *hmask) == *hmask {
                released_ids.push(hid.clone());
            }
        }
    }

    if total_saved_us > i64::MAX as i128 || total_saved_us < i64::MIN as i128 {
        return Err("saved_us overflow".to_string());
    }
    if total_saved_kib > i64::MAX as i128 || total_saved_kib < i64::MIN as i128 {
        return Err("saved_kib overflow".to_string());
    }

    selected_ids.sort();
    released_ids.sort();

    Ok(json!({
        "selected": selected_ids,
        "released": released_ids,
        "saved_kib": total_saved_kib as i64,
        "saved_us": total_saved_us as i64,
        "partitions": partition_count,
    }))
}

/// Compare two equal-popcount masks whose bit order is lexical component ID.
fn lex_mask_less(a: usize, b: usize) -> bool {
    let diff = a ^ b;
    if diff == 0 {
        return false;
    }
    let lowest = diff.isolate_lowest_one();
    (a & lowest) != 0
}

#[cfg(test)]
mod tests {
    use super::plan;
    use serde_json::{json, Value};

    #[test]
    fn later_component_can_require_earlier_or_mutually_dependent_component() {
        let mut a = comp("a", "n", 0, 0, 0, 0, 1);
        let mut b = comp("b", "n", 5, 10, 1, 1, 3);
        b["requires"] = json!(["a"]);
        for deps in [json!([]), json!(["b"])] {
            a["requires"] = deps;
            let out =
                plan(&json!({"hosts":[{"id":"n","kib":100,"retained":false}],"components":[b,a]}))
                    .unwrap();
            assert_eq!(out["selected"], json!(["a", "b"]));
            assert_eq!(out["saved_us"], 24);
        }
    }

    fn comp(
        id: &str,
        host: &str,
        native_kib: i64,
        js: i64,
        native: i64,
        bridge: i64,
        calls: i64,
    ) -> Value {
        json!({
            "id": id,
            "host": host,
            "native_kib": native_kib,
            "eligible": true,
            "requires": [],
            "js_us": js,
            "native_us": native,
            "bridge_us": bridge,
            "calls": calls
        })
    }

    fn ok(input: Value) -> (Vec<String>, Vec<String>, i64, i64, i64) {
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
        (
            sel,
            rel,
            o["saved_kib"].as_i64().unwrap(),
            o["saved_us"].as_i64().unwrap(),
            o["partitions"].as_i64().unwrap(),
        )
    }

    #[test]
    fn selects_profitable_component_and_counts_bridge_cost() {
        let input = json!({
            "hosts": [{"id": "h", "kib": 500, "retained": false}],
            "components": [
                comp("a", "h", 100, 100, 20, 10, 10)
            ]
        });
        let (sel, rel, kib, us, parts) = ok(input);
        assert_eq!(sel, vec!["a"]);
        assert_eq!(rel, vec!["h"]);
        assert_eq!(kib, 400);
        // 10 calls * (100 - 20 - 10)
        assert_eq!(us, 700);
        assert_eq!(parts, 1);
    }

    #[test]
    fn bridge_cost_can_make_selection_unprofitable() {
        let input = json!({
            "hosts": [{"id": "h", "kib": 5000, "retained": false}],
            "components": [
                comp("a", "h", 100, 50, 10, 40, 10) // net time zero
            ]
        });
        let (sel, rel, kib, us, parts) = ok(input);
        assert!(sel.is_empty());
        assert!(rel.is_empty());
        assert_eq!(kib, 0);
        assert_eq!(us, 0);
        assert_eq!(parts, 0);
    }

    #[test]
    fn requires_positive_time_and_nonnegative_memory_per_group() {
        let negative_memory = json!({
            "hosts": [{"id": "h", "kib": 50, "retained": false}],
            "components": [
                comp("a", "h", 100, 100, 10, 10, 1)
            ]
        });
        let (sel, rel, kib, us, parts) = ok(negative_memory);
        assert!(sel.is_empty());
        assert_eq!((rel.len(), kib, us, parts), (0, 0, 0, 0));

        let retained_host_ok = json!({
            "hosts": [{"id": "h", "kib": 0, "retained": true}],
            "components": [
                comp("a", "h", 0, 100, 10, 10, 1)
            ]
        });
        let (sel, rel, kib, us, parts) = ok(retained_host_ok);
        assert_eq!(sel, vec!["a"]);
        assert!(rel.is_empty());
        assert_eq!(kib, 0);
        assert_eq!(us, 80);
        assert_eq!(parts, 1);
    }

    #[test]
    fn independent_regions_are_optimised_separately() {
        let input = json!({
            "hosts": [
                {"id": "h1", "kib": 500, "retained": false},
                {"id": "h2", "kib": 500, "retained": false},
                {"id": "h3", "kib": 500, "retained": false}
            ],
            "components": [
                comp("a", "h1", 100, 100, 10, 10, 1),
                comp("b", "h2", 100, 50, 10, 10, 1),
                comp("c", "h3", 100, 10, 50, 10, 1)
            ]
        });
        let (sel, rel, kib, us, parts) = ok(input);
        assert_eq!(sel, vec!["a", "b"]);
        assert_eq!(rel, vec!["h1", "h2"]);
        assert_eq!(kib, 800);
        assert_eq!(us, 80 + 30);
        assert_eq!(parts, 2);
    }

    #[test]
    fn shared_host_and_dependencies_merge_regions() {
        let input = json!({
            "hosts": [
                {"id": "h1", "kib": 500, "retained": false},
                {"id": "h2", "kib": 500, "retained": false}
            ],
            "components": [
                {"id": "a", "host": "h1", "native_kib": 100, "eligible": true,
                 "requires": ["b"], "js_us": 100, "native_us": 10, "bridge_us": 0, "calls": 1},
                {"id": "b", "host": "h2", "native_kib": 100, "eligible": true,
                 "requires": [], "js_us": 100, "native_us": 10, "bridge_us": 0, "calls": 1}
            ]
        });
        let (sel, rel, kib, us, parts) = ok(input);
        assert_eq!(sel, vec!["a", "b"]);
        assert_eq!(rel, vec!["h1", "h2"]);
        assert_eq!(kib, 800);
        assert_eq!(us, 180);
        assert_eq!(parts, 1);
    }

    #[test]
    fn tie_prefers_fewer_selected_components() {
        let tie = json!({
            "hosts": [{"id": "hr", "kib": 999, "retained": true}],
            "components": [
                {"id": "a", "host": "hr", "native_kib": 0, "eligible": true,
                 "requires": [], "js_us": 100, "native_us": 0, "bridge_us": 0, "calls": 1},
                {"id": "b", "host": "hr", "native_kib": 0, "eligible": true,
                 "requires": ["c"], "js_us": 100, "native_us": 0, "bridge_us": 0, "calls": 1},
                {"id": "c", "host": "hr", "native_kib": 0, "eligible": true,
                 "requires": [], "js_us": 0, "native_us": 100, "bridge_us": 0, "calls": 1}
            ]
        });
        // {a} and {a,b,c} both save 100us and 0kib; fewer selected wins.
        let (sel, rel, kib, us, parts) = ok(tie);
        assert_eq!(sel, vec!["a"]);
        assert!(rel.is_empty());
        assert_eq!(kib, 0);
        assert_eq!(us, 100);
        assert_eq!(parts, 1);
    }

    #[test]
    fn oversize_region_is_skipped_conservatively() {
        let mut components = Vec::new();
        for i in 0..21 {
            components.push(comp(&format!("c{i:02}"), "big", 0, 100, 0, 0, 1));
        }
        components.push(comp("ok", "small", 0, 100, 0, 0, 1));
        let input = json!({
            "hosts": [
                {"id": "big", "kib": 10000, "retained": false},
                {"id": "small", "kib": 10, "retained": false}
            ],
            "components": components
        });
        let (sel, rel, _, us, parts) = ok(input);
        assert_eq!(sel, vec!["ok"]);
        assert_eq!(rel, vec!["small"]);
        assert_eq!(us, 100);
        assert_eq!(parts, 1);
    }

    #[test]
    fn scales_to_one_thousand_small_groups() {
        let mut hosts = Vec::new();
        let mut components = Vec::new();
        for i in 0..1000 {
            let hid = format!("h{i:04}");
            let cid = format!("c{i:04}");
            hosts.push(json!({"id": hid, "kib": 100, "retained": false}));
            components.push(comp(&cid, &hid, 10, 100, 10, 5, 1));
        }
        let (sel, rel, kib, us, parts) = ok(json!({"hosts": hosts, "components": components}));
        assert_eq!(sel.len(), 1000);
        assert_eq!(rel.len(), 1000);
        assert_eq!(kib, 90000);
        assert_eq!(us, 85000);
        assert_eq!(parts, 1000);
    }

    #[test]
    fn validation_and_overflow_rejected() {
        let base_host = json!([{"id": "h", "kib": 100, "retained": false}]);
        assert!(plan(&json!(null)).is_err());
        assert!(plan(&json!({"hosts": []})).is_err());

        let mut bad = comp("a", "h", 1, 10, 1, 0, 1);
        bad.as_object_mut()
            .unwrap()
            .insert("bridge_us".into(), json!(-1));
        assert!(plan(&json!({"hosts": base_host, "components": [bad]})).is_err());

        let mut missing = comp("a", "h", 1, 10, 1, 0, 1);
        missing.as_object_mut().unwrap().remove("calls");
        assert!(plan(&json!({"hosts": base_host, "components": [missing]})).is_err());

        // Host kib total overflow.
        assert!(plan(&json!({
            "hosts": [
                {"id": "a", "kib": i64::MAX, "retained": false},
                {"id": "b", "kib": 1, "retained": false}
            ],
            "components": []
        }))
        .is_err());

        // Individual time savings overflows final i64.
        let huge = comp("a", "h", 0, i64::MAX, 0, 0, 2);
        assert!(plan(&json!({"hosts": base_host, "components": [huge]})).is_err());

        // Aggregate i128 overflow from repeated large negative products.
        let negatives: Vec<_> = (0..3)
            .map(|i| {
                json!({
                    "id": format!("n{i}"),
                    "host": format!("h{i}"),
                    "native_kib": 0,
                    "eligible": true,
                    "requires": [],
                    "js_us": 0,
                    "native_us": i64::MAX,
                    "bridge_us": i64::MAX,
                    "calls": i64::MAX
                })
            })
            .collect();
        let hosts: Vec<_> = (0..3)
            .map(|i| json!({"id": format!("h{i}"), "kib": 1, "retained": false}))
            .collect();
        assert!(plan(&json!({"hosts": hosts, "components": negatives})).is_err());
    }

    #[test]
    fn empty_plan_is_valid() {
        let (sel, rel, kib, us, parts) = ok(json!({"hosts": [], "components": []}));
        assert!(sel.is_empty());
        assert!(rel.is_empty());
        assert_eq!(kib, 0);
        assert_eq!(us, 0);
        assert_eq!(parts, 0);
    }
}
