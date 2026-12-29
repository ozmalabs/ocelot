//! Replace an under-supplied callback with the result field of an
//! existing, arity-aware iterator. The caller still owns its no-callback
//! path and the producer keeps each of its other consumers.
use super::*;

mod annotation;

fn initializer<'s>(s: &Source<'s>, call: Node<'_>, input: &str) -> Option<(&'s str, &'s str)> {
    let attr = call.child_by_field_name("function")?;
    let object = s.get(attr.child_by_field_name("object")?);
    if attr.kind() != "attribute" || s.get(one_arg(call)?) != input {
        return None;
    }
    Some((
        module_alias(s, object)?,
        s.get(attr.child_by_field_name("attribute")?),
    ))
}

fn emitted(s: &Source<'_>, cycle: Node<'_>, obj: &str, cb: &str, count: &str) -> Option<Facts> {
    let [key, item] = children(cycle.child_by_field_name("left")?)[..] else {
        return None;
    };
    let [expr] = suite(cycle.child_by_field_name("body")?)[..] else {
        return None;
    };
    let event = expr.named_child(0)?;
    if expr.kind() != "expression_statement"
        || event.kind() != "yield"
        || cycle.child_by_field_name("alternative").is_some()
    {
        return None;
    }
    let values = event.named_child(0)?;
    let [call, a, b, c] = children(values)[..] else {
        return None;
    };
    let projection = [s.get(item), s.get(key), obj];
    if values.kind() != "expression_list"
        || item.kind() != "identifier"
        || key.kind() != "identifier"
        || projection[0] == projection[1]
        || projection[..2].iter().any(|v| [cb, obj, count].contains(v))
        || [s.get(a), s.get(b), s.get(c)] != projection
    {
        return None;
    }
    let [first, v, k, parent, n] = arguments(call)?[..] else {
        return None;
    };
    let name = call.child_by_field_name("function")?;
    if name.kind() != "identifier"
        || s.get(first) != cb
        || [s.get(v), s.get(k), s.get(parent)] != projection
        || n.kind() != "keyword_argument"
        || !s.is(n, "value", count)
    {
        return None;
    }
    let key = s.get(n.child_by_field_name("name")?);
    let forwarded = dispatch::prefix(s, s.get(name), key)?;
    Some(vec![
        ("callback result in first field", line(event)),
        ("argument forwarding", forwarded),
    ])
}

fn protocol(lib: &Library<'_>, factory: (&str, &str)) -> Option<Dependency> {
    let s = &lib.source;
    let f = declared(s, &lib.symbol)?;
    let names = params(s, f)?;
    let [obj, callback, rest @ ..] = names.as_slice() else {
        return None;
    };
    let statements = body(f)?;
    let [guard, bind, remaining @ .., cycle] = statements.as_slice() else {
        return None;
    };
    let (stream, source) = plain_assignment(*bind)?;
    let helper = source.child_by_field_name("function")?;
    if helper.kind() != "identifier"
        || s.get(one_arg(source)?) != obj
        || cycle.kind() != "for_statement"
        || !s.is(*cycle, "right", s.get(stream))
        || guard.kind() != "if_statement"
        || !s.is(*guard, "condition", &format!("{callback} is None"))
    {
        return None;
    }
    match (rest, remaining) {
        ([], []) => {}
        ([reverse], [branch])
            if branch.kind() == "if_statement"
                && s.is(*branch, "condition", reverse)
                && branch.child_by_field_name("alternative").is_none()
                && s.is(
                    f.child_by_field_name("parameters")?.named_child(2)?,
                    "value",
                    "False",
                ) => {}
        _ => return None,
    }
    let alt = guard.child_by_field_name("alternative")?;
    if alt.kind() != "else_clause" {
        return None;
    }
    let [init, arity] = suite(alt.child_by_field_name("body")?)[..] else {
        return None;
    };
    let (cb, create) = plain_assignment(init)?;
    let (count, measure) = plain_assignment(arity)?;
    let [target, maximum] = arguments(measure)?[..] else {
        return None;
    };
    if initializer(s, create, callback)? != factory
        || s.get(target) != s.get(cb)
        || maximum.kind() != "keyword_argument"
        || !s.is(maximum, "value", "3")
    {
        return None;
    }
    let calculator = declared(s, s.get(measure.child_by_field_name("function")?))?;
    let [_, bound] = children(calculator.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    if !s.is(maximum, "name", &parameter(s, bound)?) {
        return None;
    }
    let locals = [s.get(cb), s.get(count), s.get(stream)];
    if locals
        .iter()
        .enumerate()
        .any(|(i, x)| locals[..i].contains(x) || names.iter().any(|v| v == x))
    {
        return None;
    }
    let mut facts = pairs::source(s, declared(s, s.get(helper))?)?;
    facts.extend([
        ("same callback factory", line(init)),
        ("arity bounded by three", line(arity)),
    ]);
    facts.extend(emitted(s, *cycle, obj, s.get(cb), s.get(count))?);
    Some(lib.support(f, facts))
}

/// A peer that consumes the first field demonstrates the public calling
/// convention. Multiple clients of one import are fine. Competing valid
/// helpers are ambiguous.
fn peer<'s>(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'s>,
    owner: Node<'_>,
    factory: (&str, &str),
) -> Option<(&'s str, usize, Dependency)> {
    let mut peers = std::collections::BTreeMap::new();
    for cycle in nodes(s.root(), "for_statement") {
        let Some(f) = enclosing(cycle, "function_definition") else {
            continue;
        };
        if f == owner || f.parent() != Some(s.root()) {
            continue;
        }
        let Some(target) = cycle.child_by_field_name("left") else {
            continue;
        };
        let [result, _, _, _] = children(target)[..] else {
            continue;
        };
        if result.kind() != "identifier"
            || s.get(result) == "_"
            || !nodes(cycle.child_by_field_name("body")?, "identifier")
                .any(|v| s.get(v) == s.get(result) && !python_declaration(v))
        {
            continue;
        }
        let call = cycle.child_by_field_name("right")?;
        let Some(args) = arguments(call) else {
            continue;
        };
        let [data, fun] = args[..] else { continue };
        if [data, fun]
            .iter()
            .any(|&v| v.kind() != "identifier" || argument(s, f, s.get(v)).is_none())
            || s.get(data) == s.get(fun)
            || s.check_reachable(cycle).is_err()
        {
            continue;
        }
        let op = call.child_by_field_name("function")?;
        peers.entry(s.get(op)).or_insert((op, line(cycle)));
        if peers.len() > 8 {
            return None;
        }
    }
    let mut candidates = peers.into_iter().filter_map(|(local, (op, used))| {
        let lib = Library::resolve(ctx, path, s, op)?;
        Some((local, used, protocol(&lib, factory)?))
    });
    let one = candidates.next()?;
    candidates.next().is_none().then_some(one)
}

