//! Bounded component-trace transfer across moved positions.
//!
//! Input is a small set of training `(source, target)` ordered traces of
//! components (each component is a fixed-width vector of string fields) plus
//! unseen source traces.  Learning searches a bounded space of partial
//! bijections from target component positions to source component positions
//! (or literal insertions), and for each mapped component a bounded field
//! correspondence (copy a source field, or emit a literal).
//!
//! The learned model is accepted only when it is the UNIQUE semantic model
//! consistent with every training pair.  Zero consistent models and multiple
//! consistent models both abstain; ambiguity is never resolved by a tiebreak.
//! Copy correspondences are preferred over literals when both explain the
//! training data, and same-index field copies are preferred, so constant
//! nuisance attributes do not manufacture spurious ambiguity.  Held-out
//! targets are never part of the request.
//!
//! Bounds: at most 64 training pairs, 6 components per trace, 8 fields per
//! component, 256 queries.  Anything outside the bounds abstains/errors rather
//! than searching unboundedly.

use serde_json::{json, Value};
use std::collections::BTreeSet;

pub const MAX_TRAIN: usize = 64;
pub const MAX_QUERIES: usize = 256;
pub const MAX_TRACE_LEN: usize = 6;
pub const MAX_FIELDS: usize = 8;

type Trace = Vec<Vec<String>>;

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum FieldMap {
    Copy(usize),
    Const(String),
}

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Slot {
    Copy {
        source: usize,
        fields: Vec<FieldMap>,
    },
    Insert {
        fields: Vec<FieldMap>,
    },
}

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Model {
    pub source_len: usize,
    pub slots: Vec<Slot>,
    pub fields: usize,
}

enum BuildOutcome {
    Valid(Model),
    Ambiguous,
    Invalid,
}

enum FieldErr {
    Invalid,
    Ambiguous,
}

fn parse_trace(value: &Value) -> Result<Trace, String> {
    let comps = value.as_array().ok_or("trace must be an array")?;
    let mut out = Vec::with_capacity(comps.len());
    for comp in comps {
        let fields = comp.as_array().ok_or("component must be an array")?;
        let mut row = Vec::with_capacity(fields.len());
        for field in fields {
            let s = field.as_str().ok_or("component field must be a string")?;
            row.push(s.to_string());
        }
        out.push(row);
    }
    Ok(out)
}

fn trace_to_json(trace: &[Vec<String>]) -> Value {
    Value::Array(
        trace
            .iter()
            .map(|row| Value::Array(row.iter().cloned().map(Value::String).collect()))
            .collect(),
    )
}

fn model_to_json(model: &Model) -> Value {
    let slots: Vec<Value> = model
        .slots
        .iter()
        .map(|slot| match slot {
            Slot::Copy { source, fields } => json!({
                "kind": "copy",
                "source": source,
                "fields": fields_json(fields),
            }),
            Slot::Insert { fields } => json!({
                "kind": "insert",
                "fields": fields_json(fields),
            }),
        })
        .collect();
    json!({"source_len": model.source_len, "fields": model.fields, "slots": slots})
}

fn fields_json(fields: &[FieldMap]) -> Value {
    Value::Array(
        fields
            .iter()
            .map(|f| match f {
                FieldMap::Copy(i) => json!({"kind": "copy", "field": i}),
                FieldMap::Const(c) => json!({"kind": "const", "value": c}),
            })
            .collect(),
    )
}

fn resolve_field(
    examples: &[(Trace, Trace)],
    target_pos: usize,
    source_pos: usize,
    field: usize,
    fields: usize,
) -> Result<FieldMap, FieldErr> {
    let mut copies = Vec::new();
    for m in 0..fields {
        if examples
            .iter()
            .all(|(s, t)| t[target_pos][field] == s[source_pos][m])
        {
            copies.push(m);
        }
    }
    if !copies.is_empty() {
        if copies.contains(&field) {
            return Ok(FieldMap::Copy(field));
        }
        if copies.len() == 1 {
            return Ok(FieldMap::Copy(copies[0]));
        }
        return Err(FieldErr::Ambiguous);
    }
    let first = &examples[0].1[target_pos][field];
    if examples.iter().all(|(_, t)| &t[target_pos][field] == first) {
        return Ok(FieldMap::Const(first.clone()));
    }
    Err(FieldErr::Invalid)
}

