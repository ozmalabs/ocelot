//! Extract a complete statement suffix into an instance method. Validate
//! the same interface again after any subsequent changes to that method.
use super::{
    blocks::{binds, python_label},
    fields::key,
    regression::public,
};
use crate::{evidence::Evidence, sha, source::*};
use std::collections::BTreeSet;
use tree_sitter::Node;

#[derive(Default)]
struct Options<'a> {
    order: Option<Vec<&'a str>>,
    repeat: Option<&'a str>,
    extra: Option<(&'a str, &'a str)>,
}

impl<'a> Options<'a> {
    fn read(mut args: &[&'a str]) -> Result<Self> {
        let mut options = Self::default();
        if let ["taking", names, rest @ ..] = args {
            options.order = Some(names.split(',').map(identifier).collect::<Result<_>>()?);
            args = rest;
        }
        if let ["repeating", local, rest @ ..] = args {
            options.repeat = Some(identifier(local)?);
            args = rest;
        }
        if let ["with", name, value, rest @ ..] = args {
            options.extra = Some((public(name)?, identifier(value)?));
            args = rest;
        }
        if !args.is_empty() {
            return Err(
                "expected taking names, repeating a local or with a parameter and initial label"
                    .into(),
            );
        }
        Ok(options)
    }
}

pub(super) fn owner<'n>(s: &'n Source<'_>, g: &mut Evidence, class: &str) -> Result<Node<'n>> {
    let c = top_level(s, g, class)?;
    if c.child_by_field_name("superclasses").is_some() {
        return Err("use a top-level class without a decorator or bases".into());
    }
    Ok(c)
}

pub(super) fn top_level<'n>(s: &'n Source<'_>, g: &mut Evidence, class: &str) -> Result<Node<'n>> {
    identifier(class)?;
    let c = g.one(
        &format!("class {class}"),
        nodes(s.root(), "class_definition").filter(|n| s.is(*n, "name", class)),
    )?;
    if c.parent() != Some(s.root()) {
        return Err("use a top-level class without a decorator or bases".into());
    }
    if nodes(c, "identifier").any(|id| {
        matches!(
            s.get(id),
            "__getattribute__" | "__getattr__" | "__setattr__" | "__slots__"
        ) && declares(id)
    }) {
        return Err("class customizes access to instance attributes".into());
    }
    Ok(c)
}

pub(super) fn method<'n>(
    s: &Source<'_>,
    g: &mut Evidence,
    c: Node<'n>,
    name: &str,
) -> Result<Node<'n>> {
    identifier(name)?;
    let f = g.one(
        &format!("method {name}"),
        nodes(c, "function_definition")
            .filter(|&n| s.is(n, "name", name) && enclosing(n, "class_definition") == Some(c)),
    )?;
    if f.parent() != Some(field(c, "body")?)
        || !s.get(f).starts_with("def ")
        || nodes(c, "attribute").any(|n| {
            s.is(n, "object", "self")
                && s.is(n, "attribute", name)
                && n.parent().is_some_and(|p| {
                    p.kind() == "delete_statement"
                        || p.child_by_field_name("left") == Some(n)
                            && matches!(
                                p.kind(),
                                "assignment"
                                    | "augmented_assignment"
                                    | "for_statement"
                                    | "for_in_clause"
                            )
                })
        })
        || field(f, "parameters")?
            .named_child(0)
            .is_none_or(|v| s.get(v) != "self")
        || nodes(c, "identifier").any(|n| {
            s.get(n) == name
                && binds(n)
                && n.parent() != Some(f)
                && enclosing(n, "function_definition").is_none()
        })
    {
        return Err(format!(
            "expected a unique, undecorated instance method {name}"
        ));
    }
    s.check_reachable(f)?;
    Ok(f)
}

pub(super) fn assignment<'n>(stmt: Node<'n>) -> Option<(Node<'n>, Node<'n>)> {
    let item = stmt.named_child(0)?;
    if stmt.kind() != "expression_statement"
        || item.kind() != "assignment"
        || item.named_child_count() != 2
    {
        return None;
    }
    let left = item.child_by_field_name("left")?;
    let right = item.child_by_field_name("right")?;
    (left.kind() == "identifier" && right.kind() != "assignment").then_some((left, right))
}

