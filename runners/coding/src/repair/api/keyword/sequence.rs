//! Infer a collection factory from an existing construction, or preserve
//! a separator that the current split loop discards.
use super::*;

pub(super) fn bind<'n>(plan: &mut Build<'n>, func: Node<'n>) -> Result<Node<'n>> {
    let option = plan.proof.name.clone();
    if matches!(
        option.as_str(),
        "keep_separator" | "keep_separators" | "keep_delimiter" | "keep_delimiters"
    ) {
        return delimiter(plan, func);
    }
    let kind = ["set", "frozenset", "dict", "tuple", "list", "bytes", "str"]
        .into_iter()
        .find(|kind| {
            [
                format!("base{kind}"),
                format!("base_{kind}"),
                format!("{kind}_type"),
                format!("{kind}_factory"),
            ]
            .contains(&option)
        })
        .ok_or("cannot infer a factory or separator option")?;
    let s = plan.src;
    if nodes(s.root(), "identifier").any(|id| s.get(id) == kind && python_declaration(id)) {
        return Err("the collection constructor could be shadowed".into());
    }
    let body = field(func, "body")?;
    let call = one(
        nodes(body, "call").filter(|&n| s.is(n, "function", kind)),
        "collection construction",
    )?;
    let returned = enclosing(call, "return_statement").ok_or("expected a returned collection")?;
    parameter(plan, func, kind, true)?;
    if returned.named_child(0) == Some(call) {
        let constructor = field(call, "function")?;
        plan.replace(constructor, "construct result", option)?;
        return Ok(call);
    }
    // A bound pure method used by each iteration of a generator. Bind
    // the receiver once, avoiding repeated evaluation of a new factory.
    let method = call
        .parent()
        .filter(|n| n.kind() == "attribute" && n.child_by_field_name("object") == Some(call))
        .ok_or("missing bound collection operation")?;
    let action = s.get(field(method, "attribute")?);
    if !s.is(call, "arguments", "()")
        || !matches!(
            (kind, action),
            (
                "set" | "frozenset",
                "union" | "intersection" | "difference" | "symmetric_difference"
            ) | ("str" | "bytes", "join")
        )
        || method
            .parent()
            .is_none_or(|n| n.kind() != "argument_list" || n.named_child(0) != Some(method))
        || enclosing(method, "generator_expression").is_none()
        || nodes(func, "identifier")
            .any(|id| s.get(id) == action && method.child_by_field_name("attribute") != Some(id))
        || returned.parent() != Some(body)
    {
        return Err("cannot safely bind the result factory".into());
    }
    plan.insert(
        returned,
        "bind collection method",
        returned.start_byte(),
        format!(
            "{action} = {option}().{action}{}{}",
            plan.nl,
            s.indent(returned)?
        ),
    )?;
    plan.replace(method, "reuse collection method", action.to_owned())?;
    Ok(call)
}

fn delimiter<'n>(plan: &mut Build<'n>, func: Node<'n>) -> Result<Node<'n>> {
    let s = plan.src;
    let body = field(func, "body")?;
    let loop_node = one(nodes(body, "for_statement"), "split loop")?;
    let item = field(loop_node, "left")?;
    let branch = one(
        statements(field(loop_node, "body")?).into_iter(),
        "split decision",
    )?;
    let pred = field(branch, "condition")?;
    let test = field(pred, "function")?;
    if item.kind() != "identifier"
        || branch.kind() != "if_statement"
        || pred.kind() != "call"
        || test.kind() != "identifier"
        || !has(s, field(func, "parameters")?, s.get(test))
        || !matches!(children(field(pred,"arguments")?).as_slice(),[v] if s.get(*v)==s.get(item))
    {
        return Err("expected a unary separator predicate on the loop variable".into());
    }
    let accepted = statements(field(branch, "consequence")?);
    let head = *accepted.first().ok_or("empty separator arm")?;
    let yielded = head
        .named_child(0)
        .filter(|v| v.kind() == "yield" && v.named_child_count() == 1)
        .ok_or("expected the current group to be yielded at a separator")?;
    let bucket = yielded
        .named_child(0)
        .filter(|v| v.kind() == "identifier")
        .ok_or("missing group binding")?;
    let target = s.get(bucket);
    let init = format!("{target} = []");
    let append = format!("{target}.append({})", s.get(item));
    let alternative = field(branch, "alternative")?;
    if alternative.kind() != "else_clause"
        || !matches!(statements(field(alternative,"body")?).as_slice(),[v] if s.get(*v)==append)
        || !accepted.iter().skip(1).any(|&n| s.get(n) == init)
        || !statements(body)
            .iter()
            .any(|&n| s.get(n) == init && n.start_byte() < loop_node.start_byte())
        || nodes(branch, "identifier")
            .filter(|&id| s.get(id) == s.get(item))
            .count()
            != 2
    {
        return Err("the separator is not uniquely discarded between list groups".into());
    }
    s.line(head)?;
    let nl = plan.nl;
    let base = s.indent(head)?;
    parameter(plan, func, "False", false)?;
    plan.insert(
        head,
        "emit separator group",
        head.end_byte(),
        format!(
            "{nl}{base}if {}:{nl}{base}    yield [{}]",
            plan.proof.name,
            s.get(item)
        ),
    )?;
    Ok(head)
}
