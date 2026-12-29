//! Check which member of an aligned pair is used for a count. Padding
//! one result to match the other can manufacture an excess at the caller.
use super::*;

pub(super) fn requested(ticket: &str) -> bool {
    let lower = ticket.to_ascii_lowercase();
    let mut ignore = false;
    for sentence in lower.split(['.', '?', '!']) {
        let terms = sentence
            .split(|c: char| !c.is_ascii_alphanumeric())
            .collect::<Vec<_>>();
        if !terms.contains(&"padding") {
            continue;
        }
        if terms.iter().any(|term| {
            matches!(
                *term,
                "never" | "not" | "don" | "preserve" | "keep" | "retain"
            )
        }) {
            return false;
        }
        ignore |= terms.contains(&"empty")
            && terms.iter().any(|term| {
                matches!(
                    *term,
                    "ignore" | "ignored" | "exclude" | "excluded" | "omit" | "omitted"
                )
            });
    }
    ignore
}

/// Dropping a list copy must not expose an input alias. Require earlier
/// local list construction. Nested helpers may compute other values, but
/// cannot capture the returned list.
fn local_list(s: &Source<'_>, owner: Node<'_>, dest: Node<'_>) -> Option<usize> {
    let mut initialized = None;
    if owner.end_byte() - owner.start_byte() > 16384
        || [
            "global_statement",
            "nonlocal_statement",
            "named_expression",
            "delete_statement",
        ]
        .iter()
        .any(|k| nodes(owner, k).next().is_some())
    {
        return None;
    }
    for id in nodes(owner, "identifier")
        .filter(|&n| s.get(n) == s.get(dest) && n.start_byte() < dest.start_byte())
    {
        if enclosing(id, "function_definition") != Some(owner) || enclosing(id, "lambda").is_some()
        {
            return None;
        }
        let parent = id.parent()?;
        if !python_declaration(id) {
            if parent.kind() != "argument_list"
                || !matches!(
                    s.get(parent.parent()?.child_by_field_name("function")?),
                    "list" | "len"
                )
            {
                return None;
            }
            continue;
        }
        let val = if matches!(parent.kind(), "pattern_list" | "tuple_pattern") {
            let rhs = parent.parent()?.child_by_field_name("right")?;
            if matches!(rhs.kind(), "tuple" | "expression_list") {
                let index = children(parent).into_iter().position(|n| n == id)?;
                rhs.named_child(index)?
            } else if rhs.kind() == "list_comprehension" {
                rhs.child_by_field_name("body")?
            } else {
                return None;
            }
        } else {
            let rhs = parent.child_by_field_name("right")?;
            if rhs.kind() == "binary_operator" && s.is(rhs, "operator", "+") {
                rhs.child_by_field_name("left")?
            } else {
                rhs
            }
        };
        if !matches!(val.kind(), "list" | "list_comprehension") && !s.is(val, "function", "list") {
            return None;
        }
        initialized.get_or_insert(line(id));
    }
    initialized
}

fn copied_add<'n>(s: &Source<'_>, statement: Node<'n>) -> Option<(Node<'n>, Node<'n>)> {
    let (target, add) = plain_assignment(statement)?;
    if add.kind() != "binary_operator" || !s.is(add, "operator", "+") {
        return None;
    }
    let copied = add.child_by_field_name("left")?;
    if !s.is(copied, "function", "list") || s.get(one_arg(copied)?) != s.get(target) {
        return None;
    }
    Some((target, add.child_by_field_name("right")?))
}

fn unpack<'n>(n: Node<'n>) -> Option<[Node<'n>; 3]> {
    if !matches!(
        n.kind(),
        "expression_list" | "tuple" | "pattern_list" | "tuple_pattern"
    ) {
        return None;
    }
    children(n).try_into().ok()
}

fn count_guard<'n>(s: &Source<'_>, class: Node<'n>, groups: &str, limit: &str) -> Option<Node<'n>> {
    // A caller indexing the padded tail might require equal lengths.
    if nodes(class, "subscript").any(|n| {
        s.is(n, "value", groups)
            && !n.child_by_field_name("subscript").is_some_and(|key| {
                key.kind() == "slice"
                    && s.get(key)
                        .strip_prefix(':')
                        .is_some_and(|end| end.trim() == limit)
            })
    }) {
        return None;
    }
    unique(nodes(class, "comparison_operator").filter(|n| {
        if n.child_count() != 3
            || !n.child(1).is_some_and(|op| s.get(op) == ">")
            || !n.child(2).is_some_and(|v| s.get(v) == limit)
        {
            return false;
        }
        let Some(parent) = n
            .parent()
            .filter(|p| p.child_by_field_name("condition") == Some(*n))
        else {
            return false;
        };
        let Some(body) = parent.child_by_field_name("consequence") else {
            return false;
        };
        let Some(left) = n.child(0) else { return false };
        s.is(left, "function", "len")
            && one_arg(left).is_some_and(|arg| s.get(arg) == groups)
            && matches!(suite(body).as_slice(),[ret] if ret.kind()=="return_statement")
    }))
}

