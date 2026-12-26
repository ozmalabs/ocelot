//! Python method extraction and bounded, interpolated display strings.
use super::python::function;
use crate::{evidence::Evidence, source::*};
use std::collections::BTreeSet;
use tree_sitter::Node;

pub(super) fn reference(name: &str) -> Result<&str> {
    for part in name.split('.') {
        identifier(part)?;
    }
    Ok(name)
}

pub(super) fn statement(n: Node<'_>) -> Result<Node<'_>> {
    n.parent()
        .filter(|stmt| stmt.kind() == "expression_statement")
        .ok_or_else(|| "expected a complete expression statement".into())
}

fn contains(s: &Source<'_>, root: Node<'_>, id: &str) -> bool {
    nodes(root, "identifier").any(|n| s.get(n) == id)
}

fn method_class(method: Node<'_>) -> Result<Node<'_>> {
    let class = enclosing(method, "class_definition").ok_or("expected a class method")?;
    if method.parent() != Some(field(class, "body")?) {
        return Err("expected an undecorated class method".into());
    }
    Ok(class)
}

fn locals<'a>(s: &'a Source<'_>, owner: Node<'a>, name: &str, at: usize) -> Result<()> {
    identifier(name)?;
    let params = field(owner, "parameters")?;
    if nodes(params, "identifier").any(|n| {
        s.get(n) == name
            && n.parent().is_some_and(|p| {
                p == params
                    || matches!(
                        p.kind(),
                        "typed_parameter" | "default_parameter" | "typed_default_parameter"
                    )
            })
    }) {
        return Ok(());
    }
    if !nodes(owner, "assignment").any(|n| {
        n.end_byte() <= at
            && s.is(n, "left", name)
            && enclosing(n, "function_definition") == Some(owner)
    }) {
        return Err(format!("unknown local {name}"));
    }
    Ok(())
}

/// Lift an expression only if its input is the sole local dependency.
pub(super) fn extract(
    s: &Source<'_>,
    g: &mut Evidence,
    binding: &str,
    new: &str,
    arg: &str,
    owner: &str,
) -> Result<Vec<Edit>> {
    for name in [binding, new, arg] {
        identifier(name)?;
    }
    let method = function(s, g, owner)?;
    let class = method_class(method)?;
    let assignment = g.one(
        &format!("assignment to {binding} in {owner}"),
        nodes(method, "assignment").filter(|n| {
            s.is(*n, "left", binding) && enclosing(*n, "function_definition") == Some(method)
        }),
    )?;
    let expr = field(assignment, "right")?;
    locals(s, method, arg, assignment.start_byte())?;
    let params = field(method, "parameters")?;
    if params.named_child(0).is_none_or(|n| s.get(n) != "self") || new == arg || new == binding {
        return Err("expected an instance method and fresh method name".into());
    }
    let call = format!("self.{new}({arg})");
    let installed = nodes(class, "function_definition")
        .filter(|n| s.is(*n, "name", new))
        .collect::<Vec<_>>();
    let (body, verify) = match installed.as_slice() {
        [] if !contains(s, class, new) => (expr, false),
        [helper] if s.get(expr) == call => {
            let block = field(*helper, "body")?;
            let ret = block
                .named_child(0)
                .filter(|v| v.kind() == "return_statement" && block.named_child_count() == 1)
                .ok_or("expected a single return expression")?;
            (ret.named_child(0).ok_or("missing return value")?, true)
        }
        _ => return Err(format!("occupied method name {new}")),
    };
    if !contains(s, body, arg)
        || nodes(body, "identifier").any(|n| {
            let id = s.get(n);
            id != arg
                && !matches!(
                    id,
                    "str" | "len" | "int" | "float" | "min" | "max" | "abs" | "round" | "bool"
                )
        })
        || s.get(body).contains('\n')
    {
        return Err(format!("expression must depend on {arg} alone"));
    }
    let indent = s.indent(method)?;
    let first = field(method, "body")?
        .named_child(0)
        .ok_or("method without a body")?;
    let unit = s.indent(first)?;
    let helper = format!(
        "@staticmethod\n{indent}def {new}({arg}):\n{unit}return {}\n\n{indent}",
        s.get(body)
    );
    if verify {
        if s.text[..method.start_byte()].ends_with(&helper) {
            return Ok(vec![]);
        }
        return Err("conflicting helper definition".into());
    }
    Ok(vec![
        Edit::insert(method.start_byte(), helper),
        Edit::replace(expr, call),
    ])
}

fn json_str(text: &str) -> Result<String> {
    serde_json::to_string(text).map_err(|e| e.to_string())
}

/// Render a deliberately small field language, never arbitrary Python.
fn display(text: &str) -> Result<(String, BTreeSet<&str>)> {
    let mut fields = BTreeSet::new();
    let mut target = String::new();
    let mut rest = text;
    while let Some((literal, right)) = rest.split_once('{') {
        if literal.contains('}') {
            return Err("unmatched display brace".into());
        }
        target.push_str(literal);
        let (expr, tail) = right
            .split_once('}')
            .ok_or("missing closing display brace")?;
        let (name, extra) = if let Some(name) = expr.strip_suffix("+1") {
            (name, " + 1")
        } else if let Some(name) = expr.strip_suffix('?') {
            (name, " or '?'")
        } else {
            (expr, "")
        };
        fields.insert(identifier(name)?);
        target.push_str(&format!("{{{name}{extra}}}"));
        rest = tail;
    }
    if rest.contains('}') {
        return Err("unmatched display brace".into());
    }
    target.push_str(rest);
    let prefix = if fields.is_empty() { "" } else { "f" };
    Ok((format!("{prefix}{}", json_str(&target)?), fields))
}

pub(super) fn show(
    s: &Source<'_>,
    g: &mut Evidence,
    message: &str,
    subject: &str,
    owner: &str,
    options: &[&str],
) -> Result<Vec<Edit>> {
    reference(subject)?;
    let method = function(s, g, owner)?;
    let (output, fields) = display(message)?;
    let (prefix, drop, mut inputs) = match options {
        [] => (None, None, &[][..]),
        ["replacing", start] => (Some(*start), None, &[][..]),
        ["replacing", start, "dropping", old] => (Some(*start), Some(identifier(old)?), &[][..]),
        ["using", more @ ..] if !more.is_empty() => (None, None, more),
        _ => return Err("specify a unique message prefix or its display fields".into()),
    };
    let setters = nodes(method, "call").filter(|n| {
        s.is(*n, "function", &format!("{subject}.set"))
            && enclosing(*n, "function_definition") == Some(method)
    });
    let call = g.one(
        &format!("message setter for {subject} in {owner}"),
        setters.filter(|n| {
            let Some(args) = n.child_by_field_name("arguments") else {
                return false;
            };
            let Some(arg) = args.named_child(0) else {
                return false;
            };
            if args.named_child_count() != 1
                || !matches!(arg.kind(), "string" | "concatenated_string")
            {
                return false;
            }
            prefix.is_none_or(|p| {
                s.get(arg) == output
                    || nodes(arg, "string_content")
                        .next()
                        .is_some_and(|v| s.get(v).starts_with(p))
            })
        }),
    )?;
    let arg = field(call, "arguments")?
        .named_child(0)
        .ok_or("missing message")?;
    let stmt = statement(call)?;
    let indent = s.indent(stmt)?;
    let mut lines = String::new();
    let mut defined = BTreeSet::new();
    while !inputs.is_empty() {
        let name = identifier(inputs[0])?;
        if !fields.contains(name) || !defined.insert(name) {
            return Err(format!("unused or duplicate display field {name}"));
        }
        let tail = match inputs {
            [_, "via", formatter, "by", key, tail @ ..] => {
                let helper = formatter
                    .strip_prefix("self.")
                    .ok_or("expected an instance formatter")?;
                identifier(helper)?;
                let class = method_class(method)?;
                g.one(
                    &format!("formatter {helper}"),
                    nodes(class, "function_definition").filter(|n| {
                        s.is(*n, "name", helper) && enclosing(*n, "class_definition") == Some(class)
                    }),
                )?;
                locals(s, method, key, stmt.start_byte())?;
                lines.push_str(&format!("{name} = {formatter}({key})\n{indent}"));
                tail
            }
            [_, "from", source, "within", size, "default", fallback, tail @ ..] => {
                let (obj, key) = source.split_once('.').ok_or("expected a mapping and key")?;
                identifier(key)?;
                locals(s, method, obj, stmt.start_byte())?;
                let limit = size
                    .parse::<usize>()
                    .ok()
                    .filter(|n| (2..=4096).contains(n))
                    .ok_or("expected a text width from 2 to 4096")?;
                lines.push_str(&format!("{name} = \" \".join(str({obj}.get({}) or {}).split())\n{indent}if len({name}) > {limit}:\n{indent}    {name} = {name}[:{}] + \"…\"\n{indent}",json_str(key)?,json_str(fallback)?,limit-1));
                tail
            }
            _ => return Err("expected a formatter or bounded text field".into()),
        };
        inputs = match tail {
            [] => &[],
            ["and", more @ ..] if !more.is_empty() => more,
            _ => return Err("separate fields with 'and'".into()),
        };
    }
    for field in fields.difference(&defined) {
        locals(s, method, field, stmt.start_byte())?;
    }
    if s.get(arg) == output {
        if !s.text[..stmt.start_byte()].ends_with(&lines)
            || drop.is_some_and(|n| contains(s, method, n))
        {
            return Err("partially updated display".into());
        }
        return Ok(vec![]);
    }
    if defined.iter().any(|name| contains(s, method, name))
        || nodes(arg, "comment").next().is_some()
    {
        return Err("display field already used or message contains comments".into());
    }
    let mut edits = vec![Edit::replace(arg, output)];
    if !lines.is_empty() {
        edits.push(Edit::insert(stmt.start_byte(), lines));
    }
    if let Some(old) = drop {
        let assignment = stmt
            .prev_named_sibling()
            .and_then(|n| n.named_child(0))
            .filter(|n| n.kind() == "assignment" && s.is(*n, "left", old))
            .ok_or("expected preceding assignment")?;
        let lookup = field(assignment, "right")?;
        if !s.is(field(lookup, "function")?, "attribute", "get")
            || !contains(s, arg, old)
            || fields.contains(old)
            || nodes(method, "identifier").any(|n| {
                s.get(n) == old
                    && (n.start_byte() < assignment.start_byte() || n.end_byte() > arg.end_byte())
            })
        {
            return Err("only remove a single-use lookup for this message".into());
        }
        edits.push(Edit {
            range: s.line(assignment)?,
            value: String::new(),
        });
    }
    Ok(edits)
}
