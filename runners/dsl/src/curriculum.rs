//! Pure curriculum selection over a graph projection. First request the live
//! evidence endpoints, then rank the replayable subset of that same projection.
use crate::sym::Interner;
use crate::value::{SurfaceKind, Value};
use serde_json::{json, Value as J};
use std::cmp::Reverse;
use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;

pub fn call_tool(args: &[Value], _: &Interner) -> Value {
    let [Value::Surface(SurfaceKind::Bytes, bytes)] = args else {
        return Value::None;
    };
    let Ok(input) = serde_json::from_slice::<J>(bytes) else {
        return Value::None;
    };
    Value::Surface(
        SurfaceKind::Text,
        Arc::from(select(&input).to_string().into_bytes()),
    )
}

fn text<'a>(a: &'a J, key: &str) -> &'a str {
    a[key].as_str().unwrap_or("").trim()
}
fn num(a: &J, key: &str) -> i64 {
    a[key]
        .as_i64()
        .or_else(|| text(a, key).parse().ok())
        .unwrap_or_default()
}
fn list(v: &J) -> &[J] {
    v.as_array().map(Vec::as_slice).unwrap_or_default()
}
fn words(s: &str) -> BTreeSet<String> {
    s.to_lowercase()
        .split(|c: char| !c.is_ascii_alphabetic())
        .filter(|w| !w.is_empty())
        .map(str::to_owned)
        .collect()
}

const EVAL: &str = "independent_evaluation";
const KINDS: &[&str] = &[
    "reply_fix",
    "self_improvement",
    "unanswered",
    "code_write",
    "reply_quality",
    "lesson_adoption",
];
const STOP: &str = "about after also and are based choose could decide from help improve improving into learn learning next one own pick practice recent select should skill something that the their these this those through to useful using what when where which with work would your";

fn open(row: &J, history: &[&J], only: bool) -> bool {
    let a = &row["attrs"];
    let source = text(a, "source");
    if !matches!(text(a, "status"), "noted" | "promoted")
        || !KINDS.contains(&text(a, "kind"))
        || text(a, "content").is_empty()
        || (only && source != EVAL)
        || !matches!(
            source,
            EVAL | "human_feedback"
                | "conversation"
                | "implicit"
                | "teacher_learning"
                | "self_curriculum"
        )
    {
        return false;
    }
    if source == "self_curriculum"
        && (num(a, "selected_count") > 1 || a["curriculum_wrapper"] == true)
    {
        return false;
    }
    let pipelines = list(&row["pipelines"]);
    if matches!(source, "teacher_learning" | "self_curriculum")
        && !pipelines.is_empty()
        && pipelines.iter().all(|p| p == "experiment")
    {
        return false;
    }
    !history.iter().any(|h| {
        if source != EVAL {
            return true;
        }
        if !h["selected_evaluation_batch_id"].is_null() {
            return num(h, "selected_evaluation_batch_id") == num(a, "latest_evaluation_batch_id");
        }
        let hash = text(h, "selected_evaluation_checkpoint_sha256");
        !hash.is_empty() && hash == text(a, "evaluation_checkpoint_sha256")
    })
}

struct Candidate<'a> {
    id: i64,
    attrs: &'a J,
    hits: usize,
    identity: String,
    stable: String,
}
impl Candidate<'_> {
    fn dimension(&self) -> &str {
        text(self.attrs, "evaluation_dimension")
    }
    fn priority(&self) -> i64 {
        num(self.attrs, "priority")
    }
    fn recurrence(&self) -> i64 {
        num(self.attrs, "evaluation_recurrence_count").max(1)
    }
    fn rank(
        &self,
    ) -> (
        Reverse<usize>,
        Reverse<i64>,
        bool,
        Reverse<i64>,
        &str,
        &str,
        i64,
    ) {
        (
            Reverse(self.hits),
            Reverse(self.priority()),
            text(self.attrs, "status") != "promoted",
            Reverse(self.recurrence()),
            &self.identity,
            &self.stable,
            self.id,
        )
    }
}

