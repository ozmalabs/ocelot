//! A permissive lookup may retry a missing key with another type. In
//! an exact comparison, take the loop's existing mismatch path before
//! the lookup. Leave lookups on non-mappings and other callers alone.
use super::*;

fn get<'a>(s: &Source<'_>, call: Node<'a>, target: &str) -> Option<Node<'a>> {
    let op = call.child_by_field_name("function")?;
    if op.kind() != "attribute" || !s.is(op, "object", target) || !s.is(op, "attribute", "get") {
        return None;
    }
    let [key, _] = arguments(call)?[..] else {
        return None;
    };
    Some(key)
}

fn fallback(s: &Source<'_>, f: Node<'_>) -> Option<Facts> {
    let names = params(s, f)?;
    let [data, key, ..] = names.as_slice() else {
        return None;
    };
    let block = f.child_by_field_name("body")?;
    if !stable(s, block, data) || !stable(s, block, key) {
        return None;
    }
    let [read, guard, tail] = body(f)?[..] else {
        return None;
    };
    let (local, lookup) = plain_assignment(read)?;
    if s.get(get(s, lookup, data)?) != key
        || tail.kind() != "return_statement"
        || s.get(tail.named_child(0)?) != s.get(local)
        || guard.kind() != "if_statement"
        || guard.child_by_field_name("alternative").is_some()
    {
        return None;
    }
    let check = guard.child_by_field_name("condition")?;
    if check.kind() != "comparison_operator"
        || s.get(check.named_child(0)?) != s.get(local)
        || !s.is(check, "operators", "is")
    {
        return None;
    }
    let retry = unique(nodes(guard, "call").filter(|&c| get(s, c, data).is_some()))?;
    let converted = get(s, retry, data)?;
    let transform = s.get(converted.child_by_field_name("function")?);
    let write = retry.parent()?;
    if !matches!(transform, "int" | "str")
        || !edits::builtin_at(s, transform, converted)
        || s.get(one_arg(converted)?) != key
        || write.kind() != "assignment"
        || !s.is(write, "left", s.get(local))
        || write.child_by_field_name("right") != Some(retry)
        || s.check_reachable(retry).is_err()
    {
        return None;
    }
    Some(vec![
        ("literal lookup", line(read)),
        ("converted fallback", line(retry)),
    ])
}

fn lookup(s: &Source<'_>, f: Node<'_>) -> Option<Facts> {
    if let Some(facts) = fallback(s, f) {
        return Some(facts);
    }
    // A type switch can delegate the dictionary case to a local function.
    let names = params(s, f)?;
    let [data, key, ..] = names.as_slice() else {
        return None;
    };
    let branch = *body(f)?.first()?;
    let guard = branch.child_by_field_name("condition")?;
    if branch.kind() != "if_statement"
        || s.get(guard) != format!("isinstance({data}, dict)")
        || !edits::builtin_at(s, "isinstance", guard)
        || !edits::builtin_at(s, "dict", guard)
    {
        return None;
    }
    let [delegate] = suite(branch.child_by_field_name("consequence")?)[..] else {
        return None;
    };
    let (result, call) = plain_assignment(delegate)?;
    let name = s.get(call.child_by_field_name("function")?);
    let [a, b, ..] = arguments(call)?[..] else {
        return None;
    };
    let last = *body(f)?.last()?;
    if s.get(a) != data
        || s.get(b) != key
        || !stable(s, f, name)
        || last.kind() != "return_statement"
        || s.get(last.named_child(0)?) != s.get(result)
    {
        return None;
    }
    let mut facts = fallback(s, declared(s, name)?)?;
    facts.push(("dictionary lookup", line(delegate)));
    Some(facts)
}

fn compared(s: &Source<'_>, expr: Node<'_>, found: &str, value: &str) -> bool {
    if s.get(expr) == format!("{found} == {value}") {
        return true;
    }
    arguments(expr).is_some_and(
        |args| matches!(args.as_slice(),[a,b,..] if s.get(*a)==found && s.get(*b)==value),
    )
}