fn build_model(map: &[Option<usize>], examples: &[(Trace, Trace)], fields: usize) -> BuildOutcome {
    let mut slots = Vec::with_capacity(map.len());
    for (target_pos, choice) in map.iter().enumerate() {
        match choice {
            Some(source_pos) => {
                let mut maps = Vec::with_capacity(fields);
                let mut ambiguous = false;
                for field in 0..fields {
                    match resolve_field(examples, target_pos, *source_pos, field, fields) {
                        Ok(m) => maps.push(m),
                        Err(FieldErr::Invalid) => return BuildOutcome::Invalid,
                        Err(FieldErr::Ambiguous) => ambiguous = true,
                    }
                }
                if ambiguous {
                    return BuildOutcome::Ambiguous;
                }
                if maps.iter().all(|m| matches!(m, FieldMap::Const(_))) {
                    // A mapped component whose every output field is literal
                    // is semantically an insertion; normalize so equivalent
                    // correspondences deduplicate to one model.
                    slots.push(Slot::Insert { fields: maps });
                } else {
                    slots.push(Slot::Copy {
                        source: *source_pos,
                        fields: maps,
                    });
                }
            }
            None => {
                let mut maps = Vec::with_capacity(fields);
                for field in 0..fields {
                    let first = &examples[0].1[target_pos][field];
                    if examples.iter().all(|(_, t)| &t[target_pos][field] == first) {
                        maps.push(FieldMap::Const(first.clone()));
                    } else {
                        return BuildOutcome::Invalid;
                    }
                }
                slots.push(Slot::Insert { fields: maps });
            }
        }
    }
    BuildOutcome::Valid(Model {
        source_len: examples[0].0.len(),
        slots,
        fields,
    })
}

fn search_models(
    examples: &[(Trace, Trace)],
    target_len: usize,
    source_len: usize,
    fields: usize,
) -> (Vec<Model>, bool, bool) {
    // Returns (unique models capped at 2, saw_ambiguous_field_map, hit_bound).
    let mut map = vec![None; target_len];
    let mut used = vec![false; source_len];
    let mut models: Vec<Model> = Vec::new();
    let mut keys: BTreeSet<String> = BTreeSet::new();
    let mut saw_ambiguous = false;

    fn recurse(
        j: usize,
        target_len: usize,
        source_len: usize,
        fields: usize,
        examples: &[(Trace, Trace)],
        map: &mut [Option<usize>],
        used: &mut [bool],
        models: &mut Vec<Model>,
        keys: &mut BTreeSet<String>,
        saw_ambiguous: &mut bool,
    ) -> bool {
        // Return true once two distinct hypotheses are known.
        if models.len() >= 2 || (*saw_ambiguous && !models.is_empty()) {
            return true;
        }
        if j == target_len {
            match build_model(map, examples, fields) {
                BuildOutcome::Valid(model) => {
                    let key = format!("{:?}", model);
                    if keys.insert(key) {
                        models.push(model);
                    }
                }
                BuildOutcome::Ambiguous => {
                    *saw_ambiguous = true;
                }
                BuildOutcome::Invalid => {}
            }
            return models.len() >= 2 || (*saw_ambiguous && !models.is_empty());
        }
        // Insertion choice.
        map[j] = None;
        if recurse(
            j + 1,
            target_len,
            source_len,
            fields,
            examples,
            map,
            used,
            models,
            keys,
            saw_ambiguous,
        ) {
            return true;
        }
        // Partial-bijection source choices.
        for i in 0..source_len {
            if used[i] {
                continue;
            }
            used[i] = true;
            map[j] = Some(i);
            let stop = recurse(
                j + 1,
                target_len,
                source_len,
                fields,
                examples,
                map,
                used,
                models,
                keys,
                saw_ambiguous,
            );
            used[i] = false;
            map[j] = None;
            if stop {
                return true;
            }
        }
        false
    }

    recurse(
        0,
        target_len,
        source_len,
        fields,
        examples,
        &mut map,
        &mut used,
        &mut models,
        &mut keys,
        &mut saw_ambiguous,
    );
    (models, saw_ambiguous, false)
}

