//! Infer a missing branch condition from executions. First observe the
//! parent, then ask whether changing a decision helps. Only a distinct,
//! ordinary source repair is allowed to enter the candidate graph.
use super::{
    trace::{self, Site},
    Binding, Change, Experiment, Probe, Reading,
};
use crate::{
    assessment,
    evidence::Evidence,
    source::{children, enclosing, identifier, nodes, Result, Source},
};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};
use substrate_rs::graph::NodeID;
use tree_sitter::Node;

mod relations;

const MAX_SITES: usize = 16;
const MAX_VISITS: usize = 8;

#[derive(Serialize)]
pub struct Watch {
    pub path: String,
    pub line: usize,
    pub names: Vec<String>,
    #[serde(skip)]
    test: Test,
}

struct Test {
    start: usize,
    end: usize,
    expression: String,
    body_line: usize,
    last_line: usize,
    priority: i32,
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Visit {
    pub line: usize,
    pub after: usize,
    pub shapes: Vec<Shape>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ranks: Option<Vec<Option<u8>>>,
}

#[derive(Clone, Copy, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum Shape {
    None,
    Yes,
    No,
    Negative,
    Zero,
    Positive,
    Empty,
    Filled,
    Other,
    Unbound,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Proof {
    pub trial: String,
    pub predicate: String,
    pub original: bool,
}

fn inputs(src: &Source<'_>, n: Node<'_>, condition: Node<'_>) -> Option<Vec<String>> {
    let owner = enclosing(n, "function_definition")?;
    let used = nodes(condition, "identifier")
        .map(|id| src.get(id))
        .collect::<BTreeSet<_>>();
    let mut names = BTreeSet::new();
    for param in children(owner.child_by_field_name("parameters")?) {
        let name = match param.kind() {
            "identifier" => param,
            "typed_parameter" => param.named_child(0)?,
            "default_parameter" | "typed_default_parameter" => param.child_by_field_name("name")?,
            _ => continue,
        };
        let text = src.get(name);
        if !matches!(text, "self" | "cls" | "_")
            && !used.contains(text)
            && text.len() <= 100
            && identifier(text).is_ok()
        {
            names.insert(text.to_owned());
        }
    }
    (1..=16)
        .contains(&names.len())
        .then(|| names.into_iter().collect())
}

fn watch(path: &str, src: &Source<'_>, site: &Site, branch: Node<'_>) -> Option<Watch> {
    let cond = branch.child_by_field_name("condition")?;
    let body = branch.child_by_field_name("consequence")?;
    if cond.start_position().row + 1 != site.line
        || cond.end_position().row + 1 != site.line
        || body.start_position().row < site.line
        || src.get(cond).len() > 256
        || matches!(
            cond.kind(),
            "true" | "false" | "none" | "integer" | "float" | "string"
        )
        || ["named_expression", "yield", "await", "lambda"]
            .iter()
            .any(|k| nodes(cond, k).next().is_some())
        || src.check_reachable(branch).is_err()
    {
        return None;
    }
    let expression = if matches!(cond.kind(), "boolean_operator" | "conditional_expression") {
        format!("({})", src.get(cond))
    } else {
        src.get(cond).to_owned()
    };
    Some(Watch {
        path: path.to_owned(),
        line: site.line,
        names: inputs(src, branch, cond)?,
        test: Test {
            start: cond.start_byte(),
            end: cond.end_byte(),
            expression,
            body_line: body.start_position().row + 1,
            last_line: body.end_position().row + 1,
            priority: site.priority,
        },
    })
}

pub(super) fn select(
    path: &str,
    src: &Source<'_>,
    sites: &[Site],
    parent: &Reading,
    out: &mut Vec<Watch>,
) {
    if parent.passed.is_empty() {
        return;
    }
    let failing: BTreeSet<_> = parent.failed.iter().collect();
    let mut hits = BTreeMap::new();
    for t in parent.traces.iter().filter(|t| t.path == path) {
        for line in t.lines.iter().copied().collect::<BTreeSet<_>>() {
            let (fail, pass) = hits.entry(line).or_insert((0, 0));
            if failing.contains(&t.check) {
                *fail += 1;
            } else {
                *pass += 1;
            }
        }
    }
    let active = sites
        .iter()
        .filter(|site| {
            hits.get(&site.line)
                .is_some_and(|&(fail, pass)| fail == failing.len() && pass > 0)
        })
        .map(|site| (site.line, site))
        .collect::<BTreeMap<_, _>>();
    if active.is_empty() {
        return;
    }
    for branch in nodes(src.root(), "if_statement").chain(nodes(src.root(), "elif_clause")) {
        if let Some(found) = active
            .get(&(branch.start_position().row + 1))
            .and_then(|site| watch(path, src, site, branch))
        {
            out.push(found);
        }
    }
}

fn validate(
    ctx: &super::Context<'_>,
    sites: &[Watch],
    parent: &Reading,
    reading: &Reading,
) -> Result<()> {
    if reading.invalid.is_some()
        || assessment::outcomes(&parent.named("", ""))?
            != assessment::outcomes(&reading.named("", ""))?
    {
        return Err("the parent outcome changed during condition observation".into());
    }
    trace::validate(ctx, reading)?;
    let expected = sites
        .iter()
        .map(|s| ((s.path.as_str(), s.line), s.names.len()))
        .collect::<BTreeMap<_, _>>();
    let mut count = 0;
    for trace in &reading.traces {
        let lines = trace.lines.iter().copied().collect::<BTreeSet<_>>();
        let mut seen = BTreeMap::new();
        for visit in &trace.visits {
            count += 1;
            let hits = seen.entry(visit.line).or_insert(0);
            *hits += 1;
            if expected.get(&(trace.path.as_str(), visit.line)) != Some(&visit.shapes.len())
                || !relations::consistent(visit)
                || !lines.contains(&visit.line)
                || (visit.after != 0 && !lines.contains(&visit.after))
                || *hits > MAX_VISITS + 1
                || count > MAX_SITES * 128 * (MAX_VISITS + 1)
            {
                return Err(
                    "condition observations do not match the requested lines and slots".into(),
                );
            }
        }
    }
    Ok(())
}

/// Evaluate only predicates whose semantics are known for these primitive
/// categories. Every executable name comes from the actual parameter list.
fn terms(name: &str, labels: &[(Shape, bool)]) -> Vec<String> {
    use Shape::*;
    if labels.iter().any(|(s, _)| *s == Unbound) {
        return Vec::new();
    }
    let mut choices = Vec::new();
    let agrees = |test: fn(Shape) -> bool| labels.iter().all(|&(shape, want)| test(shape) == want);
    if agrees(|s| s == None) {
        choices.push(format!("{name} is None"));
    }
    if agrees(|s| s != None) {
        choices.push(format!("{name} is not None"));
    }
    if labels
        .iter()
        .all(|(s, _)| matches!(s, Yes | No | Empty | Filled))
    {
        if agrees(|s| matches!(s, Yes | Filled)) {
            choices.push(name.to_owned());
        }
        if agrees(|s| matches!(s, No | Empty)) {
            choices.push(format!("not {name}"));
        }
    }
    if labels
        .iter()
        .all(|(s, _)| matches!(s, Negative | Zero | Positive))
    {
        for (op, shape) in [("<", Negative), ("==", Zero), (">", Positive)] {
            if labels.iter().all(|&(s, want)| (s == shape) == want) {
                choices.push(format!("{name} {op} 0"));
            }
        }
        for (op, shape) in [(">=", Negative), ("!=", Zero), ("<=", Positive)] {
            if labels.iter().all(|&(s, want)| (s != shape) == want) {
                choices.push(format!("{name} {op} 0"));
            }
        }
    }
    choices
}

struct Contrast<'a> {
    site: &'a Watch,
    original: bool,
    terms: Vec<String>,
}