// Narrow a whole-turn miss only if one component explains it. A second
// independently failed component vetoes narrowing for this portfolio.
fn refinement<'a>(
    groups: &BTreeMap<&'a str, Vec<&Candidate>>,
    batches: &J,
    practice: &BTreeMap<&str, usize>,
) -> Option<&'a str> {
    let least = groups.keys().map(|d| practice[d]).min()?;
    let mut options = BTreeSet::new();
    for (dimension, rows) in groups {
        if !dimension.to_lowercase().starts_with("whole-turn ") {
            continue;
        }
        for row in rows {
            let cases = list(&batches[num(row.attrs, "latest_evaluation_batch_id").to_string()]);
            for whole in cases.iter().filter(|c| {
                text(c, "dimension") == *dimension
                    && c["passed"] != true
                    && !text(c, "prompt").is_empty()
            }) {
                let mut failed = BTreeSet::new();
                for case in cases {
                    let d = text(case, "dimension");
                    let lower = d.to_lowercase();
                    if case["prompt"] == whole["prompt"]
                        && case["passed"] != true
                        && (lower.starts_with("multi-ask ") || lower.starts_with("multi-turn "))
                    {
                        if let Some((&key, _)) = groups.get_key_value(d) {
                            failed.insert(key);
                        }
                    }
                }
                if failed.len() > 1 {
                    return None;
                }
                if let Some(&component) = failed.first() {
                    if practice[component] == least {
                        options.insert((Reverse(row.recurrence()), component));
                    }
                }
            }
        }
    }
    options.first().map(|o| o.1)
}

fn dimension_words(s: &str) -> BTreeSet<String> {
    let mut terms = words(s);
    for word in
        "multi ask asks whole turn same family completeness subtask subtasks request requests"
            .split_whitespace()
    {
        terms.remove(word);
    }
    terms
}

