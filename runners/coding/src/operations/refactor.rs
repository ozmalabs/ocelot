//! Refactor an existing Python implementation without copying it into a
//! demonstration. Recheck the interface and every captured operand after
//! all subsequent edits to the worker have been composed.
use super::{
    blocks::{binds, python_label},
    python::function,
};
use crate::{evidence::Evidence, sha, source::*};
use std::collections::BTreeSet;
use tree_sitter::Node;

fn plain<'a>(s: &'a Source<'_>, g: &mut Evidence, name: &str) -> Result<Node<'a>> {
    let f = function(s, g, name)?;
    if f.parent() != Some(s.root()) || !s.get(f).starts_with("def ") || !s.indent(f)?.is_empty() {
        return Err("expected a plain module-level function".into());
    }
    if nodes(s.root(), "identifier").any(|id| {
        s.get(id) == name
            && binds(id)
            && id.parent() != Some(f)
            && enclosing(id, "function_definition").is_none()
    }) {
        return Err("module function is rebound".into());
    }
    Ok(f)
}

fn fresh(s: &Source<'_>, scope: Node<'_>, name: &str) -> Result<()> {
    identifier(name)?;
    if nodes(scope, "identifier").any(|id| s.get(id) == name && !python_label(id)) {
        return Err(format!("expected a fresh name, found {name}"));
    }
    Ok(())
}

fn tag<'a>(
    s: &'a Source<'_>,
    g: &mut Evidence,
    f: Node<'a>,
    callee: &str,
    message: &str,
) -> Result<Node<'a>> {
    let chosen = g.one(
        "standalone call with the requested message",
        nodes(field(f, "body")?, "call").filter(|&call| {
            if !s.is(call, "function", callee) || enclosing(call, "function_definition") != Some(f)
            {
                return false;
            }
            let Some(args) = call.child_by_field_name("arguments") else {
                return false;
            };
            children(args).last().is_some_and(|&last| {
                last.kind() == "string"
                    && [format!("'{message}'"), format!("\"{message}\"")]
                        .contains(&s.get(last).to_owned())
            })
        }),
    )?;
    let statement = chosen
        .parent()
        .filter(|n| n.kind() == "expression_statement" && n.named_child_count() == 1)
        .ok_or("the check must be a standalone call")?;
    s.line(statement)?;
    if [
        "await",
        "yield",
        "lambda",
        "named_expression",
        "for_in_clause",
        "comment",
        "interpolation",
    ]
    .iter()
    .any(|kind| nodes(chosen, kind).next().is_some())
        || nodes(chosen, "string").any(|n| s.get(n).contains('\n'))
    {
        return Err(
            "extract only a synchronous expression without local scopes or multiline literals"
                .into(),
        );
    }
    Ok(statement)
}

