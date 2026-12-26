//! Account for Python acquisitions in a private factory or in a with clause.
//! Require each visible factory use to enter a synchronous context before
//! changing what it returns. Keep setup outside the transaction.
use crate::{evidence::Evidence, source::*};
use std::collections::BTreeMap;
use tree_sitter::Node;

pub(super) fn acquisitions<'a>(
    s: &'a Source<'_>,
    acquire: &'a str,
) -> impl Iterator<Item = Node<'a>> {
    nodes(s.root(), "call").filter(move |n| {
        s.is(*n, "function", acquire)
            && n.parent().is_some_and(|p| {
                p.kind() == "assignment" && p.child_by_field_name("right") == Some(*n)
            })
    })
}

fn consumers(s: &Source<'_>, graph: &mut Evidence, factory: Node<'_>) -> Result<()> {
    let name_node = field(factory, "name")?;
    let name = s.get(name_node);
    let class = enclosing(factory, "class_definition");
    if !name.starts_with('_')
        || name.starts_with("__")
        || enclosing(factory, "function_definition").is_some()
        || class.is_some_and(|c| c.parent() != Some(s.root()))
    {
        return Err("expected a private module function or method".into());
    }
    let callee = match class {
        Some(_) => format!("self.{name}"),
        None => name.to_owned(),
    };
    let mut uses = 0;
    for reference in nodes(s.root(), "identifier").filter(|n| *n != name_node && s.get(*n) == name)
    {
        let fail = || {
            format!(
                "expected direct with use of {callee} on line {}",
                reference.start_position().row + 1
            )
        };
        let call = enclosing(reference, "call").ok_or_else(fail)?;
        if !s.is(call, "function", &callee)
            || !field(call, "function")?
                .byte_range()
                .contains(&reference.start_byte())
            || enclosing(call, "class_definition") != class
            || enclosing(call, "function_definition") == Some(factory)
        {
            return Err(fail());
        }
        let mut value = call.parent().ok_or_else(fail)?;
        if value.kind() == "as_pattern" {
            value = value.parent().ok_or_else(fail)?;
        }
        let statement = enclosing(value, "with_statement").ok_or_else(fail)?;
        if value.kind() != "with_item" || !s.get(statement).starts_with("with ") {
            return Err(fail());
        }
        s.check_reachable(call)?;
        uses += 1;
        graph.observe(
            "CodeHandleUse",
            &[
                ("factory", name),
                ("line", &(call.start_position().row + 1).to_string()),
            ],
        )?;
    }
    if uses == 0 {
        return Err("no local context manager use for this handle".into());
    }
    Ok(())
}

fn import(
    s: &Source<'_>,
    symbol: &str,
    module: &str,
    owner: Node<'_>,
    managed: bool,
    edits: &mut Vec<Edit>,
) -> Result<()> {
    let declaration = format!("from {module} import {symbol}");
    let existing = children(s.root())
        .into_iter()
        .find(|n| s.get(*n) == declaration && n.end_byte() < owner.start_byte());
    for n in nodes(s.root(), "identifier").filter(|n| s.get(*n) == symbol) {
        let binding = enclosing(n, "import_from_statement");
        if existing.is_some() && binding == existing {
            continue;
        }
        // Repeating the same import in another local scope is harmless.
        // Aliases, assignments and parameters still veto the operation.
        if symbol == "closing" && binding.is_some_and(|node| s.get(node) == declaration) {
            continue;
        }
        let allowed = if symbol == "closing" {
            n.parent()
                .is_some_and(|p| p.kind() == "call" && s.is(p, "function", symbol))
                && enclosing(n, "with_item").is_some()
        } else {
            owner.byte_range().contains(&n.start_byte())
                && (enclosing(n, "decorator").is_some() || enclosing(n, "type").is_some())
        };
        let local_import = || {
            enclosing(n, "function_definition")
                .and_then(|f| f.child_by_field_name("body"))
                .is_some_and(|body| {
                    children(body)
                        .iter()
                        .any(|stmt| stmt.end_byte() < n.start_byte() && s.get(*stmt) == declaration)
                })
        };
        if allowed && (managed || (symbol == "closing" && (existing.is_some() || local_import()))) {
            continue;
        }
        return Err(format!("cannot establish a unique binding for {symbol}"));
    }
    if existing.is_none() {
        if managed {
            return Err(format!("missing import for {symbol}"));
        }
        let start = children(s.root())
            .into_iter()
            .find(|n| {
                !matches!(n.kind(), "comment" | "future_import_statement")
                    && !(n.kind() == "expression_statement"
                        && n.named_child(0).is_some_and(|c| c.kind() == "string"))
            })
            .ok_or("missing module body")?;
        edits.push(Edit::insert(start.start_byte(), format!("{declaration}\n")));
    }
    Ok(())
}

