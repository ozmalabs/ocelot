//! A repeated observation can compare two current readings that drift
//! together. Capture one field at acquisition and include it in the check.
//! Only an observed missing exception can enable the candidate.
use super::{fresh, newline, offer, plain_assignment, Change, Rewrite, Site, Vocabulary};
use crate::{
    repair::Reading,
    source::{children, enclosing, identifier, nodes, Edit, Source},
};
use std::collections::BTreeSet;
use tree_sitter::Node;

pub(super) struct Pattern<'a> {
    pub rule: Rewrite,
    property: &'a str,
    initial: usize,
    repeated: usize,
}

fn name<'a>(src: &Source<'a>, n: Node<'_>) -> Option<&'a str> {
    (n.kind() == "identifier").then_some(())?;
    identifier(src.get(n)).ok()
}

fn comparison<'a>(src: &Source<'_>, n: Node<'a>, op: &str) -> Option<(Node<'a>, Node<'a>)> {
    (n.kind() == "comparison_operator" && n.child_count() == 3 && src.get(n.child(1)?) == op)
        .then_some((n.child(0)?, n.child(2)?))
}

fn empty_call<'a>(call: Node<'a>) -> Option<Node<'a>> {
    let args = call.child_by_field_name("arguments")?;
    (call.kind() == "call" && args.kind() == "argument_list" && args.named_child_count() == 0)
        .then_some(())?;
    call.child_by_field_name("function")
}

fn guard(stmt: Node<'_>) -> Option<(Node<'_>, Node<'_>)> {
    let call = stmt.named_child(0)?;
    if stmt.kind() != "expression_statement" || call.kind() != "call" {
        return None;
    }
    let args = children(call.child_by_field_name("arguments")?);
    match args.as_slice() {
        [condition] | [condition, _] => Some((call.child_by_field_name("function")?, *condition)),
        _ => None,
    }
}

/// Identify a single optional field check in the local observation.
fn observation<'a>(src: &Source<'_>, body: Node<'a>) -> Option<(Node<'a>, Node<'a>, Node<'a>)> {
    let mut branches = children(body)
        .into_iter()
        .filter(|s| s.kind() == "if_statement");
    let branch = branches.next()?;
    if branches.next().is_some() || branch.child_by_field_name("alternative").is_some() {
        return None;
    }
    let (handle, absent) = comparison(src, branch.child_by_field_name("condition")?, "is not")?;
    let receiver = name(src, handle)?;
    let suite = branch.child_by_field_name("consequence")?;
    if absent.kind() != "none" || suite.named_child_count() != 1 {
        return None;
    }
    let (predicate, check) = guard(suite.named_child(0)?)?;
    let (left, field) = comparison(src, check, "==")?;
    let current = if left.kind() == "subscript" {
        let index = left.child_by_field_name("subscript")?;
        if index.kind() != "integer" || left.named_child_count() != 2 {
            return None;
        }
        left.child_by_field_name("value")?
    } else {
        left
    };
    let method = empty_call(current)?;
    if ![field, method]
        .iter()
        .all(|&attr| attr.kind() == "attribute" && src.is(attr, "object", receiver))
    {
        return None;
    }
    Some((handle, field, predicate))
}

/// Accept a single member read or a parallel unpack of member reads
/// from the same parameter. Never evaluate the supplier a second time.
fn acquisition<'a>(
    src: &Source<'_>,
    anchor: Node<'a>,
    receiver: &str,
    owner: Node<'a>,
) -> Option<Node<'a>> {
    let left = anchor.child_by_field_name("left")?;
    let right = anchor.child_by_field_name("right")?;
    let (targets, sources) = match (left.kind(), right.kind()) {
        ("identifier", "attribute") => (vec![left], vec![right]),
        ("pattern_list", "expression_list") => (children(left), children(right)),
        _ => return None,
    };
    if targets.len() != sources.len()
        || targets.len() > 8
        || anchor.child_by_field_name("type").is_some()
    {
        return None;
    }
    let supplier = name(src, sources.first()?.child_by_field_name("object")?)?;
    let params = owner.child_by_field_name("parameters")?;
    if !children(params)
        .into_iter()
        .any(|p| name(src, p) == Some(supplier))
    {
        return None;
    }
    let mut result = None;
    let mut seen = BTreeSet::new();
    for (target, source) in targets.into_iter().zip(sources) {
        let local = name(src, target)?;
        if local == supplier
            || !seen.insert(local)
            || source.kind() != "attribute"
            || !src.is(source, "object", supplier)
        {
            return None;
        }
        if local == receiver {
            result = Some(target);
        }
    }
    result
}

