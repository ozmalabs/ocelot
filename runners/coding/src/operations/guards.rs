//! Fit one integer condition at a named site in a Python demonstration.
//! A hypothesis is an interval of integer thresholds. Only one surviving
//! relation with a single threshold can supply code to the block matcher.
use super::fit::read_integer;
use crate::{evidence::Evidence, source::*};
use serde::Deserialize;
use serde_json::json;
use std::collections::{BTreeMap, BTreeSet};
use substrate_rs::value::Value;
use tree_sitter::Node;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Guard {
    examples: Vec<Vec<i64>>,
    checks: Vec<Vec<i64>>,
}

// max(left) - min(right) <= threshold. A zero mask denotes the constant
// zero for a single-column bound. Equal masks describe a spread. Disjoint
// masks describe one or more signed differences sharing a bound.
#[derive(Clone, Copy)]
struct Relation {
    left: u8,
    right: u8,
}

fn columns(mask: u8) -> impl Iterator<Item = usize> {
    (0..4).filter(move |i| mask & (1 << i) != 0)
}

impl Relation {
    fn all(arity: usize) -> impl Iterator<Item = Self> {
        let limit = 1u8 << arity;
        (0..limit).flat_map(move |left| {
            (0..limit).filter_map(move |right| {
                let valid = if left == 0 || right == 0 {
                    (left | right).count_ones() == 1
                } else if left == right {
                    left.count_ones() >= 2
                } else {
                    left & right == 0
                };
                valid.then_some(Self { left, right })
            })
        })
    }

    fn measure(self, row: &[i64]) -> i128 {
        let high = columns(self.left).map(|i| row[i]).max().unwrap_or(0);
        let low = columns(self.right).map(|i| row[i]).min().unwrap_or(0);
        i128::from(high) - i128::from(low)
    }

    fn render(self, names: &[&str], k: i128) -> String {
        // Emit comparisons only. A local called max, min or abs cannot
        // change how an inferred condition behaves.
        if self.left == 0 {
            return format!("{} >= {}", names[self.right.trailing_zeros() as usize], -k);
        }
        if self.right == 0 {
            return format!("{} <= {k}", names[self.left.trailing_zeros() as usize]);
        }
        let mut terms = Vec::new();
        for i in columns(self.left) {
            for j in columns(self.right) {
                let (a, b) = (names[i], names[j]);
                if self.left == self.right {
                    if i < j {
                        terms.push(format!("{} <= {a} - {b} <= {k}", -k));
                    }
                } else if k < 0 {
                    terms.push(format!("{b} - {a} >= {}", -k));
                } else {
                    terms.push(format!("{a} - {b} <= {k}"));
                }
            }
        }
        terms.join(" and ")
    }
}

struct Family {
    relation: Relation,
    low: i128,
    high: i128,
}

impl Guard {
    fn families(&self, arity: usize) -> Vec<Family> {
        Relation::all(arity)
            .filter_map(|relation| {
                let measure = |row: &Vec<i64>| relation.measure(row);
                let low = self
                    .examples
                    .iter()
                    .filter(|r| r[arity] == 1)
                    .map(measure)
                    .max()?;
                let high = self
                    .examples
                    .iter()
                    .filter(|r| r[arity] == 0)
                    .map(measure)
                    .min()?
                    - 1;
                (low <= high).then_some(Family {
                    relation,
                    low,
                    high,
                })
            })
            .collect()
    }

    // Look near the supplied observations. An unlabeled query is useful
    // only if there are consistent rules on both sides of its answer.
    fn probe(&self, arity: usize, families: &[Family]) -> Option<Vec<i64>> {
        for row in &self.examples {
            let mut args = row[..arity].to_vec();
            for i in 0..arity {
                for change in [-1, 1] {
                    let Some(value) = row[i].checked_add(change) else {
                        continue;
                    };
                    args[i] = value;
                    if families.iter().any(|f| f.relation.measure(&args) <= f.high)
                        && families.iter().any(|f| f.relation.measure(&args) > f.low)
                    {
                        return Some(args);
                    }
                }
                args[i] = row[i];
            }
        }
        None
    }

    fn solve(&self, graph: &mut Evidence, name: &str, names: &[&str]) -> Result<String> {
        let n = names.len();
        if !(2..=32).contains(&self.examples.len()) || !(1..=32).contains(&self.checks.len()) {
            return Err("provide 2–32 guard examples and 1–32 separate checks".into());
        }
        let mut seen = BTreeSet::new();
        for r in self.examples.iter().chain(&self.checks) {
            if r.len() != n + 1 || !matches!(r[n], 0 | 1) || !seen.insert(&r[..n]) {
                return Err(format!(
                    "use distinct rows with {n} integers then 0 or 1 for {name}"
                ));
            }
        }
        if !(0..=1).all(|label| self.examples.iter().any(|r| r[n] == label)) {
            return Err("demonstrate both accepted and rejected inputs".into());
        }
        let possible = self.families(n);
        graph.observe(
            "GuardSearch",
            &[
                ("name", name),
                ("arguments", &names.join(",")),
                ("examples", &self.examples.len().to_string()),
                ("relations", &Relation::all(n).count().to_string()),
                ("surviving", &possible.len().to_string()),
            ],
        )?;
        let k = match possible.as_slice() {
            [] => return Err(format!("no integer guard fits {name}")),
            [f] if f.low == f.high => f.low,
            _ => {
                if let Some(row) = self.probe(n, &possible) {
                    let question = format!("{row:?}");
                    graph.observe("GuardQuestion", &[("name", name), ("arguments", &question)])?;
                    return Err(format!(
                        "ambiguous guard {name}. Should {question} be accepted?"
                    ));
                }
                return Err(format!(
                    "ambiguous guard {name}. Provide distinguishing examples"
                ));
            }
        };
        let expression = possible[0].relation.render(names, k);
        let parsed = Source::parse("condition.py", &expression)?;
        let root = parsed
            .root()
            .named_child(0)
            .and_then(|s| s.named_child(0))
            .ok_or("missing guard")?;
        if parsed.get(root) != expression {
            return Err("invalid guard expression".into());
        }
        for (group, rows) in [("examples", &self.examples), ("checks", &self.checks)] {
            for (i, row) in rows.iter().enumerate() {
                let condition = term(&parsed, root, names, &row[..n])?;
                if graph.evaluate(&condition)? != Value::Bool(row[n] == 1) {
                    graph.observe(
                        "GuardCounterexample",
                        &[
                            ("name", name),
                            ("expression", &expression),
                            ("group", group),
                            ("index", &i.to_string()),
                        ],
                    )?;
                    return Err(format!("{group} refute {name} at row {}", i + 1));
                }
            }
        }
        graph.observe(
            "GuardRule",
            &[
                ("name", name),
                ("expression", &expression),
                ("checks", &self.checks.len().to_string()),
            ],
        )?;
        Ok(format!("({expression})"))
    }
}

