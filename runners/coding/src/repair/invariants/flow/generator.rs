//! Check both production and consumption of a generator's current item.
//! Scope an exception handler to the advance, never the yield. In the
//! lifetime case the skipped branch must still consume exactly one item.
use super::*;

fn yielded(n: Node<'_>) -> Option<Node<'_>> {
    let expr = n.named_child(0)?;
    (n.kind() == "expression_statement" && expr.kind() == "yield" && expr.child_count() == 2)
        .then_some(expr.named_child(0)?)
}

pub(super) fn advance(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let body = stmt.parent()?;
    let cycle = body.parent()?;
    if cycle.kind() != "while_statement"
        || !s.is(cycle, "condition", "True")
        || cycle.child_by_field_name("alternative").is_some()
    {
        return None;
    }
    let [output, step] = suite(body)[..] else {
        return None;
    };
    let (value, call) = plain_assignment(stmt)?;
    let func = call.child_by_field_name("function")?;
    let input = one_arg(call)?;
    let owner = enclosing(cycle, "function_definition")?;
    let block = owner.child_by_field_name("body")?;
    let name = s.get(func);
    if step != stmt
        || stmt.named_child(0)?.child_count() != 3
        || cycle.parent() != Some(block)
        || suite(block).last() != Some(&cycle)
        || s.get(yielded(output)?) != s.get(value)
        || func.kind() != "identifier"
        || input.kind() != "identifier"
        || name == s.get(value)
        || nodes(owner, "yield").filter(|n| n.is_named()).count() != 1
        || nodes(s.root(), "wildcard_import").next().is_some()
        || !plain_scope(s, owner)
        || !stable(s, s.root(), "StopIteration")
    {
        return None;
    }
    let source = if name == "next" && s.get(input) != s.get(value) {
        if !edits::builtin_at(s, name, stmt) || !stable(s, block, s.get(input)) {
            return None;
        }
        argument(s, owner, s.get(input))?
    } else {
        if s.get(input) != s.get(value) || !stable(s, block, name) {
            return None;
        }
        argument(s, owner, name)?
    };
    argument(s, owner, s.get(value))?;
    simple(s, stmt)?;
    let indent = s.indent(stmt).ok()?;
    let step = unit(s, stmt)?;
    let nl = newline(s);
    let text = s.get(stmt);
    Some(Rewrite {
        rule: "finish_on_exhaustion",
        value: name.into(),
        line: line(stmt),
        supports: vec![("advance input",line(source)),("yield before advance",line(output))],
        edits: vec![Edit::replace(stmt,
            format!("try:{nl}{indent}{step}{text}{nl}{indent}except StopIteration:{nl}{indent}{step}break"))],
    })
}

fn emits(s: &Source<'_>, n: Node<'_>, name: &str) -> bool {
    yielded(n).is_some_and(|v| v.kind() == "identifier" && s.get(v) == name)
}

/// The exhausted tail should follow the same rule as the normal exit.
/// Rebinding the former group is safe only on the path that returns
/// immediately, with no closure or cleanup that could see it afterwards.
pub(super) fn remainder(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let call = yielded(stmt)?;
    if call.kind() != "call" || !s.is(call, "function", "list") {
        return None;
    }
    let iter = one_arg(call)?;
    let branch = stmt.parent()?;
    let [here, exit] = suite(branch)[..] else {
        return None;
    };
    let inner = branch.parent()?;
    let prior = inner.prev_named_sibling()?;
    let empty = inner.next_named_sibling()?;
    let (bucket, init) = plain_assignment(empty)?;
    let name = s.get(bucket);
    let cycle = enclosing(stmt, "for_statement")?;
    let end = cycle.next_named_sibling()?;
    let terminal = unique(suite(end.child_by_field_name("consequence")?).into_iter())?;
    let owner = enclosing(stmt, "function_definition")?;
    let block = owner.child_by_field_name("body")?;
    let outer = inner.parent()?.parent()?;
    if here != stmt
        || exit.kind() != "return_statement"
        || exit.named_child_count() != 0
        || iter.kind() != "identifier"
        || !s.is(cycle, "right", s.get(iter))
        || name == s.get(iter)
        || inner.kind() != "if_statement"
        || inner.child_by_field_name("consequence") != Some(branch)
        || outer.kind() != "if_statement"
        || outer.parent()? != cycle.child_by_field_name("body")?
        || cycle.parent() != Some(block)
        || end.kind() != "if_statement"
        || cycle.child_by_field_name("alternative").is_some()
        || end.child_by_field_name("alternative").is_some()
        || suite(block).last() != Some(&end)
        || !s.is(end, "condition", name)
        || !emits(s, terminal, name)
        || !emits(s, prior, name)
        || init.kind() != "list"
        || init.named_child_count() != 0
        || !plain_scope(s, owner)
        || !edits::builtin_at(s, "list", stmt)
        || !stable(s, cycle, s.get(iter))
        || s.is(cycle, "left", name)
        || argument(s, owner, name).is_some()
    {
        return None;
    }
    let initial = unique(suite(block).into_iter().filter(|&n| {
        n.end_byte() < cycle.start_byte()
            && plain_assignment(n).is_some_and(|(v, r)| s.get(v) == name && s.get(r) == "[]")
    }))?;
    // The input is an iterator, so list() consumes the *remaining* items.
    let source = unique(suite(block).into_iter().filter(|&n| {
        n.end_byte() < cycle.start_byte()
            && plain_assignment(n).is_some_and(|(v, r)| {
                s.get(v) == s.get(iter)
                    && r.kind() == "call"
                    && s.is(r, "function", "iter")
                    && one_arg(r).is_some()
            })
    }))?;
    if !edits::builtin_at(s, "iter", source)
        || nodes(block, "identifier").any(|v| {
            python_declaration(v)
                && ((s.get(v) == s.get(iter) && Some(v) != plain_assignment(source).map(|x| x.0))
                    || (s.get(v) == name
                        && v != bucket
                        && Some(v) != plain_assignment(initial).map(|x| x.0)))
        })
    {
        return None;
    }
    simple(s, stmt)?;
    let base = s.indent(stmt).ok()?;
    let extra = unit(s, stmt)?;
    let nl = newline(s);
    Some(Rewrite {
        rule: "omit_empty_remainder",
        line: line(stmt),
        value: name.into(),
        supports: vec![
            ("iterator", line(source)),
            ("earlier output", line(prior)),
            ("guard on normal exit", line(end)),
        ],
        edits: vec![Edit::replace(
            stmt,
            format!(
                "{name} = {}{nl}{base}if {name}:{nl}{base}{extra}yield {name}",
                s.get(call)
            ),
        )],
    })
}

fn numeric_predicate(node: Node<'_>, depth: u8) -> bool {
    if depth == 0 {
        return false;
    }
    match node.kind() {
        "integer" | "identifier" => true,
        "binary_operator"
        | "boolean_operator"
        | "comparison_operator"
        | "not_operator"
        | "parenthesized_expression" => children(node)
            .into_iter()
            .all(|n| numeric_predicate(n, depth - 1)),
        _ => false,
    }
}

/// Avoid keeping a removed object alive across a suspension. Move the
/// read only past a plain numeric predicate independent of the buffer.
pub(super) fn consume(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let (item, call) = plain_assignment(stmt)?;
    let attr = call.child_by_field_name("function")?;
    if attr.kind() != "attribute"
        || !s.is(call, "arguments", "()")
        || !s.is(attr, "attribute", "popleft")
    {
        return None;
    }
    let buf = attr.child_by_field_name("object")?;
    let body = stmt.parent()?;
    let cycle = body.parent()?;
    let guard = stmt.next_named_sibling()?;
    let test = guard.child_by_field_name("condition")?;
    let yield_stmt = unique(suite(guard.child_by_field_name("consequence")?).into_iter())?;
    let f = enclosing(stmt, "function_definition")?;
    if buf.kind() != "identifier"
        || cycle.kind() != "for_statement"
        || cycle.child_by_field_name("body")? != body
        || stmt.named_child(0)?.child_count() != 3
        || guard.kind() != "if_statement"
        || guard.child_by_field_name("alternative").is_some()
        || !emits(s, yield_stmt, s.get(item))
        || !numeric_predicate(test, 8)
        || nodes(test, "identifier").any(|v| s.get(v) == s.get(buf))
        || nodes(f, "identifier")
            .filter(|&id| s.get(id) == s.get(item))
            .count()
            != 2
        || !plain_scope(s, f)
        || !stable(s, cycle, s.get(buf))
    {
        return None;
    }
    let init = cycle.prev_named_sibling()?;
    let (target, constructor) = plain_assignment(init)?;
    if s.get(target) != s.get(buf)
        || constructor.kind() != "call"
        || !imported(
            s,
            constructor.child_by_field_name("function")?,
            "collections",
            "deque",
        )
    {
        return None;
    }
    simple(s, stmt)?;
    simple(s, yield_stmt)?;
    s.line(guard).ok()?;
    if nodes(guard, "comment").next().is_some()
        || s.line(stmt).ok()?.end != s.line(guard).ok()?.start
    {
        return None;
    }
    let base = s.indent(guard).ok()?;
    let indent = s.indent(yield_stmt).ok()?;
    let nl = newline(s);
    let pop = s.get(call);
    Some(Rewrite {
        rule: "release_before_suspension",
        value: s.get(item).into(),
        line: line(stmt),
        supports: vec![
            ("buffer construction", line(init)),
            ("conditional yield", line(yield_stmt)),
        ],
        edits: vec![Edit {
            range: stmt.start_byte()..guard.end_byte(),
            value: format!(
                "if {}:{nl}{indent}yield {pop}{nl}{base}else:{nl}{indent}{pop}",
                s.get(test)
            ),
        }],
    })
}
