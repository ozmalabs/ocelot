//! A longer secondary stream should not create primary items. Keep the
//! pair order and fill value while advancing the secondary only on demand.
use super::*;
use std::ops::Range;

pub(super) fn requested(value: &str, ticket: &str) -> bool {
    let Some((primary, secondary)) = value.split_once(" before ") else {
        return false;
    };
    let Some(head) = ticket.lines().next() else {
        return false;
    };
    let lower = head.to_ascii_lowercase();
    let words: Vec<_> = lower
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .filter(|s| !s.is_empty())
        .collect();
    !words.iter().any(|w| {
        matches!(
            *w,
            "allow" | "keep" | "ignore" | "never" | "not" | "don" | "preserve"
        )
    }) && words
        .windows(3)
        .any(|v| v[0] == secondary && v[2] == primary && matches!(v[1], "outnumber" | "exceed"))
        && words.iter().any(|v| {
            matches!(
                *v,
                "fix" | "stop" | "remove" | "truncate" | "avoid" | "omit" | "prevent"
            )
        })
}

fn label<'s>(s: &Source<'s>, f: Node<'_>, v: Node<'_>) -> Option<&'s str> {
    let (id, symbol) = match v.kind() {
        "identifier" => (v, v),
        "attribute" => (
            v.child_by_field_name("object")?,
            v.child_by_field_name("attribute")?,
        ),
        _ => return None,
    };
    if id.kind() != "identifier" || !stable(s, f.child_by_field_name("body")?, s.get(id)) {
        return None;
    }
    argument(s, f, s.get(id))?;
    crate::operations::public_name(s.get(symbol)).ok()
}

fn padding<'s>(s: &Source<'s>, extra: &[Node<'_>]) -> Option<&'s str> {
    if extra.is_empty() {
        return Some("None");
    }
    let [arg] = extra else {
        return None;
    };
    if arg.kind() != "keyword_argument" || !s.is(*arg, "name", "fillvalue") {
        return None;
    }
    let value = arg.child_by_field_name("value")?;
    (matches!(value.kind(), "integer" | "none" | "true" | "false")
        || value.kind() == "string" && nodes(value, "interpolation").next().is_none())
    .then_some(s.get(value))
}

/// An exclusively used direct import can be removed. Keep aliases, shared
/// declarations, comments and public re-exports untouched.
pub(in crate::repair::invariants) fn unused_import(
    s: &Source<'_>,
    stmt: Node<'_>,
    path: &str,
    ctx: &Context<'_>,
) -> Option<Range<usize>> {
    let (_, call) = plain_assignment(stmt)?;
    if !s.is(call, "function", "zip_longest")
        || path.rsplit('/').next() == Some("__init__.py")
        || ctx.files.iter().any(|(&name, text)| {
            name != path && (text.contains("zip_longest") || text.contains("import *"))
        })
        || s.text.matches("zip_longest").count() != 2
        || s.text.contains("__all__")
        || s.text.contains("globals(")
        || s.text.contains("locals(")
    {
        return None;
    }
    let import = unique(children(s.root()).into_iter().filter(|n| {
        n.kind() == "import_from_statement" && s.get(*n) == "from itertools import zip_longest"
    }))?;
    if import
        .prev_named_sibling()
        .is_some_and(|v| v.kind() == "comment" && line(v) + 1 == line(import))
    {
        return None;
    }
    s.line(import).ok()
}

pub(super) fn derive(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let (assign, call) = plain_assignment(stmt)?;
    if call.kind() != "call"
        || !s.is(call, "function", "zip_longest")
        || !imported(
            s,
            call.child_by_field_name("function")?,
            "itertools",
            "zip_longest",
        )
    {
        return None;
    }
    simple(s, stmt)?;
    let args = children(call.child_by_field_name("arguments")?);
    let [left, right, rest @ ..] = args.as_slice() else {
        return None;
    };
    let f = enclosing(stmt, "function_definition")?;
    let body = f.child_by_field_name("body")?;
    let (main, side) = (label(s, f, *left)?, label(s, f, *right)?);
    let fill = padding(s, rest)?;
    let stmts = suite(body);
    let [.., before, ret] = stmts.as_slice() else {
        return None;
    };
    if *before != stmt
        || ret.kind() != "return_statement"
        || main == side
        || !plain_scope(s, f)
        || !edits::builtin_at(s, "next", stmt)
        || !edits::builtin_at(s, "iter", stmt)
    {
        return None;
    }
    let generator = ret.named_child(0)?;
    let [output, clause] = children(generator)[..] else {
        return None;
    };
    if generator.kind() != "generator_expression"
        || clause.kind() != "for_in_clause"
        || !s.is(clause, "right", s.get(assign))
        || output.kind() != "tuple"
    {
        return None;
    }
    let [a, b] = children(clause.child_by_field_name("left")?)[..] else {
        return None;
    };
    if a.kind() != "identifier"
        || b.kind() != "identifier"
        || s.get(a) == s.get(b)
        || ![a, b]
            .iter()
            .all(|&item| nodes(output, "identifier").any(|id| s.get(id) == s.get(item)))
    {
        return None;
    }
    let primary = format!("_{main}");
    let secondary = format!("_{side}_iter");
    let each = s.get(a);
    for name in [&primary, &secondary] {
        fresh(s, stmt, name)?;
    }
    let indent = s.indent(stmt).ok()?;
    let sep = format!("{}{indent}", newline(s));
    let name = s.get(assign);
    let result=format!("{primary} = {}{sep}{secondary} = iter({}){sep}{name} = (({each}, next({secondary}, {fill})) for {each} in {primary})",
        s.get(*left),s.get(*right));
    let supports = vec![
        ("primary entries", line(*left)),
        ("secondary entries", line(*right)),
        ("paired output", line(*ret)),
    ];
    Some(Rewrite {
        rule: "bound_parallel_items",
        line: line(stmt),
        value: format!("{main} before {side}"),
        supports,
        edits: vec![Edit::replace(stmt, result)],
    })
}
