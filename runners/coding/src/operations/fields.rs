//! Project an existing value into a Python dictionary, using a neighbouring
//! key to locate the right record even when it is nested in another call.
use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

pub(super) fn key<'s>(s: &Source<'s>, pair: Node<'_>) -> Result<&'s str> {
    let n = field(pair, "key")?;
    let raw = s.get(n);
    let plain = raw
        .strip_prefix('"')
        .and_then(|v| v.strip_suffix('"'))
        .or_else(|| raw.strip_prefix('\'').and_then(|v| v.strip_suffix('\'')));
    plain
        .filter(|v| n.kind() == "string" && !v.contains(['\\', '\'', '"']))
        .ok_or_else(|| "expected literal dictionary keys".into())
}

// A static conditional unpacking is admissible when neither branch can
// shadow the anchor or the new field. Never assume an unknown map is empty.
fn check_unpack(s: &Source<'_>, n: Node<'_>, reserved: [&str; 2]) -> Result<()> {
    let mut pending = vec![n];
    while let Some(current) = pending.pop() {
        let current = ungroup(current);
        match (current.kind(), children(current).as_slice()) {
            ("dictionary_splat", [map]) => pending.push(*map),
            ("dictionary", entries) => pending.extend(entries),
            ("conditional_expression", [yes, _, no]) => pending.extend([*yes, *no]),
            ("pair", _) if !reserved.contains(&key(s, current)?) => {}
            _ => return Err("cannot exclude a shadowed dictionary field".into()),
        }
    }
    Ok(())
}

/// Require a parameter or an earlier unconditional assignment in this
/// function or a lexically enclosing function. A local assignment later
/// in the function can hide an outer name, including on an untaken path.
pub(super) fn binding<'a>(s: &Source<'_>, at: Node<'a>, name: &str) -> Result<Node<'a>> {
    let mut site = at;
    while let Some(owner) = enclosing(site, "function_definition") {
        let params = children(field(owner, "parameters")?);
        let parameters = params.into_iter().find(|&p| {
            s.get(p) == name
                || s.is(p, "name", name)
                || p.kind() == "typed_parameter"
                    && p.named_child(0).is_some_and(|id| s.get(id) == name)
        });
        let local = |n: &Node<'_>| enclosing(*n, "function_definition") == Some(owner);
        if ["delete_statement", "global_statement", "nonlocal_statement"]
            .iter()
            .any(|kind| {
                nodes(owner, kind)
                    .filter(local)
                    .any(|n| nodes(n, "identifier").any(|v| s.get(v) == name))
            })
        {
            return Err(format!("cannot establish the binding for {name}"));
        }
        if let Some(param) = parameters {
            return Ok(param);
        }
        let body = field(owner, "body")?;
        let mut shadowed = false;
        for assignment in nodes(body, "assignment")
            .filter(local)
            .filter(|n| s.is(*n, "left", name))
        {
            shadowed = true;
            if assignment.end_byte() <= site.start_byte()
                && assignment.child_by_field_name("right").is_some()
                && assignment.parent().and_then(|stmt| stmt.parent()) == Some(body)
            {
                return field(assignment, "left");
            }
        }
        if shadowed
            || enclosing(owner, "class_definition")
                .is_some_and(|c| owner.parent().and_then(|b| b.parent()) == Some(c))
        {
            break;
        }
        site = owner;
    }
    Err(format!("expected an earlier binding for {name}"))
}

pub(super) fn expose(
    s: &Source<'_>,
    g: &mut Evidence,
    value: &str,
    name: &str,
    previous: &str,
    function: &str,
) -> Result<Vec<Edit>> {
    for id in [value, name, previous] {
        identifier(id)?;
    }
    if name == previous {
        return Err("use a distinct dictionary key".into());
    }
    let owner = super::python::function(s, g, function)?;
    let entry = g.one(
        &format!("dictionary entry {previous} in {function}"),
        nodes(field(owner, "body")?, "pair").filter(|n| {
            enclosing(*n, "function_definition") == Some(owner)
                && key(s, *n).is_ok_and(|k| k == previous)
        }),
    )?;
    s.check_reachable(entry)?;
    let map = entry
        .parent()
        .filter(|n| n.kind() == "dictionary")
        .ok_or("expected a dictionary")?;
    let source = binding(s, entry, value)?;
    g.one(&format!("source of {name}"), [source])?;
    let mut present = false;
    for pair in children(map) {
        match pair.kind() {
            "pair" if key(s, pair)? == name => {
                if present
                    || !s.is(pair, "value", value)
                    || pair.prev_named_sibling() != Some(entry)
                {
                    return Err(format!("conflicting dictionary field {name}"));
                }
                present = true;
            }
            "dictionary_splat" => check_unpack(s, pair, [previous, name])?,
            "pair" | "comment" => {}
            _ => return Err("unknown dictionary entry".into()),
        }
    }
    if present {
        return Ok(vec![]);
    }
    let tail = s.text[entry.end_byte()..].split('\n').next().unwrap_or("");
    if tail.trim_start_matches([',', ' ', '\t']).starts_with('#') {
        return Err("keep the comment attached to the existing entry".into());
    }
    let quote = &s.get(field(entry, "key")?)[..1];
    let sep = match s.indent(entry) {
        Ok(indent) if tail.trim().trim_end_matches(',').is_empty() => format!("\n{indent}"),
        _ => " ".into(),
    };
    Ok(vec![Edit::insert(
        entry.end_byte(),
        format!(",{sep}{quote}{name}{quote}: {value}"),
    )])
}
