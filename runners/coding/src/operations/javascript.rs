//! Thread a typed condition through a callback and render transient status
//! next to a view. Never infer denial from empty or absent data.
use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

fn function<'a>(s: &'a Source<'_>, g: &mut Evidence, name: &str) -> Result<Node<'a>> {
    g.one(
        &format!("function {name}"),
        nodes(s.root(), "function_declaration").filter(|n| s.is(*n, "name", name)),
    )
}

fn owner(n: Node<'_>) -> Option<Node<'_>> {
    std::iter::successors(n.parent(), |p| p.parent()).find(|p| {
        matches!(
            p.kind(),
            "function_declaration" | "function_expression" | "arrow_function" | "method_definition"
        )
    })
}

/// Require a simple list of the requested arity. The extra argument must
/// already agree everywhere on a second pass, including the default.
fn extend(s: &Source<'_>, list: Node<'_>, arity: usize, last: &str) -> Result<Option<Edit>> {
    let args = children(list);
    if args
        .iter()
        .any(|n| matches!(n.kind(), "spread_element" | "rest_pattern" | "comment"))
    {
        return Err("cannot safely extend this argument list".into());
    }
    if args.len() == arity + 1 && s.get(args[arity]) == last {
        return Ok(None);
    }
    if args.len() != arity {
        return Err(format!("expected {arity} arguments before {last}"));
    }
    let (pos, separator) = match args.last() {
        Some(arg) => (arg.end_byte(), ", "),
        None => (list.start_byte() + 1, ""),
    };
    Ok(Some(Edit::insert(pos, format!("{separator}{last}"))))
}

pub(super) fn forward(
    s: &Source<'_>,
    g: &mut Evidence,
    flag: &str,
    sender: &str,
    callback: &str,
    code: &str,
    caller: &str,
) -> Result<Vec<Edit>> {
    for name in [flag, sender, callback, caller] {
        identifier(name)?;
    }
    if code.len() != 3 || !matches!(code.parse::<u16>(), Ok(100..=599)) {
        return Err("expected a three-digit HTTP status".into());
    }
    let relay = function(s, g, sender)?;
    let handler = function(s, g, caller)?;
    let parent = owner(relay).ok_or("expected a callback argument in an enclosing function")?;
    if relay.parent() != handler.parent() || owner(handler) != Some(parent) {
        return Err("the sender and caller must share a scope".into());
    }
    g.one(
        &format!("outer callback parameter {callback}"),
        children(field(parent, "parameters")?)
            .into_iter()
            .filter(|n| s.get(*n) == callback),
    )?;
    let call = g.one(
        &format!("call to {callback} in {sender}"),
        nodes(relay, "call_expression")
            .filter(|n| owner(*n) == Some(relay) && s.is(*n, "function", callback)),
    )?;
    let caught = g.one(
        &format!("call to {sender} in a catch block of {caller}"),
        nodes(handler, "call_expression").filter(|n| {
            owner(*n) == Some(handler)
                && s.is(*n, "function", sender)
                && enclosing(*n, "catch_clause").is_some()
        }),
    )?;
    let catch = enclosing(caught, "catch_clause").ok_or("expected catch")?;
    if owner(catch) != Some(handler) {
        return Err("catch belongs to another scope".into());
    }
    let error = field(catch, "parameter")?;
    identifier(s.get(error))?;
    let condition = format!("{}.status === {code}", s.get(error));
    let params = field(relay, "parameters")?;
    let args = field(call, "arguments")?;
    let edits = [
        extend(s, params, 0, &format!("{flag} = false"))?,
        extend(s, args, 1, flag)?,
        extend(s, field(caught, "arguments")?, 0, &condition)?,
    ];
    if edits.iter().any(Option::is_some) {
        if edits.iter().any(Option::is_none) || nodes(relay, "identifier").any(|n| s.get(n) == flag)
        {
            return Err("partially forwarded or conflicting flag".into());
        }
        if nodes(parent, "call_expression").any(|n| {
            s.is(n, "function", sender)
                && n != caught
                && n.child_by_field_name("arguments")
                    .is_some_and(|a| a.named_child_count() != 0)
        }) {
            return Err("another caller already passes arguments to the sender".into());
        }
    }
    Ok(edits.into_iter().flatten().collect())
}

pub(super) struct Notice<'a> {
    pub message: &'a str,
    pub class: &'a str,
    pub name: &'a str,
    pub element: &'a str,
    pub flag: &'a str,
    pub callback: &'a str,
}

