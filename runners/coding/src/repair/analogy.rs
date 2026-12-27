//! Transfer an existing membership check on the same expression. For
//! example, `value = read(a.key); value in a.blanks` can suggest that
//! `read(b.key) is None` should also check the blanks configured on b.
//! The public execution still has to distinguish the proposed predicate.
use super::{edits::replaceable, trace::Site, Binding, Change};
use crate::source::{children, enclosing, nodes, Source};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn receiver<'a>(src: &Source<'a>, attr: Node<'_>) -> Option<&'a str> {
    let obj = attr.child_by_field_name("object")?;
    if obj.kind() != "identifier" {
        return None;
    }
    Some(src.get(obj))
}

/// Resolve one local name to the only assignment in its function, and
/// only if that assignment precedes and encloses the use on all paths.
fn origin<'t>(src: &Source<'_>, value: Node<'t>) -> Option<Node<'t>> {
    if value.kind() != "identifier" {
        return Some(value);
    }
    let name = src.get(value);
    let function = enclosing(value, "function_definition")?;
    let mut definitions = nodes(function, "assignment").filter(|&n| {
        src.is(n, "left", name) && enclosing(n, "function_definition") == Some(function)
    });
    let def = definitions.next()?;
    if definitions.next().is_some() || def.end_byte() > value.start_byte() {
        return None;
    }
    let block = enclosing(def, "block")?;
    if !std::iter::successors(value.parent(), |n| n.parent()).any(|n| n == block) {
        return None;
    }
    if ["augmented_assignment", "for_statement", "named_expression"]
        .iter()
        .any(|kind| {
            nodes(function, kind).any(|n| src.is(n, "left", name) || src.is(n, "name", name))
        })
    {
        return None;
    }
    def.child_by_field_name("right")
}

/// Rename only a receiver, preserving the accessed field, other operands,
/// literal data and syntax. Scope the resulting key to a single class.
fn key<'t>(src: &Source<'_>, expr: Node<'t>, name: &str) -> Option<(Option<usize>, String)> {
    if !matches!(expr.kind(), "call" | "attribute" | "subscript") || src.get(expr).len() > 384 {
        return None;
    }
    let mut shape = String::new();
    let mut pos = expr.start_byte();
    for id in nodes(expr, "identifier").filter(|&n| {
        src.get(n) == name
            && n.parent().is_some_and(|p| {
                p.kind() == "attribute" && p.child_by_field_name("object") == Some(n)
            })
    }) {
        shape.push_str(&src.text[pos..id.start_byte()]);
        shape.push('\0');
        pos = id.end_byte();
    }
    if pos == expr.start_byte() {
        return None;
    }
    shape.push_str(&src.text[pos..expr.end_byte()]);
    Some((
        enclosing(expr, "class_definition").map(|c| c.start_byte()),
        shape,
    ))
}

/// Distinguish a mutable checklist from the complete input that defined
/// it. A filtered comprehension must preserve the original elements. A
/// subsequent removal links the subset to this same incoming item.
fn checklist(
    src: &Source<'_>,
    item: Node<'_>,
    subset: Node<'_>,
    words: &super::trace::Vocabulary,
) -> Option<(String, Binding)> {
    if item.kind() != "identifier" || subset.kind() != "identifier" {
        return None;
    }
    let check = enclosing(subset, "if_statement")?;
    let end = check.child_by_field_name("condition")?.end_byte();
    if end < subset.end_byte()
        || check
            .child_by_field_name("consequence")?
            .named_child(0)?
            .kind()
            != "raise_statement"
    {
        return None;
    }
    let source = origin(src, subset)?;
    if source.kind() != "list_comprehension" {
        return None;
    }
    let contents = children(source);
    let [value, iteration, condition] = contents.as_slice() else {
        return None;
    };
    let seq = iteration.child_by_field_name("right")?;
    if seq.kind() != "identifier"
        || value.kind() != "identifier"
        || !src.is(*iteration, "left", src.get(*value))
        || condition.kind() != "if_clause"
    {
        return None;
    }
    let relevant = nodes(*condition, "identifier").any(|name| {
        src.get(name).split('_').any(|part| {
            matches!(part, "default" | "defaults" | "optional" | "required") && words.mentions(part)
        })
    });
    if !relevant {
        return None;
    }
    let function = enclosing(check, "function_definition")?;
    let original = src.get(seq);
    if !children(function.child_by_field_name("parameters")?)
        .into_iter()
        .any(|p| src.get(p) == original || src.is(p, "name", original))
        || nodes(function, "identifier").any(|id| {
            id.start_byte() > source.end_byte()
                && id.start_byte() < subset.start_byte()
                && src.get(id) == original
                && crate::operations::binds_name(id)
        })
    {
        return None;
    }
    let filtered = src.get(subset);
    let removable = format!("{filtered}.remove");
    let corresponding = format!("({})", src.get(item));
    let removal = nodes(function, "call").find(|&call| {
        call.start_byte() > end
            && src.is(call, "function", &removable)
            && src.is(call, "arguments", &corresponding)
            && enclosing(call, "function_definition") == Some(function)
            && enclosing(call, "for_statement") == enclosing(check, "for_statement")
    })?;
    Some((
        original.to_owned(),
        Binding::Collection {
            line: source.start_position().row + 1,
            original: original.to_owned(),
            filtered: filtered.to_owned(),
            removal: removal.start_position().row + 1,
        },
    ))
}

