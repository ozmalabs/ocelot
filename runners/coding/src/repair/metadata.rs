//! A partial application does not automatically copy its function's
//! identity. Reuse the module's imported decorator and a live parameter.
use crate::source::{children, enclosing, nodes, Source};
use tree_sitter::Node;

pub(super) fn reported(text: &str) -> bool {
    let lower = text.to_ascii_lowercase();
    (text.contains("'functools.partial' object has no attribute") && text.contains("__name__"))
        || lower.contains("partial")
            && lower.contains("preserve")
            && (lower.contains("function name")
                || lower.contains("wrapper assignments")
                || lower.contains("function metadata"))
}

pub(super) fn imports(src: &Source<'_>) -> bool {
    if nodes(src.root(), "wildcard_import").next().is_some() {
        return false;
    }
    ["partial", "wraps"].iter().all(|&name| {
        let mut bindings = nodes(src.root(), "identifier").filter(|&id| {
            src.get(id) == name
                && (crate::operations::binds_name(id)
                    || id
                        .parent()
                        .is_some_and(|p| p.kind() == "typed_default_parameter"))
        });
        let Some(id) = bindings.next() else {
            return false;
        };
        let Some(import) = enclosing(id, "import_from_statement") else {
            return false;
        };
        bindings.next().is_none()
            && id.parent().is_some_and(|n| n.kind() == "dotted_name")
            && import.parent() == Some(src.root())
            && src.is(import, "module_name", "functools")
    })
}

pub(super) fn wrapper(src: &Source<'_>, call: Node<'_>) -> Option<String> {
    if !src.is(call, "function", "partial") || src.get(call).len() > 384 {
        return None;
    }
    let parent = call.parent()?;
    let f = enclosing(call, "function_definition")?;
    match parent.kind() {
        "return_statement" => {}
        "assignment" if parent.child_by_field_name("right") == Some(call) => {
            let dest = parent.child_by_field_name("left")?;
            if dest.kind() != "identifier"
                || nodes(f, "call").any(|c| {
                    src.is(c, "function", "update_wrapper")
                        && c.child_by_field_name("arguments")
                            .and_then(|a| a.named_child(0))
                            .is_some_and(|n| src.get(n) == src.get(dest))
                })
            {
                return None;
            }
        }
        _ => return None,
    }
    let arg = call.child_by_field_name("arguments")?.named_child(0)?;
    let original = if arg.kind() == "call" {
        let attr = arg.child_by_field_name("function")?;
        if !src.is(attr, "attribute", "__get__") {
            return None;
        }
        attr.child_by_field_name("object")?
    } else {
        arg
    };
    if original.kind() != "identifier" {
        return None;
    }
    let name = src.get(original);
    for scope in std::iter::successors(Some(f), |&owner| enclosing(owner, "function_definition")) {
        if [
            "assignment",
            "augmented_assignment",
            "for_statement",
            "for_in_clause",
            "named_expression",
        ]
        .iter()
        .any(|kind| nodes(scope, kind).any(|a| src.is(a, "left", name) || src.is(a, "name", name)))
        {
            return None;
        }
        let parameter = children(scope.child_by_field_name("parameters")?)
            .into_iter()
            .any(|p| src.get(p) == name || src.is(p, "name", name));
        if parameter {
            return Some(format!("wraps({name})({})", src.get(call)));
        }
    }
    None
}