fn consumers(s: &Source<'_>, owner: Node<'_>, index: usize) -> Option<Vec<(&'static str, usize)>> {
    let class = enclosing(owner, "class_definition")?;
    let method = owner.child_by_field_name("name")?;
    if class.end_byte() - class.start_byte() > 131072
        || owner.parent()? != class.child_by_field_name("body")?
        || s.get(owner.child_by_field_name("parameters")?.named_child(0)?) != "self"
        || nodes(class, "function_definition")
            .filter(|n| s.is(*n, "name", s.get(method)))
            .count()
            != 1
    {
        return None;
    }
    let mut supports = vec![];
    for target in nodes(class, "attribute")
        .filter(|n| s.is(*n, "object", "self") && s.is(*n, "attribute", s.get(method)))
    {
        let call = target.parent()?;
        let saved = call.parent()?;
        if call.kind() != "call"
            || saved.kind() != "assignment"
            || saved.child_by_field_name("right")? != call
        {
            return None;
        }
        let mut destinations = saved.child_by_field_name("left")?;
        let mut binding = saved;
        if destinations.kind() == "identifier" {
            let next = saved.parent()?.next_named_sibling()?.named_child(0)?;
            if next.kind() != "assignment" || !s.is(next, "right", s.get(destinations)) {
                return None;
            }
            destinations = next.child_by_field_name("left")?;
            binding = next;
        }
        let fields = unpack(destinations)?;
        if fields
            .iter()
            .any(|n| n.kind() != "attribute" || !s.is(*n, "object", "self"))
            || fields
                .iter()
                .map(|n| s.get(*n))
                .collect::<std::collections::BTreeSet<_>>()
                .len()
                != 3
        {
            return None;
        }
        let groups = s.get(fields[index]);
        let limit = s.get(fields[2]);
        let check = count_guard(s, class, groups, limit)?;
        let peer = s.get(fields[1 - index]);
        if nodes(class, "call")
            .any(|c| s.is(c, "function", "len") && one_arg(c).is_some_and(|a| s.get(a) == peer))
            || !edits::builtin_at(s, "len", check)
        {
            return None;
        }
        supports.push(("stored groups", line(binding)));
        supports.push(("excess group check", line(check)));
        if supports.len() > 16 {
            return None;
        }
    }
    (!supports.is_empty()).then_some(supports)
}

pub(super) fn excess(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let (dest, padding) = copied_add(s, stmt)?;
    if padding.kind() != "binary_operator" || !s.is(padding, "operator", "*") {
        return None;
    }
    let unit = padding.child_by_field_name("left")?;
    let count = padding.child_by_field_name("right")?;
    if !matches!(s.get(unit), "[set()]" | "[[]]" | "[()]" | "[{}]")
        || !s.is(count, "function", "len")
        || !edits::builtin_at(s, "list", stmt)
        || !edits::builtin_at(s, "len", stmt)
        || s.get(unit) == "[set()]" && !edits::builtin_at(s, "set", stmt)
    {
        return None;
    }
    let extra = one_arg(count)?;
    let block = stmt.parent()?;
    let branch = block.parent()?;
    let owner = enclosing(stmt, "function_definition")?;
    if extra.kind() != "identifier"
        || branch.kind() != "if_statement"
        || branch.child_by_field_name("alternative").is_some()
        || branch.parent()? != owner.child_by_field_name("body")?
    {
        return None;
    }
    let [prepare, add, tail] = suite(block)[..] else {
        return None;
    };
    if tail != stmt {
        return None;
    }
    let (more, values) = plain_assignment(prepare)?;
    let (other, append) = copied_add(s, add)?;
    if !matches!(values.kind(), "list" | "list_comprehension")
        || s.get(more) != s.get(extra)
        || s.get(append) != s.get(extra)
        || s.get(other) == s.get(dest)
    {
        return None;
    }
    let ret = branch.next_named_sibling()?;
    if ret.kind() != "return_statement" {
        return None;
    }
    let outputs = unpack(ret.named_child(0)?)?;
    let position = outputs.iter().position(|v| s.get(*v) == s.get(dest))?;
    if position > 1
        || s.get(outputs[1 - position]) != s.get(other)
        || outputs.iter().any(|n| n.kind() != "identifier")
    {
        return None;
    }
    let guard = branch.child_by_field_name("condition")?;
    let matched = s.get(outputs[2]);
    if guard.kind() != "comparison_operator"
        || guard.child_count() != 3
        || s.get(guard.child(0)?) != matched
        || s.get(guard.child(1)?) != "<"
        || [s.get(dest), s.get(extra), s.get(other)].contains(&matched)
    {
        return None;
    }
    let initial = local_list(s, owner, dest)?;
    let mut supports = consumers(s, owner, position)?;
    supports.push(("local list", initial));
    supports.extend([("add real group", line(add)), ("aligned return", line(ret))]);
    Some(Rewrite {
        rule: "exclude_counted_padding",
        value: s.get(dest).into(),
        line: line(stmt),
        supports,
        edits: vec![Edit {
            range: s.line(stmt).ok()?,
            value: String::new(),
        }],
    })
}