pub(super) fn parameters<'s>(s: &Source<'s>, f: Node<'_>) -> Result<Vec<&'s str>> {
    let mut names = vec![];
    for param in children(field(f, "parameters")?) {
        let n = match param.kind() {
            "identifier" => param,
            "keyword_separator" => continue,
            "default_parameter" | "typed_default_parameter" => field(param, "name")?,
            "typed_parameter" => param.named_child(0).ok_or("unbound parameter")?,
            _ => return Err("unsupported parameter in extracted method".into()),
        };
        let id = identifier(s.get(n))?;
        if names.contains(&id) {
            return Err(format!("repeated parameter {id}"));
        }
        names.push(id);
    }
    Ok(names)
}

pub(crate) fn declares(n: Node<'_>) -> bool {
    binds(n)
        || n.parent().is_some_and(|p| {
            matches!(
                p.kind(),
                "as_pattern_target"
                    | "pattern_list"
                    | "list_pattern"
                    | "tuple_pattern"
                    | "list_splat_pattern"
                    | "dictionary_splat_pattern"
            ) || (matches!(p.kind(), "augmented_assignment" | "for_in_clause")
                && p.child_by_field_name("left") == Some(n))
                || (p.kind() == "typed_default_parameter"
                    && p.child_by_field_name("name") == Some(n))
        })
}

pub(super) fn supported(s: &Source<'_>, f: Node<'_>) -> Result<()> {
    for kind in [
        "global_statement",
        "nonlocal_statement",
        "delete_statement",
        "named_expression",
        "yield",
        "await",
        "match_statement",
        "import_statement",
        "import_from_statement",
        "lambda",
        "class_definition",
    ] {
        if nodes(f, kind).next().is_some() {
            return Err(format!("unsupported {kind} in extracted method"));
        }
    }
    if nodes(f, "call").any(|n| {
        n.child_by_field_name("function").is_some_and(|callee| {
            matches!(
                s.get(callee),
                "super" | "locals" | "globals" | "vars" | "eval" | "exec" | "dir"
            )
        })
    }) {
        return Err("refuse a call that may depend on the current frame".into());
    }
    if nodes(field(f, "body")?, "identifier").any(|id| s.get(id) == "self" && declares(id)) {
        return Err("rebound method receiver".into());
    }
    Ok(())
}

/// A requested repeat is limited to a guarded lookup on a value passed
/// to the worker. Keep the original expression at the original point too.
pub(super) fn lookup<'s>(s: &Source<'s>, stmt: Node<'_>) -> Result<(&'s str, &'s str)> {
    let (local, expr) = assignment(stmt).ok_or("expected one guarded field read")?;
    let guard = field(expr, "left")?;
    let read = field(expr, "right")?;
    if expr.kind() != "boolean_operator"
        || !s.is(expr, "operator", "and")
        || guard.kind() != "identifier"
        || read.kind() != "subscript"
        || read.named_child_count() != 2
        || !s.is(read, "value", s.get(guard))
    {
        return Err("only repeat a guarded literal field lookup".into());
    }
    let raw = s.get(field(read, "subscript")?);
    let label = raw
        .strip_prefix('\'')
        .and_then(|v| v.strip_suffix('\''))
        .or_else(|| raw.strip_prefix('"').and_then(|v| v.strip_suffix('"')))
        .ok_or("expected a quoted field name")?;
    identifier(label)?;
    if s.get(local) == s.get(guard) {
        return Err("a lookup must not overwrite its source".into());
    }
    Ok((s.get(local), s.get(guard)))
}

/// Between a read and a second read, allow the operands only in a
/// call-free guard with an early exit. This rules out writes through a
/// subscript, passing the mapping to another function or creating aliases.
pub(super) fn unchanged(s: &Source<'_>, stmts: &[Node<'_>], names: &[&str]) -> bool {
    stmts.iter().all(|&stmt| {
        if !nodes(stmt, "identifier").any(|id| names.contains(&s.get(id)) && !python_label(id)) {
            return true;
        }
        stmt.kind() == "if_statement"
            && stmt.child_by_field_name("alternative").is_none()
            && stmt
                .child_by_field_name("condition")
                .is_some_and(|test| nodes(test, "call").next().is_none())
            && stmt
                .child_by_field_name("consequence")
                .is_some_and(|block| {
                    block.named_child_count() == 1
                        && block.named_child(0).is_some_and(|exit| {
                            matches!(exit.kind(), "return_statement" | "raise_statement")
                        })
                })
    })
}

