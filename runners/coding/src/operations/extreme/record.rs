//! Only extend plain frozen records. Copy the selected result once
//! after traversal, preserving any earlier refusal state.
use super::*;

fn fields(plan: &mut Plan<'_, '_>, class: Node<'_>, args: &[Node<'_>]) -> Result<()> {
    let s = plan.s;
    let Goal { value, index, .. } = plan.goal;
    let mut originals = Vec::new();
    let mut members = BTreeSet::new();
    let mut initial = false;
    let mut methods = false;
    for stmt in statements(field(class, "body")?) {
        if stmt.kind() == "decorated_definition"
            && stmt.named_child_count() == 2
            && stmt.named_child(0).is_some_and(|d| s.get(d) == "@property")
        {
            methods = true;
            let f = field(stmt, "definition")?;
            if f.kind() != "function_definition"
                || !members.insert(public(s.get(field(f, "name")?))?)
            {
                return Err("expected distinct property names".into());
            }
            continue;
        }
        let assignment = stmt.named_child(0).ok_or("missing record field")?;
        if methods || stmt.kind() != "expression_statement" || assignment.kind() != "assignment" {
            return Err("expected simple record fields followed by optional properties".into());
        }
        let name = public(s.get(field(assignment, "left")?))?;
        let annotation = s.get(field(assignment, "type")?);
        if !members.insert(name)
            || annotation.contains("ClassVar")
            || annotation.contains("InitVar")
            || annotation.contains("KW_ONLY")
        {
            return Err("expected ordinary distinct constructor fields".into());
        }
        if [value, index].contains(&name) {
            if !plan.installed {
                return Err("field already present".into());
            }
        } else {
            if assignment.child_by_field_name("right").is_some() {
                return Err("expected positional record fields without defaults".into());
            }
            if args
                .get(originals.len())
                .is_some_and(|&arg| s.get(arg) == plan.goal.seed)
            {
                if initial || annotation != "int" {
                    return Err("the running measurement must fill one integer field".into());
                }
                initial = true;
            }
            originals.push(stmt);
        }
    }
    let last = *originals.last().ok_or("expected existing record fields")?;
    if s.indent(last)? != "    "
        || nodes(class, "identifier")
            .filter(|&id| [value, index].contains(&s.get(id)))
            .count()
            != if plan.installed { 2 } else { 0 }
    {
        return Err("expected two fresh output fields".into());
    }
    // An existing trailing field comment belongs to the prior field.
    let (tail, _) = s.text[last.end_byte()..]
        .split_once('\n')
        .ok_or("missing line after record field")?;
    if !tail.trim().is_empty() && !tail.trim().starts_with('#') {
        return Err("unexpected extra code on record field line".into());
    }
    plan.insert(
        last.end_byte() + tail.len() + 1,
        format!("    {value}: int | None = None\n    {index}: int | None = None\n"),
    )?;
    if !initial || originals.len() != args.len() {
        return Err(
            "the constructor must retain the running measurement in an integer field".into(),
        );
    }
    Ok(())
}

