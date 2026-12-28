//! Trace the first positional receiver either directly to a managed
//! call, or through a single private return. A shared helper is edited
//! once even when several public callers converge on it.
use super::*;
use signature::{body, count, function};

pub(super) fn managed(call: Node<'_>) -> Result<Node<'_>> {
    let mut item = call.parent().ok_or("missing managed call")?;
    if item.kind() == "as_pattern" && item.named_child(0) == Some(call) {
        item = item.parent().ok_or("missing context manager")?;
    }
    if item.kind() != "with_item" {
        return Err("expected a direct context manager call".into());
    }
    let clause = item.parent().ok_or("missing with clause")?;
    if clause.kind() != "with_clause" || statements(clause) != [item] {
        return Err("expected a single managed resource".into());
    }
    clause
        .parent()
        .filter(|p| p.kind() == "with_statement")
        .ok_or("missing with statement".into())
}

fn forwarded<'s, 'n>(
    s: &Source<'s>,
    f: Node<'n>,
    receiver: &str,
    key: &str,
) -> Result<(&'s str, Node<'n>)> {
    let [ret] = body(f)?[..] else {
        return Err("expected a single delegated return or one workspace".into());
    };
    let call = ret.named_child(0).ok_or("missing delegated return")?;
    let target = field(call, "function")?;
    let name = identifier(s.get(target))?;
    let args = field(call, "arguments")?;
    if ret.kind() != "return_statement"
        || call.kind() != "call"
        || !name.starts_with('_')
        || name.starts_with("__")
        || args.named_child(0).is_none_or(|v| s.get(v) != receiver)
        || nodes(args, "identifier")
            .filter(|&v| s.get(v) == receiver)
            .count()
            != 1
        || nodes(args, "interpolation").next().is_some()
        || children(args).iter().any(|v| {
            !matches!(
                v.kind(),
                "identifier" | "string" | "integer" | "true" | "false" | "none"
            ) && !(v.kind() == "keyword_argument"
                && s.is(*v, "name", key)
                && s.is(*v, "value", key))
        })
    {
        return Err("expected a private call forwarding the receiver and simple arguments".into());
    }
    Ok((name, call))
}

/// Preserve the priority of simple, already present validation errors.
/// Do not move past an arbitrary call, an assignment or an early exit.
fn preconditions(
    s: &Source<'_>,
    g: &mut Evidence,
    module: &str,
) -> Result<BTreeMap<String, NodeID>> {
    let mut known = g.route_predicates()?;
    known.retain(|name, _| {
        member_import(s, name, module).is_ok_and(|i| i.parent() == Some(s.root()))
    });
    if known.is_empty() {
        return Ok(known);
    }
    let mut helpers = BTreeMap::new();
    for f in statements(s.root())
        .into_iter()
        .filter(|n| n.kind() == "function_definition")
    {
        if !s.get(f).starts_with("def _")
            || !matches!(children(field(f,"parameters")?).as_slice(),[a] if a.kind()=="identifier")
        {
            continue;
        }
        let [single] = statements(field(f, "body")?)[..] else {
            continue;
        };
        let Ok((name, condition)) = validation::checked_call(s, single) else {
            continue;
        };
        if let Some(&proof) = known.get(name) {
            if safe_test(s, condition) && signature::unique_name(s, f).is_ok() {
                helpers.insert(s.get(field(f, "name")?).to_owned(), proof);
            }
        }
    }
    known.extend(helpers);
    Ok(known)
}

fn safe_test(s: &Source<'_>, expr: Node<'_>) -> bool {
    nodes(expr, "call").all(|call| {
        field(call, "function").is_ok_and(|callee| {
            let name = s.get(callee);
            matches!(name, "type" | "len" | "getattr" | "all" | "any")
                && !nodes(s.root(), "identifier").any(|v| s.get(v) == name && tail::declares(v))
        })
    }) && [
        "lambda",
        "await",
        "yield",
        "named_expression",
        "interpolation",
        "list_splat",
        "dictionary_splat",
    ]
    .iter()
    .all(|k| nodes(expr, k).next().is_none())
}

fn existing_check(
    s: &Source<'_>,
    stmt: Node<'_>,
    known: &BTreeMap<String, NodeID>,
) -> Option<NodeID> {
    if stmt.kind() != "expression_statement" {
        return None;
    }
    let call = stmt.named_child(0)?;
    let name = s.get(field(call, "function").ok()?);
    let proof = known.get(name)?;
    safe_test(s, field(call, "arguments").ok()?).then_some(*proof)
}

pub(super) fn route(
    steps: &mut Steps<'_, '_>,
    module: &str,
    receiver: &str,
    entries: &[String],
) -> Result<()> {
    let s = steps.s;
    if !statements(s.root())
        .into_iter()
        .any(|n| n.kind() == "import_from_statement" && s.is(n, "module_name", module))
    {
        return Err(format!(
            "expected a relative import from {module} beside callers of {receiver}"
        ));
    }
    let goal = steps.goal;
    let key = &goal.option;
    let check = goal.helper();
    let known = preconditions(s, steps.graph, module)?;
    let mut pending = entries.iter().cloned().collect::<BTreeSet<_>>();
    let mut changed = BTreeSet::new();
    while let Some(name) = pending.pop_first() {
        if !changed.insert(name.clone()) {
            continue;
        }
        if changed.len() > 24 {
            return Err("the route has too many intermediate functions".into());
        }
        let f = function(s, steps.graph, &name)?;
        steps.receive(f, &name, receiver)?;
        let calls = nodes(f, "attribute")
            .filter(|&a| s.is(a, "object", receiver) && s.is(a, "attribute", &goal.source))
            .collect::<Vec<_>>();
        if calls.is_empty() {
            let (target, call) = forwarded(s, f, receiver, key)?;
            steps.forward(call, &name, target)?;
            steps.accounted(f, 3)?;
            count(s, f, &check, 0)?;
            pending.insert(target.to_owned());
        } else {
            let [attribute] = calls[..] else {
                return Err("multiple possible workspace calls".into());
            };
            let call = attribute.parent().ok_or("missing workspace call")?;
            if call.kind() != "call"
                || field(call, "function")? != attribute
                || managed(call)?.parent() != Some(field(f, "body")?)
            {
                return Err("expected an unaliased workspace directly in the caller body".into());
            }
            let statement = format!("{receiver}.{check}({key})");
            let mut anchor = None;
            for stmt in body(f)? {
                if let Some(proof) = existing_check(s, stmt, &known) {
                    steps.graph.prior_validation(proof, stmt)?;
                } else {
                    anchor = Some(stmt);
                    break;
                }
            }
            let first = anchor.ok_or("missing executable workspace call")?;
            if steps.installed {
                if s.get(first) != statement {
                    return Err("the preflight check must precede callbacks and early exits".into());
                }
                s.line(first)?;
            } else {
                steps.before(first, &statement)?;
            }
            count(s, f, &check, usize::from(steps.installed))?;
            steps
                .graph
                .option_use(key, &name, "validate", &check, first)?;
            steps.forward(call, &name, &goal.entry())?;
            steps.accounted(f, 4)?;
        }
    }
    Ok(())
}
