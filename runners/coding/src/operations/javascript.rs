//! Thread a typed condition through a callback and render transient status
//! next to a view. Never infer denial from empty or absent data.
use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

pub(super) mod click;
pub(super) mod gesture;
pub(super) mod repair;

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
            "function_declaration"
                | "function_expression"
                | "arrow_function"
                | "method_definition"
                | "generator_function"
                | "generator_function_declaration"
        )
    })
}

/// Follow the target part of a binding pattern. Property access and the
/// right hand side of a default read the name without rebinding it.
fn binds_or_writes(mut node: Node<'_>) -> bool {
    while let Some(parent) = node.parent() {
        let target = |key| parent.child_by_field_name(key) == Some(node);
        match parent.kind() {
            "formal_parameters" | "update_expression" => return true,
            "class"
            | "class_declaration"
            | "function_declaration"
            | "function_expression"
            | "generator_function"
            | "generator_function_declaration"
            | "variable_declarator" => {
                return target("name");
            }
            "arrow_function" | "catch_clause" => return target("parameter"),
            "assignment_expression" | "augmented_assignment_expression" | "for_in_statement" => {
                return target("left");
            }
            "array_pattern" | "object_pattern" | "rest_pattern" | "parenthesized_expression" => {}
            "pair_pattern" if target("value") => {}
            "assignment_pattern" | "object_assignment_pattern" if target("left") => {}
            _ => return false,
        }
        node = parent;
    }
    false
}

/// Conservatively require one stable binding in the scope carrying the
/// flag. A matching callee spelling alone can select a different function.
fn stable(s: &Source<'_>, scope: Node<'_>, declaration: Node<'_>) -> Result<()> {
    let name = s.get(declaration);
    if nodes(scope, "identifier")
        .chain(nodes(scope, "shorthand_property_identifier_pattern"))
        .any(|id| id != declaration && s.get(id) == name && binds_or_writes(id))
    {
        return Err(format!("shadowed or reassigned JavaScript binding {name}"));
    }
    Ok(())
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

/// An expression-bodied wrapper may relay a single argument unchanged.
/// Extend that path only when both the formal and actual can be traced.
fn receiver<'a>(s: &Source<'_>, input: Node<'a>, flag: &str) -> Result<(Node<'a>, Vec<Edit>)> {
    if input.kind() == "identifier" {
        return Ok((input, vec![]));
    }
    if input.kind() != "arrow_function" {
        return Err("expected a direct callback or a transparent arrow".into());
    }
    let body = ungroup(field(input, "body")?);
    if body.kind() != "call_expression" {
        return Err("wrapper must forward one call".into());
    }
    let target = field(body, "function")?;
    let arguments = field(body, "arguments")?;
    let args = children(arguments);
    let short = input.child_by_field_name("parameter");
    let params = match short {
        Some(param) => vec![param],
        None => children(field(input, "parameters")?),
    };
    if !(1..=2).contains(&params.len())
        || params.len() != args.len()
        || target.kind() != "identifier"
        || params.iter().zip(&args).any(|(&p, &a)| {
            p.kind() != "identifier"
                || a.kind() != "identifier"
                || s.get(p) != s.get(a)
                || s.get(p) == s.get(target)
        })
        || s.get(params[0]) == flag
        || s.get(target) == flag
    {
        return Err("callback wrapper changes or shadows an argument".into());
    }
    if params.len() == 2 {
        if s.get(params[0]) == s.get(params[1]) {
            return Err("duplicate callback parameter".into());
        }
        return Ok((target, vec![]));
    }
    let parameter = if let Some(single) = short {
        Edit::replace(single, format!("({}, {flag})", s.get(single)))
    } else {
        Edit::insert(params[0].end_byte(), format!(", {flag}"))
    };
    Ok((
        target,
        vec![
            parameter,
            Edit::insert(args[0].end_byte(), format!(", {flag}")),
        ],
    ))
}

