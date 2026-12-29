//! Evidence that the two inputs of a substitution have separate jobs.
use super::*;

/// The key of a simple mapping lookup also selects the item to refresh.
pub(in crate::repair) fn lookup<'n>(
    s: &Source<'_>,
    call: Node<'n>,
) -> Option<(Node<'n>, Node<'n>)> {
    let f = call.child_by_field_name("function")?;
    let store = f.child_by_field_name("object")?;
    let [key] = children(call.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    (call.kind() == "call"
        && s.is(f, "attribute", "get")
        && matches!(store.kind(), "identifier" | "attribute")
        && key.kind() == "identifier")
        .then_some((store, key))
}

pub(in crate::repair) fn refresh(s: &Source<'_>, call: Node<'_>, store: &str, key: &str) -> bool {
    let Some(f) = call.child_by_field_name("function") else {
        return false;
    };
    let Some(args) = call.child_by_field_name("arguments") else {
        return false;
    };
    call.kind() == "call"
        && s.is(f, "object", store)
        && s.is(f, "attribute", "move_to_end")
        && children(args).first().is_some_and(|&k| s.get(k) == key)
}

fn key_use(s: &Source<'_>, call: Node<'_>, op: &str, replacement: Option<&str>) -> Option<Binding> {
    let branch = call.parent()?;
    if branch.kind() != "if_statement" || branch.child_by_field_name("condition")? != call {
        return None;
    }
    let (map, key) = lookup(s, call)?;
    let body = branch.child_by_field_name("consequence")?;
    let use_site = nodes(body, "call").find(|&v| refresh(s, v, s.get(map), s.get(key)))?;
    let reason = if let Some(other) = replacement {
        // Only claim a key/value conflict for an observed assignment of the
        // substituted operand into the same mapping at the original key.
        nodes(branch, "assignment").find(|&write| {
            write.child_by_field_name("left").is_some_and(|left| {
                left.kind() == "subscript"
                    && s.is(left, "value", s.get(map))
                    && s.is(left, "subscript", s.get(key))
            }) && s.is(write, "right", other)
        })?;
        "lookup_uses_stored_value"
    } else if op == "negate_condition" {
        "refreshes_absent_key"
    } else {
        "null_value_confused_with_absent_key"
    };
    Some(conflict_at(s, reason, key, use_site))
}

fn inputs(s: &Source<'_>, f: Node<'_>, value: Node<'_>, replacement: &str) -> Option<()> {
    let params = f.child_by_field_name("parameters")?;
    [s.get(value), replacement]
        .iter()
        .all(|&v| {
            nodes(params, "identifier")
                .any(|id| s.get(id) == v && crate::operations::python_declaration(id))
        })
        .then_some(())
}

/// Returning the same argument twice can make two calls look distinct
/// solely because the callbacks differ. Preserve positional roles.
fn pair(s: &Source<'_>, value: Node<'_>, replacement: &str) -> Option<Binding> {
    let tuple = value.parent()?;
    if tuple.kind() != "tuple"
        || tuple.parent()?.kind() != "return_statement"
        || tuple.named_child_count() != 2
    {
        return None;
    }
    let f = enclosing(tuple, "function_definition")?;
    inputs(s, f, value, replacement)?;
    let peer = children(tuple)
        .into_iter()
        .find(|&n| n != value && s.get(n) == replacement)?;
    Some(conflict_at(s, "collapses_output_inputs", value, peer))
}

/// Overwriting two distinct constructor arguments with the same parameter
/// can bypass validation and make independent fields aliases.
fn capture(s: &Source<'_>, value: Node<'_>, replacement: &str) -> Option<Binding> {
    let assignment = value.parent()?;
    if assignment.kind() != "assignment" || assignment.child_by_field_name("right")? != value {
        return None;
    }
    let field = assignment.child_by_field_name("left")?;
    if field.kind() != "attribute" || !s.is(field, "object", "self") {
        return None;
    }
    let f = enclosing(assignment, "function_definition")?;
    inputs(s, f, value, replacement)?;
    if !s.is(f, "name", "__init__") {
        return None;
    }
    let peer = nodes(f.child_by_field_name("body")?, "assignment").find(|&v| {
        s.is(v, "right", replacement)
            && v.child_by_field_name("left").is_some_and(|target| {
                target.kind() == "attribute"
                    && s.is(target, "object", "self")
                    && s.get(target) != s.get(field)
            })
            && enclosing(v, "function_definition") == Some(f)
    })?;
    Some(conflict_at(s, "collapses_constructor_inputs", field, peer))
}

pub(super) fn conflict(
    s: &Source<'_>,
    n: Node<'_>,
    op: &str,
    replacement: &str,
) -> Option<Binding> {
    match op {
        "call_presence" | "negate_condition" => key_use(s, n, op, None),
        "local_operand" if n.kind() == "identifier" => {
            if n.parent()?.kind() == "argument_list" {
                key_use(s, n.parent()?.parent()?, op, Some(replacement))
            } else {
                capture(s, n, replacement).or_else(|| pair(s, n, replacement))
            }
        }
        _ => None,
    }
}
