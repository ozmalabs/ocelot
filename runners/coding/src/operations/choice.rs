//! Guard an assigned call with an existing value and reuse the same
//! function on the other branch. A fallback supplies data, never a body.
use super::{
    fields::{binding, key},
    python::function,
    regression::public,
    tail::{assignment, declares, supported},
};
use crate::{evidence::Evidence, sha, source::*};
use tree_sitter::Node;

fn input(s: &Source<'_>, owner: Node<'_>, stmt: Node<'_>, name: &str) -> Result<()> {
    let id = binding(s, stmt, identifier(name)?)?;
    if enclosing(id, "function_definition") != Some(owner)
        || nodes(owner, "identifier").any(|n| n != id && s.get(n) == name && declares(n))
    {
        return Err(format!("expected one local value for {name}"));
    }
    Ok(())
}

fn alternative(
    s: &Source<'_>,
    owner: Node<'_>,
    stmt: Node<'_>,
    fallback: &str,
    name: &str,
    count: usize,
) -> Result<()> {
    let src = Source::parse("alternative.py", fallback)?;
    let expression = src.root().named_child(0).ok_or("missing alternative")?;
    let call = expression.named_child(0).ok_or("missing alternate call")?;
    let args = children(field(call, "arguments")?);
    if expression.kind() != "expression_statement"
        || src.get(call) != fallback
        || !src.is(call, "function", name)
        || args.len() != count
    {
        return Err("use the same function and argument count for both branches".into());
    }
    let mut pending = args;
    while let Some(n) = pending.pop() {
        match n.kind() {
            "identifier" => input(s, owner, stmt, src.get(n))?,
            "string" if nodes(n, "interpolation").next().is_none() => {}
            "integer" | "true" | "false" | "none" => {}
            "list" | "tuple" => pending.extend(children(n)),
            "dictionary" => {
                let mut keys = std::collections::BTreeSet::new();
                for item in children(n) {
                    if !keys.insert(key(&src, item)?) {
                        return Err("repeated fallback field".into());
                    }
                    pending.push(field(item, "value")?);
                }
            }
            _ => return Err("pass only local values or literals in the alternate call".into()),
        }
    }
    Ok(())
}

pub(super) fn add(
    s: &Source<'_>,
    g: &mut Evidence,
    assigned: &str,
    guard: &str,
    fallback: &str,
    owner: &str,
) -> Result<Vec<Edit>> {
    public(assigned)?;
    let f = function(s, g, owner)?;
    supported(s, f)?;
    let stmt = g.one(
        "assignment to guard",
        nodes(f, "expression_statement").filter(|&n| {
            enclosing(n, "function_definition") == Some(f)
                && assignment(n).is_some_and(|(id, _)| s.get(id) == assigned)
        }),
    )?;
    s.line(stmt)?;
    s.check_reachable(stmt)?;
    input(s, f, stmt, guard)?;
    let (id, value) = assignment(stmt).ok_or("missing assigned value")?;
    let expr = ungroup(value);
    let original = if expr.kind() == "conditional_expression" {
        expr.named_child(0).ok_or("missing first branch")?
    } else {
        expr
    };
    let callee = identifier(s.get(field(original, "function")?))?;
    let def = function(s, g, callee)?;
    let params = children(field(def, "parameters")?);
    let args = children(field(original, "arguments")?);
    let nearby = def.parent() == stmt.parent() && def.end_byte() < stmt.start_byte();
    let rebound = def.parent() == Some(s.root())
        && nodes(s.root(), "identifier").any(|n| {
            s.get(n) == callee
                && declares(n)
                && n.parent() != Some(def)
                && enclosing(n, "function_definition").is_none()
        });
    if original.kind() != "call"
        || !s.get(def).starts_with("def ")
        || rebound
        || (def.parent() != Some(s.root()) && !nearby)
        || def == f
        || params.len() != args.len()
        || params.iter().any(|p| p.kind() != "identifier")
        || args.iter().any(|a| {
            matches!(
                a.kind(),
                "keyword_argument" | "list_splat" | "dictionary_splat" | "comment"
            )
        })
        || nodes(f, "identifier").any(|n| {
            declares(n)
                && ((s.get(n) == callee && n.parent() != Some(def))
                    || (s.get(n) == assigned && n != id))
        })
    {
        return Err("expected an unshadowed local function with positional arguments".into());
    }
    alternative(s, f, stmt, fallback, callee, args.len())?;
    let regular = s.get(original);
    if regular == fallback || &s.text[id.end_byte()..value.start_byte()] != " = " {
        return Err("expected distinct alternatives and a plain assignment".into());
    }
    let align = format!("{}{}", s.indent(stmt)?, " ".repeat(assigned.len() + 4));
    let output = format!("({regular} if {guard} else\n{align}{fallback})");
    g.operands(
        &sha(&format!("{}\n{assigned} = {output}", s.get(def))),
        None,
    )?;
    g.observe(
        "CodeCallChoice",
        &[
            ("assigned", assigned),
            ("guard", guard),
            ("callee", callee),
            ("fallback", fallback),
        ],
    )?;
    if s.get(value) == output {
        return Ok(vec![]);
    }
    if value != original {
        return Err("the existing choice differs from the requested one".into());
    }
    Ok(vec![Edit::replace(value, output)])
}
