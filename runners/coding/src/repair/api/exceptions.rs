//! Make an existing exception handler optional. No new exception is
//! caught. Retain earlier specific handlers and an existing finalizer.
use super::*;

pub(super) fn header<'s, 'n>(
    s: &Source<'s>,
    clause: Node<'n>,
) -> Result<(&'s str, Option<&'s str>, Node<'n>)> {
    let block = one(
        children(clause).into_iter().filter(|n| n.kind() == "block"),
        "handler body",
    )?;
    let raw = s.text[clause.start_byte()..block.start_byte()]
        .trim()
        .strip_prefix("except ")
        .and_then(|v| v.strip_suffix(':'))
        .ok_or("expected a named exception")?;
    let (class, name) = match raw.split_once(" as ") {
        Some((class, name)) => (class, Some(identifier(name)?)),
        None => (raw, None),
    };
    Ok((identifier(class)?, name, block))
}

fn resource_tail(s: &Source<'_>, stmt: Node<'_>) -> bool {
    let Some(expr) = stmt
        .named_child(0)
        .filter(|_| stmt.kind() == "expression_statement")
    else {
        return false;
    };
    let saving = expr.kind() == "assignment";
    let call = if saving {
        if !expr
            .child_by_field_name("left")
            .is_some_and(|v| v.kind() == "identifier")
        {
            return false;
        }
        expr.child_by_field_name("right")
    } else {
        Some(expr)
    };
    let Some(call) = call.filter(|n| n.kind() == "call" && s.is(*n, "arguments", "()")) else {
        return false;
    };
    let Ok(callee) = field(call, "function") else {
        return false;
    };
    let Ok(name) = field(callee, "attribute") else {
        return false;
    };
    if saving {
        s.get(name) == "getvalue"
    } else {
        matches!(s.get(name), "flush" | "close" | "release")
    }
}

fn preserve_cleanup(plan: &mut Build<'_>, protected: Node<'_>) -> Result<()> {
    if children(protected)
        .iter()
        .any(|n| n.kind() == "finally_clause")
    {
        return Ok(());
    }
    let suite = protected.parent().ok_or("missing protected suite")?;
    let mut rest = statements(suite)
        .into_iter()
        .filter(|n| n.start_byte() >= protected.end_byte())
        .collect::<Vec<_>>();
    let s = plan.src;
    if rest.last().is_some_and(|v| v.kind() == "return_statement") {
        rest.pop();
    }
    let Some(&first) = rest.first().filter(|&&stmt| resource_tail(s, stmt)) else {
        return Ok(());
    };
    if rest.len() > 8
        || !rest
            .iter()
            .all(|&n| resource_tail(s, n) && nodes(n, "call").count() == 1)
        || nodes(protected, "return_statement").next().is_some()
    {
        return Err("clarify the scope of cleanup after this handler".into());
    }
    let base = s.indent(protected)?;
    for stmt in rest {
        s.line(stmt)?;
        if stmt.start_position().row != stmt.end_position().row || s.indent(stmt)? != base {
            return Err("expected separate cleanup statements".into());
        }
        let prefix = if stmt == first {
            format!("finally:{}{base}", plan.nl)
        } else {
            String::new()
        };
        plan.insert(stmt, "finally", stmt.start_byte(), format!("{prefix}    "))?;
    }
    Ok(())
}

pub(super) fn policy<'n>(plan: &mut Build<'_>, func: Node<'n>, capture: bool) -> Result<Node<'n>> {
    let s = plan.src;
    plain(s, func)?;
    if func.parent() != Some(s.root())
        && enclosing(func, "class_definition").and_then(|c| c.child_by_field_name("body"))
            != func.parent()
    {
        return Err("expected a top-level function or direct method".into());
    }
    if nodes(s.root(), "identifier").any(|id| s.get(id) == "Exception" && python_declaration(id))
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return Err("Exception could be shadowed".into());
    }
    let clause = one(
        nodes(func, "except_clause").filter(|&n| matches!(header(s, n), Ok(("Exception", _, _)))),
        "general handler",
    )?;
    let protected = clause
        .parent()
        .filter(|v| v.kind() == "try_statement")
        .ok_or("expected a plain try")?;
    let (_, _, body) = header(s, clause)?;
    let head = statements(body)
        .into_iter()
        .next()
        .ok_or("missing handler body")?;
    if nodes(body, "raise_statement").next().is_some()
        || nodes(body, "try_statement").next().is_some()
    {
        return Err("handler already redirects errors".into());
    }
    plan.parameter(func, if capture { "True" } else { "False" })?;
    let base = s.indent(head)?;
    if !base.bytes().all(|c| c == b' ') {
        return Err("use space indentation for the handler".into());
    }
    let flag = &plan.proof.name;
    let test = if capture {
        format!("not {flag}")
    } else {
        flag.clone()
    };
    let nl = plan.nl;
    plan.insert(
        head,
        "reraising guard",
        head.start_byte(),
        format!("if {test}:{nl}{base}    raise{nl}{base}"),
    )?;
    preserve_cleanup(plan, protected)?;
    Ok(head)
}
