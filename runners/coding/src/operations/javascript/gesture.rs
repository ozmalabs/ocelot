//! End an interaction whose selected object has been removed. For a
//! reversible pointer preview, use the move handler's fields and formatting
//! to distinguish preview values from subsequent manual edits.
mod pointer;
mod preview;
use super::{binds_or_writes, click, function, owner, stable};
use crate::{evidence::Evidence, source::*};
pub(in crate::operations) use pointer::bind;
use tree_sitter::Node;

fn member(path: &str) -> Result<(&str, &str)> {
    let (state, property) = path
        .split_once('.')
        .ok_or("name a state and one property")?;
    if inherited(property) {
        return Err("use a data property".into());
    }
    Ok((identifier(state)?, identifier(property)?))
}

// A fresh literal can still inherit a value. A nullish assignment would
// then skip the first capture and later read the inherited property.
fn inherited(name: &str) -> bool {
    matches!(
        name,
        "__proto__"
            | "prototype"
            | "constructor"
            | "toString"
            | "valueOf"
            | "toLocaleString"
            | "isPrototypeOf"
            | "propertyIsEnumerable"
            | "hasOwnProperty"
            | "__defineGetter__"
            | "__defineSetter__"
            | "__lookupGetter__"
            | "__lookupSetter__"
    )
}

fn shadowed(src: &Source<'_>, names: &[&str]) -> bool {
    nodes(src.root(), "identifier")
        .chain(nodes(src.root(), "shorthand_property_identifier_pattern"))
        .any(|id| {
            names.contains(&src.get(id))
                && (binds_or_writes(id) || enclosing(id, "import_statement").is_some())
        })
}

fn comment(note: &[&str], indent: &str) -> Result<String> {
    match note {
        [] => Ok(String::new()),
        ["because", message]
            if !message.is_empty()
                && message.len() <= 512
                && message.trim() == *message
                && !message.chars().any(char::is_control)
                && !message.contains(['\u{2028}', '\u{2029}']) =>
        {
            Ok(format!("// {message}\n{indent}"))
        }
        _ => Err("use because followed by a short single-line comment".into()),
    }
}

fn variable<'a>(src: &'a Source<'_>, g: &mut Evidence, name: &str) -> Result<Node<'a>> {
    identifier(name)?;
    let declaration = g.one(
        &format!("module variable {name}"),
        nodes(src.root(), "variable_declarator").filter(|&n| src.is(n, "name", name)),
    )?;
    let list = declaration.parent().ok_or("missing declaration")?;
    if list.kind() != "lexical_declaration" || list.parent() != Some(src.root()) {
        return Err(format!("expected a module variable for {name}"));
    }
    let binding = field(declaration, "name")?;
    for id in nodes(src.root(), "identifier")
        .chain(nodes(src.root(), "shorthand_property_identifier_pattern"))
        .filter(|&id| id != binding && src.get(id) == name)
    {
        if enclosing(id, "import_statement").is_some()
            || binds_or_writes(id)
                && !id.parent().is_some_and(|p| {
                    p.kind() == "assignment_expression" && p.child_by_field_name("left") == Some(id)
                })
        {
            return Err(format!("conflicting binding for {name}"));
        }
    }
    Ok(declaration)
}

fn key<'a>(src: &Source<'a>, item: Node<'_>) -> Result<&'a str> {
    match item.kind() {
        "shorthand_property_identifier" => identifier(src.get(item)),
        "pair" => identifier(src.get(field(item, "key")?)),
        _ => Err("the interaction must start with a plain object".into()),
    }
}

