use super::*;

fn builtin(name: &str) -> bool {
    matches!(
        name,
        "Exception"
            | "ValueError"
            | "TypeError"
            | "LookupError"
            | "IndexError"
            | "KeyError"
            | "AttributeError"
            | "RuntimeError"
            | "NotImplementedError"
            | "OverflowError"
    )
}

/// Accept only ordinary subclasses without constructor or dispatch changes.
fn class(s: &Source<'_>, name: &str) -> Option<Vec<(&'static str, usize)>> {
    let mut base = name;
    let mut facts = vec![];
    for _ in 0..6 {
        if builtin(base) {
            return edits::builtin(s, base).then_some(facts);
        }
        let def = origin::declaration(s, s.root(), base)?;
        let [parent] = children(def.child_by_field_name("superclasses")?)[..] else {
            return None;
        };
        if def.kind() != "class_definition"
            || parent.kind() != "identifier"
            || children(def.child_by_field_name("body")?)
                .into_iter()
                .any(|child| {
                    !matches!(child.kind(), "pass_statement" | "comment")
                        && !(child.kind() == "expression_statement"
                            && child
                                .named_child(0)
                                .is_some_and(|value| matches!(value.kind(), "string" | "ellipsis")))
                })
        {
            return None;
        }
        facts.push((
            if facts.is_empty() {
                "exception class"
            } else {
                "exception base"
            },
            line(def),
        ));
        base = s.get(parent);
    }
    None
}

fn attribute_route(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    object: Node<'_>,
    target: &str,
    old: &str,
) -> Option<Vec<Dependency>> {
    let receiver = s.get(object);
    let module = flow::iteration::module_alias(s, receiver)?;
    if object.kind() != "identifier"
        || nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "attribute").any(|access| {
            s.is(access, "object", receiver)
                && (s.is(access, "attribute", target) || s.is(access, "attribute", old))
                && access.parent().is_some_and(|n| {
                    n.kind() == "delete_statement" || n.child_by_field_name("left") == Some(access)
                })
        })
    {
        return None;
    }
    let library = Origin::locate(ctx, path, module, target)?;
    let facts = class(&library.source, target)?;
    library.proof(target, "exception", facts)
}

pub(super) fn change(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    stmt: Node<'_>,
    priority: i32,
    target: &str,
) -> Option<Change> {
    let [call] = children(stmt)[..] else {
        return None;
    };
    let name = call.child_by_field_name("function")?;
    if call.kind() != "call"
        || !children(call.child_by_field_name("arguments")?)
            .iter()
            .all(|arg| matches!(arg.kind(), "string" | "identifier"))
        || stmt.start_position().row != stmt.end_position().row
    {
        return None;
    }
    let (qualifier, wanted) = target
        .rsplit_once('.')
        .map_or((None, target), |(q, v)| (Some(q), v));
    let mut supports = vec![("raise site", line(stmt))];
    let (site, deps) = match name.kind() {
        "attribute" => {
            let object = name.child_by_field_name("object")?;
            if qualifier.is_some_and(|q| q != s.get(object)) {
                return None;
            }
            let site = name.child_by_field_name("attribute")?;
            let deps = attribute_route(ctx, path, s, object, wanted, s.get(site))?;
            (site, deps)
        }
        "identifier" if qualifier.is_none() => {
            supports.extend(class(s, wanted)?);
            (name, vec![])
        }
        _ => return None,
    };
    if !s.get(site).starts_with(|c: char| c.is_ascii_uppercase()) || s.get(site) == wanted {
        return None;
    }
    if let Some(guard) = enclosing(stmt, "if_statement") {
        supports.push(("existing rejection condition", line(guard)));
    }
    let rule = Rewrite {
        rule: "raise_named_exception",
        line: line(stmt),
        value: target.into(),
        supports,
        edits: vec![Edit::replace(site, wanted)],
    };
    let mut change = offer(s, stmt, rule, path, priority)?;
    let Binding::Invariant { dependencies, .. } = change.binding.as_deref_mut()? else {
        return None;
    };
    *dependencies = deps;
    Some(change)
}
