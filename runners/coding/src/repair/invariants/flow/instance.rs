//! Recover an instance method's relationship to the receiver. A display
//! method should not edit a list by alias. A builder asked to preserve a
//! subclass needs the receiver's runtime class, not a fixed constructor.
use super::state::{member, method};
use super::*;

pub(super) fn requested(rule: &Rewrite, ticket: &str) -> bool {
    let title = ticket.lines().next().unwrap_or_default();
    let words: Vec<_> = title
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .filter(|w| !w.is_empty())
        .collect();
    let mentions = |values: &[&str]| {
        words
            .iter()
            .any(|w| values.iter().any(|v| w.eq_ignore_ascii_case(v)))
    };
    match rule.rule {
        "snapshot_for_display" => {
            mentions(&[
                "print",
                "printing",
                "display",
                "repr",
                "__repr__",
                "str",
                "__str__",
                "rendering",
                "formatting",
            ]) && mentions(&[
                "altered", "alter", "mutate", "mutating", "mutation", "changes", "changed",
                "modifies", "modified", "side", "state",
            ]) && mentions(&[
                "fix", "fixed", "avoids", "avoid", "prevent", "stop", "without", "never", "not",
            ]) && !mentions(&["allow", "permit", "enable", "keep"])
        }
        "preserve_receiver_class" => {
            words.contains(&rule.value.as_str())
                && mentions(&[
                    "subclass",
                    "subclasses",
                    "subclassing",
                    "subtype",
                    "subtypes",
                ])
                && mentions(&[
                    "create",
                    "creation",
                    "creating",
                    "construction",
                    "return",
                    "preserve",
                    "support",
                ])
                && !mentions(&[
                    "not", "never", "disable", "ignore", "avoid", "disallow", "prevent", "without",
                    "stop", "don",
                ])
        }
        _ => false,
    }
}

fn instance<'n>(s: &Source<'_>, stmt: Node<'n>) -> Option<(Node<'n>, Node<'n>)> {
    let f = enclosing(stmt, "function_definition")?;
    let methods = f.parent()?;
    let class = methods.parent()?;
    if class.kind() != "class_definition"
        || class.parent()? != s.root()
        || s.get(class).len() > 65536
        || !plain_scope(s, f)
        || statements(f)?.first() != Some(&stmt)
        || method(s, methods, s.get(f.child_by_field_name("name")?))? != f
    {
        return None;
    }
    simple(s, stmt)?;
    Some((f, methods))
}

/// An alias participates in exactly one mutation, then one formatting
/// call. A separate reader of this field can observe the unwanted write.
pub(super) fn display(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let (local, value) = plain_assignment(stmt)?;
    member(s, value)?;
    let view = enclosing(stmt, "function_definition")?;
    if !matches!(
        s.get(view.child_by_field_name("name")?),
        "__repr__" | "__str__"
    ) {
        return None;
    }
    let (_, methods) = instance(s, stmt)?;
    let field = s.get(value);
    let alias = s.get(local);
    let body = view.child_by_field_name("body")?;
    let [binding, change, read] = nodes(body, "identifier")
        .filter(|&id| s.get(id) == alias && !crate::operations::python_label(id))
        .collect::<Vec<_>>()[..]
    else {
        return None;
    };
    if binding != local
        || alias == "self"
        || children(view.child_by_field_name("parameters")?).len() != 1
    {
        return None;
    }
    let write = change.parent()?;
    match write.kind() {
        "augmented_assignment"
            if s.is(write, "left", alias)
                && s.is(write, "operator", "+=")
                && write.child_by_field_name("right")?.kind() == "list" => {}
        "attribute"
            if s.is(write, "object", alias)
                && matches!(
                    s.get(write.child_by_field_name("attribute")?),
                    "append" | "extend"
                )
                && write.parent()?.kind() == "call"
                && one_arg(write.parent()?).is_some() => {}
        _ => return None,
    }
    let format = read.parent()?.parent()?;
    let callee = format.child_by_field_name("function")?;
    if format.kind() != "call"
        || one_arg(format)? != read
        || !(s.is(callee, "attribute", "join")
            && callee.child_by_field_name("object")?.kind() == "string"
            || matches!(s.get(callee), "str" | "repr")
                && edits::builtin_at(s, s.get(callee), format))
    {
        return None;
    }
    let init = method(s, methods, "__init__")?;
    let set = unique(nodes(methods, "assignment").filter(|&n| s.is(n, "left", field)))?;
    if set.parent()?.parent() != init.child_by_field_name("body")
        || set.child_by_field_name("right")?.kind() != "list"
        || nodes(methods, "augmented_assignment").any(|n| s.is(n, "left", field))
    {
        return None;
    }
    let consumer = unique(nodes(methods, "for_statement").filter(|&n| s.is(n, "right", field)))?;
    if [view, init].contains(&enclosing(consumer, "function_definition")?) {
        return None;
    }
    Some(Rewrite {
        rule: "snapshot_for_display",
        value: field.into(),
        line: line(stmt),
        supports: vec![
            ("stored list", line(set)),
            ("local mutation", line(write)),
            ("format local list", line(format)),
            ("read instance list", line(consumer)),
        ],
        edits: vec![Edit::replace(value, format!("{field}[:]"))],
    })
}