impl Notice<'_> {
    pub fn plan(&self, s: &Source<'_>, g: &mut Evidence) -> Result<Vec<Edit>> {
        let Self {
            message,
            class,
            name,
            element,
            flag,
            callback,
        } = *self;
        for id in [name, element, flag, callback] {
            identifier(id)?;
        }
        if name == flag
            || [element, callback].contains(&name)
            || [element, callback].contains(&flag)
        {
            return Err("expected distinct bindings for the status and its flag".into());
        }
        let definition = g.one(
            &format!("arrow callback {callback}"),
            nodes(s.root(), "variable_declarator").filter(|n| {
                s.is(*n, "name", callback)
                    && n.child_by_field_name("value")
                        .is_some_and(|v| v.kind() == "arrow_function")
            }),
        )?;
        let render = field(definition, "value")?;
        let scope = enclosing(definition, "statement_block").ok_or("expected a local view")?;
        let view = g.one(
            &format!("element {element} next to {callback}"),
            nodes(scope, "variable_declarator").filter(|n| {
                s.is(*n, "name", element)
                    && enclosing(*n, "statement_block") == Some(scope)
                    && n.end_byte() < definition.start_byte()
            }),
        )?;
        let factory = field(field(view, "value")?, "function")?;
        let make = identifier(s.get(factory))?;
        let visibility = g.one(
            &format!("visibility assignment for {element}"),
            nodes(render, "assignment_expression").filter(|n| {
                s.is(*n, "left", &format!("{element}.hidden")) && owner(*n) == Some(render)
            }),
        )?;
        let assignment = visibility.parent().ok_or("missing visibility statement")?;
        if assignment.kind() != "expression_statement"
            || assignment.parent() != Some(field(render, "body")?)
        {
            return Err("visibility must be set on every redraw".into());
        }
        let append = g.one(
            &format!("append of {element}"),
            nodes(scope, "call_expression").filter(|n| {
                let Some(method) = n.child_by_field_name("function") else {
                    return false;
                };
                let Some(args) = n.child_by_field_name("arguments") else {
                    return false;
                };
                s.is(method, "property", "append")
                    && enclosing(*n, "statement_block") == Some(scope)
                    && args.named_child(0).is_some_and(|a| s.get(a) == element)
                    && n.start_byte() > definition.end_byte()
            }),
        )?;
        let declaration = view.parent().ok_or("missing element declaration")?;
        let mut anchor = declaration;
        while let Some(next) = anchor.next_named_sibling() {
            if next.kind() != "expression_statement"
                || !s.get(next).starts_with(&format!("{element}.setAttribute("))
            {
                break;
            }
            anchor = next;
        }
        let indent = s.indent(anchor)?;
        let arm = s.indent(assignment)?;
        let init=format!("\n{indent}const {name} = {make}(\"div\");\n{indent}{name}.setAttribute(\"role\", \"status\");");
        let class = serde_json::to_string(class).map_err(|e| e.to_string())?;
        let message = serde_json::to_string(message).map_err(|e| e.to_string())?;
        let update=format!("\n{arm}{name}.className = {flag} ? {class} : \"\";\n{arm}{name}.textContent = {flag} ? {message} : \"\";");
        let parameter = extend(
            s,
            field(render, "parameters")?,
            1,
            &format!("{flag} = false"),
        )?;
        let sibling = extend(s, field(append, "arguments")?, 1, name)?;
        let mut edits = vec![];
        if !s.text[anchor.end_byte()..].starts_with(&init) {
            edits.push(Edit::insert(anchor.end_byte(), init));
        }
        if !s.text[assignment.end_byte()..].starts_with(&update) {
            edits.push(Edit::insert(assignment.end_byte(), update));
        }
        edits.extend(parameter);
        edits.extend(sibling);
        if !edits.is_empty() {
            if edits.len() != 4
                || nodes(scope, "identifier").any(|n| s.get(n) == name)
                || nodes(render, "identifier").any(|n| s.get(n) == flag)
            {
                return Err("partial announcement or occupied status name".into());
            }
            s.line(assignment)?;
            s.line(anchor)?;
        }
        Ok(edits)
    }
}
