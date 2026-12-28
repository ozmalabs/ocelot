//! Follow a named value through a unique return call into a plain data
//! object. A diagnostic tuple must be read inside each relevant handler.
use super::*;
use std::collections::BTreeSet;

fn has_value(s: &Source<'_>, func: Node<'_>, returned: Node<'_>, name: &str) -> Result<bool> {
    let body = field(func, "body")?;
    let params = field(func, "parameters")?;
    let definitions = nodes(func, "identifier")
        .filter(|&id| s.get(id) == name && python_declaration(id))
        .collect::<Vec<_>>();
    let [id] = definitions.as_slice() else {
        return Ok(false);
    };
    if nodes(func, "delete_statement").any(|d| has(s, d, name)) {
        return Ok(false);
    }
    let Some(binding) = id.parent() else {
        return Ok(false);
    };
    if binding == params
        || (binding.parent() == Some(params) && binding.child_by_field_name("name") == Some(*id))
    {
        return Ok(true);
    }
    Ok(binding.kind() == "assignment"
        && binding.child_by_field_name("right").is_some()
        && binding.end_byte() < returned.start_byte()
        && binding.parent().and_then(|p| p.parent()) == Some(body))
}

fn capture(
    plan: &mut Build<'_>,
    func: Node<'_>,
    returned: Node<'_>,
    arguments: Node<'_>,
) -> Result<()> {
    let s = plan.src;
    let name = &plan.proof.name;
    if name != "exc_info"
        || has(s, func, name)
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return Err("requested field needs a definite local value".into());
    }
    let sys = one(
        nodes(s.root(), "identifier").filter(|&n| s.get(n) == "sys" && python_declaration(n)),
        "sys binding",
    )?;
    if !enclosing(sys, "import_statement")
        .is_some_and(|n| n.parent() == Some(s.root()) && s.get(n) == "import sys")
    {
        return Err("expected an unshadowed import sys".into());
    }
    let body = field(func, "body")?;
    let protected = one(nodes(body, "try_statement"), "exception producer")?;
    let anchor = match protected
        .parent()
        .and_then(|b| b.parent())
        .filter(|p| p.kind() == "with_statement")
    {
        Some(context) => context,
        None => protected,
    };
    if anchor.parent() != Some(body) || returned.start_byte() < anchor.end_byte() {
        return Err("expected the result after a protected call".into());
    }
    let mut names: BTreeSet<_> = children(arguments)
        .into_iter()
        .filter_map(|arg| arg.child_by_field_name("value"))
        .filter(|n| n.kind() == "identifier")
        .map(|n| s.get(n))
        .collect();
    let mut handlers = vec![];
    for clause in children(protected)
        .into_iter()
        .filter(|n| n.kind() == "except_clause")
    {
        let (_, alias, block) = exceptions::header(s, clause)?;
        let caught = alias.ok_or("handler needs an exception binding")?;
        names.retain(|&local| {
            nodes(block, "assignment").any(|n| s.is(n, "left", local) && s.is(n, "right", caught))
        });
        let last = statements(block).pop().ok_or("missing exception handler")?;
        if matches!(
            last.kind(),
            "return_statement" | "raise_statement" | "break_statement" | "continue_statement"
        ) {
            return Err("handler exits before the return call".into());
        }
        handlers.push(last);
    }
    if !(1..=8).contains(&handlers.len()) || names.len() != 1 {
        return Err(
            "expected a shared exception value across handlers and the returned object".into(),
        );
    }
    let nl = plan.nl;
    plan.insert(
        anchor,
        "empty diagnostic",
        anchor.start_byte(),
        format!("exc_info = None{nl}{}", s.indent(anchor)?),
    )?;
    for last in handlers {
        s.line(last)?;
        plan.insert(
            last,
            "capture diagnostic",
            last.end_byte(),
            format!("{nl}{}exc_info = sys.exc_info()", s.indent(last)?),
        )?;
    }
    Ok(())
}