/// Require a fresh state object and direct uses. Aliases or computed
/// accesses could contain another writer to the requested storage slot.
fn interaction<'a>(src: &'a Source<'_>, g: &mut Evidence, state: &str) -> Result<Node<'a>> {
    let decl = variable(src, g, state)?;
    if shadowed(src, &["undefined"])
        || !decl.parent().is_some_and(|n| src.is(n, "kind", "let"))
        || decl
            .child_by_field_name("value")
            .is_some_and(|n| src.get(n) != "undefined")
    {
        return Err("expected mutable, initially empty interaction state".into());
    }
    let mut starts = vec![];
    let binding = field(decl, "name")?;
    for id in nodes(src.root(), "identifier")
        .chain(nodes(src.root(), "shorthand_property_identifier"))
        .filter(|&n| src.get(n) == state && n != binding)
    {
        let p = id.parent().ok_or("missing state use")?;
        match p.kind() {
            "assignment_expression" if p.child_by_field_name("left") == Some(id) => {
                let value = field(p, "right")?;
                if value.kind() == "object"
                    && p.parent()
                        .is_some_and(|s| s.kind() == "expression_statement")
                {
                    starts.push(p);
                } else if src.get(value) != "undefined" {
                    return Err("state may carry values from an earlier interaction".into());
                }
            }
            "member_expression" if p.child_by_field_name("object") == Some(id) => {}
            "unary_expression" if src.is(p, "operator", "!") => {}
            "binary_expression"
                if src.is(p, "operator", "&&") && p.child_by_field_name("left") == Some(id) => {}
            "parenthesized_expression"
                if p.parent().is_some_and(|n| n.kind() == "if_statement") => {}
            _ => return Err(format!("indirect use of {state}")),
        }
    }
    let start = g.one("fresh interaction object", starts)?;
    let mut keys = std::collections::BTreeSet::new();
    for item in children(field(start, "right")?) {
        let name = key(src, item)?;
        if inherited(name) || !keys.insert(name) {
            return Err("ambiguous initial interaction properties".into());
        }
    }
    Ok(start)
}

fn writes<'a>(src: &'a Source<'_>, path: &'a str) -> impl Iterator<Item = Node<'a>> {
    nodes(src.root(), "assignment_expression").filter(move |&n| src.is(n, "left", path))
}

pub(in crate::operations) fn end(
    src: &Source<'_>,
    g: &mut Evidence,
    path: &str,
    list: &str,
    name: &str,
    note: &[&str],
) -> Result<Vec<Edit>> {
    let (state, object) = member(path)?;
    let start = interaction(src, g, state)?;
    let supplied = children(field(start, "right")?)
        .into_iter()
        .any(|item| key(src, item) == Ok(object));
    if usize::from(supplied) + writes(src, path).count() != 1 {
        return Err("expected one source of the selected object".into());
    }
    let collection = variable(src, g, list)?;
    if field(collection, "value")?.kind() != "array" {
        return Err("expected an array of current objects".into());
    }
    let update = function(src, g, identifier(name)?)?;
    let body = field(update, "body")?;
    if update.parent() != Some(src.root()) {
        return Err("expected a module function".into());
    }
    stable(src, src.root(), field(update, "name")?)?;
    g.one(
        "iteration over the current objects",
        children(body).into_iter().filter(|&n| {
            n.kind() == "for_in_statement"
                && src.is(n, "operator", "of")
                && src.is(n, "right", list)
        }),
    )?;
    let first = body.named_child(0).ok_or("empty update function")?;
    let indent = src.indent(first)?;
    if indent.is_empty() || first.named_child(0).is_some_and(|n| n.kind() == "string") {
        return Err("expected an indented function body without a directive".into());
    }
    let note = comment(note, indent)?;
    let line = format!(
        "{note}if({state}?.{object} && !{list}.includes({path})){state}=undefined;\n{indent}"
    );
    let pos = first.start_byte();
    let present = src.text[pos..].starts_with(&line);
    if nodes(body, "identifier")
        .any(|n| src.get(n) == state && (!present || n.start_byte() >= pos + line.len()))
    {
        return Err("other interaction logic in the update function".into());
    }
    g.observe(
        "CodeCollectionMembership",
        &[
            ("selection", path),
            ("collection", list),
            ("function", name),
        ],
    )?;
    Ok(if present {
        vec![]
    } else {
        vec![Edit::insert(pos, line)]
    })
}

pub(in crate::operations) fn contains(src: &Source<'_>, element: &str) -> bool {
    nodes(src.root(), "member_expression").any(|n| {
        src.is(n, "object", element)
            && (src.is(n, "property", "onpointermove") || src.is(n, "property", "onpointercancel"))
    })
}

fn handler<'a>(
    src: &'a Source<'_>,
    g: &mut Evidence,
    element: &str,
    event: &str,
) -> Result<Node<'a>> {
    let target = g.one(
        &format!("{element}.{event}"),
        nodes(src.root(), "member_expression")
            .filter(|&n| src.is(n, "object", element) && src.is(n, "property", event)),
    )?;
    let assignment = target.parent().ok_or("missing pointer handler")?;
    let mut arrow = field(assignment, "right")?;
    if event == "onpointercancel"
        && arrow.kind() == "assignment_expression"
        && src.is(arrow, "left", &format!("{element}.onlostpointercapture"))
    {
        arrow = field(arrow, "right")?;
    }
    let body = field(arrow, "body")?;
    if assignment.kind() != "assignment_expression"
        || assignment.child_by_field_name("left") != Some(target)
        || assignment
            .parent()
            .is_none_or(|s| s.kind() != "expression_statement" || s.parent() != Some(src.root()))
        || arrow.kind() != "arrow_function"
        || arrow.child(0).is_some_and(|n| n.kind() == "async")
        || body.kind() != "statement_block"
    {
        return Err("expected a direct synchronous pointer handler".into());
    }
    Ok(body)
}

