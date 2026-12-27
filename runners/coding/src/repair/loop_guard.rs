//! Complete a loop's initial skip condition from a sibling that consumes
//! the same record fields. Only copy a literal comparison on the current
//! record. Public executions still decide whether the analogy holds.
use super::{edits::replaceable, trace::Site, Binding, Change};
use crate::source::{children, nodes, Source};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

#[derive(Eq, PartialEq)]
struct Condition<'a> {
    key: &'a str,
    op: &'a str,
    value: &'a str,
}

struct Loop<'a> {
    owner: &'a str,
    collection: &'a str,
    row: &'a str,
    fields: BTreeSet<&'a str>,
    guard: Node<'a>,
    parts: Vec<Condition<'a>>,
}

fn literal<'a>(src: &'a Source<'_>, n: Node<'_>) -> Option<&'a str> {
    let raw = src.get(n);
    let q = raw.chars().next()?;
    let data = raw.strip_prefix(q)?.strip_suffix(q)?;
    (n.kind() == "string"
        && matches!(q, '\'' | '"')
        && (1..=80).contains(&data.len())
        && data
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || "_- .:".contains(c)))
    .then_some(data)
}

fn condition<'a>(src: &'a Source<'_>, n: Node<'_>, row: &str) -> Option<Condition<'a>> {
    if n.kind() != "comparison_operator" || n.child_count() != 3 {
        return None;
    }
    let get = n.child(0)?;
    let attr = get.child_by_field_name("function")?;
    let op = src.get(n.child(1)?);
    if get.kind() != "call"
        || attr.kind() != "attribute"
        || !src.is(attr, "object", row)
        || !src.is(attr, "attribute", "get")
        || !matches!(op, "==" | "!=")
    {
        return None;
    }
    let args = get.child_by_field_name("arguments")?;
    if args.named_child_count() != 1 {
        return None;
    }
    Some(Condition {
        key: literal(src, args.named_child(0)?)?,
        op,
        value: literal(src, n.child(2)?)?,
    })
}

fn inspect<'a>(src: &'a Source<'_>, stmt: Node<'a>) -> Option<Loop<'a>> {
    let body = stmt.child_by_field_name("body")?;
    let first = body.named_child(0)?;
    let gate = first.child_by_field_name("condition")?;
    let consequence = first.child_by_field_name("consequence")?;
    if first.kind() != "if_statement"
        || first.named_child_count() != 2
        || consequence.named_child_count() != 1
        || consequence.named_child(0)?.kind() != "continue_statement"
        || gate.start_position().row != gate.end_position().row
        || src.get(gate).len() > 384
        || src.check_reachable(first).is_err()
    {
        return None;
    }
    let variable = stmt.child_by_field_name("left")?;
    let input = stmt.child_by_field_name("right")?;
    let f = stmt.parent()?.parent()?;
    if f.kind() != "function_definition"
        || f.parent()?.kind() != "module"
        || variable.kind() != "identifier"
        || input.kind() != "identifier"
        || stmt.child(0)?.kind() != "for"
    {
        return None;
    }
    let row = src.get(variable);
    let collection = src.get(input);
    let params = children(f.child_by_field_name("parameters")?);
    if !params.iter().any(|&p| match p.kind() {
        "identifier" => src.get(p) == collection,
        "typed_parameter" => p
            .named_child(0)
            .is_some_and(|n| n.kind() == "identifier" && src.get(n) == collection),
        _ => false,
    }) {
        return None;
    }
    // The parameter must flow straight to the loop. No aliases, writes,
    // extra reads or nested captures of this collection are admissible.
    let mut uses =
        nodes(f.child_by_field_name("body")?, "identifier").filter(|&n| src.get(n) == collection);
    if uses.next() != Some(input) || uses.next().is_some() {
        return None;
    }
    let parts = match gate.kind() {
        "comparison_operator" => vec![condition(src, gate, row)?],
        "boolean_operator" if src.is(gate, "operator", "or") && gate.child_count() == 3 => {
            let a = condition(src, gate.child_by_field_name("left")?, row)?;
            let b = condition(src, gate.child_by_field_name("right")?, row)?;
            if a.key == b.key {
                return None;
            }
            vec![a, b]
        }
        _ => return None,
    };
    // Match by actual record accesses below the guard. Rebinding or
    // passing the record to an unknown function breaks that evidence.
    let mut fields = BTreeSet::new();
    for id in nodes(body, "identifier")
        .filter(|&id| id.start_byte() >= first.end_byte() && src.get(id) == row)
    {
        let access = id.parent()?;
        // In totals[item["name"]] += 1 the record access is still a
        // read, even though the enclosing counter is assigned to.
        let index = access.parent().is_some_and(|p| {
            p.kind() == "subscript" && p.child_by_field_name("subscript") == Some(access)
        });
        if access.kind() != "subscript"
            || access.child_by_field_name("value") != Some(id)
            || access.named_child_count() != 2
            || !index && !replaceable(access)
        {
            return None;
        }
        fields.insert(literal(src, access.child_by_field_name("subscript")?)?);
    }
    if !(1..=16).contains(&fields.len()) {
        return None;
    }
    Some(Loop {
        owner: src.get(f.child_by_field_name("name")?),
        collection,
        row,
        fields,
        guard: gate,
        parts,
    })
}

