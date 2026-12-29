//! A None callback failure can use a sibling's proven truth-test default.
//! Wrap the parameter once before use and leave lazy operands untouched.
use super::*;
use crate::repair::{
    edits::{builtin_at, unary},
    Reading,
};

pub(super) fn request(ticket: &str) -> Option<(&str, &str)> {
    let mut lines = ticket
        .lines()
        .map(str::trim)
        .filter(|l| !l.is_empty() && !l.starts_with("Merge pull request #"));
    let words = lines
        .next()?
        .trim_end_matches('.')
        .split_whitespace()
        .collect::<Vec<_>>();
    let (value, function) = match words.as_slice() {
        [verb, value, "work", "in", func] | [verb, value, "work", "in", func, "again"]
            if verb.eq_ignore_ascii_case("make") =>
        {
            (*value, *func)
        }
        [verb, value, "in", func]
            if ["allow", "support", "handle"]
                .iter()
                .any(|w| w.eq_ignore_ascii_case(verb)) =>
        {
            (*value, *func)
        }
        _ => return None,
    };
    let name = value.trim_matches('`').strip_suffix("=None")?;
    let owner = public_name(function.trim_matches('`').trim_end_matches("()")).ok()?;
    (lines.next().is_none() && public_name(name).is_ok() && name != "bool" && name != owner)
        .then_some((owner, name))
}

pub(super) fn diagnosed(ctx: &Context<'_>, paths: &[&str], r: &Reading) -> Result<Option<Change>> {
    let Some((owner, name)) = request(ctx.ticket) else {
        return Ok(None);
    };
    if !r.failed.iter().all(|k| {
        r.diagnostics
            .get(k)
            .is_some_and(|d| d == "TypeError: 'NoneType' object is not callable")
    }) {
        return Ok(None);
    }
    let edit = resolve(
        ctx,
        paths,
        Proof {
            owner: owner.into(),
            name: name.into(),
            uses: vec![],
            effect: Effect::Fallback,
        },
    )?;
    if !r.failed.iter().all(|k| {
        r.traces
            .iter()
            .any(|t| t.check == *k && t.path == edit.path && t.frames.contains(&edit.line))
    }) {
        return Err("the failure frames do not reach the optional callback".into());
    }
    Ok(Some(edit))
}

impl Proof {
    pub(crate) fn fallback(&self) -> bool {
        matches!(self.effect, Effect::Fallback)
    }
}

// A sibling must actually invoke the argument or use it as a predicate
// in a builtin iterator. A coincidentally named variable is insufficient.
fn donors<'n>(s: &'n Source<'n>, target: Node<'n>, key: &str) -> Result<Vec<Node<'n>>> {
    let mut examples = Vec::new();
    for f in statements(s.root())
        .into_iter()
        .filter(|&n| n != target && n.kind() == "function_definition")
    {
        for p in children(field(f, "parameters")?)
            .into_iter()
            .filter(|&n| s.is(n, "name", key))
        {
            let Some(value) = p.child_by_field_name("value") else {
                continue;
            };
            if !matches!(s.get(value), "bool" | "None") || examples.len() >= 16 {
                return Err("competing callback defaults".into());
            }
            let implicit = s.get(value) == "None";
            let body = field(f, "body")?;
            let mut used = false;
            for id in nodes(body, "identifier").filter(|&n| s.get(n) == key) {
                let context = id.parent().ok_or("unbound callback")?;
                let mapped = context.kind() == "argument_list"
                    && context.named_child(0) == Some(id)
                    && context.named_child_count() == 2
                    && context.parent().is_some_and(|call| {
                        call.child_by_field_name("function").is_some_and(|n| {
                            // filter(None, ...) tests each item directly.
                            // map(None, ...) attempts to call None instead.
                            (s.get(n) == "filter" || !implicit && s.get(n) == "map")
                                && builtin_at(s, s.get(n), call)
                        })
                    });
                if enclosing(id, "function_definition") != Some(f)
                    || !(mapped
                        || !implicit
                            && context.child_by_field_name("function") == Some(id)
                            && unary(context))
                {
                    return Err("cannot establish the sibling's callback role".into());
                }
                used = true;
            }
            if !used && implicit {
                return Err("the sibling's None default is not a builtin filter predicate".into());
            }
            if used {
                examples.push(p);
            }
        }
    }
    if examples.is_empty() {
        return Err("supply a sibling with a matching predicate default".into());
    }
    Ok(examples)
}

fn predicate(s: &Source<'_>, call: Node<'_>) -> Result<()> {
    let p = call.parent().ok_or("missing callback context")?;
    if matches!(p.kind(), "if_statement" | "if_clause" | "not_operator")
        && p.named_child(0) == Some(call)
    {
        return Ok(());
    }
    // The paired generator retains each item beside its condition for
    // future use. The predicate must be applied to that same item.
    if p.kind() == "tuple" && p.named_child_count() == 2 && p.named_child(0) == Some(call) {
        let item = p.named_child(1).ok_or("missing paired item")?;
        if item.kind() == "identifier"
            && field(call, "arguments")?
                .named_child(0)
                .is_some_and(|n| s.get(n) == s.get(item))
            && p.parent().is_some_and(|gen| {
                gen.kind() == "generator_expression"
                    && gen.named_child_count() == 2
                    && gen
                        .named_child(1)
                        .is_some_and(|loop_| s.is(loop_, "left", s.get(item)))
            })
        {
            return Ok(());
        }
    }
    Err("use a unary condition or a lazy pair with its input".into())
}

pub(super) fn forward<'s>(plan: &mut Build<'s>, target: Node<'s>) -> Result<Node<'s>> {
    let s = plan.src;
    let key = &plan.proof.name;
    plain(s, target)?;
    if target.parent() != Some(s.root()) || !builtin_at(s, "bool", target) {
        return Err("need an unshadowed truth-test default".into());
    }
    let params = field(target, "parameters")?;
    one(
        children(params)
            .into_iter()
            .filter(|&n| n.kind() == "identifier" && s.get(n) == key),
        "predicate parameter",
    )?;
    let body = field(target, "body")?;
    let id = one(
        nodes(body, "identifier").filter(|&n| s.get(n) == key),
        "predicate use",
    )?;
    let call = id
        .parent()
        .filter(|&n| n.kind() == "call" && s.is(n, "function", key) && unary(n))
        .ok_or("callback is not a unary predicate")?;
    s.check_reachable(call)?;
    predicate(s, call)?;
    let examples = donors(s, target, key)?;
    let first = statements(body)
        .into_iter()
        .find(|n| {
            n.kind() != "expression_statement"
                || n.named_child(0).is_none_or(|v| v.kind() != "string")
        })
        .ok_or("missing predicate body")?;
    let indent = s.indent(first)?;
    if indent.is_empty() {
        return Err("expected a multiline function".into());
    }
    let nl = plan.nl;
    for p in examples {
        let role = if s.is(p, "value", "None") {
            "builtin filter with absent predicate"
        } else {
            "sibling predicate default"
        };
        plan.proof.uses.push((role, p.start_position().row + 1));
    }
    let code = format!("if {key} is None:{nl}{indent}{indent}{key} = bool{nl}{indent}");
    plan.insert(
        call,
        "default only the absent predicate",
        first.start_byte(),
        code,
    )?;
    Ok(id)
}