fn at(parent: &Reading, site: &Watch) -> BTreeSet<String> {
    parent
        .traces
        .iter()
        .filter(|t| t.path == site.path && t.lines.contains(&site.line))
        .map(|t| t.check.clone())
        .collect()
}

/// The first line after the header must be the start of the consequent
/// or a line outside it. Ignore interrupted or repeated failing visits
/// rather than assigning one test result to several decisions.
fn contrast<'a>(site: &'a Watch, parent: &Reading, sample: &Reading) -> Option<Contrast<'a>> {
    let checks = at(parent, site);
    if checks != at(sample, site) {
        return None;
    }
    let mut rows = vec![];
    let mut target = None;
    for trace in sample
        .traces
        .iter()
        .filter(|t| t.path == site.path && checks.contains(&t.check))
    {
        let failed = parent.failed.contains(&trace.check);
        let mut visits = 0;
        for visit in trace.visits.iter().filter(|v| v.line == site.line) {
            visits += 1;
            let taken = visit.after == site.test.body_line;
            if !taken && visit.after <= site.test.last_line {
                return None;
            }
            if failed && target.replace(taken).is_some_and(|prior| prior != taken) {
                return None;
            }
            rows.push((visit, taken, failed));
        }
        if !(1..=MAX_VISITS).contains(&visits) || failed && visits != 1 {
            return None;
        }
    }
    let original = target?;
    // A pass that took the same branch forces the correction to be
    // selective. Passes on the other side are preserved by short-circuiting.
    if !rows
        .iter()
        .any(|&(_, taken, failed)| !failed && taken == original)
    {
        return None;
    }
    let mut predicates = vec![];
    for (i, name) in site.names.iter().enumerate() {
        let labels = rows
            .iter()
            .filter(|(_, taken, _)| *taken == original)
            .map(|&(v, _, failed)| (v.shapes[i], original != failed))
            .collect::<Vec<_>>();
        predicates.extend(terms(name, &labels));
    }
    let decisions = rows
        .into_iter()
        .filter(|(_, taken, _)| *taken == original)
        .map(|(v, _, failed)| (v, original != failed))
        .collect::<Vec<_>>();
    relations::extend(&site.names, &decisions, &mut predicates);
    if predicates.is_empty() || predicates.len() > 16 {
        return None;
    }
    Some(Contrast {
        site,
        original,
        terms: predicates,
    })
}