/// An expression may depend on locals in the containing function and
/// names bound at module scope. Pass locals as names, preserving the
/// short-circuit evaluation of e.g. field reads inside the check.
fn captures<'a>(
    s: &Source<'a>,
    f: Node<'_>,
    expression: Node<'_>,
    site: Node<'_>,
) -> Result<Vec<&'a str>> {
    let mut captured = vec![];
    let params = field(f, "parameters")?;
    let body = field(f, "body")?;
    let globals: BTreeSet<_> = nodes(s.root(), "identifier")
        .filter(|&id| {
            id.parent().is_some_and(|decl| {
                matches!(decl.kind(), "function_definition" | "class_definition")
                    && decl.child_by_field_name("name") == Some(id)
                    && decl.parent() == Some(s.root())
            }) || binds(id)
                && enclosing(id, "function_definition").is_none()
                && enclosing(id, "class_definition").is_none()
        })
        .map(|id| s.get(id))
        .collect();
    if [
        "global_statement",
        "nonlocal_statement",
        "named_expression",
        "delete_statement",
        "match_statement",
    ]
    .iter()
    .any(|k| nodes(body, k).next().is_some())
    {
        return Err("unsupported dynamic binding in the owner".into());
    }
    for id in nodes(expression, "identifier").filter(|&n| !python_label(n)) {
        let name = s.get(id);
        if captured.contains(&name) {
            continue;
        }
        let param = children(params).into_iter().any(|p| {
            s.get(p) == name
                || s.is(p, "name", name)
                || p.kind() == "typed_parameter"
                    && p.named_child(0).is_some_and(|v| s.get(v) == name)
        });
        let mut local = false;
        let mut available = param;
        for binding in nodes(body, "identifier").filter(|&n| {
            s.get(n) == name && !python_label(n) && enclosing(n, "function_definition") == Some(f)
        }) {
            let Some(parent) = binding.parent() else {
                continue;
            };
            if matches!(
                parent.kind(),
                "as_pattern_target" | "pattern_list" | "tuple_pattern" | "list_pattern"
            ) {
                return Err(format!("ambiguous unpacking for {name}"));
            }
            if !binds(binding) {
                continue;
            }
            local = true;
            if parent.kind() == "assignment" && parent.end_byte() < site.start_byte() {
                let block = enclosing(parent, "block");
                available |=
                    std::iter::successors(site.parent(), |p| p.parent()).any(|p| Some(p) == block);
            }
            if parent.kind() == "for_statement" {
                available |=
                    std::iter::successors(site.parent(), |p| p.parent()).any(|p| p == parent);
            }
        }
        if available {
            captured.push(name);
        } else if local
            || !globals.contains(name)
                && !matches!(
                    name,
                    "len"
                        | "min"
                        | "max"
                        | "abs"
                        | "all"
                        | "any"
                        | "type"
                        | "isinstance"
                        | "int"
                        | "str"
                        | "bool"
                        | "tuple"
                        | "list"
                        | "dict"
                        | "set"
                        | "getattr"
                        | "hasattr"
                        | "sum"
                )
        {
            return Err(format!(
                "cannot establish where {name} is bound before this call"
            ));
        }
    }
    if captured.is_empty() || captured.len() > 12 {
        return Err("expected 1–12 live inputs to the extracted check".into());
    }
    Ok(captured)
}

fn relative(s: &Source<'_>, stmt: Node<'_>) -> Result<String> {
    let indent = s.indent(stmt)?;
    let mut lines = s.get(stmt).lines();
    let mut text = lines.next().ok_or("empty check")?.to_owned();
    for line in lines {
        text.push('\n');
        text.push_str(
            line.strip_prefix(indent)
                .ok_or("continuation extends outside the original indent")?,
        );
    }
    Ok(text)
}

pub(super) fn lift(
    s: &Source<'_>,
    g: &mut Evidence,
    callee: &str,
    message: &str,
    helper: &str,
    owner: &str,
) -> Result<Vec<Edit>> {
    for name in [callee, helper, owner] {
        identifier(name)?;
    }
    if helper == callee || helper == owner || message.contains(['\\', '\n']) {
        return Err("expected a fresh helper and plain message".into());
    }
    let f = plain(s, g, owner)?;
    let installed = nodes(s.root(), "function_definition").any(|n| s.is(n, "name", helper));
    let (statement, site, existing) = if installed {
        let def = plain(s, g, helper)?;
        let statement = tag(s, g, def, callee, message)?;
        if children(field(def, "body")?) != [statement]
            || nodes(f, "string").any(|n| s.get(n).trim_matches(['\'', '"']) == message)
        {
            return Err("the check must occur only in the extracted helper".into());
        }
        let site = g.one(
            "use of the extracted helper",
            nodes(f, "call").filter(|&c| {
                s.is(c, "function", helper) && enclosing(c, "function_definition") == Some(f)
            }),
        )?;
        let site = site
            .parent()
            .filter(|n| n.kind() == "expression_statement")
            .ok_or("expected a standalone helper call")?;
        (statement, site, Some(def))
    } else {
        fresh(s, s.root(), helper)?;
        let statement = tag(s, g, f, callee, message)?;
        (statement, statement, None)
    };
    s.check_reachable(site)?;
    let inputs = captures(s, f, statement, site)?.join(", ");
    let code = relative(s, statement)?;
    let call = format!("{helper}({inputs})");
    let helper_text = format!("def {call}:\n    {}", code.replace('\n', "\n    "));
    g.operands(&sha(&helper_text), None)?;
    g.export_function(helper, &inputs)?;
    g.observe(
        "CodeExtractedCheck",
        &[("owner", owner), ("name", helper), ("parameters", &inputs)],
    )?;
    if let Some(def) = existing {
        if s.get(def) != helper_text
            || s.get(site) != call
            || nodes(f, "identifier").any(|id| s.get(id) == helper && binds(id))
        {
            return Err(
                "an existing helper or its arguments differ from the selected check".into(),
            );
        }
        return Ok(vec![]);
    }
    Ok(vec![
        Edit::insert(f.start_byte(), format!("{helper_text}\n\n\n")),
        Edit::replace(statement, call),
    ])
}