/// At this boundary every input must be a parameter or the result of a
/// straight-line assignment. An early return or raise introduces no names.
fn available<'s>(s: &Source<'s>, f: Node<'_>, prefix: &[Node<'_>]) -> Result<BTreeSet<&'s str>> {
    let mut locals = parameters(s, f)?.into_iter().collect::<BTreeSet<_>>();
    for &stmt in prefix {
        if stmt.kind() == "comment" {
            continue;
        }
        if let Some((local, _)) = assignment(stmt) {
            locals.insert(s.get(local));
            if !nodes(stmt, "identifier").any(|id| id != local && declares(id)) {
                continue;
            }
        } else if (stmt.kind() == "if_statement" || stmt.kind() == "expression_statement")
            && !nodes(stmt, "identifier").any(declares)
        {
            continue;
        }
        return Err("use an unconditional binding before the extraction boundary".into());
    }
    Ok(locals)
}

struct Interface<'a> {
    args: Vec<&'a str>,
    repeated: Option<&'a str>,
}

/// Put context arguments first. If the method assembles one record from
/// multiple inputs, use the order already visible in that record for them.
/// Ties, duplicate fields and arbitrary expressions retain first-use order.
fn record_order(s: &Source<'_>, tail: &[Node<'_>], args: &mut [&str]) {
    let mut records = tail
        .iter()
        .flat_map(|&stmt| nodes(stmt, "dictionary"))
        .filter_map(|map| {
            let mut names = vec![];
            for pair in children(map) {
                let name = key(s, pair).ok()?;
                if args.contains(&name) && s.is(pair, "value", name) {
                    if names.contains(&name) {
                        return None;
                    }
                    names.push(name);
                }
            }
            (names.len() >= 2).then_some(names)
        });
    if let (Some(fields), None) = (records.next(), records.next()) {
        args.sort_by_key(|k| fields.iter().position(|name| name == k));
    }
}

fn captures<'s>(
    s: &Source<'s>,
    method: Node<'_>,
    prefix: &[Node<'_>],
    tail: &[Node<'_>],
    options: &Options<'_>,
    installed: bool,
) -> Result<Interface<'s>> {
    let locals = available(s, method, prefix)?;
    let front: BTreeSet<_> = prefix
        .iter()
        .flat_map(|&n| nodes(n, "identifier"))
        .filter(|&id| !python_label(id))
        .map(|id| s.get(id))
        .collect();
    let mut args = vec![];
    let extra = options.extra.map(|p| p.0);
    if extra.is_some_and(|v| front.contains(v) || locals.contains(v)) {
        return Err("the new parameter is already in use".into());
    }
    for id in tail
        .iter()
        .flat_map(|&n| nodes(n, "identifier"))
        .filter(|&id| !python_label(id))
    {
        let n = s.get(id);
        if (declares(id) && (locals.contains(n) || front.contains(n) || Some(n) == extra))
            || (!installed && Some(n) == extra)
        {
            return Err(format!("binding {n} crosses the method boundary"));
        }
        if n != "self" && locals.contains(n) && !args.contains(&n) {
            args.push(n);
        }
    }
    let mut repeated = None;
    if let Some(name) = options.repeat {
        let positions = prefix
            .iter()
            .enumerate()
            .filter(|(_, n)| assignment(**n).is_some_and(|(k, _)| s.get(k) == name))
            .collect::<Vec<_>>();
        let [(i, stmt)] = positions.as_slice() else {
            return Err(format!("missing or ambiguous read of {name}"));
        };
        let (_, base) = lookup(s, **stmt)?;
        let before = &prefix[..*i];
        let fresh = before
            .iter()
            .rposition(|&n| assignment(n).is_some_and(|(id, _)| s.get(id) == base))
            .map_or(0, |j| j + 1);
        if !args.contains(&name)
            || !args.contains(&base)
            || !locals.contains(base)
            || !unchanged(s, &before[fresh..], &[base])
            || !unchanged(s, &prefix[i + 1..], &[base, name])
        {
            return Err("the repeated input must be live and unchanged".into());
        }
        args.retain(|&n| n != name);
        repeated = Some(s.get(**stmt));
    }
    if let Some(order) = &options.order {
        if args.len() != order.len() || args.iter().any(|n| !order.contains(n)) {
            return Err(format!(
                "expected exactly the live inputs {}",
                args.join(", ")
            ));
        }
        args.sort_by_key(|k| order.iter().position(|n| n == k));
    } else {
        record_order(s, tail, &mut args);
    }
    if args.len() > 16 {
        return Err("pass at most 16 inputs to the extracted method".into());
    }
    Ok(Interface { args, repeated })
}

fn ends_in_return(mut last: Node<'_>) -> Result<()> {
    while last.kind() == "with_statement" {
        last = children(field(last, "body")?)
            .pop()
            .ok_or("empty context")?;
    }
    if last.kind() != "return_statement" {
        return Err("extract statements ending in an explicit return".into());
    }
    Ok(())
}

