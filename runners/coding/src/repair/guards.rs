//! A local edit can make a failure disappear by disabling a later
//! computation. Keep the conflicting use on the graph so a direct request
//! can be distinguished from a guess made during an otherwise open search.
use super::Binding;
use crate::source::{children, enclosing, nodes, ungroup, Source};
use tree_sitter::Node;

fn conflict_at(s: &Source<'_>, reason: &'static str, subject: Node<'_>, site: Node<'_>) -> Binding {
    Binding::GuardConflict {
        reason,
        subject: s.get(subject).into(),
        witness: site.start_position().row + 1,
    }
}

/// A return on every nonempty input would leave the following traversal
/// with only empty collections. Look through comments and initialization
/// of unrelated local scalars, never through a call or a possible update.
fn traversal(s: &Source<'_>, negation: Node<'_>) -> Option<Binding> {
    let guard = negation.parent()?;
    let collection = ungroup(negation.child_by_field_name("argument")?);
    let name = s.get(collection);
    if guard.kind() != "if_statement"
        || guard.child_by_field_name("condition") != Some(negation)
        || !matches!(collection.kind(), "identifier" | "attribute")
        || nodes(collection, "call").next().is_some()
        || !matches!(children(guard.child_by_field_name("consequence")?).as_slice(),
            [action] if matches!(action.kind(),"return_statement"|"raise_statement"|"continue_statement"|"break_statement"))
    {
        return None;
    }
    let first = if let Some(other) = guard.child_by_field_name("alternative") {
        if other.kind() != "else_clause" {
            return None;
        }
        other.child_by_field_name("body")?.named_child(0)?
    } else {
        guard.next_named_sibling()?
    };
    for step in std::iter::successors(Some(first), |n| n.next_named_sibling()).take(6) {
        if step.kind() == "comment" {
            continue;
        }
        if step.kind() == "for_statement" && s.is(step, "right", name) {
            return Some(conflict_at(
                s,
                "nonempty_return_would_skip_iteration",
                collection,
                step,
            ));
        }
        if step.kind() != "expression_statement" {
            break;
        }
        let set = step.named_child(0)?;
        if set.kind() != "assignment"
            || set.child_by_field_name("left")?.kind() != "identifier"
            || nodes(set, "call").next().is_some()
            || nodes(set, "named_expression").next().is_some()
            || nodes(set, "yield").next().is_some()
            || nodes(collection, "identifier").any(|id| s.is(set, "left", s.get(id)))
        {
            break;
        }
    }
    None
}

/// In a singleton arm x[0] is the whole input. An arm using a
/// calculated index is evidence for why general inputs take another path.
fn singleton(s: &Source<'_>, comparison: Node<'_>) -> Option<Binding> {
    if s.get(comparison.child(1)?) != "==" {
        return None;
    }
    let [a, b] = children(comparison)[..] else {
        return None;
    };
    let count = match (s.get(a), s.get(b)) {
        ("1", _) => b,
        (_, "1") => a,
        _ => return None,
    };
    let args = count.child_by_field_name("arguments")?;
    let [source] = children(args)[..] else {
        return None;
    };
    if count.kind() != "call"
        || !s.is(count, "function", "len")
        || !matches!(source.kind(), "identifier" | "attribute")
    {
        return None;
    }
    let guard = enclosing(comparison, "if_statement")?;
    let test = guard.child_by_field_name("condition")?;
    if test.start_byte() > comparison.start_byte()
        || test.end_byte() < comparison.end_byte()
        || guard.end_byte() - guard.start_byte() > 8192
    {
        return None;
    }
    let name = s.get(source);
    let fixed = guard.child_by_field_name("consequence")?;
    let general = guard.child_by_field_name("alternative")?;
    let reads = |sub: Node<'_>| s.is(sub, "value", name);
    if !nodes(fixed, "subscript")
        .any(|n| reads(n) && (s.is(n, "subscript", "0") || s.is(n, "subscript", "-1")))
    {
        return None;
    }
    let other = nodes(general, "subscript").find(|&n| {
        reads(n)
            && n.child_by_field_name("subscript").is_some_and(|index| {
                matches!(index.kind(), "identifier" | "call" | "binary_operator")
            })
    })?;
    Some(conflict_at(
        s,
        "singleton_branch_uses_a_fixed_index",
        source,
        other,
    ))
}

pub(super) fn conflict(
    s: &Source<'_>,
    node: Node<'_>,
    operation: &str,
    replacement: &str,
) -> Option<Binding> {
    if operation == "paired_builtin"
        && matches!(
            (s.get(node), replacement),
            ("list", "set") | ("set", "list")
        )
    {
        let call = node.parent()?;
        let owner = enclosing(call, "function_definition")?;
        let function = owner.child_by_field_name("name")?;
        // Reordering or dropping duplicates inside a shared producer
        // changes all consumers, even if one call site needs uniqueness.
        let outer = std::iter::successors(Some(call), |n| n.parent()).find(|n| {
            n.parent()
                .is_none_or(|p| p.kind() != "parenthesized_expression")
        })?;
        let parent = outer.parent()?;
        let site = match parent.kind() {
            "return_statement" | "yield" => parent,
            "assignment" if parent.child_by_field_name("right") == Some(outer) => {
                let name = parent.child_by_field_name("left")?;
                if name.kind() != "identifier" {
                    return None;
                }
                nodes(owner, "return_statement").find(|ret| {
                    ret.start_byte() > call.end_byte()
                        && ret
                            .named_child(0)
                            .is_some_and(|v| s.get(ungroup(v)) == s.get(name))
                })?
            }
            _ => return None,
        };
        return Some(conflict_at(
            s,
            "changes_returned_collection",
            function,
            site,
        ));
    }
    if operation == "remove_negation" {
        return traversal(s, node);
    }
    if !matches!(
        operation,
        "operator" | "reverse_operator" | "integer_boundary"
    ) {
        return None;
    }
    let cmp = node.parent()?;
    if cmp.kind() != "comparison_operator" || cmp.child_count() != 3 {
        return None;
    }
    if matches!(s.get(node), "==" | "!=") && matches!(replacement, "<" | ">" | "<=" | ">=") {
        if let Some(literal) = children(cmp).into_iter().find(|n| n.kind() == "string") {
            // One example that should be included in a category does not
            // justify accepting an entire lexical interval.
            return Some(conflict_at(
                s,
                "literal_equality_does_not_establish_order",
                literal,
                cmp,
            ));
        }
    }
    singleton(s, cmp)
}
