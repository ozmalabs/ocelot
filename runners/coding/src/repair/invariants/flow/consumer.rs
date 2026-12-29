//! Recover arguments at a callback boundary. A child is already passed
//! in the first position. Only project the parent when the ticket
//! requests that role and one path already passes that exact object.
use super::*;

pub(super) fn parent(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let (_, call) = plain_assignment(stmt)?;
    let callback = call.child_by_field_name("function")?;
    let [item, key, source] = children(call.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    let [yes, flag, no] = children(source)[..] else {
        return None;
    };
    if source.kind() != "conditional_expression"
        || [callback, item, key, yes, flag, no]
            .iter()
            .any(|n| n.kind() != "identifier")
    {
        return None;
    }
    let f = enclosing(stmt, "function_definition")?;
    let body = f.child_by_field_name("body")?;
    let outer = enclosing(stmt, "for_statement")?;
    let walk = outer.child_by_field_name("right")?;
    let owner = one_arg(walk)?;
    let [index, value] = children(outer.child_by_field_name("left")?)[..] else {
        return None;
    };
    if !plain_scope(s, f)
        || stmt.parent() != outer.child_by_field_name("body")
        || walk.kind() != "call"
        || owner.kind() != "identifier"
        || walk.child_by_field_name("function")?.kind() != "identifier"
        || index.kind() != "identifier"
        || value.kind() != "identifier"
        || s.get(index) != s.get(key)
        || s.get(value) != s.get(item)
        || s.get(item) == s.get(key)
        || s.get(yes) == s.get(no)
        || ![yes, no]
            .iter()
            .all(|&p| [s.get(owner), s.get(item)].contains(&s.get(p)))
        || [owner, flag, callback]
            .iter()
            .any(|&n| !stable(s, body, s.get(n)) || argument(s, f, s.get(n)).is_none())
        || [index, value].iter().any(|&n| {
            !stable(
                s,
                outer.child_by_field_name("body").unwrap_or(outer),
                s.get(n),
            )
        })
    {
        return None;
    }
    simple(s, stmt)?;
    Some(Rewrite {
        supports: vec![
            ("callback input", line(argument(s, f, s.get(callback))?)),
            ("parent traversal", line(outer)),
            ("conditional child", line(source)),
        ],
        rule: "pass_callback_parent",
        value: s.get(owner).into(),
        line: line(stmt),
        edits: vec![Edit::replace(source, s.get(owner))],
    })
}

/// All uses of the local helper must ask for a truth value. Returning a
/// bare bool would otherwise erase a match object's groups and span.
fn truth_only(s: &Source<'_>, f: Node<'_>) -> Option<()> {
    let declared = f.child_by_field_name("name")?;
    let scope = enclosing(f, "function_definition")?;
    let mut uses = 0;
    for n in nodes(scope, "identifier").filter(|&id| id != declared && s.get(id) == s.get(declared))
    {
        let mut call = n.parent()?;
        if call.kind() != "call"
            || call.child_by_field_name("function") != Some(n)
            || enclosing(call, "function_definition") != Some(scope)
            || call.start_byte() < f.end_byte()
        {
            return None;
        }
        let mut parent = call.parent()?;
        while matches!(
            parent.kind(),
            "boolean_operator" | "parenthesized_expression" | "not_operator"
        ) {
            call = parent;
            parent = parent.parent()?;
        }
        if !matches!(
            parent.kind(),
            "if_statement" | "elif_clause" | "while_statement"
        ) || parent.child_by_field_name("condition") != Some(call)
        {
            return None;
        }
        uses += 1;
    }
    (uses > 0).then_some(())
}

/// A combined alternation shares flags and capture numbering. Evaluate
/// each input separately only if the caller needs an existential result.
pub(super) fn independent(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let call = stmt.named_child(0)?;
    let action = call.child_by_field_name("function")?;
    let [alternatives, text, ref rest @ ..] = children(call.child_by_field_name("arguments")?)[..]
    else {
        return None;
    };
    if !matches!(s.get(action), "re.match" | "re.search" | "re.fullmatch")
        || text.kind() != "identifier"
        || rest.len() > 1
        || rest
            .iter()
            .any(|&n| n.kind() != "attribute" || !s.is(n, "object", "re"))
        || !matches!(
            s.get(alternatives.child_by_field_name("function")?),
            "'|'.join" | "\"|\".join"
        )
    {
        return None;
    }
    let patterns = one_arg(alternatives)?;
    let f = enclosing(stmt, "function_definition")?;
    let body = f.child_by_field_name("body")?;
    if patterns.kind() != "identifier"
        || !plain_scope(s, f)
        || !edits::builtin_at(s, "any", call)
        || !stable(s, body, s.get(text))
        || !stable(s, body, s.get(patterns))
    {
        return None;
    }
    argument(s, f, s.get(text))?;
    argument(s, f, s.get(patterns))?;
    truth_only(s, f)?;
    let import = unique(
        children(s.root())
            .into_iter()
            .filter(|&n| s.get(n) == "import re"),
    )?;
    if import.end_byte() > f.start_byte()
        || nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "identifier").any(|n| {
            s.get(n) == "re"
                && python_declaration(n)
                && enclosing(n, "import_statement") != Some(import)
        })
    {
        return None;
    }
    // Bind the same collection that the helper already visits one rule at a time.
    let precedent = unique(nodes(f, "for_in_clause").filter(|&c| {
        c.end_byte() < stmt.start_byte()
            && s.is(c, "right", s.get(patterns))
            && c.parent().is_some_and(|v| v.kind() == "list_comprehension")
    }))?;
    let item = precedent.child_by_field_name("left")?;
    if item.kind() != "identifier"
        || [s.get(text), s.get(patterns), "re", "any"].contains(&s.get(item))
    {
        return None;
    }
    simple(s, stmt)?;
    let mut args = vec![s.get(item), s.get(text)];
    args.extend(rest.iter().map(|n| s.get(*n)));
    Some(Rewrite {
        rule: "independent_pattern_checks",
        line: line(stmt),
        value: s.get(patterns).to_owned(),
        supports: vec![
            ("pattern module", line(import)),
            ("individual rules", line(precedent)),
            ("local predicate", line(f)),
        ],
        edits: vec![Edit::replace(
            call,
            format!(
                "any({}({}) for {} in {})",
                s.get(action),
                args.join(", "),
                s.get(item),
                s.get(patterns)
            ),
        )],
    })
}