impl Contrast<'_> {
    fn change(&self, test: &str, trial: Option<&str>) -> Change {
        let op = if self.original { "and" } else { "or" };
        let site = self.site;
        Change {
            binding: trial.map(|id| {
                Box::new(Binding::Condition(Proof {
                    trial: id.to_owned(),
                    predicate: test.to_owned(),
                    original: self.original,
                }))
            }),
            path: site.path.clone(),
            line: site.line,
            start: site.test.start,
            end: site.test.end,
            replacement: format!("{} {op} {test}", site.test.expression),
            operation: if trial.is_some() {
                "refine_condition"
            } else {
                "force_branch"
            },
            priority: site.test.priority + 120,
        }
    }
}

impl<F: FnMut(&Probe<'_>) -> Result<Reading>> Experiment<'_, F> {
    pub(super) fn investigate(
        &mut self,
        graph: &mut Evidence,
        goal: NodeID,
        parent: &Reading,
        mut sites: Vec<Watch>,
        changes: &mut Vec<Change>,
    ) -> Result<()> {
        sites.sort_by_key(|s| (std::cmp::Reverse(s.test.priority), s.path.clone(), s.line));
        sites.truncate(MAX_SITES);
        let sample = self.execute("conditions", None, None, None, false, Some(&sites))?;
        validate(self.ctx, &sites, parent, &sample)?;
        graph.condition_sample(goal, &sites, &sample)?;
        for site in &sites {
            if self.trial + 3 > self.checks.budget || self.trial >= 5 {
                break;
            }
            let Some(c) = contrast(site, parent, &sample) else {
                continue;
            };
            // Never enter the constant override as a repair alternative.
            let forced = c.change(if c.original { "False" } else { "True" }, None);
            let Ok((_, revision)) = self.ctx.materialize(&forced) else {
                continue;
            };
            let reading = self.measure("force_branch", Some(&revision))?;
            if graph.condition_contrast(goal, site, c.original, parent, &reading)? {
                changes.extend(
                    c.terms
                        .iter()
                        .map(|term| c.change(term, Some(&reading.token))),
                );
            }
        }
        Ok(())
    }
}
