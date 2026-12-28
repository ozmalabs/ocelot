//! A separate public operation creates a fresh writer. Reuse only the
//! numeric validation. The allowed destinations follow the existing
//! branches and the explicit user policy.
use super::super::file_limit::writer_origin;
use super::*;
use signature::{body, optional};
use validation::Guard;

pub(super) fn identify(
    s: &Source<'_>,
    goal: &Goal,
    method: &str,
    module: &str,
) -> Result<(String, bool)> {
    let classes = nodes(s.root(), "class_definition").filter(|&n| s.is(n, "name", &goal.owner));
    let mut candidates = classes
        .flat_map(|c| nodes(c, "function_definition"))
        .filter(|&n| s.is(n, "name", method));
    let f = candidates
        .next()
        .filter(|_| candidates.next().is_none())
        .ok_or("expected one export method")?;
    let mut imports = nodes(f, "import_from_statement").filter(|&n| s.is(n, "module_name", module));
    let import = imports
        .next()
        .filter(|_| imports.next().is_none())
        .ok_or("expected a sibling export import in the method")?;
    let name = s.get(field(import, "name")?);
    public(name)?;
    if s.get(import) != format!("from {module} import {name}")
        || member_import(s, name, module)? != import
    {
        return Err("expected an unaliased local import of the export routine".into());
    }
    let installed = tail::parameters(s, f)?.contains(&goal.option.as_str());
    Ok((name.into(), installed))
}

pub(super) fn host(
    steps: &mut Steps<'_, '_>,
    class: Node<'_>,
    guard: Guard,
    export: &str,
    module: &str,
) -> Result<()> {
    let s = steps.s;
    let goal = steps.goal;
    let Pathway::Through {
        method,
        rules,
        writer,
        file,
    } = &goal.pathway
    else {
        return Err("expected an export route".into());
    };
    writer_origin(s, class, &guard.receiver, writer, module, file)?;
    let (current, active) = identify(s, goal, method, module)?;
    if current != export || active != steps.installed {
        return Err("inconsistent export declaration or target".into());
    }
    let f = tail::method(s, steps.graph, class, method)?;
    let label = format!("{}.{method}", goal.owner);
    let key = &goal.option;
    steps.receive(f, &label, "self")?;
    let flag = &rules.exclude.0;
    optional(s, f, flag, "False")?;
    signature::stable(s, f, flag)?;
    let stmts = body(f)?;
    let alternate = steps.graph.one(
        "excluded destination",
        stmts
            .iter()
            .copied()
            .filter(|&n| n.kind() == "if_statement" && s.is(n, "condition", flag)),
    )?;
    let before = stmts
        .iter()
        .take_while(|&&n| n != alternate)
        .copied()
        .collect::<Vec<_>>();
    let before = if steps.installed {
        let (last, prior) = before.split_last().ok_or("missing destination checks")?;
        if !s.is(*last, "condition", &format!("{key} is not None")) {
            return Err("misplaced destination checks".into());
        }
        prior
    } else {
        &before
    };
    if before
        .iter()
        .any(|n| !guard.precondition(s, steps.graph, *n))
    {
        return Err("unexpected work before destination checks".into());
    }
    let branch = alternate
        .next_named_sibling()
        .ok_or("missing export branch")?;
    if alternate.child_by_field_name("alternative").is_some()
        || branch.kind() != "if_statement"
        || branch.child_by_field_name("alternative").is_some()
        || !statements(field(alternate, "consequence")?)
            .last()
            .is_some_and(|n| n.kind() == "return_statement")
    {
        return Err("expected an early return and a distinct export destination".into());
    }
    let condition = field(branch, "condition")?;
    let enabled = s.get(condition);
    let setting = s.get(field(condition, "left")?);
    let setting = setting
        .strip_suffix(" is not None")
        .ok_or("expected an optional destination setting")?;
    public(setting)?;
    if enabled != format!("{setting} is not None or {}", guard.receiver) {
        return Err("unrecognized destination setting or receiver".into());
    }
    optional(s, f, setting, "None")?;
    signature::stable(s, f, setting)?;
    let [import, ret] = statements(field(branch, "consequence")?)[..] else {
        return Err("expected a single imported return".into());
    };
    let call = ret.named_child(0).ok_or("missing export call")?;
    let args = children(field(call, "arguments")?);
    if import.kind() != "import_from_statement"
        || !s.is(import, "name", export)
        || ret.kind() != "return_statement"
        || call.kind() != "call"
        || !s.is(call, "function", export)
        || args.first().is_none_or(|&v| s.get(v) != "self")
        || args.len() != 3 + usize::from(steps.installed)
        || args[1].kind() != "identifier"
        || !destination(s, args[2], setting, &guard.receiver)
        || nodes(f, "call")
            .filter(|&n| s.is(n, "function", export))
            .count()
            != 1
    {
        return Err(
            "expected the selected export to receive self, a destination and its setting".into(),
        );
    }
    steps.before(alternate, &guard.destination(key, rules, enabled))?;
    steps
        .graph
        .option_use(key, &label, "validate", enabled, alternate)?;
    steps.forward(call, &label, export)?;
    steps.accounted(f, 6)
}

fn destination(s: &Source<'_>, arg: Node<'_>, setting: &str, receiver: &str) -> bool {
    let [left, test, right] = children(arg)[..] else {
        return false;
    };
    if arg.kind() != "conditional_expression" {
        return false;
    }
    let other = if s.get(test) == format!("{setting} is None") && s.get(right) == setting {
        left
    } else if s.get(test) == format!("{setting} is not None") && s.get(left) == setting {
        right
    } else {
        return false;
    };
    other.kind() == "integer" || s.is(other, "object", receiver)
}
