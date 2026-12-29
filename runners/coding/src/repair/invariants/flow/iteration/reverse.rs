//! Reverse pairs before delegating to a fold which consumes the key.
//! Reversing plain values before the helper numbers them loses the key.
use super::*;

fn index_use(
    s: &Source<'_>,
    cycle: Node<'_>,
    callback: &str,
    lib: &Library<'_>,
    facts: &mut Facts,
) -> Option<usize> {
    let [key, value] = children(cycle.child_by_field_name("left")?)[..] else {
        return None;
    };
    let [stmt] = suite(cycle.child_by_field_name("body")?)[..] else {
        return None;
    };
    let (acc, call) = plain_assignment(stmt)?;
    let function = call.child_by_field_name("function")?;
    let operands = arguments(call)?;
    let args = match operands.as_slice() {
        args if s.get(function) == callback => args,
        [cb, _, _, _, kw]
            if s.get(*cb) == callback
                && function.kind() == "identifier"
                && kw.kind() == "keyword_argument" =>
        {
            let name = s.get(function);
            if !imported(s, function, &lib.module, name) {
                return None;
            }
            let key = s.get(kw.child_by_field_name("name")?);
            facts.push((
                "argument forwarding",
                dispatch::prefix(&lib.source, name, key)?,
            ));
            &operands[1..4]
        }
        _ => return None,
    };
    let [a, b, c] = args else { return None };
    (key.kind() == "identifier"
        && value.kind() == "identifier"
        && s.get(key) != s.get(value)
        && s.get(*a) == s.get(acc)
        && s.get(*b) == s.get(value)
        && s.get(*c) == s.get(key)
        && ![s.get(value), s.get(key), callback].contains(&s.get(acc)))
    .then(|| line(stmt))
}

fn consumer<'a>(
    ctx: &'a Context<'_>,
    path: &str,
    s: &'a Source<'_>,
    f: Node<'_>,
) -> Option<(&'a str, Facts, Dependency)> {
    let names = params(s, f)?;
    let [input, callback, ..] = names.as_slice() else {
        return None;
    };
    let statements = body(f)?;
    let [first, .., cycle, last] = statements.as_slice() else {
        return None;
    };
    let (local, wrap) = plain_assignment(*first)?;
    if cycle.kind() != "for_statement"
        || last.kind() != "return_statement"
        || !s.is(*cycle, "right", s.get(local))
        || !stable(s, f.child_by_field_name("body")?, input)
        || !statements[1..].iter().all(|&n| stable(s, n, s.get(local)))
        || !s.is(wrap, "function", "iter")
        || !edits::builtin_at(s, "iter", wrap)
    {
        return None;
    }
    let call = one_arg(wrap)?;
    let helper = call.child_by_field_name("function")?;
    if s.get(one_arg(call)?) != input {
        return None;
    }
    let lib = Library::resolve(ctx, path, s, helper)?;
    let def = declared(&lib.source, &lib.symbol)?;
    let mut facts = pairs::source(&lib.source, def)?;
    let used = index_use(s, *cycle, callback, &lib, &mut facts)?;
    Some((
        s.get(helper),
        vec![("pair consumption", line(*first)), ("index argument", used)],
        lib.support(def, facts),
    ))
}

pub(super) fn recover(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    branch: Node<'_>,
) -> Option<(Rewrite, Dependency)> {
    let caller = enclosing(branch, "function_definition")?;
    let [test, tail] = body(caller)?[..] else {
        return None;
    };
    if test != branch
        || tail.kind() != "return_statement"
        || !plain_scope(s, caller)
        || nodes(test, "comment").next().is_some()
        || s.get(test).contains(';')
    {
        return None;
    }
    let names = params(s, caller)?;
    let [input, _, ..] = names.as_slice() else {
        return None;
    };
    pairs::instance(s, branch, input, "Mapping")?;
    let [map] = suite(branch.child_by_field_name("consequence")?)[..] else {
        return None;
    };
    let alt = branch.child_by_field_name("alternative")?;
    if alt.kind() != "else_clause" {
        return None;
    }
    let [seq] = suite(alt.child_by_field_name("body")?)[..] else {
        return None;
    };
    let (m, old) = plain_assignment(map)?;
    let (v, slice) = plain_assignment(seq)?;
    if s.get(m) != input
        || s.get(v) != input
        || s.get(old) != format!("dict(reversed(list({input}.items())))")
        || s.get(slice) != format!("list({input})[::-1]")
        || !["dict", "reversed", "list"]
            .iter()
            .all(|k| edits::builtin_at(s, k, branch))
    {
        return None;
    }
    s.line(test).ok()?;
    simple(s, map)?;
    simple(s, seq)?;
    let delegate = tail.named_child(0)?;
    let callee = delegate.child_by_field_name("function")?;
    if callee.kind() != "identifier"
        || !stable(s, caller, s.get(callee))
        || !arguments(delegate)?
            .iter()
            .map(|&v| s.get(v))
            .eq(names.iter().map(String::as_str))
    {
        return None;
    }
    let consumer_fn = declared(s, s.get(callee))?;
    if params(s, consumer_fn)?.len() != names.len() {
        return None;
    }
    let (local, mut supports, dependency) = consumer(ctx, path, s, consumer_fn)?;
    supports.extend([
        ("reversed mapping", line(map)),
        ("reversed values", line(seq)),
        ("delegate call", line(tail)),
    ]);
    let rule = Rewrite {
        line: line(test),
        rule: "preserve_iteration_keys",
        value: input.clone(),
        supports,
        edits: vec![Edit::replace(
            test,
            format!("{input} = dict(reversed(list({local}({input}))))"),
        )],
    };
    Some((rule, dependency))
}
