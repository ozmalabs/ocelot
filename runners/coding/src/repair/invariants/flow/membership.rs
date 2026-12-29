//! A singleton case already defines how to treat a missing key. Require
//! the same membership before indexing a pair or each input of a generator.
use super::*;
use crate::{repair::guards, source::ungroup};

pub(super) fn requested(ticket: &str) -> bool {
    let lower = ticket.to_ascii_lowercase();
    let words = lower
        .split(|ch: char| !ch.is_ascii_alphanumeric())
        .filter(|s| !s.is_empty())
        .collect::<Vec<_>>();
    !words.iter().any(|w| {
        matches!(
            *w,
            "raise"
                | "raising"
                | "propagate"
                | "throws"
                | "throw"
                | "ignore"
                | "skip"
                | "allow"
                | "permit"
                | "preserve"
        )
    }) && (words
        .iter()
        .any(|w| matches!(*w, "absent" | "unknown" | "missing" | "unrecognized"))
        || words.windows(2).any(|p| p == ["not", "in"]))
}

fn paired(s: &Source<'_>, call: Node<'_>, items: &str) -> Option<()> {
    let func = call.child_by_field_name("function")?;
    if s.get(func) == "zip" {
        return (edits::builtin_at(s, "zip", func)
            && s.get(call) == format!("zip({items}, {items}[1:])"))
        .then_some(());
    }
    if s.get(func) != "pairwise" || s.get(one_arg(call)?) != items {
        return None;
    }
    // Import the same named operation directly, never infer an alias
    // from the ticket or a callable passed as another parameter.
    let binding = unique(
        nodes(s.root(), "identifier").filter(|&n| s.get(n) == "pairwise" && python_declaration(n)),
    )?;
    let import = enclosing(binding, "import_from_statement")?;
    (import.parent() == Some(s.root())
        && import.end_byte() < call.start_byte()
        && binding.parent()?.kind() == "dotted_name"
        && binding.parent()?.parent() == Some(import))
    .then_some(())
}

/// A direct generator element, or the first element of an adjacent pair,
/// must index the very container named in the singleton return.
fn lookup<'a>(
    s: &Source<'_>,
    call: Node<'a>,
    items: &str,
    table: &str,
) -> Option<(Node<'a>, Node<'a>)> {
    if !s.is(call, "function", "all") || !edits::builtin_at(s, "all", call) {
        return None;
    }
    let gen = call.child_by_field_name("arguments")?;
    let [test, clause] = children(gen)[..] else {
        return None;
    };
    if gen.kind() != "generator_expression" || clause.kind() != "for_in_clause" {
        return None;
    }
    let target = clause.child_by_field_name("left")?;
    let source = clause.child_by_field_name("right")?;
    let (key, read) = if target.kind() == "identifier" && s.get(source) == items {
        (target, test)
    } else {
        let [a, b] = children(target)[..] else {
            return None;
        };
        if !matches!(target.kind(), "pattern_list" | "tuple_pattern")
            || a.kind() != "identifier"
            || b.kind() != "identifier"
            || s.get(a) == s.get(b)
            || test.kind() != "comparison_operator"
            || test.child_count() != 3
            || s.get(test.child(1)?) != "in"
            || s.get(test.child(0)?) != s.get(b)
        {
            return None;
        }
        paired(s, source, items)?;
        (a, test.child(2)?)
    };
    (read.kind() == "subscript"
        && read.named_child_count() == 2
        && s.is(read, "value", table)
        && s.is(read, "subscript", s.get(key))
        && ![items, table].contains(&s.get(key)))
    .then_some((key, read))
}

pub(super) fn checked_index(s: &Source<'_>, ret: Node<'_>) -> Option<Rewrite> {
    simple(s, ret)?;
    let condition = ungroup(ret.named_child(0)?);
    let (left, call) =
        if condition.kind() == "boolean_operator" && s.is(condition, "operator", "and") {
            let test = ungroup(condition.child_by_field_name("left")?);
            (Some(test), ungroup(condition.child_by_field_name("right")?))
        } else {
            (None, condition)
        };
    if call.kind() != "call" || !s.is(call, "function", "all") {
        return None;
    }
    let f = enclosing(ret, "function_definition")?;
    let body = f.child_by_field_name("body")?;
    let stmts = suite(body);
    let [.., guard, last] = stmts.as_slice() else {
        return None;
    };
    if *last != ret
        || guard.kind() != "if_statement"
        || guard.child_by_field_name("alternative").is_some()
        || !plain_scope(s, f)
        || !edits::builtin_at(s, "len", *guard)
    {
        return None;
    }
    let case = unique(suite(guard.child_by_field_name("consequence")?).into_iter())?;
    let check = case.named_child(0)?;
    if case.kind() != "return_statement"
        || check.kind() != "comparison_operator"
        || check.child_count() != 3
        || s.get(check.child(1)?) != "in"
    {
        return None;
    }
    let [single, mapping] = children(check)[..] else {
        return None;
    };
    let collection = single.child_by_field_name("value")?;
    let (items, table) = (s.get(collection), s.get(mapping));
    if single.kind() != "subscript"
        || !s.is(single, "subscript", "0")
        || mapping.kind() != "identifier"
        || collection.kind() != "identifier"
        || items == table
        || !s.is(*guard, "condition", &format!("len({items}) == 1"))
        || !stable(s, body, items)
        || !stable(s, body, table)
    {
        return None;
    }
    argument(s, f, table)?;
    argument(s, f, items)?;
    let (index, read) = lookup(s, call, items, table)?;
    let key = s.get(index);
    let mut supports = vec![
        ("singleton check", line(*guard)),
        ("membership", line(check)),
        ("indexed access", line(read)),
    ];
    let mut parts = vec![];
    if let Some(test) = left {
        if s.get(guards::distinct_input(s, test)?) != items || s.get(test.child(1)?) != "==" {
            return None;
        }
        supports.push(("distinct inputs", line(test)));
        parts.push(s.get(test).to_owned());
    }
    // Preserve any original short circuit and the exact lookup. The
    // generator's own binding is local and can be reused in a new one.
    parts.push(format!("all({key} in {table} for {key} in {items})"));
    parts.push(s.get(call).to_owned());
    let pad = s.indent(ret).ok()?;
    let step = pad.strip_prefix(s.indent(f).ok()?)?;
    if step.is_empty() {
        return None;
    }
    let nl = newline(s);
    let join = format!("{nl}{pad}{step}");
    let result = format!(
        "return ({join}{}{nl}{pad})",
        parts.join(&format!("{join}and "))
    );
    Some(Rewrite {
        rule: "check_indexed_inputs",
        line: line(ret),
        value: format!("{items} in {table}"),
        supports,
        edits: vec![Edit::replace(ret, result)],
    })
}
