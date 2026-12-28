//! Toggle equality under a positive universal comparison or a negative
//! existential one. Under "not any" the predicate identifies violations,
//! so including equality in that predicate makes acceptance stricter.
use super::*;
use crate::repair::semantics::imported;

fn counterpart(op: &str, require_equal: bool) -> Option<&'static str> {
    match (op, require_equal) {
        ("<", true) => Some("<="),
        (">", true) => Some(">="),
        ("<=", false) => Some("<"),
        (">=", false) => Some(">"),
        ("lt", true) => Some("le"),
        ("gt", true) => Some("ge"),
        ("le", false) => Some("lt"),
        ("ge", false) => Some("gt"),
        _ => None,
    }
}

fn switch(s: &Source<'_>, name: &str) -> bool {
    !nodes(s.root(), "identifier").any(|n| s.get(n) == name && python_declaration(n))
}

pub(super) fn bind<'n>(plan: &mut Build<'n>, func: Node<'n>) -> Result<Node<'n>> {
    let s = plan.src;
    let option = plan.proof.name.clone();
    let strict = option == "strict";
    let returned = one(nodes(func, "return_statement"), "ordering return")?;
    let expression = ungroup(returned.named_child(0).ok_or("missing comparison")?);
    let negative = expression.kind() == "not_operator";
    let core = if negative {
        ungroup(field(expression, "argument")?)
    } else {
        expression
    };
    let desired = negative == strict;
    let operand = if core.kind() == "comparison_operator" {
        core
    } else {
        let reducer = if negative { "any" } else { "all" };
        if !s.is(core, "function", reducer) || !switch(s, reducer) {
            return Err("expected a comparison, all or not any".into());
        }
        let args = field(core, "arguments")?;
        let seq = if args.kind() == "generator_expression" {
            args
        } else {
            one(children(args).into_iter(), "comparison sequence")?
        };
        if seq.kind() == "generator_expression" {
            field(seq, "body")?
        } else {
            return mapped(plan, func, seq, desired);
        }
    };
    let [left, right] = children(operand)[..] else {
        return Err("expected a binary comparison".into());
    };
    if operand.kind() != "comparison_operator"
        || left.kind() != "identifier"
        || right.kind() != "identifier"
        || s.get(operand).contains(['\n', '#'])
    {
        return Err("expected two simple comparison operands".into());
    }
    let alternative = counterpart(s.get(operand.child(1).ok_or("missing operator")?), desired)
        .ok_or("the predicate does not support this equality change")?;
    parameter(plan, func, "False", false)?;
    plan.replace(
        operand,
        "toggle equality",
        format!(
            "({} {alternative} {} if {option} else {})",
            s.get(left),
            s.get(right),
            s.get(operand)
        ),
    )?;
    Ok(operand)
}

fn mapped<'n>(
    plan: &mut Build<'n>,
    func: Node<'n>,
    call: Node<'n>,
    desired: bool,
) -> Result<Node<'n>> {
    let s = plan.src;
    let function = field(call, "function")?;
    if !imported(s, function, "itertools", "starmap") {
        return Err("expected an imported pair map".into());
    }
    let [variable, _] = children(field(call, "arguments")?)[..] else {
        return Err("expected a comparator and its pairs".into());
    };
    let name = s.get(variable);
    let body = field(func, "body")?;
    if variable.kind() != "identifier"
        || nodes(func, "identifier")
            .filter(|&id| s.get(id) == name)
            .count()
            != 2
    {
        return Err("expected a comparison used only here".into());
    }
    let set = one(
        nodes(body, "assignment").filter(|&stmt| s.is(stmt, "left", name)),
        "direction selection",
    )?;
    if set.parent().and_then(|v| v.parent()) != Some(body) || set.end_byte() >= call.start_byte() {
        return Err("conditional comparator binding".into());
    }
    let old = field(set, "right")?;
    if old.kind() != "conditional_expression" {
        return Err("expected a conditional comparator".into());
    }
    let [a, test, b] = children(old)[..] else {
        return Err("expected a direction flag".into());
    };
    if test.kind() != "identifier"
        || s.get(a) == s.get(b)
        || !imported(s, a, "operator", s.get(a))
        || !imported(s, b, "operator", s.get(b))
    {
        return Err("expected two distinct imported ordering functions".into());
    }
    let other =
        |v| counterpart(s.get(v), desired).ok_or("check the existing direction and strictness");
    let (first, second) = (other(a)?, other(b)?);
    let import = one(
        children(s.root())
            .into_iter()
            .filter(|&n| n.kind() == "import_from_statement" && s.is(n, "module_name", "operator")),
        "operator import",
    )?;
    if s.get(import).contains(['\n', '(', ')'])
        || !switch(s, first)
        || !switch(s, second)
        || has(s, func, first)
        || has(s, func, second)
    {
        return Err("operator import would conflict".into());
    }
    parameter(plan, func, "False", false)?;
    plan.insert(
        import,
        "import companion comparisons",
        import.end_byte(),
        format!(", {second}, {first}"),
    )?;
    plan.replace(
        old,
        "toggle equality",
        format!(
            "({first} if {} else {second}) if {} else ({})",
            s.get(test),
            plan.proof.name,
            s.get(old)
        ),
    )?;
    Ok(old)
}