fn inside(outer: Node<'_>, inner: Node<'_>) -> bool {
    outer.start_byte() <= inner.start_byte() && inner.end_byte() <= outer.end_byte()
}

fn surface(src: &Source<'_>, g: &mut Evidence, element: &str) -> Result<()> {
    let target = variable(src, g, element)?;
    stable(src, src.root(), field(target, "name")?)?;
    let lookup = field(target, "value")?;
    if lookup.kind() != "call_expression"
        || !matches!(children(field(lookup, "arguments")?).as_slice(), [n] if n.kind()=="string")
    {
        return Err("expected a DOM id for the pointer target".into());
    }
    click::lookup(src, g, target, lookup)?;
    if nodes(src.root(), "subscript_expression").any(|n| src.is(n, "object", element))
        || nodes(src.root(), "member_expression").any(|n| {
            (src.is(n, "object", element) && src.is(n, "property", "addEventListener"))
                || (src.get(n) == "document.getElementById" && binds_or_writes(n))
        })
    {
        return Err("expected direct pointer handlers and a stable DOM lookup".into());
    }
    Ok(())
}

pub(in crate::operations) fn restore(
    src: &Source<'_>,
    g: &mut Evidence,
    path: &str,
    element: &str,
    storage: &str,
    note: &[&str],
) -> Result<Vec<Edit>> {
    let (state, _) = member(path)?;
    let (destination, slot) = member(storage)?;
    if state != destination || path == storage {
        return Err("store original fields separately on the same state".into());
    }
    let start = interaction(src, g, state)?;
    surface(src, g, element)?;
    let down = handler(src, g, element, "onpointerdown")?;
    let movement = handler(src, g, element, "onpointermove")?;
    let cancel = handler(src, g, element, "onpointercancel")?;
    if !inside(down, start)
        || owner(start) != down.parent()
        || start.parent().and_then(|s| s.parent()) != Some(down)
        || children(field(start, "right")?)
            .into_iter()
            .any(|n| key(src, n) == Ok(slot))
        || shadowed(src, &["Object", "document"])
        || nodes(src.root(), "member_expression")
            .any(|n| src.get(n) == "Object.assign" && binds_or_writes(n))
    {
        return Err("need fresh storage and unshadowed pointer operations".into());
    }
    let selected = g.one("assignment to the preview object", writes(src, path))?;
    if !inside(down, selected)
        || selected.start_byte() <= start.end_byte()
        || selected
            .parent()
            .is_none_or(|s| s.kind() != "expression_statement")
        || owner(selected) != down.parent()
    {
        return Err("expected object selection in pointer down".into());
    }
    let form = preview::infer(src, g, movement, path)?;
    let rollback = form.rollback(src, cancel, path, storage, note)?;
    let original = g.one(
        "copy of the selected object",
        writes(src, &rollback.original),
    )?;
    if original.parent().and_then(|s| s.prev_named_sibling()) != selected.parent()
        || src.get(field(original, "right")?) != format!("{{...{path}}}")
    {
        return Err("expected a shallow copy after selection".into());
    }
    let uses = nodes(src.root(), "member_expression")
        .filter(|&n| src.is(n, "object", state) && src.is(n, "property", slot))
        .collect::<Vec<_>>();
    g.observe(
        "CodeFieldRollback",
        &[
            ("selection", path),
            ("element", element),
            ("storage", storage),
            ("keys", form.keys),
            ("format", form.format),
            ("lookup", form.lookup),
        ],
    )?;
    if src.get(cancel) == rollback.body
        && form.captured(src, &rollback.capture)
        && uses.len() == 3
        && uses.iter().filter(|&&n| inside(cancel, n)).count() == 2
    {
        return Ok(vec![]);
    }
    if !uses.is_empty() || !rollback.pristine {
        return Err("preview storage or cancellation already has other behavior".into());
    }
    Ok(vec![
        form.capture(rollback.capture),
        Edit::replace(cancel, rollback.body),
    ])
}