pub(super) fn enumerate(
    path: &str,
    src: &Source<'_>,
    sites: &[Site],
    words: &super::trace::Vocabulary,
    out: &mut Vec<Change>,
) {
    let covered: BTreeMap<_, _> = sites.iter().map(|s| (s.line, s.priority)).collect();
    let mut examples = BTreeMap::new();
    let mut wanted = vec![];
    for comparison in nodes(src.root(), "comparison_operator").take(4096) {
        let line = comparison.start_position().row + 1;
        if comparison.end_position().row + 1 != line
            || src.get(comparison).len() > 384
            || !replaceable(comparison)
        {
            continue;
        }
        let parts = children(comparison);
        let [left, right] = parts.as_slice() else {
            continue;
        };
        let op = src.text[left.end_byte()..right.start_byte()].trim();
        if op == "not in" && covered.contains_key(&line) {
            if let Some((replacement, binding)) = checklist(src, *left, *right, words) {
                out.push(Change {
                    path: path.to_owned(),
                    line,
                    start: right.start_byte(),
                    end: right.end_byte(),
                    replacement,
                    operation: "membership_before_filtering",
                    priority: covered[&line] + 120,
                    binding: Some(Box::new(binding)),
                });
            }
        }
        if matches!(op, "in" | "not in") && right.kind() == "attribute" {
            let (Some(obj), Some(value), Some(member)) = (
                receiver(src, *right),
                origin(src, *left),
                right.child_by_field_name("attribute"),
            ) else {
                continue;
            };
            if let Some(shape) = key(src, value, obj) {
                let attrs = examples.entry(shape).or_insert_with(BTreeMap::new);
                attrs.entry(src.get(member)).or_insert((obj, line));
            }
        } else if right.kind() == "none"
            && matches!(op, "is" | "is not")
            && covered.contains_key(&line)
        {
            if let Some(value) = origin(src, *left) {
                wanted.push((comparison, *left, value, op, line));
            }
        }
    }
    for (comparison, left, value, op, line) in wanted {
        let operands: BTreeSet<_> = nodes(value, "attribute")
            .filter_map(|n| receiver(src, n))
            .collect();
        for new in operands {
            let Some(shape) = key(src, value, new) else {
                continue;
            };
            let Some(matches) = examples.get(&shape) else {
                continue;
            };
            for (&member, &(old, source_line)) in matches.iter().take(16) {
                let test = if op == "is" { "in" } else { "not in" };
                let plural = member.split('_').any(|s| {
                    matches!(
                        s,
                        "empty" | "missing" | "unset" | "null" | "absent" | "sentinels" | "blanks"
                    )
                });
                if !plural {
                    continue;
                }
                let replacement = format!("{} {test} {new}.{member}", src.get(left));
                out.push(Change {
                    path: path.to_owned(),
                    line,
                    start: comparison.start_byte(),
                    end: comparison.end_byte(),
                    replacement,
                    operation: "membership_example",
                    priority: covered[&line] + 110,
                    binding: Some(Box::new(Binding::Example {
                        line: source_line,
                        variable: old.to_owned(),
                        bound: new.to_owned(),
                        member: member.to_owned(),
                    })),
                });
            }
        }
    }
}