/// Each new reference must resolve to the original local. Reject unknown
/// binding forms by admitting only the reads used by this pattern.
fn stable(
    src: &Source<'_>,
    owner: Node<'_>,
    handle: Node<'_>,
    function: Node<'_>,
    saved: Node<'_>,
    predicate: &str,
) -> bool {
    let targets = [handle, function, saved];
    let names = targets.map(|id| src.get(id));
    nodes(owner, "identifier").all(|id| {
        let Some(p) = id.parent() else { return false };
        if targets.contains(&id)
            || p.kind() == "attribute" && p.child_by_field_name("attribute") == Some(id)
            || p.kind() == "keyword_argument" && p.child_by_field_name("name") == Some(id)
        {
            return true;
        }
        let text = src.get(id);
        if text == names[0] {
            return enclosing(id, "function_definition") == function.parent()
                && (p.kind() == "comparison_operator"
                    || p.kind() == "attribute"
                        && p.parent().is_some_and(|use_at| {
                            matches!(use_at.kind(), "call" | "comparison_operator")
                        }));
        }
        if text == names[1] {
            return enclosing(id, "function_definition") == Some(owner)
                && empty_call(p) == Some(id)
                && p.parent()
                    .is_some_and(|n| matches!(n.kind(), "comparison_operator" | "assignment"));
        }
        if text == names[2] {
            return matches!(p.kind(), "comparison_operator" | "return_statement")
                && enclosing(id, "function_definition") == Some(owner);
        }
        text != predicate || p.kind() == "call" && p.child_by_field_name("function") == Some(id)
    })
}

pub(super) fn pattern<'a>(src: &Source<'a>, anchor: Node<'_>) -> Option<Pattern<'a>> {
    let stmt = anchor.parent()?;
    let observe = stmt.next_named_sibling()?;
    if stmt.kind() != "expression_statement"
        || observe.kind() != "function_definition"
        || !src.is(observe, "parameters", "()")
        || observe.child(0)?.kind() != "def"
    {
        return None;
    }
    let owner = enclosing(stmt, "function_definition")?;
    if stmt.parent()? != owner.child_by_field_name("body")?
        || owner.end_byte() - owner.start_byte() > 32768
    {
        return None;
    }
    let function = observe.child_by_field_name("name")?;
    let body = observe.child_by_field_name("body")?;
    let (handle, field, guard_id) = observation(src, body)?;
    let receiver = name(src, handle)?;
    let property = name(src, field.child_by_field_name("attribute")?)?;
    let predicate = name(src, guard_id)?;
    let target = acquisition(src, anchor, receiver, owner)?;
    let first = observe.next_named_sibling()?;
    let (saved, call) = plain_assignment(first)?;
    if name(src, empty_call(call)?)? != name(src, function)?
        || body
            .named_child(body.named_child_count().checked_sub(1)?)?
            .kind()
            != "return_statement"
        || !stable(src, owner, target, function, saved, predicate)
    {
        return None;
    }
    let repeated = std::iter::successors(first.next_named_sibling(), |s| s.next_named_sibling())
        .find(|&stmt| {
            let Some((verify, condition)) = guard(stmt) else {
                return false;
            };
            let Some((call, expected)) = comparison(src, condition, "==") else {
                return false;
            };
            src.get(verify) == predicate
                && src.get(expected) == src.get(saved)
                && empty_call(call).is_some_and(|f| src.get(f) == src.get(function))
        })?;
    src.check_reachable(field).ok()?;
    src.check_reachable(repeated).ok()?;
    let value = format!("{}_{property}", name(src, saved)?);
    fresh(src, anchor, &value)?;
    let start = src.line(stmt).ok()?.end;
    let indent = src.indent(stmt).ok()?;
    let capture = format!(
        "{indent}{value} = {receiver}.{property} if {receiver} is not None else None{}",
        newline(src)
    );
    let check = Edit::insert(field.end_byte(), format!(" == {value}"));
    let rule = Rewrite {
        supports: vec![],
        rule: "preserve_initial_field",
        value,
        line: field.start_position().row + 1,
        edits: vec![Edit::insert(start, capture), check],
    };
    Some(Pattern {
        rule,
        property,
        initial: first.start_position().row + 1,
        repeated: repeated.start_position().row + 1,
    })
}

pub(super) fn enumerate(
    path: &str,
    src: &Source<'_>,
    sites: &[Site],
    words: &Vocabulary,
    reading: &Reading,
    out: &mut Vec<Change>,
) {
    let observed = reading
        .traces
        .iter()
        .filter(|t| {
            t.path == path
                && reading.diagnostics.get(&t.check).is_some_and(|message| {
                    message.starts_with("AssertionError: ") && message.ends_with(" not raised")
                })
        })
        .map(|t| t.lines.iter().copied().collect::<BTreeSet<_>>())
        .collect::<Vec<_>>();
    if observed.is_empty() {
        return;
    }
    let active = observed.iter().flatten().copied().collect::<BTreeSet<_>>();
    for anchor in nodes(src.root(), "assignment")
        .filter(|n| active.contains(&(n.start_position().row + 1)))
        .take(256)
    {
        if out.len() >= 16384 {
            break;
        }
        let Some(p) = pattern(src, anchor) else {
            continue;
        };
        let Some(site) = sites.iter().find(|s| s.line == p.rule.line) else {
            continue;
        };
        let lines = [
            anchor.start_position().row + 1,
            p.rule.line,
            p.initial,
            p.repeated,
        ];
        if words.mentions(&p.property.to_ascii_lowercase())
            && observed
                .iter()
                .any(|trace| lines.iter().all(|n| trace.contains(n)))
        {
            if let Some(change) = offer(src, anchor, p.rule, path, site.priority + 125) {
                out.push(change);
            }
        }
    }
}