pub(super) fn recover(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    stmt: Node<'_>,
) -> Option<(Rewrite, Dependency)> {
    let (out, projection) = plain_assignment(stmt)?;
    if projection.kind() != "list_comprehension" {
        return None;
    }
    let [call, clause] = children(projection)[..] else {
        return None;
    };
    let item = clause.child_by_field_name("left")?;
    let seq = clause.child_by_field_name("right")?;
    if clause.kind() != "for_in_clause"
        || item.kind() != "identifier"
        || seq.kind() != "identifier"
        || s.get(one_arg(call)?) != s.get(item)
        || s.get(clause).starts_with("async ")
    {
        return None;
    }
    let f = enclosing(stmt, "function_definition")?;
    let guard = enclosing(stmt, "if_statement")?;
    if guard.parent() != f.child_by_field_name("body")
        || !plain_scope(s, f)
        || f.parent() != Some(s.root())
        || nodes(guard, "comment").any(|c| c.start_byte() < stmt.end_byte())
    {
        return None;
    }
    let [init, project] = children(guard.child_by_field_name("consequence")?)[..] else {
        return None;
    };
    let (cb, create) = plain_assignment(init)?;
    let func = one_arg(create)?;
    let input = s.get(seq);
    let callback = s.get(func);
    let names = [s.get(cb), input, callback, s.get(item), s.get(out)];
    if stmt != project
        || func.kind() != "identifier"
        || !s.is(call, "function", s.get(cb))
        || names
            .iter()
            .enumerate()
            .any(|(i, n)| names[..i].contains(n) || *n == "result" || *n == "_")
        || !s.is(guard, "condition", &format!("{callback} is not None"))
        || nodes(f, "identifier")
            .filter(|&id| s.get(id) == s.get(cb))
            .count()
            != 2
    {
        return None;
    }
    let args = params(s, f)?;
    let scope = f.child_by_field_name("body")?;
    if !args.iter().any(|n| n == input)
        || !args.iter().any(|n| n == callback)
        || args.iter().any(|n| n == s.get(cb))
        || ![input, callback].iter().all(|x| stable(s, scope, x))
    {
        return None;
    }
    simple(s, init)?;
    simple(s, stmt)?;
    let factory = initializer(s, create, callback)?;
    let (local, example, dep) = peer(ctx, path, s, f, factory)?;
    let mut edits = vec![
        Edit {
            range: s.line(init).ok()?,
            value: String::new(),
        },
        Edit::replace(
            projection,
            format!("[result for result, _, _, _ in {local}({input}, {callback})]"),
        ),
    ];
    let mut supports = vec![
        ("callback normalization", line(init)),
        ("related iterator consumer", example),
    ];
    if let Some((edit, signature)) = annotation::widen(s, f, input, callback, example)? {
        edits.push(edit);
        supports.push(("callback signatures", signature));
    }
    Some((
        Rewrite {
            line: line(stmt),
            rule: "project_callback_arguments",
            value: local.into(),
            supports,
            edits,
        },
        dep,
    ))
}
