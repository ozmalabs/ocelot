//! Keep changes to a collection at their consumer. Removing the same
//! position twice removes another element after the first deletion.
//! Negative positions also move when the list is shortened.
use super::*;

fn single(n: Node<'_>) -> Option<Node<'_>> {
    unique(suite(n).into_iter())
}

fn deletion<'n>(s: &Source<'_>, action: Node<'n>) -> Option<Node<'n>> {
    if action.kind() == "delete_statement" {
        return Some(action);
    }
    let [block, catch] = children(action)[..] else {
        return None;
    };
    if action.kind() != "try_statement"
        || catch.kind() != "except_clause"
        || s.get(catch.named_child(0)?) != "IndexError"
        || s.get(single(catch.named_child(1)?)?) != "pass"
        || !stable(s, s.root(), "IndexError")
    {
        return None;
    }
    let delete = single(block)?;
    (delete.kind() == "delete_statement").then_some(delete)
}

pub(super) fn removal(s: &Source<'_>, loop_: Node<'_>) -> Option<Rewrite> {
    let f = enclosing(loop_, "function_definition")?;
    let block = f.child_by_field_name("body")?;
    let order = loop_.child_by_field_name("right")?;
    let at = loop_.child_by_field_name("left")?;
    if loop_.parent() != Some(block)
        || loop_.child_by_field_name("alternative").is_some()
        || at.kind() != "identifier"
        || order.kind() != "call"
        || !s.is(order, "function", "sorted")
    {
        return None;
    }
    let [positions, flag] = children(order.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    if flag.kind() != "keyword_argument"
        || !s.is(flag, "name", "reverse")
        || !s.is(flag, "value", "True")
    {
        return None;
    }
    let action = single(loop_.child_by_field_name("body")?)?;
    let delete = deletion(s, action)?;
    let [sub] = children(delete)[..] else {
        return None;
    };
    let data = sub.child_by_field_name("value")?;
    let name = s.get(data);
    let index = s.get(at);
    let source = argument(s, f, name)?;
    if sub.kind() != "subscript"
        || data.kind() != "identifier"
        || !s.is(sub, "subscript", index)
        || !scope(s, f, Some(delete))
        || !stable(s, block, name)
        || !["sorted", "set"]
            .iter()
            .all(|k| edits::builtin_at(s, k, loop_))
    {
        return None;
    }
    let mut supports = vec![
        ("sequence argument", line(source)),
        ("remove at index", line(delete)),
    ];
    let distinct = positions.kind() == "call" && s.is(positions, "function", "set");
    let raw = if distinct {
        one_arg(positions)?
    } else {
        positions
    };
    let keys = s.get(raw);
    if raw.kind() != "identifier" || [index, name].contains(&keys) || name == index {
        return None;
    }
    if !distinct {
        return Some(Rewrite {
            rule: "distinct_removal_positions",
            line: line(loop_),
            value: keys.into(),
            supports,
            edits: vec![Edit::replace(positions, format!("set({keys})"))],
        });
    }
    // Replacing an ignored IndexError by a bounds check needs a known
    // list input and a snapshot of the original length before mutation.
    let hint = s.get(source.parent()?.child_by_field_name("type")?);
    if !["list[", "List[", "t.List[", "typing.List["]
        .iter()
        .any(|prefix| hint.starts_with(prefix))
        || action == delete
        || !edits::builtin_at(s, "len", loop_)
        || nodes(action, "comment").next().is_some()
    {
        return None;
    }
    let first = loop_.prev_named_sibling()?;
    let (stored, items) = plain_assignment(first)?;
    if s.get(stored) != keys
        || items.kind() != "call"
        || items.child_by_field_name("function")?.kind() != "identifier"
        || one_arg(items)?.kind() != "identifier"
        || first.named_child(0)?.child_count() != 3
        || nodes(first, "identifier")
            .any(|n| [index, name, keys].contains(&s.get(n)) && n != stored)
        || nodes(block, "identifier")
            .filter(|&id| s.get(id) == keys)
            .count()
            != 2
    {
        return None;
    }
    simple(s, first)?;
    simple(s, delete)?;
    s.line(action).ok()?;
    let size = format!("{name}_len");
    if nodes(f, "identifier").any(|id| s.get(id) == size) {
        return None;
    }
    let indent = s.indent(first).ok()?;
    let nl = newline(s);
    supports.push(("position inputs", line(first)));
    supports.push(("ignored out-of-range deletion", line(action)));
    Some(Rewrite {
        rule: "original_removal_positions",
        line: line(loop_),
        value: name.into(),
        supports,
        edits: vec![
            Edit::insert(
                first.start_byte(),
                format!("{size} = len({name}){nl}{indent}"),
            ),
            Edit::replace(
                items,
                format!(
                    "{{{index} if {index} >= 0 else {size} + {index} for {index} in {}}}",
                    s.get(items)
                ),
            ),
            Edit::replace(positions, keys),
            Edit::replace(
                action,
                format!(
                    "if 0 <= {index} < {size}:{nl}{}{}",
                    s.indent(delete).ok()?,
                    s.get(delete)
                ),
            ),
        ],
    })
}

/// A decreasing index must visit zero and then stop. Require a search
/// returning the index of a matching item, with a distinct missing value.
pub(super) fn backward(s: &Source<'_>, n: Node<'_>) -> Option<Rewrite> {
    let f = enclosing(n, "function_definition")?;
    let block = f.child_by_field_name("body")?;
    let index = n.child_by_field_name("condition")?;
    let name = s.get(index);
    let [test, step] = suite(n.child_by_field_name("body")?)[..] else {
        return None;
    };
    if index.kind() != "identifier"
        || n.parent() != Some(block)
        || n.child_by_field_name("alternative").is_some()
        || s.get(step) != format!("{name} -= 1")
        || test.kind() != "if_statement"
        || test.child_by_field_name("alternative").is_some()
        || s.get(single(test.child_by_field_name("consequence")?)?) != format!("return {name}")
        || s.get(n.next_named_sibling()?) != "return -1"
        || !plain_scope(s, f)
    {
        return None;
    }
    let cond = test.child_by_field_name("condition")?;
    let read = unique(nodes(cond, "subscript").filter(|&v| s.is(v, "subscript", name)))?;
    let data = read.child_by_field_name("value")?;
    if data.kind() != "identifier"
        || !stable(s, block, s.get(data))
        || nodes(cond, "call").next().is_some()
    {
        return None;
    }
    argument(s, f, s.get(data))?;
    let length = format!("len({})", s.get(data));
    let start = unique(suite(block).into_iter().filter(|item| {
        item.end_byte() < n.start_byte()
            && item.kind() == "expression_statement"
            && item.named_child(0).is_some_and(|a| {
                a.kind() == "assignment" && s.is(a, "left", name) && s.get(a).contains(&length)
            })
    }))?;
    if !edits::builtin_at(s, "len", start) {
        return None;
    }
    let rhs = start.named_child(0)?.child_by_field_name("right")?;
    if s.get(rhs) != format!("{length} - 1") {
        let limit = rhs.child_by_field_name("left")?;
        if rhs.kind() != "assignment"
            || limit.kind() != "identifier"
            || !s.is(rhs, "right", &length)
            || !s.is(cond, "operator", "and")
            || !s.is(cond, "left", &format!("{name} < {}", s.get(limit)))
        {
            return None;
        }
    }
    Some(Rewrite {
        rule: "bounded_backward_search",
        value: name.into(),
        line: line(n),
        supports: vec![
            ("initial length", line(start)),
            ("read candidate", line(read)),
            ("step toward zero", line(step)),
        ],
        edits: vec![Edit::replace(index, format!("{name} >= 0"))],
    })
}

/// A computed negative stop would be interpreted relative to the end
/// *again*. Only clamp a single-item, forward slice using that exact stop.
pub(super) fn slice_stop(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let f = enclosing(stmt, "function_definition")?;
    let (stop, choice) = plain_assignment(stmt)?;
    let [positive, test, negative] = children(choice)[..] else {
        return None;
    };
    let start = test.child(0)?;
    let a = s.get(start);
    let z = s.get(stop);
    let branch = stmt.parent()?.parent()?;
    let ret = branch.next_named_sibling()?;
    let slice = ret.named_child(0)?;
    let data = slice.child_by_field_name("value")?;
    if stop.kind() != "identifier"
        || start.kind() != "identifier"
        || data.kind() != "identifier"
        || a == z
        || test.kind() != "comparison_operator"
        || s.get(test) != format!("{a} >= 0")
        || branch.kind() != "if_statement"
        || !s.is(branch, "condition", &format!("{z} is None"))
        || single(branch.child_by_field_name("consequence")?)? != stmt
        || branch.child_by_field_name("alternative").is_some()
        || ret.kind() != "return_statement"
        || slice.kind() != "subscript"
        || !s.is(slice, "subscript", &format!("{a}:{z}"))
        || !plain_scope(s, f)
        || !["len", "max"].iter().all(|k| edits::builtin_at(s, k, stmt))
    {
        return None;
    }
    for v in [a, z, s.get(data)] {
        argument(s, f, v)?;
    }
    let positive = crate::source::ungroup(positive);
    let offset = crate::source::ungroup(negative);
    if s.get(positive) != format!("{a} + 1")
        || s.get(offset) != format!("len({}) + {a} + 1", s.get(data))
    {
        return None;
    }
    Some(Rewrite {
        rule: "clamp_computed_stop",
        value: z.into(),
        line: line(stmt),
        supports: vec![("omitted stop", line(branch)), ("return slice", line(ret))],
        edits: vec![Edit::replace(
            negative,
            format!("max(0, {})", s.get(offset)),
        )],
    })
}
