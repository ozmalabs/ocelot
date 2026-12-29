//! A decorator can give a custom callback the same receiver as the wrapped
//! method. Preserve the old default by adapting its variadic interface.
use super::*;
use crate::{operations::python_declaration, repair::forward, source::identifier};

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Callback {
    pub parameter: String,
    pub helper: String,
    pub default: String,
    pub path: String,
    pub line: usize,
    pub calls: Vec<usize>,
    arguments: String,
}

impl Callback {
    pub(super) fn supported(&self, reading: &Reading, path: &str) -> bool {
        // Sibling branches are mutually exclusive. Each call must be
        // observed somewhere and every failing check must reach a call.
        let hit = |check: &str, line| {
            reading
                .traces
                .iter()
                .any(|t| t.path == path && t.check == check && t.lines.contains(&line))
        };
        !reading.failed.is_empty()
            && !self.calls.is_empty()
            && reading
                .failed
                .iter()
                .all(|check| self.calls.iter().any(|&line| hit(check, line)))
            && self.calls.iter().all(|&line| {
                reading
                    .failed
                    .iter()
                    .chain(&reading.passed)
                    .any(|check| hit(check, line))
            })
            && reading
                .passed
                .iter()
                .any(|check| self.calls.iter().any(|&line| hit(check, line)))
    }

    fn adapter(&self, name: &str, newline: &str) -> String {
        let args = &self.arguments;
        format!(
            "def {name}(self, {args}):{newline}    return {}({args}){newline}{newline}{newline}",
            self.default
        )
    }
}

pub(super) fn requested(text: &str) -> Option<(&str, &str)> {
    let text = text.trim_end_matches('.');
    let body = if let Some(issue) = text.strip_prefix("Fix #") {
        let (id, body) = issue.split_once(": ")?;
        id.parse::<u64>().ok()?;
        body
    } else {
        text
    };
    let words = body.split_whitespace().collect::<Vec<_>>();
    let (target, callback) = match words.as_slice() {
        ["Pass" | "pass" | "Forward" | "forward", "self", "to", target, callback, "function" | "callback"] => {
            (*target, *callback)
        }
        ["Pass" | "pass" | "Forward" | "forward", "self", "to", callback, "in", target] => {
            (*target, *callback)
        }
        _ => return None,
    };
    Some((
        identifier(target.strip_prefix('@')?).ok()?,
        identifier(callback).ok()?,
    ))
}

fn declaration<'n>(s: &Source<'_>, scope: Node<'n>, name: &str) -> Option<Node<'n>> {
    unique(nodes(scope, "identifier").filter(|&id| {
        if s.get(id) != name || !python_declaration(id) {
            return false;
        }
        !id.parent().is_some_and(|p| {
            p.kind() == "default_parameter" && p.child_by_field_name("value") == Some(id)
        })
    }))
}

fn plain<'n>(s: &'n Source<'_>, name: &str) -> Option<Node<'n>> {
    let def = declaration(s, s.root(), name)?.parent()?;
    if def.kind() != "function_definition"
        || def.parent() != Some(s.root())
        || !s.get(def).starts_with("def ")
        || nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "delete_statement")
            .any(|n| nodes(n, "identifier").any(|id| s.get(id) == name))
    {
        return None;
    }
    s.check_reachable(def).ok()?;
    Some(def)
}