fn select(input: &J) -> J {
    let only = input["evaluation_only"] == true;
    let mut history: BTreeMap<i64, Vec<&J>> = BTreeMap::new();
    let mut practice = BTreeMap::new();
    let mut prior = Vec::new();
    for h in list(&input["history"]) {
        let a = &h["attrs"];
        let d = text(a, "selected_evaluation_dimension");
        if !d.is_empty() {
            *practice.entry(d).or_insert(0usize) += 1;
            prior.push(dimension_words(d));
        }
        if matches!(
            text(a, "status"),
            "selected" | "submitted" | "staged" | "adopted"
        ) {
            for id in list(&h["selected"]).iter().filter_map(J::as_i64) {
                history.entry(id).or_default().push(a);
            }
        }
    }
    let rows: Vec<_> = list(&input["rows"])
        .iter()
        .filter(|r| {
            open(
                r,
                history
                    .get(&num(r, "id"))
                    .map(Vec::as_slice)
                    .unwrap_or_default(),
                only,
            )
        })
        .collect();
    if input["evidence"].is_null() {
        let ids: Vec<_> = rows.iter().map(|r| num(r, "id")).collect();
        let batches: BTreeSet<_> = rows
            .iter()
            .filter(|r| {
                text(&r["attrs"], "evaluation_dimension")
                    .to_lowercase()
                    .starts_with("whole-turn ")
            })
            .map(|r| num(&r["attrs"], "latest_evaluation_batch_id"))
            .collect();
        return json!({"ids":ids,"batches":batches});
    }
    let mut query = words(text(input, "framing"));
    query.retain(|w| w.len() > 2 && !STOP.split_whitespace().any(|s| s == w));
    let mut candidates = Vec::new();
    for row in rows {
        let id = num(row, "id");
        let evidence = &input["evidence"][id.to_string()];
        if evidence["replayable"] != true {
            continue;
        }
        let a = &row["attrs"];
        let content = text(a, "content")
            .split_whitespace()
            .collect::<Vec<_>>()
            .join(" ")
            .to_lowercase();
        let mut terms = words(&content);
        terms.extend(words(text(a, "evaluation_dimension")));
        let hits = terms.intersection(&query).count();
        let scope: Vec<_> = [
            "source",
            "kind",
            "scope",
            "scope_id",
            "session",
            "session_id",
            "conversation_id",
            "source_id",
            "source_message_id",
            "message_id",
            "evidence",
            "evidence_id",
            "evidence_key",
            "provenance",
            "evaluation_dimension",
            "evaluation_case_key",
            "evaluation_checkpoint_sha256",
            "latest_evaluation_batch_id",
            "observed_dialogue",
        ]
        .iter()
        .map(|&k| &a[k])
        .collect();
        let identity = json!([content, scope, evidence]).to_string();
        candidates.push(Candidate {
            id,
            attrs: a,
            hits,
            identity,
            stable: a.to_string(),
        });
    }
    candidates.sort_by(|a, b| a.rank().cmp(&b.rank()));
    let mut equivalents = BTreeMap::new();
    for c in &candidates {
        *equivalents.entry(&c.identity).or_insert(0usize) += 1;
    }
    let mut seen = BTreeSet::new();
    let unique: Vec<_> = candidates
        .iter()
        .filter(|c| seen.insert(&c.identity))
        .collect();
    let mut groups = BTreeMap::new();
    for c in &unique {
        if text(c.attrs, "source") == EVAL {
            groups
                .entry(c.dimension())
                .or_insert_with(Vec::new)
                .push(*c);
            practice.entry(c.dimension()).or_default();
        }
    }
    let refined = refinement(&groups, &input["batches"], &practice);
    let focus = groups
        .iter()
        .min_by_key(|(&d, rows)| {
            let outage = d == "response generation availability"
                && rows.iter().any(|r| {
                    num(r.attrs, "evaluation_no_response_count").saturating_mul(2)
                        >= num(r.attrs, "evaluation_total_cases").max(1)
                });
            let lower = d.to_lowercase();
            let trajectory = lower.starts_with("whole-turn ") || lower.starts_with("multi-turn ");
            let tokens = dimension_words(d);
            let overlap = prior
                .iter()
                .map(|p| {
                    tokens.intersection(p).count() as f64 / tokens.union(p).count().max(1) as f64
                })
                .fold(0.0, f64::max);
            (
                Reverse(rows[0].hits),
                Some(d) != refined,
                !outage,
                practice[d],
                !trajectory,
                overlap.to_bits(),
                Reverse(rows[0].priority()),
                Reverse(rows.iter().map(|r| r.recurrence()).max()),
                lower,
            )
        })
        .map(|(&d, _)| d);

    // One evaluation dimension competes alongside ordinary concerns. Within
    // each relevance tier, give every family a first turn before repeats.
    let mut queues = BTreeMap::new();
    let mut ordered = Vec::new();
    for c in unique {
        let eval = text(c.attrs, "source") == EVAL;
        if eval && Some(c.dimension()) != focus {
            continue;
        }
        let kind = text(c.attrs, "kind");
        let round = queues.entry((c.hits, kind)).or_insert(0usize);
        ordered.push((*round, c));
        *round += 1;
    }
    ordered.sort_by(|(i, a), (j, b)| {
        (Reverse(a.hits), i, a.rank()).cmp(&(Reverse(b.hits), j, b.rank()))
    });
    let mut selected = Vec::new();
    for (round, c) in ordered
        .into_iter()
        .take(num(input, "limit").max(0) as usize)
    {
        let kind = text(c.attrs, "kind");
        let d = c.dimension();
        let mut terms = words(text(c.attrs, "content"));
        terms.extend(words(d));
        let matched: Vec<_> = query.intersection(&terms).collect();
        selected.push(json!({
            "concern_id": c.id, "family": kind, "source": text(c.attrs, "source"),
            "capability_label": if d.is_empty() { kind } else { d },
            "matched_terms": matched,
            "relevance_score": (10000.0 * c.hits as f64 / query.len().max(1) as f64).round() / 10000.0,
            "priority": c.priority(), "promoted": text(c.attrs, "status") == "promoted",
            "equivalent_count": equivalents[&c.identity], "family_round": round,
            "evaluation_only": only, "evaluation_focus": focus, "refined_subtask": refined,
            "prior_selections": practice.get(d), "recurrence": c.recurrence(),
            "policy": "framing_then_family_round_then_priority"
        }));
    }
    J::Array(selected)
}
