//! Bind directional requests to an existing producer and its corresponding
//! use. Explicit contracts constrain a checked search as well as a preview.
use super::{edits, ticket, Binding, Change, Context, Result};
use crate::{
    operations::binds_name,
    source::{children, enclosing, field, identifier, nodes, Source},
};
use std::collections::BTreeSet;
use tree_sitter::Node;

#[derive(PartialEq)]
enum Effect<'a> {
    Default(&'a str),
    OptionalMethod(&'a str),
    Stream,
}

fn effect<'a>(prose: &'a str, words: &BTreeSet<&'a str>) -> Result<Option<Effect<'a>>> {
    let lower = prose.to_ascii_lowercase();
    let contains = |phrases: &[&str]| phrases.iter().any(|p| lower.contains(p));
    let mut effects = vec![];
    if contains(&[
        "default return",
        "default value",
        "default for ",
        "default to ",
    ]) && contains(&["make ", "use ", "set ", "change ", "should ", "must "])
    {
        let literals = ["True", "False", "None"];
        if literals.iter().filter(|v| words.contains(**v)).count() > 1 {
            return Err("supply a single new default".into());
        }
        for value in literals {
            if words.contains(value)
                && ["to", "be", "use", "is", "return"]
                    .iter()
                    .any(|w| prose.contains(&format!("{w} {value}")))
            {
                effects.push(Effect::Default(value));
            }
        }
    }
    if contains(&["fix ", "handle ", "support ", "when ", "skip "]) {
        for &name in words {
            if name.starts_with("__")
                && name.ends_with("__")
                && name.len() > 4
                && identifier(name).is_ok()
                && (prose.contains(&format!("{name} is None"))
                    || prose.contains(&format!("{name} = None")))
            {
                effects.push(Effect::OptionalMethod(name));
            }
        }
    }
    if contains(&[
        "infinite iterator",
        "infinite iterable",
        "infinite input",
        "lazy iteration",
        "lazily",
        "consume lazily",
        "lazy flattening",
    ]) && contains(&[
        "make ", "accept ", "support ", "allow ", "consume ", "flatten ", "should ",
    ]) {
        effects.push(Effect::Stream);
    }
    if effects.is_empty() {
        return Ok(None);
    }
    if effects.len() != 1
        || lower
            .split(|c: char| !c.is_alphanumeric() && c != '\'')
            .any(|w| {
                matches!(
                    w,
                    "not"
                        | "don't"
                        | "never"
                        | "already"
                        | "avoid"
                        | "previously"
                        | "currently"
                        | "without"
                        | "shouldn't"
                        | "instead"
                )
            })
    {
        return Err("specify one positive behavior to change".into());
    }
    Ok(effects.pop())
}

fn direct_use(src: &Source<'_>, id: Node<'_>) -> bool {
    let Some(parent) = id.parent() else {
        return false;
    };
    if parent.kind() == "return_statement" {
        return true;
    }
    if parent.kind() != "argument_list"
        || !matches!(children(parent).as_slice(), [_, value] if *value == id)
    {
        return false;
    }
    let Some(callee) = parent
        .parent()
        .and_then(|call| call.child_by_field_name("function"))
    else {
        return false;
    };
    match src.get(callee) {
        "next" => edits::builtin_at(src, "next", id),
        _ => callee.kind() == "attribute" && src.is(callee, "attribute", "get"),
    }
}

fn default_use<'a>(src: &Source<'_>, function: Node<'a>, name: &str) -> Option<Node<'a>> {
    let mut ids = nodes(function.child_by_field_name("body")?, "identifier")
        .filter(|&id| src.get(id) == name);
    let id = ids.next()?;
    (ids.next().is_none()
        && enclosing(id, "function_definition") == Some(function)
        && enclosing(id, "lambda").is_none()
        && edits::replaceable(id)
        && direct_use(src, id)
        && src.check_reachable(id).is_ok())
    .then_some(id)
}

/// Only the whole literal of a particular existing parameter may differ.
/// Re-parse the signature and check the sole fallback read on both sides.
pub(super) fn check_default(before: &Source<'_>, after: &Source<'_>, edit: &Change) -> Result<()> {
    let Some(Binding::Default {
        function,
        parameter,
        original,
        line,
    }) = edit.binding.as_deref()
    else {
        return Err("missing optional argument binding".into());
    };
    for (src, value) in [(before, original), (after, &edit.replacement)] {
        let token = src
            .root()
            .named_descendant_for_byte_range(edit.start, edit.start + value.len())
            .ok_or("missing default")?;
        let param = token.parent().ok_or("missing parameter")?;
        let owner = enclosing(param, "function_definition").ok_or("missing declaration")?;
        if !matches!(value.as_str(), "None" | "True" | "False")
            || src.get(token) != value
            || token.start_byte() != edit.start
            || token.start_position().row + 1 != *line
            || !matches!(
                param.kind(),
                "default_parameter" | "typed_default_parameter"
            )
            || field(param, "value")? != token
            || !src.is(param, "name", parameter)
            || param.parent() != owner.child_by_field_name("parameters")
            || !src.is(owner, "name", function)
            || default_use(src, owner, parameter)
                .is_none_or(|n| n.start_position().row + 1 != edit.line)
        {
            return Err("the optional argument or its fallback read changed".into());
        }
    }
    Ok(())
}

fn optional(
    src: &Source<'_>,
    path: &str,
    function: Node<'_>,
    replacement: &str,
    words: &BTreeSet<&str>,
) -> Result<Vec<Change>> {
    let mut changes = vec![];
    for param in children(field(function, "parameters")?) {
        if !matches!(
            param.kind(),
            "default_parameter" | "typed_default_parameter"
        ) {
            continue;
        }
        let value = field(param, "value")?;
        let name = src.get(field(param, "name")?);
        if !matches!(value.kind(), "none" | "true" | "false")
            || src.get(value) == replacement
            || !words.contains(name) && !words.contains("return")
        {
            continue;
        }
        let Some(usage) = default_use(src, function, name) else {
            continue;
        };
        changes.push(Change {
            path: path.into(),
            line: usage.start_position().row + 1,
            start: value.start_byte(),
            end: value.end_byte(),
            priority: 127,
            operation: "parameter_default",
            replacement: replacement.into(),
            binding: Some(Box::new(Binding::Default {
                function: src.get(field(function, "name")?).into(),
                parameter: name.into(),
                original: src.get(value).into(),
                line: value.start_position().row + 1,
            })),
        });
    }
    Ok(changes)
}

fn method(src: &Source<'_>, call: Node<'_>, name: &str) -> Option<String> {
    if !src.is(call, "function", "hasattr") {
        return None;
    }
    let guard = call.parent()?;
    if !matches!(guard.kind(), "if_statement" | "elif_clause")
        || guard.child_by_field_name("condition")? != call
    {
        return None;
    }
    let args = children(call.child_by_field_name("arguments")?);
    let [object, attr] = args.as_slice() else {
        return None;
    };
    let receiver = src.get(*object);
    let literal = src.get(*attr);
    if object.kind() != "identifier"
        || (literal != format!("'{name}'") && literal != format!("\"{name}\""))
        || !["hasattr", "getattr"]
            .iter()
            .all(|n| edits::builtin(src, n))
    {
        return None;
    }
    let builtin = match name {
        "__iter__" => "iter",
        "__reversed__" => "reversed",
        "__len__" => "len",
        "__next__" => "next",
        "__hash__" => "hash",
        "__bool__" => "bool",
        _ => "",
    };
    let first = guard.child_by_field_name("consequence")?.named_child(0)?;
    let actual = nodes(first, "call").any(|n| {
        let Some(target) = n.child_by_field_name("function") else {
            return false;
        };
        if enclosing(n, "function_definition") != enclosing(call, "function_definition")
            || enclosing(n, "lambda").is_some()
        {
            return false;
        }
        target.kind() == "attribute"
            && src.is(target, "object", receiver)
            && src.is(target, "attribute", name)
            || !builtin.is_empty()
                && src.get(target) == builtin
                && edits::builtin(src, builtin)
                && n.child_by_field_name("arguments")
                    .is_some_and(|a| matches!(children(a).as_slice(), [o] if src.get(*o)==receiver))
    });
    actual.then(|| format!("getattr({receiver}, {literal}, None) is not None"))
}

fn stream(src: &Source<'_>, call: Node<'_>) -> Option<String> {
    let name = call.child_by_field_name("function")?;
    if name.kind() != "identifier" {
        return None;
    }
    let args = children(call.child_by_field_name("arguments")?);
    let [splat] = args.as_slice() else {
        return None;
    };
    if splat.kind() != "list_splat" || splat.named_child_count() != 1 {
        return None;
    }
    let source = splat.named_child(0)?;
    if !matches!(
        source.kind(),
        "call" | "identifier" | "generator_expression" | "attribute"
    ) || !imported(src, name, "itertools", "chain")
    {
        return None;
    }
    Some(format!(
        "{}.from_iterable({})",
        src.get(name),
        src.get(source)
    ))
}

pub(super) fn imported(src: &Source<'_>, name: Node<'_>, module: &str, symbol: &str) -> bool {
    if nodes(src.root(), "wildcard_import").next().is_some() {
        return false;
    }
    let mut defs = nodes(src.root(), "identifier").filter(|&id| {
        src.get(id) == src.get(name)
            && (binds_name(id)
                || id.parent().is_some_and(|p| {
                    matches!(
                        p.kind(),
                        "typed_default_parameter"
                            | "lambda_parameters"
                            | "pattern_list"
                            | "list_splat_pattern"
                            | "dictionary_splat_pattern"
                            | "as_pattern_target"
                            | "tuple_pattern"
                    ) || p.kind() == "for_in_clause" && p.child_by_field_name("left") == Some(id)
                }))
    });
    let Some(id) = defs.next() else {
        return false;
    };
    if defs.next().is_some() || id.start_byte() > name.start_byte() {
        return false;
    }
    let Some(origin) = id.parent() else {
        return false;
    };
    let Some(import) = origin.parent() else {
        return false;
    };
    import.kind() == "import_from_statement"
        && import.parent() == Some(src.root())
        && src.is(import, "module_name", module)
        && match origin.kind() {
            "dotted_name" => src.get(origin) == symbol,
            "aliased_import" => src.is(origin, "name", symbol),
            _ => false,
        }
}

pub(super) fn requested(ctx: &Context<'_>, paths: &[&str]) -> Result<Option<Change>> {
    let prose = ctx.ticket.replace('`', "");
    let words = prose
        .split(|c: char| !c.is_alphanumeric() && c != '_')
        .collect::<BTreeSet<_>>();
    let Some(effect) = effect(&prose, &words)? else {
        return Ok(None);
    };
    let scope = ticket::directive(ctx.ticket)?;
    let mut files = 0;
    let mut choices = vec![];
    for &path in paths {
        let text = ctx.files[path];
        if !text.lines().any(|l| {
            l.trim_start()
                .strip_prefix("def ")
                .and_then(|s| s.split_once('('))
                .is_some_and(|(name, _)| words.contains(name.trim()))
        }) {
            continue;
        }
        files += 1;
        if files > 64 {
            return Err("name a file for the requested behavior".into());
        }
        let src = Source::snapshot(path, text)?;
        for f in nodes(src.root(), "function_definition") {
            let id = field(f, "name")?;
            let name = src.get(id);
            if !words.contains(name)
                || name.len() < 4 && !prose.contains(&format!("{name}("))
                || scope.is_some_and(|s| !ticket::within(&src, id, s))
            {
                continue;
            }
            if let Effect::Default(value) = effect {
                choices.extend(optional(&src, path, f, value, &words)?);
            } else {
                for call in nodes(field(f, "body")?, "call") {
                    if enclosing(call, "function_definition") != Some(f)
                        || enclosing(call, "lambda").is_some()
                        || call.start_position().row != call.end_position().row
                        || src.get(call).len() > 384
                        || !edits::replaceable(call)
                        || src.check_reachable(call).is_err()
                    {
                        continue;
                    }
                    let (operation, new) = match effect {
                        Effect::OptionalMethod(method_name) => {
                            ("method_available", method(&src, call, method_name))
                        }
                        Effect::Stream => ("stream_iterables", stream(&src, call)),
                        Effect::Default(_) => unreachable!(),
                    };
                    let Some(replacement) = new else { continue };
                    let line = call.start_position().row + 1;
                    choices.push(Change {
                        path: path.into(),
                        line,
                        start: call.start_byte(),
                        end: call.end_byte(),
                        priority: 127,
                        operation,
                        replacement,
                        binding: Some(Box::new(Binding::Sequence {
                            role: operation,
                            source: src.get(call).into(),
                            line,
                        })),
                    });
                }
            }
            if choices.len() > 1 {
                return Err("more than one declaration matches the requested behavior".into());
            }
        }
    }
    let chosen = choices
        .pop()
        .ok_or("name one live function and a matching supported use")?;
    ctx.materialize(&chosen)?;
    Ok(Some(chosen))
}
