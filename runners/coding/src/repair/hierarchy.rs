//! Resolve a plain Python class member through local bases. Stop at
//! ambiguity, multiple paths, external classes or computed bases. Do
//! not execute imports, attribute access or user-defined lookup hooks.
use crate::source::{children, nodes, Source};
use std::collections::BTreeSet;
use tree_sitter::Node;

pub(super) fn class<'t>(src: &Source<'_>, root: Node<'t>, name: &str) -> Option<Node<'t>> {
    let mut classes = nodes(root, "class_definition").filter(|&c| src.is(c, "name", name));
    let c = classes.next()?;
    if classes.next().is_some()
        || c.parent().and_then(|p| {
            if p.kind() == "decorated_definition" {
                p.parent()
            } else {
                Some(p)
            }
        }) != Some(root)
    {
        return None;
    }
    if nodes(root, "assignment").any(|n| src.is(n, "left", name)) {
        return None;
    }
    Some(c)
}

pub(super) fn member<'t>(
    src: &'t Source<'_>,
    class_node: Node<'t>,
    name: &str,
) -> Option<Node<'t>> {
    let mut stack = vec![class_node];
    let mut seen = BTreeSet::new();
    let mut found = None;
    while let Some(owner) = stack.pop() {
        if !seen.insert(owner.start_byte()) || seen.len() > 16 {
            return None;
        }
        let mut local = None;
        for stmt in children(owner.child_by_field_name("body")?) {
            let n = match stmt.kind() {
                "expression_statement" => stmt.named_child(0)?,
                "decorated_definition" => stmt.child_by_field_name("definition")?,
                _ => stmt,
            };
            if src.is(n, "name", name) || src.is(n, "left", name) {
                if local.is_some() {
                    return None;
                }
                local = Some(if n.kind() == "assignment" { n } else { stmt });
            }
        }
        if let Some(item) = local {
            if found.is_some() {
                return None;
            }
            found = Some(item);
            continue;
        }
        if let Some(bases) = owner.child_by_field_name("superclasses") {
            for base in children(bases) {
                if base.kind() != "identifier" {
                    return None;
                }
                let key = src.get(base);
                if key == "object" {
                    continue;
                }
                let parent = class(src, src.root(), key)?;
                if parent.start_byte() >= owner.start_byte() {
                    return None;
                }
                stack.push(parent);
            }
        }
    }
    found
}

/// One direct base imported from a supplied sibling in a regular package.
/// No module search, aliases, star imports, decorators or computed ancestry.
pub(super) fn sibling_base(
    ctx: &super::Context<'_>,
    definition: &str,
    candidate: &str,
    src: &Source<'_>,
    class_node: Node<'_>,
    parent: &str,
) -> bool {
    let Some((package, file)) = definition.rsplit_once('/') else {
        return false;
    };
    let Some(module) = file.strip_suffix(".py") else {
        return false;
    };
    if candidate.rsplit_once('/').map(|p| p.0) != Some(package)
        || module == "__init__"
        || !ctx
            .files
            .contains_key(format!("{package}/__init__.py").as_str())
        || ctx
            .files
            .contains_key(format!("{package}/{module}/__init__.py").as_str())
        || class_node.parent() != Some(src.root())
        || nodes(src.root(), "wildcard_import").next().is_some()
    {
        return false;
    }
    let Some(bases) = class_node.child_by_field_name("superclasses") else {
        return false;
    };
    if !matches!(children(bases).as_slice(),[base] if base.kind()=="identifier" &&src.get(*base)==parent)
    {
        return false;
    }
    let mut bindings = nodes(src.root(), "identifier")
        .filter(|&id| src.get(id) == parent && crate::operations::python_declaration(id));
    let Some(name) = bindings
        .next()
        .and_then(|id| id.parent())
        .filter(|n| n.kind() == "dotted_name")
    else {
        return false;
    };
    bindings.next().is_none()
        && name.parent().is_some_and(|import| {
            import.kind() == "import_from_statement"
                && import.parent() == Some(src.root())
                && import.end_byte() < class_node.start_byte()
                && src.is(import, "module_name", &format!(".{module}"))
                && src.get(name) == parent
        })
}

/// Ignore comments and inert string statements, preserving interpolation.
pub(super) fn code(n: Node<'_>) -> Vec<Node<'_>> {
    children(n)
        .into_iter()
        .filter(|v| {
            !v.is_extra()
                && !(v.kind() == "expression_statement"
                    && v.named_child(0).is_some_and(|n| {
                        n.kind() == "string" && nodes(n, "interpolation").next().is_none()
                    }))
        })
        .collect()
}

pub(super) fn method<'a>(s: &'a Source<'_>, cls: Node<'a>, name: &str) -> Option<Node<'a>> {
    let f = member(s, cls, name)?;
    (f.kind() == "function_definition"
        && f.parent() == cls.child_by_field_name("body")
        && s.get(f).starts_with("def ")
        && f.child_by_field_name("parameters")?
            .named_child(0)
            .is_some_and(|p| s.get(p) == "self"))
    .then_some(f)
}

/// Bind an instance attribute to one import and one initialization.
/// Other visible uses must be context manager acquisitions.
pub(super) fn reentrant(s: &Source<'_>, cls: Node<'_>, mutex: &str) -> Option<usize> {
    mutex.strip_prefix("self.")?;
    let mut names = nodes(s.root(), "identifier")
        .filter(|&id| s.get(id) == "RLock" && crate::operations::python_declaration(id));
    if !names
        .next()
        .and_then(|n| n.parent())
        .filter(|n| n.kind() == "dotted_name" && s.get(*n) == "RLock")
        .and_then(|n| n.parent())
        .is_some_and(|p| {
            p.kind() == "import_from_statement"
                && s.is(p, "module_name", "threading")
                && p.parent() == Some(s.root())
        })
        || names.next().is_some()
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return None;
    }
    let mut initialized = None;
    for target in nodes(cls, "attribute").filter(|&n| s.get(n) == mutex) {
        let parent = target.parent()?;
        match parent.kind() {
            "with_item" => {}
            "assignment"
                if parent.child_by_field_name("left") == Some(target)
                    && s.is(parent, "right", "RLock()")
                    && initialized.is_none() =>
            {
                s.check_reachable(parent).ok()?;
                initialized = Some(parent.start_position().row + 1)
            }
            _ => return None,
        }
    }
    initialized
}
