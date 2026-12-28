//! Index conversions must agree with the sequence being addressed.
//! Keep original coordinates when counting removed intervals, normalize
//! negatives once, and avoid applying a storage transform to a live view.
use super::state::{member, method};
use super::*;

fn single<'n>(n: Node<'n>, key: &str) -> Option<Node<'n>> {
    unique(suite(n.child_by_field_name(key)?).into_iter())
}

fn parts<'n>(n: Node<'n>, key: &str) -> Option<(Node<'n>, Node<'n>)> {
    let pair = n.child_by_field_name(key)?;
    let [a, b] = children(pair)[..] else {
        return None;
    };
    (matches!(
        pair.kind(),
        "tuple" | "pattern_list" | "tuple_pattern" | "expression_list"
    ) && a.kind() == "identifier"
        && b.kind() == "identifier")
        .then_some((a, b))
}

fn length(s: &Source<'_>, methods: Node<'_>, expr: Node<'_>) -> Option<usize> {
    if methods.parent()?.kind() != "class_definition" {
        return None;
    }
    let defined = method(s, methods, "__len__")?;
    let read = single(defined, "body")?;
    if read.kind() != "return_statement"
        || read.named_child_count() != 1
        || s.get(defined.child_by_field_name("parameters")?) != "(self)"
    {
        return None;
    }
    if s.get(expr) == "len(self)" {
        if !edits::builtin_at(s, "len", expr) {
            return None;
        }
    } else {
        member(s, expr)?;
        if s.get(expr) != s.get(read.named_child(0)?) {
            return None;
        }
    }
    Some(line(read))
}

fn negative(s: &Source<'_>, guard: Node<'_>) -> Option<Rewrite> {
    let test = guard.child_by_field_name("condition")?;
    if test.kind() != "comparison_operator"
        || test.child_count() != 3
        || s.get(test.child(1)?) != ">="
    {
        return None;
    }
    let index = test.child(0)?;
    let size = test.child(2)?;
    let owner = enclosing(guard, "function_definition")?;
    if index.kind() != "identifier"
        || !s.is(owner, "name", "__getitem__")
        || method(s, owner.parent()?, "__getitem__")? != owner
        || !plain_scope(s, owner)
        || guard.child_by_field_name("alternative").is_some()
    {
        return None;
    }
    let name = s.get(index);
    let param = argument(s, owner, name)?;
    let body = owner.child_by_field_name("body")?;
    let error = single(guard, "consequence")?;
    let read = guard.next_named_sibling()?;
    if error.kind() != "raise_statement"
        || !error
            .named_child(0)
            .is_some_and(|e| s.get(e) == "IndexError" || s.is(e, "function", "IndexError"))
        || read.kind() != "return_statement"
        || !nodes(read, "identifier").any(|id| s.get(id) == name)
        || !stable(s, body, name)
        || !stable(s, s.root(), "IndexError")
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return None;
    }
    let branch = guard.parent()?;
    if suite(branch) != [guard, read] {
        return None;
    }
    if branch != body {
        let check = branch.parent()?;
        if check.parent() != Some(body)
            || check.child_by_field_name("consequence") != Some(branch)
            || ["type", "isinstance", "int"]
                .iter()
                .any(|k| !stable(s, s.root(), k))
            || !(s.is(check, "condition", &format!("type({name}) is int"))
                || s.is(check, "condition", &format!("isinstance({name}, int)")))
        {
            return None;
        }
    }
    let len = length(s, owner.parent()?, size)?;
    simple(s, error)?;
    let base = s.indent(guard).ok()?;
    let extra = unit(s, error)?;
    let nl = newline(s);
    Some(Rewrite {
        rule: "normalize_negative_subscript",
        value: name.into(),
        line: line(guard),
        supports: vec![
            ("index argument", line(param)),
            ("length definition", len),
            ("upper bound", line(error)),
            ("indexed result", line(read)),
        ],
        edits: vec![
            Edit::insert(
                guard.start_byte(),
                format!(
                    "if {name} < 0:{nl}{base}{extra}{name} += {}{nl}{base}",
                    s.get(size)
                ),
            ),
            Edit::insert(test.start_byte(), format!("{name} < 0 or ")),
        ],
    })
}