// Limit reindentation to single-line configuration of this handle.
// Never move a rebinding, control transfer or multiline literal into a try.
fn setup(s: &Source<'_>, n: Node<'_>, handle: &str) -> Result<()> {
    let reject = "expected only straight-line configuration of the acquired handle";
    let expr = n
        .named_child(0)
        .filter(|_| {
            n.kind() == "expression_statement"
                && n.named_child_count() == 1
                && n.start_position().row == n.end_position().row
        })
        .ok_or(reject)?;
    let target = match expr.kind() {
        "call" => field(expr, "function")?,
        "assignment" => field(expr, "left")?,
        _ => return Err(reject.into()),
    };
    if target.kind() != "attribute"
        || !s.is(target, "object", handle)
        || s.is(target, "attribute", "close")
        || nodes(expr, "identifier")
            .filter(|id| s.get(*id) == handle)
            .count()
            != 1
        || ["yield", "await", "named_expression", "lambda", "assignment"]
            .iter()
            .any(|kind| nodes(expr, kind).any(|v| v != expr))
    {
        return Err(reject.into());
    }
    s.line(n)?;
    Ok(())
}

pub(super) fn close(s: &Source<'_>, graph: &mut Evidence, acquire: &str) -> Result<Vec<Edit>> {
    for part in acquire.split('.') {
        identifier(part)?;
    }
    let call = graph.one("handle acquisition", acquisitions(s, acquire))?;
    let factory = enclosing(call, "function_definition").ok_or("expected a handle factory")?;
    if !s.get(factory).starts_with("def ") {
        return Err("expected a synchronous factory".into());
    }
    let body = field(factory, "body")?;
    let statements = children(body);
    let [assignment, rest @ ..] = statements.as_slice() else {
        return Err("empty handle factory".into());
    };
    let binding = call.parent().ok_or("missing assignment")?;
    let lhs = field(binding, "left")?;
    if assignment.kind() != "expression_statement"
        || binding.parent() != Some(*assignment)
        || lhs.kind() != "identifier"
    {
        return Err("expected a single handle binding as the first statement".into());
    }
    let handle = identifier(s.get(lhs))?;
    let alias = format!("{handle}_value");
    let owner = factory
        .parent()
        .filter(|p| p.kind() == "decorated_definition");
    let managed = owner.is_some();
    let definition = owner.unwrap_or(factory);
    let top_level = enclosing(factory, "class_definition")
        .map(|class| field(class, "body"))
        .transpose()?
        .unwrap_or_else(|| s.root());
    if definition.parent() != Some(top_level) {
        return Err("expected a direct module or class declaration".into());
    }
    s.check_reachable(definition)?;
    consumers(s, graph, factory)?;
    let mut edits = vec![];
    import(
        s,
        "contextmanager",
        "contextlib",
        definition,
        managed,
        &mut edits,
    )?;
    if let Some(result) = factory.child_by_field_name("return_type") {
        import(
            s,
            "Iterator",
            "collections.abc",
            definition,
            managed,
            &mut edits,
        )?;
        let annotation = s.get(result);
        if managed {
            if !annotation.starts_with("Iterator[") {
                return Err("expected an iterator annotation".into());
            }
        } else {
            if annotation.contains(['\n', '#']) {
                return Err("complex return type".into());
            }
            edits.push(Edit::replace(result, format!("Iterator[{annotation}]")));
        }
    }
    let indent = s.indent(definition)?;
    let outer = s.indent(*assignment)?;
    let step = outer
        .strip_prefix(indent)
        .filter(|unit| !unit.is_empty())
        .ok_or("invalid indentation")?;
    let inner = format!("{outer}{step}");
    let transaction = format!("with {handle} as {alias}:\n{inner}{step}yield {alias}");
    let release = format!("finally:\n{inner}{handle}.close()");
    let setup_count;
    if let Some(decorated) = owner {
        let [guard] = rest else {
            return Err("expected one guarded transaction".into());
        };
        let parts = children(*guard);
        let [block, cleanup] = parts.as_slice() else {
            return Err("expected try and finally".into());
        };
        if decorated.named_child_count() != 2
            || !decorated
                .named_child(0)
                .is_some_and(|d| s.get(d) == "@contextmanager")
            || guard.kind() != "try_statement"
            || block.kind() != "block"
            || s.get(*cleanup) != release
        {
            return Err("cannot verify release on every exit".into());
        }
        let rows = children(*block);
        let (last, setup_rows) = rows.split_last().ok_or("missing transaction")?;
        if s.get(*last) != transaction {
            return Err("cannot verify transaction and yield".into());
        }
        for &n in setup_rows {
            setup(s, n, handle)?;
        }
        setup_count = setup_rows.len();
    } else {
        let (returned, setup_rows) = rest.split_last().ok_or("missing returned handle")?;
        if returned.kind() != "return_statement"
            || returned.named_child_count() != 1
            || !returned.named_child(0).is_some_and(|v| s.get(v) == handle)
            || nodes(factory, "identifier").any(|n| s.get(n) == alias)
        {
            return Err("expected a direct return and a fresh transaction binding".into());
        }
        let start = s.line(*assignment)?.end;
        s.line(*returned)?;
        let mut guarded = format!("{outer}try:\n");
        for &n in setup_rows {
            setup(s, n, handle)?;
            guarded.push_str(&format!("{inner}{}\n", s.get(n)));
        }
        setup_count = setup_rows.len();
        guarded.push_str(&format!("{inner}{transaction}\n{outer}{release}"));
        edits.push(Edit::insert(
            factory.start_byte(),
            format!("@contextmanager\n{indent}"),
        ));
        edits.push(Edit {
            range: start..returned.end_byte(),
            value: guarded,
        });
    }
    graph.observe(
        "CodeHandleLifetime",
        &[
            ("acquire", acquire),
            ("handle", handle),
            ("setup_statements", &setup_count.to_string()),
            ("release", "close"),
            ("phase", if managed { "guarded" } else { "unprotected" }),
        ],
    )?;
    Ok(edits)
}

