//! Recover the arguments of a callback from another call through a
//! shared local helper. The observed call and the example can use
//! unrelated names for rows, keys and values.
use super::*;
use crate::source::ungroup;

fn forwarded<'n>(
    s: &'n Source<'n>,
    owner: Node<'n>,
    before: Node<'_>,
    table: &str,
    callback: &str,
) -> Option<(Node<'n>, Node<'n>, Node<'n>, Node<'n>)> {
    let call = unique(nodes(owner, "call").filter(|&n| {
        if n.end_byte() >= before.start_byte()
            || enclosing(n, "assignment")
                .is_some_and(|set| s.is(set, "left", callback) || s.is(set, "left", table))
            || !n
                .child_by_field_name("function")
                .is_some_and(|f| f.kind() == "identifier")
        {
            return false;
        }
        let Some(args) = n.child_by_field_name("arguments") else {
            return false;
        };
        let args = children(args);
        args.iter().any(|a| s.get(*a) == table) && args.iter().any(|a| s.get(*a) == callback)
    }))?;
    let name = s.get(call.child_by_field_name("function")?);
    let f = unique(
        children(s.root())
            .into_iter()
            .filter(|n| n.kind() == "function_definition" && s.is(*n, "name", name)),
    )?;
    if !plain_scope(s, f)
        || !stable(s, owner, name)
        || nodes(s.root(), "identifier")
            .any(|n| s.get(n) == name && python_declaration(n) && n.parent() != Some(f))
        || nodes(owner, "identifier").any(|n| {
            n.start_byte() >= call.start_byte()
                && n.end_byte() < before.start_byte()
                && [table, callback].contains(&s.get(n))
                && python_declaration(n)
        })
    {
        return None;
    }
    let argv = children(call.child_by_field_name("arguments")?);
    let params = children(f.child_by_field_name("parameters")?);
    let bind = |value: &str| -> Option<Node<'n>> {
        let mut indices = argv.iter().enumerate().filter(|(_, n)| s.get(**n) == value);
        let (i, _) = indices.next()?;
        if indices.next().is_some()
            || !argv[..=i].iter().all(|n| {
                !matches!(
                    n.kind(),
                    "list_splat" | "dictionary_splat" | "keyword_argument" | "comment"
                )
            })
            || !params.get(..=i)?.iter().all(|n| n.kind() == "identifier")
        {
            return None;
        }
        Some(params[i])
    };
    let (source, operation) = (bind(table)?, bind(callback)?);
    let body = f.child_by_field_name("body")?;
    (stable(s, body, s.get(source)) && stable(s, body, s.get(operation)))
        .then_some((call, f, source, operation))
}

/// Resolve a single table or its local view, then follow the row's
/// .items() bindings into the call. Do not synthesize a new accessor.
fn witness(
    s: &Source<'_>,
    f: Node<'_>,
    source: &str,
    operation: &str,
) -> Option<Vec<(&'static str, usize)>> {
    let call = unique(nodes(f, "call").filter(|n| s.is(*n, "function", operation)))?;
    let [row, col, data] = children(call.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    let walk = enclosing(call, "for_statement")?;
    let pair = walk.child_by_field_name("left")?;
    let items = walk.child_by_field_name("right")?;
    let method = items.child_by_field_name("function")?;
    let access = method.child_by_field_name("object")?;
    let object = access.child_by_field_name("value")?;
    if ![row, col, data, object]
        .iter()
        .all(|n| n.kind() == "identifier")
        || [s.get(row), s.get(col), s.get(data)]
            .into_iter()
            .collect::<std::collections::BTreeSet<_>>()
            .len()
            != 3
        || !matches!(pair.kind(), "pattern_list" | "tuple_pattern")
        || !children(pair)
            .iter()
            .map(|n| s.get(*n))
            .eq([s.get(col), s.get(data)])
        || !s.is(method, "attribute", "items")
        || !children(items.child_by_field_name("arguments")?).is_empty()
        || access.kind() != "subscript"
        || !s.is(access, "subscript", s.get(row))
        || [row, col, data].iter().any(|id| {
            !stable(
                s,
                walk.child_by_field_name("body").unwrap_or(walk),
                s.get(*id),
            )
        })
    {
        return None;
    }
    let mut proof = vec![
        ("key and stored value", line(walk)),
        ("callback example", line(call)),
    ];
    if s.get(object) != source {
        let local = unique(
            nodes(f, "identifier").filter(|&n| s.get(n) == s.get(object) && python_declaration(n)),
        )?;
        let assignment = local.parent()?;
        let value = assignment.child_by_field_name("right")?;
        if assignment.kind() != "assignment"
            || assignment.end_byte() >= walk.start_byte()
            || assignment.parent()?.parent()? != f.child_by_field_name("body")?
            || !(s.get(value) == source
                || value.kind() == "attribute" && s.is(value, "object", source))
        {
            return None;
        }
        proof.push(("local table view", line(assignment)));
    }
    Some(proof)
}

pub(super) fn callback(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let condition = stmt.child_by_field_name("condition")?;
    if condition.kind() != "boolean_operator" || !s.is(condition, "operator", "and") {
        return None;
    }
    let member = ungroup(condition.child_by_field_name("left")?);
    let rhs = ungroup(condition.child_by_field_name("right")?);
    if member.kind() != "comparison_operator"
        || member.child_count() != 3
        || s.get(member.child(1)?) != "in"
    {
        return None;
    }
    let [col, lookup] = children(member)[..] else {
        return None;
    };
    let row = lookup.child_by_field_name("subscript")?;
    let table = lookup.child_by_field_name("value")?;
    let call = if rhs.kind() == "comparison_operator" {
        rhs.child(0)?
    } else {
        rhs
    };
    let callback = call.child_by_field_name("function")?;
    let args = call.child_by_field_name("arguments")?;
    if call.kind() != "call"
        || lookup.kind() != "subscript"
        || lookup.named_child_count() != 2
        || ![row, col, table, callback]
            .iter()
            .all(|n| n.kind() == "identifier")
        || !children(args)
            .iter()
            .map(|n| s.get(*n))
            .eq([s.get(table), s.get(row), s.get(col)])
        || [s.get(row), s.get(col), s.get(callback)].contains(&s.get(table))
    {
        return None;
    }
    let owner = enclosing(stmt, "function_definition")?;
    if !plain_scope(s, owner) || line(condition) != line(call) {
        return None;
    }
    let (pass, f, src, op) = forwarded(s, owner, stmt, s.get(table), s.get(callback))?;
    let mut supports = witness(s, f, s.get(src), s.get(op))?;
    supports.push(("shared callback", line(pass)));
    supports.push(("guarded key", line(member)));
    Some(Rewrite {
        supports,
        rule: "restore_callback_arguments",
        value: s.get(callback).into(),
        line: line(call),
        edits: vec![Edit::replace(
            args,
            format!(
                "({}, {}, {}[{}])",
                s.get(row),
                s.get(col),
                s.get(lookup),
                s.get(col)
            ),
        )],
    })
}
