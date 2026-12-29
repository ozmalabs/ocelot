//! A mapping constructor may normalize every nested value. Delegating
//! copy() back to that constructor then loses identity. A distinct deep
//! copy protocol gives us a second witness to the intended separation.
use super::*;
use crate::{operations::python_declaration, repair::edits};

pub(super) fn requested(ticket: &str) -> bool {
    let lower = ticket.to_ascii_lowercase();
    let terms = lower
        .split(|c: char| !c.is_ascii_alphabetic())
        .filter(|w| !w.is_empty())
        .collect::<Vec<_>>();
    let subject = match terms.as_slice() {
        [goal @ .., "and", "corresponding", "test" | "tests"] => goal,
        _ => terms.as_slice(),
    };
    matches!(
        subject,
        ["fix" | "repair" | "correct", "copy" | "copies"]
            | ["fix" | "repair" | "correct", "shallow", "copy" | "copies"]
            | ["fix" | "repair" | "correct", "implementation", "of", "copy"]
            | ["make", "copy", "shallow"]
            | ["preserve", "nested", "identity", "in", "copy"]
    )
}

fn library<'n>(s: &'n Source<'_>, cls: Node<'n>) -> Option<(&'n str, Node<'n>)> {
    let deep = method(s, cls, "__deepcopy__")?;
    let mut calls = nodes(deep, "call").filter_map(|call| {
        let fun = call.child_by_field_name("function")?;
        s.is(fun, "attribute", "deepcopy")
            .then(|| fun.child_by_field_name("object"))?
    });
    let module = calls.next()?;
    let name = s.get(module);
    if module.kind() != "identifier"
        || calls.any(|n| s.get(n) != name)
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return None;
    }
    let declaration = unique(nodes(s.root(), "identifier").filter(|&id| {
        s.get(id) == name
            && python_declaration(id)
            && !id.parent().is_some_and(|n| {
                n.kind() == "function_definition" && n.parent() == cls.child_by_field_name("body")
            })
    }))?;
    let item = declaration.parent()?;
    let import = item.parent()?;
    if !((item.kind() == "dotted_name" && s.get(item) == "copy")
        || (item.kind() == "aliased_import" && s.is(item, "name", "copy")))
        || import.kind() != "import_statement"
        || import.parent() != Some(s.root())
        || import.end_byte() > cls.start_byte()
        || nodes(s.root(), "assignment").any(|n| s.is(n, "left", &format!("{name}.copy")))
    {
        return None;
    }
    Some((name, module))
}

/// The same key and value from a mapping loop must reach an indexed
/// assignment, with the value passed through a normalizer on the way.
fn conversion<'n>(s: &Source<'_>, init: Node<'n>) -> Option<Node<'n>> {
    unique(nodes(init, "assignment").filter_map(|assign| {
        let loop_ = enclosing(assign, "for_statement")?;
        let source = loop_.child_by_field_name("right")?;
        if !s.is(source, "arguments", "()")
            || !s.is(
                source.child_by_field_name("function")?,
                "attribute",
                "items",
            )
        {
            return None;
        }
        let [key, value] = children(loop_.child_by_field_name("left")?)[..] else {
            return None;
        };
        let left = assign.child_by_field_name("left")?;
        let right = assign.child_by_field_name("right")?;
        if key.kind() != "identifier"
            || value.kind() != "identifier"
            || left.kind() != "subscript"
            || !s.is(left, "value", "self")
            || !s.is(left, "subscript", s.get(key))
            || right.kind() != "call"
        {
            return None;
        }
        let fun = right.child_by_field_name("function")?;
        let [arg] = children(right.child_by_field_name("arguments")?)[..] else {
            return None;
        };
        (s.get(arg) == s.get(value)
            && (s.is(fun, "object", "self")
                || (matches!(s.get(fun), "dict" | "list" | "tuple" | "set")
                    && edits::builtin_at(s, s.get(fun), right))))
        .then_some(right)
    }))
}

pub(super) fn derive<'n>(ctx: &Context<'_>, s: &'n Source<'_>, cls: Node<'n>) -> Option<Plan<'n>> {
    let owner = s.get(cls.child_by_field_name("name")?);
    let copy = method(s, cls, "copy")?;
    if !s.is(cls, "superclasses", "(dict)")
        || !edits::builtin_at(s, "dict", cls)
        || !s.is(copy, "parameters", "(self)")
        || s.get(copy).to_ascii_lowercase().contains("deep")
        || ctx
            .files
            .keys()
            .any(|p| p.rsplit('/').next() == Some("copy.py") || p.ends_with("copy/__init__.py"))
        || nodes(cls, "identifier").any(|n| {
            matches!(
                s.get(n),
                "__copy__" | "__reduce__" | "__reduce_ex__" | "__new__"
            ) || (s.get(n) == "__getattribute__" && python_declaration(n))
        })
    {
        return None;
    }
    let [stmt] = code(copy.child_by_field_name("body")?)[..] else {
        return None;
    };
    let call = stmt.named_child(0)?;
    let constructor = s.get(call.child_by_field_name("function")?);
    if stmt.kind() != "return_statement"
        || call.kind() != "call"
        || !s.is(call, "arguments", "(self)")
        || (constructor != owner
            && constructor != "self.__class__"
            && !(constructor == "type(self)" && edits::builtin_at(s, "type", call)))
    {
        return None;
    }
    let (module, sibling) = library(s, cls)?;
    let converted = conversion(s, method(s, cls, "__init__")?)?;
    let mut proof = Proof {
        callback: None,
        owner: owner.into(),
        subject: "shallow copies".into(),
        sites: vec![],
    };
    proof.site("rebuilds stored values", "__init__", converted, true);
    proof.site("calls the constructor", "copy", call, true);
    proof.site(
        "uses the standard copy module",
        "__deepcopy__",
        sibling,
        false,
    );
    let replacement = format!("{module}.copy(self)");
    Some(Plan {
        operation: "preserve_shallow_identity",
        anchor: call,
        edits: vec![Edit::replace(call, &replacement)],
        replacement,
        proof,
    })
}