pub(super) fn direct_calls<'a>(
    s: &'a Source<'_>,
    acquire: &'a str,
    standalone: bool,
) -> impl Iterator<Item = Node<'a>> {
    nodes(s.root(), "call").filter(move |n| {
        s.is(*n, "function", acquire)
            && enclosing(*n, "with_item").is_some()
            && (!standalone || single_context(s, *n))
    })
}

// Standalone scope deliberately excludes compound statements and calls
// inside other managers. Include our own expanded pair for rechecking.
fn single_context(s: &Source<'_>, call: Node<'_>) -> bool {
    let Some(clause) = enclosing(call, "with_clause") else {
        return false;
    };
    let Some(first) = clause.named_child(0) else {
        return false;
    };
    let Some(pattern) = first.child_by_field_name("value") else {
        return false;
    };
    if pattern.kind() != "as_pattern" {
        return false;
    }
    match clause.named_child_count() {
        1 => pattern.named_child(0) == Some(call),
        2 => {
            first.byte_range().contains(&call.start_byte())
                && pattern
                    .named_child(0)
                    .is_some_and(|n| n.kind() == "call" && s.is(n, "function", "closing"))
                && pattern
                    .child_by_field_name("alias")
                    .is_some_and(|n| s.get(n).starts_with("_managed_"))
        }
        _ => false,
    }
}

// Enter the original object inside closing(). Its __enter__ is free to
// return another object. The body must still receive that exact value.
pub(super) fn direct(
    s: &Source<'_>,
    graph: &mut Evidence,
    acquire: &str,
    standalone: bool,
) -> Result<Vec<Edit>> {
    for part in acquire.split('.') {
        identifier(part)?;
    }
    let mut edits = Vec::new();
    let mut temporaries = BTreeMap::new();
    let mut first = None;
    let mut guarded = false;
    for (i, call) in direct_calls(s, acquire, standalone).enumerate() {
        if i >= 64 {
            return Err("expected at most 64 direct contexts".into());
        }
        first.get_or_insert(call);
        s.check_reachable(call)?;
        let clause = enclosing(call, "with_clause").ok_or("missing with clause")?;
        let statement = enclosing(clause, "with_statement").ok_or("missing with statement")?;
        if !s.get(statement).starts_with("with ") {
            return Err("expected synchronous context management".into());
        }
        let items = children(clause);
        let last = *items.last().ok_or("missing with item")?;
        let binding = field(field(last, "value")?, "alias")?;
        let name = identifier(s.get(binding))?;
        let temp = format!("_managed_{name}");
        let raw = s.get(call);
        let managed = format!("closing({raw}) as {temp}, {temp} as {name}");
        let prior = s.get(clause);
        let already = items.len() == 2 && prior == managed;
        if already {
            guarded = true;
        } else if items.len() == 1 && prior == format!("{raw} as {name}") {
            edits.push(Edit::replace(clause, managed));
        } else {
            return Err("expected a single named context with no wrappers".into());
        }
        *temporaries.entry(temp).or_insert(0usize) += if already { 2 } else { 0 };
        graph.observe(
            "CodeDirectHandle",
            &[
                ("acquire", acquire),
                ("binding", name),
                ("scope", if standalone { "standalone" } else { "direct" }),
                ("line", &(call.start_position().row + 1).to_string()),
                ("phase", if already { "guarded" } else { "unprotected" }),
            ],
        )?;
    }
    let first = first.ok_or("no matching direct acquisition")?;
    for id in nodes(s.root(), "identifier") {
        if let Some(expected) = temporaries.get_mut(s.get(id)) {
            *expected = expected
                .checked_sub(1)
                .ok_or("handle temporary would shadow an existing name")?;
        }
    }
    import(s, "closing", "contextlib", first, guarded, &mut edits)?;
    Ok(edits)
}