/// Moving left across a list of disjoint source intervals changes the
/// output coordinate, never the coordinate of the remaining boundaries.
fn interval(s: &Source<'_>, guard: Node<'_>) -> Option<Rewrite> {
    let test = guard.child_by_field_name("condition")?;
    if test.kind() != "comparison_operator"
        || test.child_count() != 3
        || s.get(test.child(1)?) != "<"
        || single(guard, "consequence")?.kind() != "break_statement"
        || guard.child_by_field_name("alternative").is_some()
    {
        return None;
    }
    let block = guard.parent()?;
    let cycle = block.parent()?;
    if cycle.kind() != "for_statement"
        || cycle.child_by_field_name("body")? != block
        || cycle.child_by_field_name("alternative").is_some()
    {
        return None;
    }
    let (lo, hi) = parts(cycle, "left")?;
    let before = cycle.prev_named_sibling()?;
    let (local, origin) = plain_assignment(before)?;
    let result = cycle.next_named_sibling()?;
    let update = guard.next_named_sibling()?;
    let transform = update.named_child(0)?;
    let owner = enclosing(cycle, "function_definition")?;
    let name = s.get(local);
    let input = s.get(origin);
    if origin.kind() != "identifier"
        || name == input
        || test.child(0)?.kind() != "identifier"
        || s.get(test.child(0)?) != name
        || s.get(test.child(2)?) != s.get(lo)
        || [lo, hi]
            .iter()
            .any(|&id| [input, name].contains(&s.get(id)))
        || suite(block) != [guard, update]
        || transform.kind() != "augmented_assignment"
        || !s.is(transform, "operator", "-=")
        || !s.is(transform, "left", name)
        || !s.is(
            transform,
            "right",
            &format!("{} - {}", s.get(hi), s.get(lo)),
        )
        || result.kind() != "return_statement"
        || s.get(result.named_child(0)?) != name
        || !stable(s, cycle, input)
        || !plain_scope(s, owner)
        || nodes(owner, "identifier")
            .filter(|&id| s.get(id) == name)
            .count()
            != 4
    {
        return None;
    }
    argument(s, owner, input)?;
    Some(Rewrite {
        rule: "compare_original_coordinate",
        value: input.into(),
        line: line(guard),
        supports: vec![
            ("original index", line(before)),
            ("source intervals", line(cycle)),
            ("remove width", line(update)),
        ],
        edits: vec![Edit::replace(test.child(0)?, input)],
    })
}

pub(super) fn branch(s: &Source<'_>, guard: Node<'_>) -> Option<Rewrite> {
    negative(s, guard)
        .or_else(|| interval(s, guard))
        .or_else(|| slice(s, guard))
}

fn conversion<'n>(s: &Source<'_>, guard: Node<'n>) -> Option<(Node<'n>, Node<'n>, Node<'n>)> {
    if guard.kind() != "if_statement"
        || guard.child_by_field_name("alternative").is_some()
        || nodes(guard, "comment").next().is_some()
    {
        return None;
    }
    let set = single(guard, "consequence")?;
    let (dst, call) = plain_assignment(set)?;
    let arg = one_arg(call)?;
    let method = call.child_by_field_name("function")?;
    if call.kind() != "call"
        || arg.kind() != "identifier"
        || s.get(dst) != s.get(arg)
        || !s.is(guard, "condition", &format!("{} is not None", s.get(dst)))
        || set.named_child(0)?.child_count() != 3
    {
        return None;
    }
    member(s, method)?;
    simple(s, set)?;
    Some((dst, method, set))
}

fn slice(s: &Source<'_>, first: Node<'_>) -> Option<Rewrite> {
    let (a, mapper, one) = conversion(s, first)?;
    let second = first.next_named_sibling()?;
    let (b, also, two) = conversion(s, second)?;
    if s.get(a) == s.get(b) || s.get(mapper) != s.get(also) {
        return None;
    }
    let f = enclosing(first, "function_definition")?;
    let block = f.child_by_field_name("body")?;
    let class = f.parent()?;
    let end = *suite(block).last()?;
    if end.kind() != "return_statement"
        || first.parent() != Some(block)
        || method(s, class, s.get(f.child_by_field_name("name")?))? != f
        || !plain_scope(s, f)
        || !edits::builtin_at(s, "max", first)
        || !edits::builtin_at(s, "len", first)
    {
        return None;
    }
    let take = end.named_child(0)?;
    let args = children(take.child_by_field_name("arguments")?);
    let [input, left, right, ..] = args.as_slice() else {
        return None;
    };
    if args.len() > 4
        || s.get(*left) != s.get(a)
        || s.get(*right) != s.get(b)
        || input.kind() != "identifier"
        || !imported(
            s,
            take.child_by_field_name("function")?,
            "itertools",
            "islice",
        )
    {
        return None;
    }
    for k in [a, b] {
        argument(s, f, s.get(k))?;
        if nodes(block, "identifier")
            .filter(|&id| s.get(id) == s.get(k))
            .count()
            != 4
        {
            return None;
        }
    }
    // Accept the live receiver or a local view of it. A second assignment
    // may reverse the direction but must still consume the live receiver.
    let src = s.get(*input);
    if src != "self" {
        let prior = first.prev_named_sibling()?;
        let (view, origin) = plain_assignment(prior)?;
        if s.get(view) != src
            || s.get(origin) != "self"
            || !edits::builtin_at(s, "reversed", prior)
            || nodes(block, "identifier").any(|id| {
                s.get(id) == src
                    && id != view
                    && python_declaration(id)
                    && id.parent().is_none_or(|p| {
                        p.kind() != "assignment" || !s.is(p, "right", "reversed(self)")
                    })
            })
        {
            return None;
        }
    }
    let producer = method(s, class, "__iter__")?;
    let convert = method(s, class, member(s, mapper)?)?;
    let index = convert.child_by_field_name("parameters")?.named_child(1)?;
    let guard = unique(
        nodes(convert, "if_statement")
            .filter(|&n| s.is(n, "condition", &format!("{} < 0", s.get(index)))),
    )?;
    let normal = single(guard, "consequence")?;
    let width = normal.named_child(0)?.child_by_field_name("right")?;
    if s.get(normal) != format!("{} += len(self)", s.get(index))
        || nodes(convert, "for_statement").next().is_none()
        || nodes(producer, "if_clause").next().is_none()
    {
        return None;
    }
    let size = length(s, class, width)?;
    let bound = |condition: Node<'_>, var: Node<'_>, assignment: Node<'_>| {
        let name = s.get(var);
        [
            Edit::insert(condition.end_byte(), format!(" and {name} < 0")),
            Edit::replace(assignment, format!("{name} = max(len(self) + {name}, 0)")),
        ]
    };
    let mut edits = bound(first.child_by_field_name("condition")?, a, one)
        .into_iter()
        .collect::<Vec<_>>();
    edits.extend(bound(second.child_by_field_name("condition")?, b, two));
    Some(Rewrite {
        rule: "slice_visible_elements",
        line: line(first),
        value: format!("{} and {}", s.get(a), s.get(b)),
        supports: vec![
            ("second bound", line(second)),
            ("negative normalization", line(normal)),
            ("visible length", size),
            ("filtered iterator", line(producer)),
            ("slice of live view", line(take)),
        ],
        edits,
    })
}

