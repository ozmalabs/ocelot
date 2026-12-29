//! An existing numbered traversal compares a running value and a
//! per-step measurement against the same bound, then advances the
//! running value. The bound and assignment identify the operands.
use super::*;

#[derive(PartialEq, Eq, Ord, PartialOrd)]
pub(crate) struct Recurrence {
    pub factory: String,
    pub seed: String,
    pub measured: String,
    pub returned: usize,
    pub line: usize,
    pub limit: String,
}

fn thresholds<'a>(s: &Source<'a>, outer: Node<'_>, key: &str, op: &str) -> BTreeSet<&'a str> {
    nodes(outer, "comparison_operator")
        .filter_map(|n| {
            let [left, right] = children(n)[..] else {
                return None;
            };
            (s.get(left) == key
                && s.text[left.end_byte()..right.start_byte()].trim() == op
                && right.kind() == "identifier")
                .then_some(s.get(right))
        })
        .collect()
}

fn advances(s: &Source<'_>, outer: Node<'_>, seed: &str, measured: &str, after: usize) -> bool {
    let Some(body) = outer.child_by_field_name("body") else {
        return false;
    };
    let Some(last) = statements(body).last().copied() else {
        return false;
    };
    last.start_byte() >= after
        && last.kind() == "expression_statement"
        && nodes(last, "assignment").any(|n| s.is(n, "left", seed) && s.is(n, "right", measured))
}

pub(crate) fn recurrences(
    s: &Source<'_>,
    record: &str,
    direction: &str,
) -> Result<BTreeSet<Recurrence>> {
    let mut plans = BTreeSet::new();
    let op = if direction == "maximum" { ">" } else { "<" };
    for f in statements(s.root())
        .into_iter()
        .filter(|n| n.kind() == "function_definition")
    {
        let mut calls = nodes(f, "call").filter(|&n| s.is(n, "function", record));
        let Some(call) = calls.next().filter(|_| calls.next().is_none()) else {
            continue;
        };
        let body = statements(field(f, "body")?);
        let Some(ret) = body.last().filter(|n| n.kind() == "return_statement") else {
            continue;
        };
        let seq = body
            .iter()
            .copied()
            .filter(|n| n.kind() == "for_statement")
            .collect::<Vec<_>>();
        let [outer] = seq[..] else { continue };
        let params = tail::parameters(s, f)?;
        let args = statements(field(call, "arguments")?);
        for stmt in body
            .iter()
            .copied()
            .take_while(|n| n.end_byte() < outer.start_byte())
        {
            let Some((id, _)) = tail::assignment(stmt) else {
                continue;
            };
            let seed = s.get(id);
            if !args.iter().any(|n| s.get(*n) == seed) {
                continue;
            }
            let bounds = thresholds(s, outer, seed, op);
            if bounds.is_empty() {
                continue;
            }
            for step in statements(field(outer, "body")?) {
                let Some((id, _)) = tail::assignment(step) else {
                    continue;
                };
                let measurement = s.get(id);
                if !advances(s, outer, seed, measurement, step.end_byte()) {
                    continue;
                }
                for &limit in bounds.intersection(&thresholds(s, outer, measurement, op)) {
                    if params.contains(&limit)
                        && !nodes(field(f, "body")?, "identifier")
                            .any(|n| s.get(n) == limit && tail::declares(n))
                    {
                        plans.insert(Recurrence {
                            factory: identifier(s.get(field(f, "name")?))?.to_owned(),
                            seed: seed.to_owned(),
                            measured: measurement.to_owned(),
                            returned: ret.start_position().row + 1,
                            line: step.start_position().row + 1,
                            limit: limit.into(),
                        });
                    }
                }
            }
        }
    }
    Ok(plans)
}