fn callback_site<'a>(
    s: &'a Source<'_>,
    g: &mut Evidence,
    parent: Node<'a>,
    callback: &str,
) -> Result<(Node<'a>, Node<'a>)> {
    let name = s.get(field(parent, "name")?);
    let params = children(field(parent, "parameters")?);
    let formal = g.one(
        &format!("outer callback parameter {callback}"),
        params.iter().copied().filter(|n| s.get(*n) == callback),
    )?;
    stable(s, parent, formal)?;
    let index = params
        .iter()
        .position(|&n| n == formal)
        .ok_or("missing callback")?;
    let scope = parent.parent().ok_or("missing caller scope")?;
    let call = g.one(
        &format!("call to {name} binding {callback}"),
        nodes(scope, "call_expression").filter(|n| s.is(*n, "function", name)),
    )?;
    let args = children(field(call, "arguments")?);
    if args
        .iter()
        .chain(params.iter())
        .any(|n| matches!(n.kind(), "spread_element" | "comment" | "rest_pattern"))
    {
        return Err("cannot index a dynamic argument list".into());
    }
    let input = g.one(
        &format!("argument {} of {name}", index + 1),
        args.get(index).copied(),
    )?;
    let uses = nodes(scope, "identifier").filter(|n| s.get(*n) == name);
    if uses.count() != 2 {
        return Err(format!("unresolved alias or shadowing of {name}"));
    }
    Ok((call, input))
}

/// Link a callback parameter to the caller's actual argument. Matching
/// names at the ends cannot prove that a wrapper forwards a new flag.
fn binding<'s>(
    s: &Source<'s>,
    g: &mut Evidence,
    parent: Node<'_>,
    callback: &str,
    flag: &str,
) -> Result<(&'s str, Vec<Edit>)> {
    let name = s.get(field(parent, "name")?);
    let scope = parent.parent().ok_or("missing caller scope")?;
    let (call, input) = callback_site(s, g, parent, callback)?;
    let (target, edits) = receiver(s, input, flag)?;
    let callback = identifier(s.get(target))?;
    if callback == flag {
        return Err("callback name conflicts with the flag".into());
    }
    let render = g.one(
        &format!("binding of argument {callback} in the caller of {name}"),
        nodes(scope, "variable_declarator").filter(|n| {
            s.is(*n, "name", callback)
                && owner(*n) == owner(call)
                && enclosing(*n, "statement_block").is_some_and(|block| {
                    block.start_byte() <= call.start_byte() && call.end_byte() <= block.end_byte()
                })
        }),
    )?;
    let block = enclosing(render, "statement_block").ok_or("missing view scope")?;
    stable(s, block, field(render, "name")?)?;
    if render.end_byte() >= call.start_byte()
        || field(render, "value")?.kind() != "arrow_function"
        || render
            .parent()
            .is_none_or(|d| !s.get(d).starts_with("const "))
    {
        return Err("expected a constant rendering function before its use".into());
    }
    for site in [call, render] {
        s.check_reachable(site)?;
    }
    Ok((callback, edits))
}

pub(super) struct Reaction<'a> {
    pub code: &'a str,
    pub caller: &'a str,
    pub message: &'a str,
    pub class: &'a str,
    pub name: &'a str,
    pub element: &'a str,
    pub flag: &'a str,
}

/// Work back from a local catch to a unique call to an enclosing callback.
fn callback_call<'a>(s: &'a Source<'_>, g: &mut Evidence, caller: &str) -> Result<Node<'a>> {
    let handler = function(s, g, caller)?;
    let parent = owner(handler).ok_or("expected a local handler")?;
    let params = children(field(parent, "parameters")?);
    let caught = nodes(handler, "call_expression")
        .filter(|&n| owner(n) == Some(handler) && enclosing(n, "catch_clause").is_some())
        .filter_map(|n| n.child_by_field_name("function").map(|n| s.get(n)))
        .collect::<Vec<_>>();
    g.one(
        "callback reached from a local error handler",
        nodes(parent, "call_expression").filter(|&n| {
            let Some(relay) = owner(n) else {
                return false;
            };
            relay.parent() == handler.parent()
                && relay != handler
                && relay
                    .child_by_field_name("name")
                    .is_some_and(|v| caught.contains(&s.get(v)))
                && params.iter().any(|&p| s.is(n, "function", s.get(p)))
        }),
    )
}

