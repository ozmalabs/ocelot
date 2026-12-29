//! Read-only recommendations. Policy supplies labels and priorities.
//! Source witnesses supply the actual reader signatures, fields, bounded
//! query, identity checks, key relationships and pause/revision veto.
mod infer;
pub(super) use infer::constructed;
pub(crate) use infer::{decision_reader, DecisionReader};
mod read;
mod sets;

use super::{fields, file_limit::statements, python, regression::public, tail};
use crate::{
    evidence::{Branch, Evidence, Rule},
    sha,
    source::*,
};
use serde::Deserialize;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

type Cases = Vec<(String, Vec<Vec<String>>, String)>;

#[derive(Deserialize, serde::Serialize)]
#[serde(deny_unknown_fields)]
struct Policy {
    watch: String,
    result: (String, String),
    cases: Cases,
}

pub(super) fn literal<'s>(s: &Source<'s>, n: Node<'_>) -> Result<&'s str> {
    let raw = s.get(n);
    let body = raw
        .strip_prefix('\'')
        .and_then(|t| t.strip_suffix('\''))
        .or_else(|| raw.strip_prefix('"').and_then(|t| t.strip_suffix('"')));
    public(
        body.filter(|_| n.kind() == "string")
            .ok_or("expected a literal word")?,
    )
}

fn policy(raw: &str) -> Result<Policy> {
    if raw.len() > 4096 {
        return Err("expected a decision policy up to 4 KiB".into());
    }
    let table: Policy =
        serde_json::from_str(raw).map_err(|e| format!("invalid decision policy: {e}"))?;
    public(&table.watch)?;
    public(&table.result.0)?;
    public(&table.result.1)?;
    if !(1..=12).contains(&table.cases.len()) {
        return Err("specify one to twelve decision states".into());
    }
    for (state, rows, otherwise) in &table.cases {
        public(state)?;
        public(otherwise)?;
        if rows.len() > 6 {
            return Err("use up to six tests per decision state".into());
        }
        for row in rows {
            for item in row {
                public(item)?;
            }
        }
    }
    Ok(table)
}

struct SourcePlan<'a, 'n> {
    s: &'a Source<'a>,
    class: Node<'n>,
    target: &'a str,
    reader: read::Reader,
    failed: String,
}

impl SourcePlan<'_, '_> {
    fn branch(
        &self,
        g: &mut Evidence,
        state: String,
        rows: Vec<Vec<String>>,
        fallback: String,
    ) -> Result<Branch> {
        let r = &self.reader;
        if !r.states.contains(&state) {
            return Err(format!("the status reader does not report {state}"));
        }
        let known =
            |key: &str| r.fields.contains(key) && r.key != key && !r.constants.contains_key(key);
        let mut prepare = vec![];
        let mut rules = vec![];
        let mut available = None;
        let mut covered = false;
        for row in rows {
            let words = row.iter().map(String::as_str).collect::<Vec<_>>();
            let (kind, test, label) = match words.as_slice() {
                ["same", left, right, label] if known(left) && known(right) && left != right => (
                    "same",
                    format!("report['{left}'] and report['{left}'] == report['{right}']"),
                    label,
                ),
                ["present", name, label] if known(name) => {
                    ("present", format!("report['{name}']"), label)
                }
                ["empty", name, label] if known(name) => {
                    ("empty", format!("not report['{name}']"), label)
                }
                ["ready", example, category, label] if available.is_none() && rules.is_empty() => {
                    let query =
                        sets::available(self.s, g, self.class, self.target, r, example, category)?;
                    available = Some(query.relation);
                    prepare.extend(query.setup);
                    prepare.push(format!("    return {}", self.failed));
                    ("ready", query.test, label)
                }
                ["covers", rows, done, extra, label] if !covered => {
                    let source = available
                        .as_ref()
                        .ok_or("coverage needs a preceding ready query in this state")?;
                    let (setup, condition) =
                        source.coverage(self.s, self.class, self.target, rows, done, extra)?;
                    prepare.extend(setup.lines().map(str::to_owned));
                    covered = true;
                    ("covers", condition, label)
                }
                _ => return Err(format!("unknown or unsupported predicate for {state}")),
            };
            rules.push(Rule {
                kind,
                test,
                label: (*label).into(),
            });
        }
        Ok(Branch {
            state,
            prepare,
            rules,
            fallback,
        })
    }
}

pub(super) fn add(
    s: &Source<'_>,
    g: &mut Evidence,
    owner: &str,
    name: &str,
    from: &str,
    raw: &str,
) -> Result<Vec<Edit>> {
    let policy = policy(raw)?;
    for word in [owner, name, from] {
        public(word)?;
    }
    if name == from
        || nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "identifier").any(|n| {
            matches!(s.get(n), "any" | "set" | "tuple" | "type" | "bool" | "len")
                && tail::declares(n)
        })
    {
        return Err("expected distinct methods and unshadowed collection operations".into());
    }
    let class = tail::owner(s, g, owner)?;
    let f = tail::method(s, g, class, from)?;
    let reader = read::bind(s, g, class, f, name, &policy.watch)?;
    let (key, fallback) = policy.result;
    if reader.fields.contains(&key)
        || key == "authority"
        || [
            reader.paused.as_str(),
            reader.store.as_str(),
            reader.subject.as_str(),
        ]
        .contains(&name)
    {
        return Err("expected a new recommendation field and method".into());
    }
    let failed = reader.output(&key, &format!("'{fallback}'"));
    let plan = SourcePlan {
        s,
        class,
        target: name,
        reader,
        failed,
    };
    let mut branches = Vec::new();
    for (state, rules, otherwise) in policy.cases {
        branches.push(plan.branch(g, state, rules, otherwise)?);
    }
    let r = &plan.reader;
    let parameter = &r.parameter;
    let mut body = vec![
        format!("snapshot = {}", r.snapshot),
        format!("report = self.{from}({parameter}={parameter})"),
    ];
    body.extend(g.decision_table(from, &r.key, &fallback, branches)?);
    let watch = policy.watch;
    body.extend([
        format!(
            "if self.{}() or {}['{watch}'] != snapshot['{watch}']:",
            r.paused, r.snapshot
        ),
        format!("    choice = '{fallback}'"),
        format!("return {}", r.output(&key, "choice")),
    ]);
    let declaration = format!(
        "def {name}(self, *, {parameter}):\n        {}",
        body.join("\n        ")
    );
    if s.indent(f)? != "    " {
        return Err("expected a four-space class indentation".into());
    }
    g.operands(&sha(&format!("{}\n{declaration}", s.get(f))), None)?;
    if nodes(class, "identifier").any(|n| s.get(n) == name) {
        let prior = tail::method(s, g, class, name)?;
        if prior.prev_named_sibling() != Some(f) || s.get(prior) != declaration {
            return Err(format!("partial or conflicting decision method {name}"));
        }
        return Ok(vec![]);
    }
    Ok(vec![Edit::insert(
        s.line(f)?.end,
        format!("\n    {declaration}\n"),
    )])
}