fn variadic(params: &[Node<'_>]) -> bool {
    matches!(params,[args,kwargs] if args.kind()=="list_splat_pattern" && kwargs.kind()=="dictionary_splat_pattern")
}

fn location(s: &Source<'_>, name: &str) -> Option<usize> {
    let def = plain(s, name)?;
    variadic(&children(def.child_by_field_name("parameters")?))
        .then(|| def.start_position().row + 1)
}

fn default_site(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    target: Node<'_>,
    name: &str,
) -> Option<(String, usize)> {
    let source = declaration(s, s.root(), name)?.parent()?;
    if source.end_byte() >= target.start_byte()
        || nodes(s.root(), "delete_statement")
            .any(|n| nodes(n, "identifier").any(|id| s.get(id) == name))
    {
        return None;
    }
    match source.kind() {
        "function_definition" => Some((path.to_string(), location(s, name)?)),
        "dotted_name" => {
            let import = source.parent()?;
            if import.kind() != "import_from_statement"
                || import.parent() != Some(s.root())
                || s.get(source) != name
            {
                return None;
            }
            let origin =
                forward::import_path(ctx, path, s.get(import.child_by_field_name("module_name")?))?;
            let library = Source::snapshot(origin, ctx.files[origin]).ok()?;
            Some((origin.into(), location(&library, name)?))
        }
        _ => None,
    }
}

// The decorator factory must return a function whose only outcome is
// the chosen wrapper, possibly with metadata copied from the method.
fn wrappers<'n>(s: &'n Source<'_>, target: Node<'n>) -> Option<(&'n str, Vec<Node<'n>>)> {
    let [inner, outer_return] = code(target.child_by_field_name("body")?)[..] else {
        return None;
    };
    if inner.kind() != "function_definition"
        || outer_return.kind() != "return_statement"
        || s.get(outer_return.named_child(0)?) != s.get(inner.child_by_field_name("name")?)
    {
        return None;
    }
    let [method] = children(inner.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    if method.kind() != "identifier" || !s.get(inner).starts_with("def ") {
        return None;
    }
    let [choose, deliver] = code(inner.child_by_field_name("body")?)[..] else {
        return None;
    };
    if deliver.kind() != "return_statement" {
        return None;
    }
    let value = deliver.named_child(0)?;
    let wrapped = if value.kind() == "identifier" {
        value
    } else {
        let [name, origin] = children(value.child_by_field_name("arguments")?)[..] else {
            return None;
        };
        if !s.is(value, "function", "functools.update_wrapper")
            || s.get(origin) != s.get(method)
            || !declaration(s, s.root(), "functools")?
                .parent()?
                .parent()
                .is_some_and(|p| s.get(p) == "import functools" && p.parent() == Some(s.root()))
        {
            return None;
        }
        name
    };
    let functions = match choose.kind() {
        "function_definition" => vec![choose],
        "if_statement" => {
            let other = choose.child_by_field_name("alternative")?;
            if other.kind() != "else_clause" {
                return None;
            }
            let [a] = code(choose.child_by_field_name("consequence")?)[..] else {
                return None;
            };
            let [b] = code(other.child_by_field_name("body")?)[..] else {
                return None;
            };
            vec![a, b]
        }
        _ => return None,
    };
    if functions.iter().any(|&f| {
        f.kind() != "function_definition"
            || !s.is(f, "name", s.get(wrapped))
            || !s.get(f).starts_with("def ")
    }) {
        return None;
    }
    Some((s.get(method), functions))
}

fn parameters<'n>(s: &Source<'_>, target: Node<'n>, name: &str) -> Option<(Node<'n>, Node<'n>)> {
    let param = unique(
        children(target.child_by_field_name("parameters")?)
            .into_iter()
            .filter(|&p| p.kind() == "default_parameter" && s.is(p, "name", name)),
    )?;
    let value = param.child_by_field_name("value")?;
    (value.kind() == "identifier").then_some((param.child_by_field_name("name")?, value))
}

