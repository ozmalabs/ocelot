//! Reuse a rejection decorator at the same relative position as two
//! earlier siblings. The function body gives the observed execution site,
//! distinct from the place where a new decorator will take effect.
use super::*;

fn target<'a>(s: &Source<'_>, root: Node<'a>, name: &str) -> Option<Node<'a>> {
    let f = unique(nodes(root, "function_definition").filter(|&f| s.is(f, "name", name)))?;
    if f.parent() == Some(root)
        || f.parent()?.kind() == "decorated_definition" && f.parent()?.parent() == Some(root)
    {
        Some(f)
    } else {
        None
    }
}

pub(super) fn anchor<'a>(s: &'a Source<'_>, name: &str) -> Option<Node<'a>> {
    let f = target(s, s.root(), name)?;
    children(f.child_by_field_name("body")?)
        .into_iter()
        .find(|n| {
            n.kind() != "comment"
                && !(n.kind() == "expression_statement"
                    && n.named_child(0).is_some_and(|v| v.kind() == "string"))
        })
}

fn wrapper<'a>(f: Node<'a>) -> (Node<'a>, Vec<Node<'a>>) {
    if let Some(owner) = f.parent().filter(|n| n.kind() == "decorated_definition") {
        (
            owner,
            children(owner)
                .into_iter()
                .filter(|n| n.kind() == "decorator")
                .collect(),
        )
    } else {
        (f, vec![])
    }
}

fn precedent<'a>(
    s: &'a Source<'_>,
    f: Node<'a>,
    label: &str,
) -> Option<(Node<'a>, Vec<(&'static str, usize)>)> {
    let (item, decorators) = wrapper(f);
    let params = f.child_by_field_name("parameters")?;
    let first = params.named_child(0)?;
    if first.kind() != "identifier" || !s.indent(item).ok()?.is_empty() {
        return None;
    }
    let mut found = None;
    let mut exact = false;
    let mut facts = vec![];
    for sibling in children(s.root())
        .into_iter()
        .take_while(|n| n.start_byte() < item.start_byte())
        .filter(|v| v.kind() == "decorated_definition")
    {
        let def = sibling.child_by_field_name("definition")?;
        if def.kind() != "function_definition" {
            continue;
        }
        let other = def.child_by_field_name("parameters")?;
        let (_, all) = wrapper(def);
        let [head, tail @ ..] = all.as_slice() else {
            continue;
        };
        if !other
            .named_child(0)
            .is_some_and(|n| s.get(n) == s.get(first))
            || decorators
                .iter()
                .map(|&v| s.get(v))
                .ne(tail.iter().map(|&v| s.get(v)))
        {
            continue;
        }
        let call = head.named_child(0)?;
        if call.kind() != "call"
            || !call
                .child_by_field_name("function")
                .is_some_and(|n| n.kind() == "identifier")
            || !one_arg(call).is_some_and(|arg| {
                s.get(arg) == format!("'{label}'") || s.get(arg) == format!("\"{label}\"")
            })
        {
            continue;
        }
        if found.is_some_and(|v| s.get(v) != s.get(*head)) {
            return None;
        }
        exact |= s.get(other) == s.get(params);
        found = Some(*head);
        facts.push(("same decorator position", line(*head)));
    }
    if !exact || facts.len() < 2 || facts.len() > 32 {
        return None;
    }
    Some((found?, facts))
}

