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
