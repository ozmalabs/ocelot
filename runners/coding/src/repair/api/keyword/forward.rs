//! Follow a keyword into one locally declared callee. Its literal
//! default supplies compatibility when the caller omits the option.
use super::*;

fn target<'n>(
    s: &'n Source<'n>,
    func: Node<'n>,
    call: Node<'n>,
    name: &str,
) -> Option<(Node<'n>, Node<'n>)> {
    let callee = field(call, "function").ok()?;
    let (scope, key, skip) = match callee.kind() {
        "identifier" => (s.root(), s.get(callee), 0),
        "attribute" if s.is(callee, "object", "self") => {
            let class = enclosing(func, "class_definition")?;
            if class.child_by_field_name("superclasses").is_some() {
                return None;
            }
            (
                field(class, "body").ok()?,
                s.get(field(callee, "attribute").ok()?),
                1,
            )
        }
        _ => return None,
    };
    let def = one(
        children(scope)
            .into_iter()
            .filter(|&d| d.kind() == "function_definition" && s.is(d, "name", key)),
        key,
    )
    .ok()?;
    if def == func
        || nodes(scope, "identifier")
            .any(|id| s.get(id) == key && python_declaration(id) && id.parent() != Some(def))
    {
        return None;
    }
    let params = children(field(def, "parameters").ok()?);
    if skip == 1 && params.first().is_none_or(|&v| s.get(v) != "self") {
        return None;
    }
    let mut slot = None;
    for (i, p) in params.into_iter().enumerate().skip(skip) {
        match p.kind() {
            "default_parameter" | "typed_default_parameter" if s.is(p, "name", name) => {
                let value = field(p, "value").ok()?;
                if !matches!(s.get(value), "None" | "True" | "False")
                    && !(value.kind() == "integer" && s.get(value).len() <= 16)
                {
                    return None;
                }
                slot = Some((i - skip, value));
            }
            "identifier"
            | "typed_parameter"
            | "default_parameter"
            | "typed_default_parameter"
            | "keyword_separator" => {}
            _ => return None,
        }
    }
    let (index, value) = slot?;
    let args = children(field(call, "arguments").ok()?);
    if args.iter().any(|arg| {
        matches!(
            arg.kind(),
            "list_splat" | "dictionary_splat" | "comment" | "generator_expression"
        )
    }) || args
        .iter()
        .filter(|n| n.kind() != "keyword_argument")
        .count()
        > index
    {
        return None;
    }
    Some((call, value))
}

pub(super) fn bind<'n>(plan: &mut Build<'n>, func: Node<'n>) -> Result<Option<Node<'n>>> {
    let s = plan.src;
    let top = field(func, "body")?;
    let name = plan.proof.name.clone();
    let mut matches = nodes(top, "call").filter_map(|call| target(s, func, call, &name));
    let Some((call, value)) = matches.next() else {
        return Ok(None);
    };
    if matches.next().is_some()
        || enclosing(call, "lambda").is_some()
        || call.parent().is_none_or(|v| {
            !matches!(
                v.kind(),
                "return_statement" | "expression_statement" | "assignment"
            ) || v.child_by_field_name("left") == Some(call)
        })
    {
        return Err("ambiguous destination for the missing keyword".into());
    }
    let args = field(call, "arguments")?;
    if args.kind() != "argument_list" {
        return Err("expected explicit call arguments".into());
    }
    let (at, sep) = children(args)
        .last()
        .map_or((args.start_byte() + 1, ""), |n| (n.end_byte(), ", "));
    plan.proof
        .uses
        .push(("callee default", value.start_position().row + 1));
    parameter(plan, func, s.get(value), true)?;
    plan.insert(call, "pass keyword", at, format!("{sep}{name}={name}"))?;
    Ok(Some(call))
}