pub enum LearnOutcome {
    Model(Model),
    Abstain(String),
}

fn constant_trace_field_count(traces: &[&Trace]) -> Option<usize> {
    let mut f = None;
    for trace in traces {
        for comp in *trace {
            match f {
                None => f = Some(comp.len()),
                Some(n) if n != comp.len() => return None,
                _ => {}
            }
        }
    }
    f
}

pub fn learn(examples_in: &[(Trace, Trace)]) -> LearnOutcome {
    if examples_in.is_empty() {
        return LearnOutcome::Abstain("no_training_data".into());
    }
    if examples_in.len() > MAX_TRAIN {
        return LearnOutcome::Abstain("training_bound_exceeded".into());
    }
    for (s, t) in examples_in {
        if s.len() > MAX_TRACE_LEN || t.len() > MAX_TRACE_LEN {
            return LearnOutcome::Abstain("trace_bound_exceeded".into());
        }
        if s.iter().any(|c| c.len() > MAX_FIELDS) || t.iter().any(|c| c.len() > MAX_FIELDS) {
            return LearnOutcome::Abstain("field_bound_exceeded".into());
        }
    }
    let all: Vec<&Trace> = examples_in.iter().flat_map(|(s, t)| [s, t]).collect();
    let fields = match constant_trace_field_count(&all) {
        Some(f) if f > 0 => f,
        Some(_) => return LearnOutcome::Abstain("empty_component".into()),
        None => return LearnOutcome::Abstain("inconsistent_field_width".into()),
    };
    let source_len = examples_in[0].0.len();
    let target_len = examples_in[0].1.len();
    if examples_in
        .iter()
        .any(|(s, t)| s.len() != source_len || t.len() != target_len)
    {
        return LearnOutcome::Abstain("inconsistent_trace_shape".into());
    }
    let (models, saw_ambiguous, _) = search_models(examples_in, target_len, source_len, fields);
    if saw_ambiguous {
        return LearnOutcome::Abstain("ambiguous_correspondence".into());
    }
    match models.len() {
        1 => LearnOutcome::Model(models.into_iter().next().unwrap()),
        0 => LearnOutcome::Abstain("no_consistent_correspondence".into()),
        _ => LearnOutcome::Abstain("ambiguous_correspondence".into()),
    }
}

pub fn apply(model: &Model, source: &Trace) -> Result<Trace, String> {
    if source.len() != model.source_len {
        return Err("query_length_mismatch".into());
    }
    if source.iter().any(|c| c.len() != model.fields) {
        return Err("query_field_mismatch".into());
    }
    let mut out = Vec::with_capacity(model.slots.len());
    for slot in &model.slots {
        match slot {
            Slot::Copy {
                source: idx,
                fields,
            } => {
                let comp = source
                    .get(*idx)
                    .ok_or_else(|| "query_slot_out_of_range".to_string())?;
                let mut row = Vec::with_capacity(fields.len());
                for f in fields {
                    match f {
                        FieldMap::Copy(m) => row.push(comp.get(*m).ok_or("invalid field")?.clone()),
                        FieldMap::Const(c) => row.push(c.clone()),
                    }
                }
                out.push(row);
            }
            Slot::Insert { fields } => {
                let mut row = Vec::with_capacity(fields.len());
                for f in fields {
                    match f {
                        FieldMap::Const(c) => row.push(c.clone()),
                        FieldMap::Copy(_) => return Err("invalid_insert_model".into()),
                    }
                }
                out.push(row);
            }
        }
    }
    Ok(out)
}