fn rejection(
    s: &Source<'_>,
    f: Node<'_>,
    label: &str,
) -> Option<(String, Vec<(&'static str, usize)>)> {
    let parameter = f.child_by_field_name("parameters")?.named_child(0)?;
    let accepted = nodes(f, "string")
        .find(|n| s.get(*n) == format!("'{label}'") || s.get(*n) == format!("\"{label}\""))?;
    let inner = unique(nodes(f, "function_definition").filter(|&n| {
        n != f
            && enclosing(n, "function_definition") == Some(f)
            && nodes(n, "raise_statement").next().is_some()
    }))?;
    let thrown = unique(nodes(inner, "raise_statement"))?;
    let call = thrown.named_child(0)?;
    let callee = call.child_by_field_name("function")?;
    let kind = callee.child_by_field_name("attribute").unwrap_or(callee);
    if kind.kind() != "identifier" || !s.get(kind).starts_with(|c: char| c.is_ascii_uppercase()) {
        return None;
    }
    let mut returned = enclosing(thrown, "function_definition")?;
    let mut facts = vec![
        ("category literal", line(accepted)),
        ("conditional rejection", line(thrown)),
    ];
    // A decorator can return a local wrapper directly, or return an
    // adapter constructed from that wrapper. Follow both return sites for
    // a decorator factory that wraps the function in another closure.
    while returned != f {
        if facts.len() >= 4 {
            return None;
        }
        let owner = enclosing(returned, "function_definition")?;
        let result = unique(
            nodes(owner, "return_statement")
                .filter(|&n| enclosing(n, "function_definition") == Some(owner)),
        )?;
        let name = s.get(returned.child_by_field_name("name")?);
        let value = result.named_child(0)?;
        let direct = value.kind() == "identifier" && s.get(value) == name;
        let adapted = value.kind() == "call"
            && value.child_by_field_name("arguments").is_some_and(|args| {
                children(args)
                    .iter()
                    .any(|n| n.kind() == "identifier" && s.get(*n) == name)
            });
        if (!direct && !adapted) || result.start_byte() < returned.end_byte() {
            return None;
        }
        facts.push(("returned wrapper", line(result)));
        returned = owner;
    }
    if enclosing(thrown, "if_statement").is_none()
        || parameter.end_byte() > accepted.start_byte()
        || accepted.start_byte() > thrown.start_byte()
    {
        return None;
    }
    Some((s.get(kind).into(), facts))
}

pub(super) fn change(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    site: Node<'_>,
    priority: i32,
    label: &str,
    func: &str,
) -> Option<Change> {
    if site != anchor(s, func)? {
        return None;
    }
    let f = enclosing(site, "function_definition")?;
    let (current, tail) = wrapper(f);
    let (decorator, mut supports) = precedent(s, f, label)?;
    let callee = decorator.named_child(0)?.child_by_field_name("function")?;
    let symbol = s.get(callee);
    if tail
        .iter()
        .any(|&n| nodes(n, "identifier").any(|id| s.get(id) == symbol))
        || s.get(decorator).contains(['\n', '\r'])
        || s.get(decorator).len() > 180
    {
        return None;
    }
    let id = unique(
        nodes(s.root(), "identifier").filter(|&n| s.get(n) == symbol && python_declaration(n)),
    )?;
    let import = enclosing(id, "import_from_statement")?;
    let module = s.get(import.child_by_field_name("module_name")?);
    if !imported(s, callee, module, symbol) {
        return None;
    }
    let helper = Origin::locate(ctx, path, module, symbol)?;
    let def = helper.definition(symbol)?;
    let (exception, facts) = rejection(&helper.source, def, label)?;
    let dependencies = helper.proof(symbol, "decorator", facts)?;
    s.check_reachable(site).ok()?;
    s.check_reachable(current).ok()?;
    let start = current.start_byte();
    let replacement = format!("{}{}", s.get(decorator), newline(s));
    supports.extend([
        ("imported guard", line(import)),
        ("target declaration", line(f)),
        ("exercised body", line(site)),
    ]);
    Some(Change {
        operation: "reuse_rejection_decorator",
        path: path.into(),
        start,
        end: start,
        priority,
        line: line(site),
        replacement,
        binding: Some(Box::new(Binding::Invariant {
            dependencies,
            removed_import: None,
            related_methods: vec![],
            anchor: site.start_byte(),
            anchor_end: site.end_byte(),
            syntax: site.kind(),
            sites: vec![start],
            supports,
            value: exception,
        })),
    })
}

pub(super) fn observed(reading: &Reading, change: &Change) -> bool {
    let Some(Binding::Invariant { value, .. }) = change.binding.as_deref() else {
        return false;
    };
    reading.traces.iter().any(|t| {
        if t.path != change.path || !t.lines.contains(&change.line) {
            return false;
        }
        let Some(msg) = reading.diagnostics.get(&t.check) else {
            return false;
        };
        msg.strip_prefix("Failed: DID NOT RAISE <class '")
            .and_then(|v| v.strip_suffix("'>"))
            .and_then(|v| v.rsplit('.').next())
            .is_some_and(|name| name == value)
            || msg == &format!("AssertionError: {value} not raised")
    })
}