pub(super) fn forward<'n>(plan: &mut Build<'n>, class: Node<'n>) -> Result<Node<'n>> {
    let s = plan.src;
    let name = plan.proof.name.clone();
    let kind = s.get(field(class, "name")?);
    if class.parent() != Some(s.root())
        || class
            .child_by_field_name("superclasses")
            .is_some_and(|n| s.get(n) != "(object)")
        || [
            "__slots__",
            "__setattr__",
            "__getattr__",
            "__getattribute__",
            &name,
        ]
        .iter()
        .any(|id| has(s, class, id))
        || nodes(s.root(), "identifier")
            .any(|n| s.get(n) == kind && python_declaration(n) && n.parent() != Some(class))
    {
        return Err("expected a unique plain class with an unused field".into());
    }
    let init = one(
        nodes(class, "function_definition").filter(|&f| s.is(f, "name", "__init__")),
        "constructor",
    )?;
    plain(s, init)?;
    let params = field(init, "parameters")?;
    let positional = children(params);
    if init.parent() != class.child_by_field_name("body")
        || positional.first().is_none_or(|&p| s.get(p) != "self")
        || positional.iter().any(|n| n.kind() != "identifier")
    {
        return Err("expected an instance constructor with named positional parameters".into());
    }
    let mut fields = BTreeSet::new();
    let body = statements(field(init, "body")?);
    for &stmt in &body {
        let item = stmt.named_child(0).ok_or("expected a field assignment")?;
        if item.kind() == "string" && Some(&stmt) == body.first() {
            continue;
        }
        let left = field(item, "left")?;
        let right = field(item, "right")?;
        if item.kind() != "assignment"
            || !s.is(left, "object", "self")
            || !s.is(left, "attribute", s.get(right))
            || !positional
                .iter()
                .skip(1)
                .any(|&id| s.get(id) == s.get(right))
            || !fields.insert(s.get(right))
        {
            return Err("constructor must simply store its inputs".into());
        }
    }
    if fields.is_empty() || fields.len() + 1 != positional.len() {
        return Err("unmapped constructor argument".into());
    }
    let call = one(
        nodes(s.root(), "call").filter(|&n| s.is(n, "function", kind)),
        "call to the result constructor",
    )?;
    let returned = call
        .parent()
        .filter(|n| n.kind() == "return_statement")
        .ok_or("expected a direct return")?;
    let producer = enclosing(call, "function_definition").ok_or("missing result producer")?;
    plain(s, producer)?;
    if returned.parent() != producer.child_by_field_name("body")
        || nodes(producer, "return_statement").count() != 1
    {
        return Err("expected a single direct result path".into());
    }
    let arguments = field(call, "arguments")?;
    let passed = children(arguments);
    for arg in &passed {
        if arg.kind() != "keyword_argument" || !fields.remove(s.get(field(*arg, "name")?)) {
            return Err("result call must use the constructor's keywords".into());
        }
    }
    if !fields.is_empty() {
        return Err("result call omits an existing field".into());
    }
    let last = *body.last().ok_or("missing stored field")?;
    s.line(last)?;
    let nl = plan.nl;
    plan.parameter(init, "None")?;
    plan.insert(
        last,
        "store field",
        last.end_byte(),
        format!("{nl}{}self.{name} = {name}", s.indent(last)?),
    )?;
    if name == "exc_info" || !has_value(s, producer, returned, &name)? {
        capture(plan, producer, returned, arguments)?;
    }
    let keyword = *passed.last().ok_or("missing result keyword")?;
    let gap = match s.indent(keyword) {
        Ok(indent) => format!("{nl}{indent}"),
        Err(_) => " ".into(),
    };
    plan.insert(
        keyword,
        "forward field",
        keyword.end_byte(),
        format!(",{gap}{name}={name}"),
    )?;
    Ok(returned)
}