struct Interface<'a> {
    positional: Vec<&'a str>,
    named: Vec<&'a str>,
}

impl<'a> Interface<'a> {
    fn read(s: &Source<'a>, f: Node<'_>) -> Result<Self> {
        let mut positional = vec![];
        let mut named = vec![];
        let mut keyword = false;
        let mut seen = BTreeSet::new();
        if f.child_by_field_name("return_type").is_some() {
            return Err("supply an unannotated function".into());
        }
        for arg in children(field(f, "parameters")?) {
            match arg.kind() {
                "keyword_separator" if !keyword => {
                    keyword = true;
                    continue;
                }
                "identifier" if seen.insert(s.get(arg)) => {}
                _ => {
                    return Err(
                        "use distinct ordinary or keyword-only arguments without defaults".into(),
                    )
                }
            }
            if keyword {
                named.push(s.get(arg));
            } else {
                positional.push(s.get(arg));
            }
        }
        if seen.is_empty() || seen.len() > 32 {
            return Err("supply one to 32 parameters".into());
        }
        Ok(Self { positional, named })
    }

    fn signature(&self, name: &str, switch: Option<&str>) -> String {
        let mut parts = self.positional.clone();
        if !self.named.is_empty() || switch.is_some() {
            parts.push("*");
        }
        parts.extend(self.named.iter().copied());
        parts.extend(switch);
        let plain = parts.join(", ");
        if plain.len() + name.len() <= 90 {
            format!("def {name}({plain}):")
        } else {
            format!("def {name}(\n    {},\n):", parts.join(",\n    "))
        }
    }

    fn call(&self, work: &str, flag: &str, value: &str) -> String {
        let mut args: Vec<_> = self.positional.iter().map(|x| x.to_string()).collect();
        args.extend(self.named.iter().map(|name| format!("{name}={name}")));
        args.push(format!("{flag}={value}"));
        let flat = args.join(", ");
        if flat.len() + work.len() <= 84 {
            format!("return {work}({flat})")
        } else {
            format!(
                "return {work}(\n        {},\n    )",
                args.join(",\n        ")
            )
        }
    }
}

fn implementation<'a>(s: &Source<'_>, f: Node<'a>) -> Result<(Node<'a>, Option<Node<'a>>)> {
    let body = field(f, "body")?;
    let mut statements = children(body).into_iter();
    let first = statements.next().ok_or("empty function")?;
    let doc = first.kind() == "expression_statement"
        && first
            .named_child(0)
            .is_some_and(|n| n.kind() == "string" && nodes(n, "interpolation").next().is_none());
    let start = if doc {
        statements.next().ok_or("missing implementation")?
    } else {
        first
    };
    if s.indent(start)? != "    " {
        return Err("use a separate body with four-space indentation".into());
    }
    Ok((start, doc.then_some(first)))
}