impl Reaction<'_> {
    pub fn plan(&self, s: &Source<'_>, g: &mut Evidence) -> Result<Vec<Edit>> {
        let call = callback_call(s, g, self.caller)?;
        let relay = owner(call).ok_or("missing callback sender")?;
        let sender = s.get(field(relay, "name")?);
        let callback = s.get(field(call, "function")?);
        let (callback, mut edits) =
            forward(s, g, self.flag, sender, callback, self.code, self.caller)?;
        let notice = Notice {
            message: self.message,
            class: self.class,
            name: self.name,
            element: self.element,
            flag: self.flag,
            callback,
        };
        edits.extend(notice.plan(s, g)?);
        Ok(edits)
    }
}

fn caught_status<'a>(
    s: &Source<'_>,
    g: &mut Evidence,
    handler: Node<'a>,
    sender: &str,
    caller: &str,
    code: &str,
) -> Result<(Node<'a>, String)> {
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
    s.check_reachable(caught)?;
    let error = field(catch, "parameter")?;
    identifier(s.get(error))?;
    stable(s, catch, error)?;
    let condition = format!("{}.status === {code}", s.get(error));
    Ok((caught, condition))
}

pub(super) fn forward<'s>(
    s: &Source<'s>,
    g: &mut Evidence,
    flag: &str,
    sender: &str,
    callback: &str,
    code: &str,
    caller: &str,
) -> Result<(&'s str, Vec<Edit>)> {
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
    stable(s, parent, field(relay, "name")?)?;
    let (renderer, mut path) = binding(s, g, parent, callback, flag)?;
    let call = g.one(
        &format!("call to {callback} in {sender}"),
        nodes(relay, "call_expression")
            .filter(|n| owner(*n) == Some(relay) && s.is(*n, "function", callback)),
    )?;
    s.check_reachable(call)?;
    let (caught, condition) = caught_status(s, g, handler, sender, caller, code)?;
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
    } else {
        stable(s, relay, field(children(params)[0], "left")?)?;
    }
    if nodes(parent, "call_expression").any(|n| {
        s.is(n, "function", sender)
            && n != caught
            && n.child_by_field_name("arguments")
                .is_some_and(|a| a.named_child_count() != 0)
    }) {
        return Err("another caller already passes arguments to the sender".into());
    }
    path.extend(edits.into_iter().flatten());
    Ok((renderer, path))
}

pub(super) struct Notice<'a> {
    pub message: &'a str,
    pub class: &'a str,
    pub name: &'a str,
    pub element: &'a str,
    pub flag: &'a str,
    pub callback: &'a str,
}

/// Permit explanatory comments between statements without treating the
/// contents of a comment as executable evidence.
fn statements_follow(s: &Source<'_>, mut at: Node<'_>, expected: &str) -> bool {
    for line in expected.trim().lines() {
        loop {
            let Some(next) = at.next_named_sibling() else {
                return false;
            };
            at = next;
            if at.kind() != "comment" {
                break;
            }
        }
        if s.get(at) != line.trim_start() {
            return false;
        }
    }
    true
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
        stable(s, scope, field(view, "name")?)?;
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
        if !statements_follow(s, anchor, &init) {
            edits.push(Edit::insert(anchor.end_byte(), init));
        }
        if !statements_follow(s, assignment, &update) {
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
        } else {
            let params = children(field(render, "parameters")?);
            stable(s, render, field(params[1], "left")?)?;
            // The declaration, role, class, text and append account for all
            // five uses. A later overwrite can invalidate a correct transfer.
            if nodes(scope, "identifier")
                .filter(|&n| s.get(n) == name)
                .count()
                != 5
            {
                return Err("unexpected use of the status element".into());
            }
        }
        Ok(edits)
    }
}