fn result(
    s: &Source<'_>,
    g: &mut Evidence,
    f: Node<'_>,
    call: Node<'_>,
    expr: Node<'_>,
    outer: Node<'_>,
) -> Result<()> {
    if expr == call {
        return Ok(());
    }
    let builder = enclosing(call, "function_definition").ok_or("missing record builder")?;
    let body = field(f, "body")?;
    let name = s.get(field(builder, "name")?);
    if builder.parent() != Some(body)
        || builder.end_byte() > outer.start_byte()
        || call.parent().is_none_or(|n| {
            n.kind() != "return_statement" || n.parent() != builder.child_by_field_name("body")
        })
        || nodes(builder, "return_statement").count() != 1
        || nodes(f, "identifier")
            .any(|id| s.get(id) == name && tail::declares(id) && id.parent() != Some(builder))
    {
        return Err("expected a single preceding local record builder".into());
    }
    let builds = |node: Node<'_>| node.kind() == "call" && s.is(node, "function", name);
    if builds(expr) {
        return Ok(());
    }
    let stored = field(expr, "left")?;
    let slot = identifier(s.get(stored))?;
    if !s.is(expr, "operator", "or") || !builds(field(expr, "right")?) {
        return Err("expected the first stored record or the final record".into());
    }
    let init = g.one(
        "empty provisional result",
        statements(body).into_iter().filter(|&stmt| {
            stmt.end_byte() < outer.start_byte()
                && tail::assignment(stmt)
                    .is_some_and(|(lhs, rhs)| s.get(lhs) == slot && s.get(rhs) == "None")
        }),
    )?;
    let (left, _) = tail::assignment(init).ok_or("missing initial result assignment")?;
    let mut used = false;
    for id in nodes(f, "identifier").filter(|&n| s.get(n) == slot && n != left && tail::declares(n))
    {
        let assign = id.parent().ok_or("missing assignment")?;
        if assign.kind() != "assignment"
            || assign.child_by_field_name("left") != Some(id)
            || !builds(field(assign, "right")?)
            || enclosing(id, "function_definition") != Some(f)
            || id.start_byte() < outer.start_byte()
            || id.end_byte() > outer.end_byte()
        {
            return Err("the provisional result can have another origin".into());
        }
        used = true;
    }
    if !used {
        return Err("no provisional result in this loop".into());
    }
    Ok(())
}

pub(super) fn attach(
    plan: &mut Plan<'_, '_>,
    g: &mut Evidence,
    class: Node<'_>,
    f: Node<'_>,
    outer: Node<'_>,
) -> Result<()> {
    let s = plan.s;
    let import = g.one(
        "standard dataclass import",
        statements(s.root()).into_iter().filter(|n| {
            n.kind() == "import_from_statement" && s.is(*n, "module_name", "dataclasses")
        }),
    )?;
    let imported = s.get(import) == "from dataclasses import dataclass, replace";
    if (!imported && s.get(import) != "from dataclasses import dataclass")
        || nodes(s.root(), "identifier").any(|n| {
            s.get(n) == "replace"
                && tail::declares(n)
                && enclosing(n, "import_from_statement") != Some(import)
        })
    {
        return Err("expected an unshadowed dataclasses.replace".into());
    }
    if !imported {
        if nodes(s.root(), "identifier").any(|n| s.get(n) == "replace") {
            return Err("existing uses of replace have an unknown origin".into());
        }
        plan.insert(import.end_byte(), ", replace".into())?;
    }
    let Goal {
        value,
        index,
        record,
        ..
    } = plan.goal;
    let call = g.one(
        "result constructor",
        nodes(f, "call").filter(|&n| s.is(n, "function", record)),
    )?;
    let args = statements(field(call, "arguments")?);
    if args.iter().any(|n| {
        matches!(
            n.kind(),
            "keyword_argument" | "list_splat" | "dictionary_splat"
        )
    }) {
        return Err("existing call must supply the original constructor fields in order".into());
    }
    fields(plan, class, &args)?;
    let ret = g.one(
        "single final return",
        nodes(f, "return_statement").filter(|&n| enclosing(n, "function_definition") == Some(f)),
    )?;
    if ret.parent() != f.child_by_field_name("body")
        || ret.start_byte() < outer.end_byte()
        || ret.named_child_count() != 1
    {
        return Err("the result must follow the entire loop".into());
    }
    s.check_reachable(ret)?;
    let expr = ret.named_child(0).ok_or("expected a return value")?;
    let render = |body: &str| format!("replace({body}, {value}={value}, {index}={index})");
    if plan.installed {
        let original = field(expr, "arguments")?
            .named_child(0)
            .ok_or("missing original record")?;
        if s.get(expr) != render(s.get(original)) {
            return Err("missing or different final record projection".into());
        }
        result(s, g, f, call, original, outer)?;
    } else {
        result(s, g, f, call, expr, outer)?;
        plan.edits.push(Edit {
            range: expr.byte_range(),
            value: render(s.get(expr)),
        });
    }
    Ok(())
}