// Independently lower the rendered comparisons back to checked arithmetic
// and graph terms. The input rows and examples never provide terms.
fn term(s: &Source<'_>, node: Node<'_>, names: &[&str], row: &[i64]) -> Result<serde_json::Value> {
    if node.kind() == "boolean_operator" && s.is(node, "operator", "and") {
        let left = term(s, field(node, "left")?, names, row)?;
        let right = term(s, field(node, "right")?, names, row)?;
        return Ok(json!({"type":"And", "items":[left, right]}));
    }
    let operands = children(node);
    if node.kind() != "comparison_operator" || !(2..=3).contains(&operands.len()) {
        return Err("expected an integer guard comparison".into());
    }
    let mut items = Vec::new();
    for pair in operands.windows(2) {
        let op = match s.text[pair[0].end_byte()..pair[1].start_byte()].trim() {
            "<=" => "Lte",
            ">=" => "Gte",
            _ => return Err("unknown guard comparator".into()),
        };
        let a = read_integer(s, pair[0], names, row, 0)?;
        let b = read_integer(s, pair[1], names, row, 0)?;
        items.push(json!({"type":op,"a":{"type":"Lit","value":a},"b":{"type":"Lit","value":b}}));
    }
    Ok(json!({"type":"And","items":items}))
}

fn in_condition(call: Node<'_>) -> bool {
    let mut child = call;
    while let Some(parent) = child.parent() {
        match parent.kind() {
            "if_statement" | "elif_clause" => {
                return parent.child_by_field_name("condition") == Some(child)
            }
            "not_operator" | "boolean_operator" | "parenthesized_expression" => child = parent,
            _ => return false,
        }
    }
    false
}

pub(super) fn fill(
    graph: &mut Evidence,
    text: &str,
    guards: &BTreeMap<String, Guard>,
) -> Result<(String, Vec<Vec<String>>)> {
    if guards.len() > 4 {
        return Err("at most four integer guards per lesson".into());
    }
    let src = Source::parse("guard.py", text)?;
    let mut edits = Vec::new();
    let mut operands = Vec::new();
    for (name, guard) in guards {
        identifier(name)?;
        let id = graph.one(
            &format!("guard marker {name}"),
            nodes(src.root(), "identifier").filter(|n| src.get(*n) == name),
        )?;
        let call = id
            .parent()
            .filter(|p| {
                p.kind() == "call"
                    && p.child_by_field_name("function") == Some(id)
                    && in_condition(*p)
            })
            .ok_or("use each guard as a direct call in an if condition")?;
        let args = children(field(call, "arguments")?);
        let names: Vec<_> = args.iter().map(|n| src.get(*n)).collect();
        if src.get(call).contains(['\n', '#'])
            || !(1..=4).contains(&names.len())
            || names.iter().collect::<BTreeSet<_>>().len() != names.len()
            || args
                .iter()
                .any(|n| n.kind() != "identifier" || identifier(src.get(*n)).is_err())
        {
            return Err("a guard needs one to four distinct identifiers".into());
        }
        edits.push(Edit::replace(call, guard.solve(graph, name, &names)?));
        operands.push(names.into_iter().map(str::to_owned).collect());
    }
    Ok((src.rewrite(edits)?, operands))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_rendered_relation_agrees_with_its_search_predicate() {
        let mut graph = Evidence::new("check integer guards");
        for n in 1..=4 {
            let names = &["a", "b", "c", "d"][..n];
            for relation in Relation::all(n) {
                for bound in [-1, 0, 2] {
                    if relation.left == relation.right && bound < 0 {
                        continue;
                    }
                    let text = relation.render(names, bound);
                    let parsed = Source::parse("condition.py", &text).unwrap();
                    let expression = parsed
                        .root()
                        .named_child(0)
                        .unwrap()
                        .named_child(0)
                        .unwrap();
                    // Exercise ties and mixed signs, including multi-way extrema.
                    for mut digits in 0..3usize.pow(n as u32) {
                        let mut row = vec![];
                        for _ in names {
                            row.push([-2, 0, 1][digits % 3]);
                            digits /= 3;
                        }
                        let condition = term(&parsed, expression, names, &row).unwrap();
                        assert_eq!(
                            graph.evaluate(&condition).unwrap(),
                            Value::Bool(relation.measure(&row) <= bound),
                            "{text} for {row:?}"
                        );
                    }
                }
            }
        }
    }
}