pub fn decide(request: &Value) -> Result<Value, String> {
    let train_values = request["train"].as_array().ok_or("missing train array")?;
    let query_values = request["queries"]
        .as_array()
        .ok_or("missing queries array")?;
    if train_values.len() > MAX_TRAIN {
        return Err("training_bound_exceeded".into());
    }
    if query_values.len() > MAX_QUERIES {
        return Err("query_bound_exceeded".into());
    }
    let mut train = Vec::with_capacity(train_values.len());
    for example in train_values {
        train.push((
            parse_trace(&example["source"])?,
            parse_trace(&example["target"])?,
        ));
    }
    let mut queries = Vec::with_capacity(query_values.len());
    for query in query_values {
        let id = query["id"].as_str().unwrap_or("").to_string();
        queries.push((id, parse_trace(&query["source"])?));
    }

    let outcome = learn(&train);
    let mut predictions = Vec::with_capacity(queries.len());
    match outcome {
        LearnOutcome::Abstain(reason) => {
            for (id, _) in &queries {
                predictions.push(json!({
                    "id": id,
                    "status": "abstain",
                    "reason": reason,
                }));
            }
            Ok(json!({
                "status": "abstain",
                "reason": reason,
                "model": Value::Null,
                "predictions": predictions,
            }))
        }
        LearnOutcome::Model(model) => {
            for (id, source) in &queries {
                match apply(&model, source) {
                    Ok(prediction) => predictions.push(json!({
                        "id": id,
                        "status": "ok",
                        "prediction": trace_to_json(&prediction),
                    })),
                    Err(reason) => predictions.push(json!({
                        "id": id,
                        "status": "abstain",
                        "reason": reason,
                    })),
                }
            }
            Ok(json!({
                "status": "ok",
                "model": model_to_json(&model),
                "predictions": predictions,
            }))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extra_effect_cannot_disappear_from_query() {
        let result = decide(&json!({"train":[{"source":[["a"]],"target":[["a"]]},
            {"source":[["b"]],"target":[["b"]]}],"queries":[{"id":"q","source":[["c"],["extra"]]}]})).unwrap();
        assert_eq!(result["predictions"][0]["reason"], "query_length_mismatch");
    }

    fn trace(v: &[&[&str]]) -> Trace {
        v.iter()
            .map(|comp| comp.iter().map(|s| s.to_string()).collect())
            .collect()
    }

    fn learn_and_apply(train: &[(Trace, Trace)], query: &Trace) -> Value {
        let examples: Vec<(Trace, Trace)> = train.to_vec();
        match learn(&examples) {
            LearnOutcome::Model(model) => {
                let predicted = apply(&model, query).unwrap();
                json!({"status": "ok", "prediction": trace_to_json(&predicted)})
            }
            LearnOutcome::Abstain(reason) => json!({"status": "abstain", "reason": reason}),
        }
    }

    #[test]
    fn swaps_moved_components_from_training_only() {
        let train = vec![
            (
                trace(&[
                    &["dom", "click", "#a"],
                    &["net", "fetch", "/a"],
                    &["dom", "render", "#l"],
                ]),
                trace(&[
                    &["net", "fetch", "/a"],
                    &["dom", "click", "#a"],
                    &["dom", "render", "#l"],
                ]),
            ),
            (
                trace(&[
                    &["dom", "focus", "#b"],
                    &["net", "load", "/b"],
                    &["dom", "paint", "#g"],
                ]),
                trace(&[
                    &["net", "load", "/b"],
                    &["dom", "focus", "#b"],
                    &["dom", "paint", "#g"],
                ]),
            ),
        ];
        let q = trace(&[
            &["dom", "hover", "#f"],
            &["net", "stream", "/v2/f"],
            &["dom", "reset", "#p"],
        ]);
        let out = learn_and_apply(&train, &q);
        assert_eq!(out["status"], "ok");
        assert_eq!(
            out["prediction"],
            trace_to_json(&trace(&[
                &["net", "stream", "/v2/f"],
                &["dom", "hover", "#f"],
                &["dom", "reset", "#p"]
            ]))
        );
    }

    #[test]
    fn middle_insert_relabels_and_transfers() {
        let train = vec![
            (
                trace(&[&["dom", "click", "#a"], &["net", "fetch", "/a"]]),
                trace(&[
                    &["dom", "click", "#a"],
                    &["audit", "log", "/audit"],
                    &["net", "fetch", "/a"],
                ]),
            ),
            (
                trace(&[&["input", "change", "#b"], &["net", "load", "/b"]]),
                trace(&[
                    &["input", "change", "#b"],
                    &["audit", "log", "/audit"],
                    &["net", "load", "/b"],
                ]),
            ),
        ];
        let q = trace(&[&["audio", "play", "#f"], &["net", "stream", "/v2/f"]]);
        let out = learn_and_apply(&train, &q);
        assert_eq!(out["status"], "ok");
        assert_eq!(
            out["prediction"],
            trace_to_json(&trace(&[
                &["audio", "play", "#f"],
                &["audit", "log", "/audit"],
                &["net", "stream", "/v2/f"]
            ]))
        );

        let relabel = vec![
            (
                trace(&[&["dom", "click", "#a"], &["net", "fetch", "/a"]]),
                trace(&[&["dom", "click", "#a"], &["network_guarded", "fetch", "/a"]]),
            ),
            (
                trace(&[&["input", "change", "#b"], &["net", "load", "/b"]]),
                trace(&[
                    &["input", "change", "#b"],
                    &["network_guarded", "load", "/b"],
                ]),
            ),
        ];
        let out = learn_and_apply(&relabel, &q);
        assert_eq!(out["status"], "ok");
        assert_eq!(
            out["prediction"],
            trace_to_json(&trace(&[
                &["audio", "play", "#f"],
                &["network_guarded", "stream", "/v2/f"]
            ]))
        );
    }

    #[test]
    fn ambiguous_correspondence_abstains() {
        let train = vec![
            (
                trace(&[&["dom", "click", "#a"], &["dom", "click", "#a"]]),
                trace(&[&["dom", "click", "#a"], &["audit", "log", "/audit"]]),
            ),
            (
                trace(&[&["input", "hover", "#b"], &["input", "hover", "#b"]]),
                trace(&[&["input", "hover", "#b"], &["audit", "log", "/audit"]]),
            ),
        ];
        let q = trace(&[&["dom", "a", "#1"], &["input", "b", "#2"]]);
        let out = learn_and_apply(&train, &q);
        assert_eq!(out["status"], "abstain");
        assert_eq!(out["reason"], "ambiguous_correspondence");
    }

    #[test]
    fn empty_and_contradictory_training_abstain() {
        let q = trace(&[&["dom", "a", "#1"]]);
        assert_eq!(learn_and_apply(&[], &q)["reason"], "no_training_data");
        let contradictory = vec![
            (
                trace(&[&["dom", "click", "#a"], &["net", "fetch", "/a"]]),
                trace(&[&["dom", "click", "#a"], &["net", "fetch", "/a"]]),
            ),
            (
                trace(&[&["dom", "click", "#a"], &["net", "fetch", "/a"]]),
                trace(&[&["dom", "click", "#a"], &["net", "load", "/a"]]),
            ),
        ];
        let out = learn_and_apply(&contradictory, &q);
        assert_eq!(out["status"], "abstain");
        assert_eq!(out["reason"], "no_consistent_correspondence");
    }

    #[test]
    fn bounds_abstain() {
        let big = vec![(
            trace(&[
                &["a", "b", "c"],
                &["d", "e", "f"],
                &["g", "h", "i"],
                &["j", "k", "l"],
                &["m", "n", "o"],
                &["p", "q", "r"],
                &["s", "t", "u"],
            ]),
            trace(&[&["a", "b", "c"]]),
        )];
        assert_eq!(
            learn_and_apply(&big, &trace(&[&["a", "b", "c"]]))["reason"],
            "trace_bound_exceeded"
        );
    }
}