/// A fluent builder instantiates its enclosing class with no arguments,
/// derives a field from the same field on the receiver and returns the
/// new instance. Reuse an existing spelling of the receiver's class.
pub(super) fn builder(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let (local, create) = plain_assignment(stmt)?;
    if !s.is(create, "arguments", "()") {
        return None;
    }
    let callee = create.child_by_field_name("function")?;
    let class = enclosing(stmt, "class_definition")?;
    let name = s.get(callee);
    if callee.kind() != "identifier" || !s.is(class, "name", name) {
        return None;
    }
    let (f, methods) = instance(s, stmt)?;
    let init = method(s, methods, "__init__")?;
    if f == init
        || children(init.child_by_field_name("parameters")?).len() != 1
        || exceptions::declaration(s, s.root(), name)? != class
        || !edits::builtin_at(s, "type", stmt)
    {
        return None;
    }
    let body = statements(f)?;
    let [_, ref writes @ .., ret] = body[..] else {
        return None;
    };
    let object = s.get(local);
    if object == "self"
        || argument(s, f, object).is_some()
        || ret.kind() != "return_statement"
        || s.get(ret.named_child(0)?) != object
        || !(1..=5).contains(&writes.len())
    {
        return None;
    }
    for write in writes {
        let set = write.named_child(0)?;
        if write.kind() != "expression_statement"
            || set.kind() != "assignment"
            || !s.is(set.child_by_field_name("left")?, "object", object)
        {
            return None;
        }
    }
    let update = writes[0].named_child(0)?;
    let lhs = update.child_by_field_name("left")?;
    let add = update.child_by_field_name("right")?;
    let carry = add.child_by_field_name("left")?;
    let field = member(s, carry)?;
    if !s.is(lhs, "attribute", field)
        || add.kind() != "binary_operator"
        || !s.is(add, "operator", "+")
        || !matches!(add.child_by_field_name("right")?.kind(), "tuple" | "list")
    {
        return None;
    }
    let origin = unique(nodes(init, "assignment").filter(|&n| s.is(n, "left", s.get(carry))))?;
    let example = unique(nodes(methods, "call").filter(|&call| {
        s.is(call, "function", "type")
            && s.is(call, "arguments", "(self)")
            && call
                .parent()
                .is_some_and(|p| s.is(p, "attribute", "__name__"))
    }))?;
    let peer = enclosing(example, "function_definition")?;
    if peer == f
        || method(s, methods, s.get(peer.child_by_field_name("name")?))? != peer
        || !edits::builtin_at(s, "type", example)
    {
        return None;
    }
    Some(Rewrite {
        rule: "preserve_receiver_class",
        value: name.into(),
        line: line(stmt),
        supports: vec![
            ("instance field", line(origin)),
            ("receiver class", line(example)),
            ("derive new field", line(update)),
            ("return new instance", line(ret)),
        ],
        edits: vec![Edit::replace(callee, s.get(example).to_owned())],
    })
}