fn mapping_name<'s>(s: &Source<'s>, owner: Node<'_>) -> Option<&'s str> {
    let binding = unique(
        children(s.root())
            .into_iter()
            .filter(|&n| {
                n.kind() == "import_from_statement" && s.is(n, "module_name", "collections.abc")
            })
            .flat_map(children)
            .filter(|&member| {
                s.get(member.child_by_field_name("name").unwrap_or(member)) == "Mapping"
            }),
    )?;
    let name = s.get(binding.child_by_field_name("alias").unwrap_or(binding));
    let usage = nodes(owner, "identifier").find(|&id| s.get(id) == name)?;
    imported(s, usage, "collections.abc", "Mapping").then_some(name)
}

pub(super) fn recover(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    stmt: Node<'_>,
) -> Option<(Rewrite, Dependency)> {
    let (local, call) = plain_assignment(stmt)?;
    let [data, index] = arguments(call)?[..] else {
        return None;
    };
    let attempt = stmt.parent()?.parent()?;
    if attempt.kind() != "try_statement"
        || data.kind() != "identifier"
        || index.kind() != "identifier"
    {
        return None;
    }
    let [block, error, success] = suite(attempt)[..] else {
        return None;
    };
    if suite(block) != [stmt] || error.kind() != "except_clause" || success.kind() != "else_clause"
    {
        return None;
    }
    let [reject] = suite(error.named_child(1)?)[..] else {
        return None;
    };
    let (result, mismatch) = plain_assignment(reject)?;
    let [compare] = suite(success.child_by_field_name("body")?)[..] else {
        return None;
    };
    let (matched, expr) = plain_assignment(compare)?;
    let cycle = attempt.parent()?.parent()?;
    if cycle.kind() != "for_statement"
        || mismatch.kind() != "false"
        || s.get(matched) != s.get(result)
    {
        return None;
    }
    let [key, val] = children(cycle.child_by_field_name("left")?)[..] else {
        return None;
    };
    let [first, stop] = suite(cycle.child_by_field_name("body")?)[..] else {
        return None;
    };
    let flag = s.get(result);
    if first != attempt
        || s.get(key) != s.get(index)
        || !compared(s, expr, s.get(local), s.get(val))
        || !s.is(stop, "condition", &format!("not {flag}"))
        || stop.child_by_field_name("alternative").is_some()
        || !matches!(suite(stop.child_by_field_name("consequence")?).as_slice(),[n] if n.kind()=="break_statement")
    {
        return None;
    }
    let owner = enclosing(cycle, "function_definition")?;
    let input = s.get(data);
    let stream = cycle.child_by_field_name("right")?;
    let expected = s.get(one_arg(stream)?);
    argument(s, owner, input)?;
    argument(s, owner, expected)?;
    let names = [input, expected, s.get(key), s.get(val), flag, s.get(local)];
    if names
        .iter()
        .enumerate()
        .any(|(i, n)| names[..i].contains(n))
        || !stable(s, owner.child_by_field_name("body")?, input)
        || !edits::builtin_at(s, "isinstance", stmt)
    {
        return None;
    }
    let mapping = mapping_name(s, owner)?;
    let lib = Library::resolve(ctx, path, s, call.child_by_field_name("function")?)?;
    let iter = stream.child_by_field_name("function")?;
    if !imported(s, iter, &lib.module, s.get(iter)) {
        return None;
    }
    let def = declared(&lib.source, &lib.symbol)?;
    let mut facts = lookup(&lib.source, def)?;
    let (_, _, keys) = pairs::mapping(&lib.source, declared(&lib.source, s.get(iter))?)?;
    facts.push(("original mapping keys", keys));
    simple(s, stmt)?;
    let pad = s.indent(stmt).ok()?;
    let indent = unit(s, stmt)?;
    let nl = newline(s);
    let key = s.get(key);
    let guard = format!(
        "if isinstance({input}, {mapping}) and {key} not in {input}:{nl}\
        {pad}{indent}{flag} = False{nl}{pad}{indent}break{nl}{nl}{pad}"
    );
    let rule = Rewrite {
        line: line(stmt),
        rule: "literal_mapping_keys",
        value: key.into(),
        supports: vec![
            ("mismatch result", line(reject)),
            ("pair comparison", line(compare)),
            ("stop on difference", line(stop)),
        ],
        edits: vec![Edit::insert(stmt.start_byte(), guard)],
    };
    Some((rule, lib.support(def, facts)))
}
