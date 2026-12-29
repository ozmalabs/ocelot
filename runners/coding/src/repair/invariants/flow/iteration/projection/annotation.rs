//! Keep the caller's callback type consistent with the helper. Only
//! extend an explicit union if a peer of the same element and result
//! types independently declares each arity on the same input.
use super::*;

fn ty(param: Node<'_>) -> Option<Node<'_>> {
    param.child_by_field_name("type")?.named_child(0)
}

fn signatures(
    s: &Source<'_>,
    peer: usize,
    sequence: &str,
    arities: &[String; 3],
    list: &str,
) -> Option<usize> {
    let usage = nodes(s.root(), "for_statement").find(|&n| line(n) == peer)?;
    let owner = enclosing(usage, "function_definition")?;
    let symbol = s.get(owner.child_by_field_name("name")?);
    if declared(s, symbol)? != owner {
        return None;
    }
    let [data, cb] = arguments(usage.child_by_field_name("right")?)?[..] else {
        return None;
    };
    if params(s, owner)? != [s.get(data), s.get(cb)] {
        return None;
    }
    let mut found = [None; 3];
    for wrapper in children(s.root())
        .into_iter()
        .filter(|n| n.kind() == "decorated_definition")
    {
        let def = wrapper.child_by_field_name("definition")?;
        if !s.is(def, "name", symbol) {
            continue;
        }
        let [items, callback] = children(def.child_by_field_name("parameters")?)[..] else {
            continue;
        };
        if s.get(ty(items)?) != sequence {
            continue;
        }
        let shape = s.get(ty(callback)?);
        for (i, signature) in arities.iter().enumerate() {
            if shape == signature || i == 2 && shape == list {
                found[i] = Some(line(def));
            }
        }
    }
    found[0]?;
    found[1]?;
    found[2]
}

pub(super) fn widen(
    s: &Source<'_>,
    f: Node<'_>,
    input: &str,
    callback: &str,
    example: usize,
) -> Option<Option<(Edit, usize)>> {
    let parameters = f.child_by_field_name("parameters")?;
    let parts = children(parameters);
    let target = parts
        .iter()
        .find(|&&p| parameter(s, p).as_deref() == Some(callback))?;
    let Some(union) = ty(*target) else {
        return Some(None);
    };
    if !nodes(union, "identifier").any(|v| s.get(v) == "Callable") {
        return Some(None);
    }
    let [data, func] = parts[..] else { return None };
    if parameter(s, data)? != input
        || func != *target
        || !s.is(func, "value", "None")
        || !children(s.root())
            .iter()
            .any(|&n| s.get(n) == "from __future__ import annotations")
        || nodes(s.root(), "identifier").any(|v| s.get(v) == "int" && python_declaration(v))
        || s.get(parameters).contains('#')
    {
        return None;
    }
    let seq = ty(data)?;
    let [class, element] = children(seq)[..] else {
        return None;
    };
    let ns = s.get(class.child_by_field_name("object")?);
    let sequence = s.get(seq);
    let item = s.get(element);
    if module_alias(s, ns) != Some("typing")
        || !s.is(class, "attribute", "Sequence")
        || element.kind() != "identifier"
        || !s.is(union, "value", &format!("{ns}.Union"))
    {
        return None;
    }
    let members = children(union);
    let [_, unary, rest @ ..] = members.as_slice() else {
        return None;
    };
    let [op, params, result] = children(*unary)[..] else {
        return None;
    };
    if s.get(op) != format!("{ns}.Callable")
        || s.get(params) != format!("[{item}]")
        || !matches!(result.kind(), "identifier" | "attribute")
        || !matches!(rest.last()?.kind(), "none")
        || rest
            .iter()
            .any(|n| !matches!(n.kind(), "none" | "identifier" | "attribute"))
    {
        return None;
    }
    let callable = |args: &str| format!("{ns}.Callable[[{args}], {}]", s.get(result));
    let signatures_needed = [
        callable(item),
        callable(&format!("{item}, int")),
        callable(&format!("{item}, int, {sequence}")),
    ];
    let list = callable(&format!("{item}, int, {ns}.List[{item}]"));
    let witness = signatures(s, example, sequence, &signatures_needed, &list)?;
    let newline = newline(s);
    let pad = s
        .indent(f.child_by_field_name("body")?.named_child(0)?)
        .ok()?;
    let mut args = format!(
        "({newline}{pad}{},{newline}{pad}{callback}: {ns}.Union[{newline}",
        s.get(data)
    );
    for option in signatures_needed
        .iter()
        .rev()
        .map(String::as_str)
        .chain(rest.iter().map(|&n| s.get(n)))
    {
        args.push_str(&format!("{pad}{pad}{option},{newline}"));
    }
    args.push_str(&format!("{pad}] = None,{newline})"));
    Some(Some((Edit::replace(parameters, args), witness)))
}
