//! A method passes a relative adjustment to a setter. The setter,
//! constructor and a separate lazy initializer have to agree on the
//! instance field and how it is initialized. No naming convention links
//! the temporary variable to the field.
use super::*;

pub(super) fn member<'s>(s: &Source<'s>, n: Node<'_>) -> Option<&'s str> {
    if n.kind() != "attribute" || !s.is(n, "object", "self") {
        return None;
    }
    Some(s.get(n.child_by_field_name("attribute")?))
}

pub(super) fn method<'n>(s: &Source<'_>, body: Node<'n>, name: &str) -> Option<Node<'n>> {
    let f = unique(
        suite(body)
            .into_iter()
            .filter(|&n| n.kind() == "function_definition" && s.is(n, "name", name)),
    )?;
    let params = f.child_by_field_name("parameters")?;
    if s.get(params.named_child(0)?) != "self"
        || !stable(s, f.child_by_field_name("body")?, "self")
        || nodes(body, "identifier").any(|id| {
            python_declaration(id)
                && s.get(id) == name
                && id.parent() != Some(f)
                && enclosing(id, "function_definition").is_none()
        })
    {
        return None;
    }
    Some(f)
}

fn first_statement(block: Node<'_>) -> Option<Node<'_>> {
    suite(block).into_iter().find(|n| {
        n.kind() != "expression_statement" || n.named_child(0).is_none_or(|v| v.kind() != "string")
    })
}

fn adjustment<'n>(
    s: &Source<'_>,
    caller: Node<'_>,
    expr: Node<'n>,
    local: &str,
) -> Option<Node<'n>> {
    let sum = if expr.kind() == "call" {
        let reducer = s.get(expr.child_by_field_name("function")?);
        let [a, b] = children(expr.child_by_field_name("arguments")?)[..] else {
            return None;
        };
        if !matches!(reducer, "min" | "max") || !edits::builtin_at(s, reducer, expr) {
            return None;
        }
        match (a.kind(), b.kind()) {
            ("integer", _) => b,
            (_, "integer") => a,
            _ => return None,
        }
    } else {
        expr
    };
    let base = sum.child_by_field_name("left")?;
    let delta = sum.child_by_field_name("right")?;
    if sum.kind() != "binary_operator"
        || s.get(base) != local
        || delta.kind() != "identifier"
        || !matches!(s.get(sum.child_by_field_name("operator")?), "+" | "-")
    {
        return None;
    }
    argument(s, caller, s.get(delta))?;
    Some(base)
}

pub(super) fn position(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let (tmp, rhs) = plain_assignment(stmt)?;
    if !s.is(rhs, "function", "len") || stmt.named_child(0)?.child_count() != 3 {
        return None;
    }
    let collection = member(s, one_arg(rhs)?)?;
    let body = stmt.parent()?;
    let caller = body.parent()?;
    let methods = caller.parent()?;
    let class = methods.parent()?;
    if class.kind() != "class_definition"
        || class.parent() != Some(s.root())
        || class.child_by_field_name("superclasses").is_some()
        || class.end_byte() - class.start_byte() > 65536
        || method(s, methods, s.get(caller.child_by_field_name("name")?))? != caller
        || !plain_scope(s, caller)
        || first_statement(body)? != stmt
        || !edits::builtin_at(s, "len", stmt)
        || s.get(tmp) == "self"
        || nodes(caller, "identifier")
            .filter(|&id| s.get(id) == s.get(tmp))
            .count()
            != 2
    {
        return None;
    }
    let use_at = stmt.next_named_sibling()?;
    simple(s, stmt)?;
    simple(s, use_at)?;
    if use_at.kind() != "expression_statement" || suite(body).last() != Some(&use_at) {
        return None;
    }
    let call = use_at.named_child(0)?;
    let to = member(s, call.child_by_field_name("function")?)?;
    let local = adjustment(s, caller, one_arg(call)?, s.get(tmp))?;
    let setter = method(s, methods, to)?;
    let params = setter.child_by_field_name("parameters")?;
    let [_, param] = children(params)[..] else {
        return None;
    };
    let write = first_statement(setter.child_by_field_name("body")?)?.named_child(0)?;
    let field = write.child_by_field_name("left")?;
    let key = member(s, field)?;
    let target = s.get(field);
    if setter == caller
        || param.kind() != "identifier"
        || write.kind() != "assignment"
        || !s.is(write, "right", s.get(param))
        || key == collection
        || nodes(methods, "function_definition").any(|v| s.is(v, "name", key))
        || !plain_scope(s, setter)
    {
        return None;
    }
    let init = method(s, methods, "__init__")?.child_by_field_name("body")?;
    let none = unique(nodes(init, "assignment").filter(|&n| {
        n.parent().and_then(|p| p.parent()) == Some(init)
            && s.is(n, "left", target)
            && s.is(n, "right", "None")
    }))?;
    let guard = unique(nodes(methods, "if_statement").filter(|&n| {
        if !s.is(n, "condition", &format!("{target} is None"))
            || n.child_by_field_name("alternative").is_some()
        {
            return false;
        }
        n.child_by_field_name("consequence").is_some_and(|block| {
            matches!(suite(block).as_slice(),
            [action] if action.named_child(0).is_some_and(|v| v.kind()=="assignment"
                && v.child_count()==3 && s.is(v,"left",target) && s.is(v,"right",s.get(rhs))))
        })
    }))?;
    let other = enclosing(guard, "function_definition")?;
    if [caller, setter].contains(&other)
        || !plain_scope(s, other)
        || method(s, methods, s.get(other.child_by_field_name("name")?))? != other
        || guard.parent() != other.child_by_field_name("body")
        || s.check_reachable(guard).is_err()
        || !edits::builtin_at(s, "len", guard)
    {
        return None;
    }
    let indent = s.indent(stmt).ok()?;
    let extra = unit(s, stmt)?;
    let nl = newline(s);
    Some(Rewrite {
        rule: "reuse_stored_position",
        value: target.into(),
        line: line(stmt),
        supports: vec![
            ("unset state", line(none)),
            ("existing initialization", line(guard)),
            ("store argument", line(write)),
            ("apply adjustment", line(use_at)),
        ],
        edits: vec![
            Edit::replace(
                stmt,
                format!(
                    "if {target} is None:{nl}{indent}{extra}{target} = {}",
                    s.get(rhs)
                ),
            ),
            Edit::replace(local, target),
        ],
    })
}
