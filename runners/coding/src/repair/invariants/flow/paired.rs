//! When two inputs are consumed and their materialized versions are
//! paired, check the lengths of the actual collections to be paired.
use super::*;

fn built<'n>(s: &Source<'_>, init: Node<'n>, operand: Node<'n>) -> Option<(Node<'n>, Node<'n>)> {
    let (dest, call) = plain_assignment(init)?;
    let origin = one_arg(operand)?;
    let kind = s.get(call.child_by_field_name("function")?);
    if operand.kind() != "call"
        || !s.is(operand, "function", "len")
        || origin.kind() != "identifier"
        || call.kind() != "call"
        || !matches!(kind, "list" | "tuple")
        || !edits::builtin_at(s, kind, call)
    {
        return None;
    }
    let input = one_arg(call)?;
    if input.kind() == "call" && s.is(input, "function", "map") {
        let [converter, items] = children(input.child_by_field_name("arguments")?)[..] else {
            return None;
        };
        if s.get(items) != s.get(origin)
            || !matches!(s.get(converter), "list" | "tuple")
            || !edits::builtin_at(s, s.get(converter), call)
            || !edits::builtin_at(s, "map", call)
        {
            return None;
        }
    } else if s.get(input) != s.get(origin) {
        return None;
    }
    Some((origin, dest))
}

pub(super) fn lengths(s: &Source<'_>, guard: Node<'_>) -> Option<Rewrite> {
    let check = guard.child_by_field_name("condition")?;
    if check.kind() != "comparison_operator"
        || check.child_count() != 3
        || s.get(check.child(1)?) != "!="
    {
        return None;
    }
    let [a, b] = children(check)[..] else {
        return None;
    };
    if !s.is(a, "function", "len") || !s.is(b, "function", "len") {
        return None;
    }
    let second = guard.prev_named_sibling()?;
    let first = second.prev_named_sibling()?;
    let (lhs, x) = built(s, first, a)?;
    let (rhs, y) = built(s, second, b)?;
    let f = enclosing(guard, "function_definition")?;
    let body = f.child_by_field_name("body")?;
    let stop = unique(suite(guard.child_by_field_name("consequence")?).into_iter())?;
    let names = [lhs, rhs, x, y].map(|id| s.get(id));
    if guard.parent() != Some(body)
        || guard.child_by_field_name("alternative").is_some()
        || !matches!(stop.kind(), "raise_statement" | "return_statement")
        || !plain_scope(s, f)
        || !edits::builtin_at(s, "len", guard)
        || !edits::builtin_at(s, "zip", guard)
        || names
            .iter()
            .enumerate()
            .any(|(idx, v)| names[..idx].contains(v))
        || !stable(s, body, s.get(lhs))
        || !stable(s, body, s.get(rhs))
        || nodes(f, "identifier").any(|id| {
            python_declaration(id)
                && (s.get(id) == s.get(x) && id != x || s.get(id) == s.get(y) && id != y)
        })
    {
        return None;
    }
    argument(s, f, s.get(lhs))?;
    argument(s, f, s.get(rhs))?;
    let paired=unique(nodes(body,"call").filter(|&n| {
        n.start_byte()>guard.end_byte() && s.is(n,"function","zip")
            && n.child_by_field_name("arguments").is_some_and(|args|
                matches!(children(args).as_slice(), [u,v] if s.get(*u)==s.get(x) && s.get(*v)==s.get(y)))
    }))?;
    s.check_reachable(paired).ok()?;
    Some(Rewrite {
        rule: "compare_materialized_lengths",
        line: line(guard),
        value: format!("{} and {}", s.get(x), s.get(y)),
        supports: vec![
            ("first collection", line(first)),
            ("second collection", line(second)),
            ("paired use", line(paired)),
        ],
        edits: vec![Edit::replace(lhs, s.get(x)), Edit::replace(rhs, s.get(y))],
    })
}