pub(super) fn extract(
    s: &Source<'_>,
    g: &mut Evidence,
    qualified: &str,
    first: &str,
    worker: &str,
    args: &[&str],
) -> Result<Vec<Edit>> {
    let (class, entry) = qualified.split_once('.').ok_or("use Class.method")?;
    identifier(first)?;
    if worker.starts_with('_') {
        identifier(worker)?;
    } else {
        public(worker)?;
    }
    let options = Options::read(args)?;
    let c = owner(s, g, class)?;
    let original = method(s, g, c, entry)?;
    supported(s, original)?;
    if entry == worker
        || worker.starts_with("__")
        || worker == "self"
        || nodes(original, "identifier").any(|n| s.get(n) == worker && !python_label(n))
        || nodes(c, "attribute").any(|n| {
            s.is(n, "attribute", worker)
                && n.parent().is_none_or(|p| {
                    p.kind() != "call" || p.child_by_field_name("function") != Some(n)
                })
        })
    {
        return Err("use a fresh worker name".into());
    }
    let installed = if nodes(c, "identifier").any(|n| s.get(n) == worker) {
        let f = method(s, g, c, worker)?;
        if original.next_named_sibling() != Some(f)
            || nodes(f, "identifier").any(|n| s.get(n) == worker && n.parent() != Some(f))
        {
            return Err(format!("conflicting method {worker}"));
        }
        supported(s, f)?;
        Some(f)
    } else {
        None
    };

    let body = children(field(original, "body")?);
    let statements = children(field(installed.unwrap_or(original), "body")?);
    let start = g.one(
        &format!("tail starting at {first}"),
        statements
            .iter()
            .copied()
            .filter(|&n| assignment(n).is_some_and(|(k, _)| s.get(k) == first)),
    )?;
    s.check_reachable(start)?;
    let index = statements
        .iter()
        .position(|&n| n == start)
        .ok_or("missing start")?;
    let prefix = if installed.is_some() {
        &body[..body.len().checked_sub(1).ok_or("missing call")?]
    } else {
        &body[..index]
    };
    let tail = &statements[index..];
    ends_in_return(*tail.last().ok_or("empty tail")?)?;
    let interface = captures(s, original, prefix, tail, &options, installed.is_some())?;
    let mut params = vec!["self"];
    params.extend_from_slice(&interface.args);
    let mut actual = interface.args.join(", ");
    if let Some((name, value)) = options.extra {
        params.push(name);
        if !actual.is_empty() {
            actual.push_str(", ");
        }
        actual.push_str(&format!("'{value}'"));
    }
    let call = format!("return self.{worker}({actual})");
    let outer = s.indent(original)?;
    let inner = s.indent(start)?;
    if inner == outer || !inner.starts_with(outer) || s.indent(body[0])? != inner {
        return Err("use a separate line for each method statement".into());
    }
    s.line(original)?;
    let mut header = format!("def {worker}({}):\n{inner}", params.join(", "));
    if let Some(read) = interface.repeated {
        header.push_str(read);
        header.push('\n');
        header.push_str(inner);
    }
    let boundary = if installed.is_some() {
        body[body.len() - 1]
    } else {
        start
    };
    let frozen = &s.text[original.start_byte()..boundary.start_byte()];
    g.operands(&sha(&format!("{frozen}{call}\n\n{outer}{header}")), None)?;
    g.observe(
        "CodeMethodExtraction",
        &[
            ("method", qualified),
            ("first", first),
            ("worker", worker),
            ("arguments", &actual),
            ("repeat", options.repeat.unwrap_or("")),
        ],
    )?;
    g.publish(worker, "name", worker)?;
    for n in &interface.args {
        g.publish(worker, n, n)?;
    }
    if let Some((name, _)) = options.extra {
        g.publish(worker, "mode", name)?;
    }
    if let Some(f) = installed {
        if index != usize::from(interface.repeated.is_some())
            || s.get(boundary) != call
            || s.text[original.end_byte()..f.start_byte()] != format!("\n\n{outer}")
            || s.text[f.start_byte()..start.start_byte()] != header
        {
            return Err("worker body, interface or call differs from extraction".into());
        }
        return Ok(Vec::new());
    }
    // The body stays byte-for-byte at its existing indentation level.
    Ok(vec![Edit::insert(
        start.start_byte(),
        format!("{call}\n\n{outer}{header}"),
    )])
}