/// A segmented list can locate a position with a (segment, offset)
/// pair. In list.insert, an index below the beginning means the first
/// position. Only use this convention when the locator actually reports
/// a pair of missing indices on a strictly negative residual.
pub(super) fn insertion(s: &Source<'_>, error: Node<'_>) -> Option<Rewrite> {
    if !matches!(s.get(error), "raise IndexError()" | "raise IndexError") {
        return None;
    }
    let guard = error.parent()?.parent()?;
    let prior = guard.prev_named_sibling()?;
    let use_site = guard.next_named_sibling()?;
    let f = enclosing(error, "function_definition")?;
    let methods = f.parent()?;
    let class = methods.parent()?;
    if guard.kind() != "if_statement"
        || guard.child_by_field_name("alternative").is_some()
        || single(guard, "consequence")? != error
        || class.kind() != "class_definition"
        || !s.is(class, "superclasses", "(list)")
        || !s.is(f, "name", "insert")
        || method(s, methods, "insert")? != f
        || !stable(s, s.root(), "IndexError")
        || !plain_scope(s, f)
        || !stable(s, s.root(), "list")
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return None;
    }
    let [receiver, index, item] = children(f.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    if s.get(receiver) != "self" || index.kind() != "identifier" || item.kind() != "identifier" {
        return None;
    }
    let assignment = prior.named_child(0)?;
    let (segment, offset) = parts(assignment, "left")?;
    let map = assignment.child_by_field_name("right")?;
    if assignment.kind() != "assignment"
        || map.kind() != "call"
        || s.get(one_arg(map)?) != s.get(index)
        || !s.is(guard, "condition", &format!("{} is None", s.get(segment)))
    {
        return None;
    }
    let locator = method(s, methods, member(s, map.child_by_field_name("function")?)?)?;
    let place = use_site.named_child(0)?;
    let insert = place.child_by_field_name("function")?;
    let target = insert.child_by_field_name("object")?;
    let segments = target.child_by_field_name("value")?;
    member(s, segments)?;
    let [which, what] = children(place.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    if use_site.kind() != "expression_statement"
        || place.kind() != "call"
        || !s.is(insert, "attribute", "insert")
        || target.kind() != "subscript"
        || !s.is(target, "subscript", s.get(segment))
        || s.get(which) != s.get(offset)
        || s.get(what) != s.get(item)
        || !plain_scope(s, locator)
        || !nodes(locator, "attribute").any(|v| s.get(v) == s.get(segments))
    {
        return None;
    }
    let returns = nodes(locator, "return_statement").collect::<Vec<_>>();
    let [missing, normal] = returns[..] else {
        return None;
    };
    let negative = missing.parent()?.parent()?;
    let test = negative.child_by_field_name("condition")?;
    let pair = normal.named_child(0)?;
    let [at, remainder] = children(pair)[..] else {
        return None;
    };
    if !matches!(pair.kind(), "expression_list" | "tuple")
        || at.kind() != "identifier"
        || remainder.kind() != "identifier"
    {
        return None;
    }
    if !matches!(s.get(missing), "return None, None" | "return (None, None)")
        || negative.kind() != "if_statement"
        || negative.next_named_sibling()? != normal
        || !s.is(negative, "condition", &format!("{} < 0", s.get(remainder)))
        || test.kind() != "comparison_operator"
        || single(negative, "consequence")? != missing
    {
        return None;
    }
    simple(s, error)?;
    let pair = format!("{}, {}", s.get(segment), s.get(offset));
    Some(Rewrite {
        rule: "insert_at_beginning",
        value: pair.clone(),
        line: line(error),
        supports: vec![
            ("negative offset", line(missing)),
            ("coordinate lookup", line(prior)),
            ("segmented insertion", line(place)),
        ],
        edits: vec![Edit::replace(error, format!("{pair} = 0, 0"))],
    })
}