/// Keep the old public interface. Move the implementation once and generate
/// two wrappers that differ only in the value of a new keyword-only flag.
pub(super) fn split(
    s: &Source<'_>,
    g: &mut Evidence,
    original: &str,
    variant: &str,
    worker: &str,
    flag: &str,
) -> Result<Vec<Edit>> {
    let names = [original, variant, worker, flag];
    for name in names {
        identifier(name)?;
    }
    if names.into_iter().collect::<BTreeSet<_>>().len() != 4 {
        return Err("use four distinct names".into());
    }
    let f = plain(s, g, original)?;
    let interface = Interface::read(s, f)?;
    let (first, doc) = implementation(s, f)?;
    if interface
        .positional
        .iter()
        .chain(&interface.named)
        .any(|&name| name == flag || name == worker || name == variant)
    {
        return Err("a new name would mask an existing parameter".into());
    }
    let original_call = interface.call(worker, flag, "False");
    let variant_body = format!(
        "{}\n    {}",
        interface.signature(variant, None),
        interface.call(worker, flag, "True")
    );
    let worker_start = interface.signature(worker, Some(flag));
    let prior = &s.text[f.start_byte()..first.start_byte()];
    let header = format!("{prior}{original_call}\n\n\n{variant_body}\n\n\n{worker_start}\n    ");
    g.operands(&sha(&header), None)?;
    g.publish(worker, "switch", flag)?;
    g.observe(
        "CodeFunctionVariant",
        &[
            ("owner", original),
            ("variant", variant),
            ("worker", worker),
            ("flag", flag),
            (
                "docstring",
                if doc.is_some() { "preserved" } else { "absent" },
            ),
        ],
    )?;
    let others = nodes(s.root(), "function_definition")
        .filter(|&n| s.is(n, "name", variant) || s.is(n, "name", worker))
        .count();
    if others != 0 {
        let entry = plain(s, g, variant)?;
        let implementation = plain(s, g, worker)?;
        if s.get(entry) != variant_body
            || s.get(first) != original_call
            || first.end_byte() != f.end_byte()
            || !s
                .get(implementation)
                .starts_with(&format!("{worker_start}\n    "))
        {
            return Err("entry points or shared implementation have changed shape".into());
        }
        if nodes(field(implementation, "body")?, "identifier")
            .any(|id| s.get(id) == flag && binds(id))
        {
            return Err("the new switch is rebound in the shared body".into());
        }
        return Ok(vec![]);
    }
    fresh(s, s.root(), variant)?;
    fresh(s, s.root(), worker)?;
    fresh(s, f, flag)?;
    let body = field(f, "body")?;
    if ["yield", "global_statement", "nonlocal_statement"]
        .iter()
        .any(|k| nodes(body, k).next().is_some())
        || nodes(body, "identifier").any(|n| {
            matches!(s.get(n), "locals" | "vars" | "super")
                || s.get(n) == original && !python_label(n)
        })
    {
        return Err(
            "a generator, reflective or recursive body cannot be split automatically".into(),
        );
    }
    // Keep the original body literally, including comments and indentation.
    Ok(vec![Edit::insert(
        first.start_byte(),
        format!("{original_call}\n\n\n{variant_body}\n\n\n{worker_start}\n    "),
    )])
}

pub(super) fn import(
    s: &Source<'_>,
    g: &mut Evidence,
    name: &str,
    module: &str,
    peer: &str,
) -> Result<Vec<Edit>> {
    let sibling = module
        .strip_prefix('.')
        .ok_or("specify an explicit sibling module such as .helpers")?;
    for word in [sibling, name, peer] {
        identifier(word)?;
    }
    if peer == name {
        return Err("select a different existing import as the anchor".into());
    }
    g.use_sibling(sibling, name)?;
    let stmt = g.one(
        "sibling import",
        children(s.root())
            .into_iter()
            .filter(|&n| n.kind() == "import_from_statement" && s.is(n, "module_name", module)),
    )?;
    let mut cursor = stmt.walk();
    let members: Vec<_> = stmt.children_by_field_name("name", &mut cursor).collect();
    let anchor = g.one(
        "imported peer",
        members.iter().copied().filter(|&n| s.get(n) == peer),
    )?;
    let existing = members.iter().filter(|&&n| s.get(n) == name).count();
    if existing > 1
        || nodes(s.root(), "identifier").any(|n| {
            s.get(n) == name && binds(n) && enclosing(n, "import_from_statement") != Some(stmt)
        })
    {
        return Err("the imported helper would be shadowed".into());
    }
    if existing == 1 {
        if !members
            .windows(2)
            .any(|pair| pair[0] == anchor && s.get(pair[1]) == name)
        {
            return Err("the helper already appears in another import position".into());
        }
        return Ok(vec![]);
    }
    fresh(s, s.root(), name)?;
    Ok(vec![Edit::insert(anchor.end_byte(), format!(", {name}"))])
}