fn complete(src: &Source<'_>, target: &Loop<'_>, donor: &Loop<'_>) -> Option<String> {
    if donor.owner == target.owner
        || donor.collection != target.collection
        || donor.fields != target.fields
    {
        return None;
    }
    let [left, right] = donor.parts.as_slice() else {
        return None;
    };
    let append = left == &target.parts[0];
    if !append && right != &target.parts[0] {
        return None;
    }
    let part = donor
        .guard
        .child_by_field_name(if append { "right" } else { "left" })?;
    let extra = src.get(part).strip_prefix(donor.row)?;
    let existing = src.get(target.guard);
    let row = target.row;
    Some(if append {
        format!("{existing} or {row}{extra}")
    } else {
        format!("{row}{extra} or {existing}")
    })
}

pub(super) fn enumerate(path: &str, src: &Source<'_>, sites: &[Site], out: &mut Vec<Change>) {
    let covered: BTreeMap<_, _> = sites.iter().map(|s| (s.line, s.priority)).collect();
    // An unseen loop could offer conflicting evidence. Skip this file if
    // we cannot examine all candidate loops within the limits.
    let statements = nodes(src.root(), "for_statement")
        .take(1025)
        .collect::<Vec<_>>();
    if statements.len() > 1024 {
        return;
    }
    let loops = statements
        .into_iter()
        .filter_map(|s| inspect(src, s))
        .take(129)
        .collect::<Vec<_>>();
    if loops.len() > 128 {
        return;
    }
    for target in loops.iter().filter(|f| f.parts.len() == 1) {
        let guard = target.guard;
        let line = guard.start_position().row + 1;
        let Some(&priority) = covered.get(&line) else {
            continue;
        };
        let mut sources = loops
            .iter()
            .filter(|f| f.parts.len() == 2)
            .filter_map(|f| complete(src, target, f).map(|text| (f, text)));
        let Some((donor, replacement)) = sources.next() else {
            continue;
        };
        if sources.any(|(_, other)| other != replacement) {
            continue;
        }
        out.push(Change {
            path: path.into(),
            line,
            start: guard.start_byte(),
            end: guard.end_byte(),
            replacement,
            operation: "sibling_loop_guard",
            priority: priority + 110,
            binding: Some(Box::new(Binding::LoopGuard {
                line: donor.guard.start_position().row + 1,
                function: donor.owner.into(),
                collection: donor.collection.into(),
                variable: donor.row.into(),
                bound: target.row.into(),
                fields: donor.fields.iter().copied().collect::<Vec<_>>().join(","),
            })),
        });
    }
}