fn newline(s: &Source<'_>) -> &'static str {
    if s.text.contains("\r\n") {
        "\r\n"
    } else {
        "\n"
    }
}

fn call<'n>(
    s: &Source<'_>,
    wrapper: Node<'n>,
    parameter: &str,
    method: &str,
) -> Option<(Node<'n>, String)> {
    let [receiver, args, kwargs] = children(wrapper.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    if s.get(receiver) != "self"
        || !variadic(&[args, kwargs])
        || declaration(s, wrapper, "self")? != receiver
    {
        return None;
    }
    for group in [args, kwargs] {
        let name = group.named_child(0)?;
        if declaration(s, wrapper, s.get(name))? != name {
            return None;
        }
    }
    let args = format!("{}, {}", s.get(args), s.get(kwargs));
    let use_at = unique(nodes(wrapper, "identifier").filter(|&n| s.get(n) == parameter))?;
    let invoke = use_at.parent()?;
    let arguments = invoke.child_by_field_name("arguments")?;
    let assign = invoke.parent()?;
    if invoke.child_by_field_name("function") != Some(use_at)
        || assign.kind() != "assignment"
        || assign.child_by_field_name("right") != Some(invoke)
        || assign.child_by_field_name("left")?.kind() != "identifier"
        || assign.parent()?.parent() != wrapper.child_by_field_name("body")
        || enclosing(invoke, "function_definition") != Some(wrapper)
        || s.get(arguments) != format!("({args})")
        || nodes(wrapper, "function_definition").any(|n| n != wrapper)
    {
        return None;
    }
    let mut saw = false;
    for n in nodes(wrapper, "identifier").filter(|&id| s.get(id) == method) {
        let forward = n.parent()?;
        if forward.child_by_field_name("function") != Some(n)
            || !s.is(forward, "arguments", &format!("(self, {args})"))
        {
            return None;
        }
        saw |= forward.start_byte() > invoke.end_byte();
    }
    saw.then_some((arguments, args))
}

pub(super) fn derive<'n>(
    ctx: &Context<'_>,
    path: &str,
    s: &'n Source<'_>,
    target: Node<'n>,
    focus: impl Fn(usize) -> bool,
) -> Option<Plan<'n>> {
    let (owner, parameter) = requested(summary(ctx.ticket)?)?;
    if !s.is(target, "name", owner) || plain(s, owner)? != target {
        return None;
    }
    let (name, old) = parameters(s, target, parameter)?;
    let default = s.get(old);
    let adapter = format!("_{owner}_{parameter}");
    let (method, functions) = wrappers(s, target)?;
    if [method, parameter, default].contains(&"self")
        || method == parameter
        || default == parameter
        || nodes(s.root(), "identifier").any(|id| s.get(id) == adapter)
        || nodes(target, "identifier")
            .filter(|&n| s.get(n) == parameter && n != name)
            .count()
            != functions.len()
        || nodes(target, "identifier")
            .any(|id| matches!(s.get(id), "locals" | "globals" | "exec" | "eval"))
        || [
            "nonlocal_statement",
            "global_statement",
            "named_expression",
            "delete_statement",
            "lambda",
        ]
        .iter()
        .any(|kind| nodes(target, kind).next().is_some())
    {
        return None;
    }
    let (source, line) = default_site(ctx, path, s, target, default)?;
    let mut proof = Proof {
        owner: owner.into(),
        subject: format!("custom {parameter} callbacks"),
        sites: vec![],
        callback: None,
    };
    proof.site("default callback", default, old, false);
    let mut edits = vec![Edit::replace(old, &adapter)];
    let mut calls = vec![];
    let mut anchor = None;
    let mut forwarded = None;
    for func in functions {
        let (arguments, args) = call(s, func, parameter, method)?;
        if forwarded.as_ref().is_some_and(|a| a != &args) {
            return None;
        }
        forwarded = Some(args);
        calls.push(arguments.start_position().row + 1);
        if focus(arguments.start_position().row + 1) {
            anchor.get_or_insert(arguments);
        }
        proof.site("callback invocation", parameter, arguments, false);
        edits.push(Edit::insert(arguments.start_byte() + 1, "self, "));
    }
    let callback = Callback {
        helper: adapter.clone(),
        parameter: parameter.into(),
        default: default.into(),
        path: source,
        line,
        calls,
        arguments: forwarded?,
    };
    edits.push(Edit::insert(
        target.start_byte(),
        callback.adapter(&adapter, newline(s)),
    ));
    let replacement = format!("(self, {})", callback.arguments);
    proof.callback = Some(callback);
    Some(Plan {
        anchor: anchor?,
        replacement,
        proof,
        edits,
        operation: "forward_method_receiver",
    })
}

pub(super) fn verify(before: &Source<'_>, after: &Source<'_>, proof: &Proof) -> Result<()> {
    let error = "could not reconstruct the method decorator";
    let info = proof.callback.as_ref().ok_or(error)?;
    let factory = plain(after, &proof.owner).ok_or(error)?;
    let (param, value) = parameters(after, factory, &info.parameter).ok_or(error)?;
    let adapter = plain(after, after.get(value)).ok_or(error)?;
    let span = adapter.start_byte()..factory.start_byte();
    if after.text.get(span.clone()).ok_or(error)? != info.adapter(after.get(value), newline(after))
    {
        return Err(error.into());
    }
    let mut undo = vec![
        Edit {
            range: span,
            value: String::new(),
        },
        Edit::replace(value, &info.default),
    ];
    for name in
        nodes(factory, "identifier").filter(|&id| id != param && after.get(id) == info.parameter)
    {
        let original = format!("({})", info.arguments);
        let call = name.parent().ok_or(error)?;
        if !after.is(call, "arguments", &format!("(self, {})", info.arguments)) {
            return Err(error.into());
        }
        undo.push(Edit::replace(
            call.child_by_field_name("arguments").ok_or(error)?,
            original,
        ));
    }
    if undo.len() != info.calls.len() + 2 || after.rewrite(undo)? != before.text {
        return Err("reversing receiver forwarding did not recover the exact original".into());
    }
    Ok(())
}
