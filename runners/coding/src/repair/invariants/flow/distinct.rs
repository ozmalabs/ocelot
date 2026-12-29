//! Complete a sequence result with an existing comparator-aware helper.
//! A same-module caller must demonstrate the convention. No replacement
//! of the shared producer or set conversion is involved.
use super::*;

fn named<'n>(s: &Source<'_>, call: Node<'n>) -> Option<Node<'n>> {
    let args = children(call.child_by_field_name("arguments")?);
    let k = unique(args.into_iter().filter(|n| n.kind() == "keyword_argument"))?;
    let value = k.child_by_field_name("value")?;
    (value.kind() == "identifier" && s.is(k, "name", s.get(value))).then_some(value)
}

fn distinct(name: &str) -> bool {
    name.split('_').any(|v| {
        matches!(
            v,
            "uniq" | "unique" | "dedup" | "distinct" | "deduplicate" | "iterunique"
        )
    })
}

fn compatible(s: &Source<'_>, f: Node<'_>, key: &str) -> Option<()> {
    let [first, second] = children(f.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    let input = match first.kind() {
        "identifier" => s.get(first),
        "typed_parameter" => s.get(first.named_child(0)?),
        _ => return None,
    };
    if !s.is(second, "name", key) || !s.is(second, "value", "None") || !plain_scope(s, f) {
        return None;
    }
    let tail = unique(nodes(f, "return_statement"))?;
    let mut result = tail.named_child(0)?;
    if s.is(result, "function", "list") && edits::builtin_at(s, "list", result) {
        result = one_arg(result)?;
    }
    let op = result.child_by_field_name("function")?;
    let [data, _] = children(result.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    (op.kind() == "identifier"
        && distinct(s.get(op))
        && s.get(data) == input
        && s.get(named(s, result)?) == key
        && s.check_reachable(tail).is_ok())
    .then_some(())
}

fn existing<'n>(s: &Source<'_>, f: Node<'n>, outer: Node<'n>, selector: &str) -> Option<usize> {
    let name = s.get(f.child_by_field_name("name")?);
    if !distinct(name) || f == outer || !stable(s, outer, name) || !s.get(f).starts_with("def ") {
        return None;
    }
    compatible(s, f, selector)?;
    if nodes(s.root(), "identifier")
        .any(|n| s.get(n) == name && python_declaration(n) && n.parent() != Some(f))
    {
        return None;
    }
    nodes(s.root(), "call")
        .find(|&call| {
            let prior = enclosing(call, "function_definition");
            s.is(call, "function", name)
                && prior.is_some_and(|p| p != f && p != outer && p.parent() == Some(s.root()))
                && call
                    .parent()
                    .is_some_and(|p| p.kind() == "return_statement")
                && named(s, call).is_some_and(|v| s.get(v) == selector)
                && s.check_reachable(call).is_ok()
        })
        .map(line)
}

pub(super) fn result(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let data = stmt.named_child(0)?;
    if data.kind() != "identifier" {
        return None;
    }
    let cycle = stmt.prev_named_sibling()?;
    let outer = enclosing(stmt, "function_definition")?;
    if cycle.kind() != "for_statement"
        || stmt.parent() != outer.child_by_field_name("body")
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return None;
    }
    let input = argument(s, outer, s.get(data))?;
    let block = cycle.child_by_field_name("body")?;
    let first = block.named_child(0)?;
    let (target, wrap) = plain_assignment(first)?;
    let call = one_arg(wrap)?;
    let compare = named(s, call)?;
    let selector = s.get(compare);
    let args = children(call.child_by_field_name("arguments")?);
    if s.get(target) != s.get(data)
        || !s.is(wrap, "function", "list")
        || !edits::builtin_at(s, "list", wrap)
        || s.get(*args.first()?) != s.get(data)
        || !stable(s, cycle, selector)
        || !plain_scope(s, outer)
        || !matches!(
            selector,
            "comparator" | "comparison" | "equals" | "equal" | "equivalent" | "same" | "cmp"
        )
    {
        return None;
    }
    let body = outer.child_by_field_name("body")?;
    let from = if stable(s, body, selector) {
        argument(s, outer, selector)?
    } else {
        let n = unique(
            nodes(body, "identifier").filter(|&n| s.get(n) == selector && python_declaration(n)),
        )?;
        let bind = enclosing(n, "assignment")?;
        if bind.end_byte() > cycle.start_byte() || bind.parent()?.parent() != Some(body) {
            return None;
        }
        n
    };
    let [head, stop] = suite(block)[..] else {
        return None;
    };
    if head != first
        || !s.is(stop, "condition", &format!("not {}", s.get(data)))
        || stop.child_by_field_name("alternative").is_some()
        || !matches!(suite(stop.child_by_field_name("consequence")?).as_slice(),[v] if v.kind()=="break_statement")
    {
        return None;
    }
    let mut helpers = children(s.root())
        .into_iter()
        .filter(|n| n.kind() == "function_definition")
        .filter_map(|f| existing(s, f, outer, selector).map(|call| (f, call)));
    let (helper, example) = helpers.next()?;
    if helpers.next().is_some() {
        return None;
    }
    let name = s.get(helper.child_by_field_name("name")?);
    let items = s.get(data);
    Some(Rewrite {
        line: line(stmt),
        rule: "distinct_by_comparison",
        value: name.into(),
        supports: vec![
            ("sequence argument", line(input)),
            ("comparison argument", line(from)),
            ("consumed comparison", line(first)),
            ("distinct operation", line(helper)),
            ("related caller", example),
        ],
        edits: vec![Edit::replace(
            data,
            format!("{name}({items}, {selector}) if {selector} is not None else {items}"),
        )],
    })
}
