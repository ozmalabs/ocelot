//! Own a pointer from capture through commit or rollback. Infer each
//! parameter locally. Reuse the existing cancellation handler verbatim.
use super::{handler, inherited, inside, interaction, key, owner, stable, surface};
use crate::{evidence::Evidence, sha, source::*};
use tree_sitter::Node;

fn parameter<'a>(body: Node<'a>) -> Result<Option<Node<'a>>> {
    let arrow = body.parent().ok_or("missing handler")?;
    let param = if let Some(id) = arrow.child_by_field_name("parameter") {
        id
    } else {
        let params = field(arrow, "parameters")?;
        match children(params).as_slice() {
            [] => return Ok(None),
            [id] => *id,
            _ => return Err("expected at most one pointer event".into()),
        }
    };
    if param.kind() != "identifier" {
        return Err("expected a named pointer event".into());
    }
    Ok(Some(param))
}

fn gate(state: &str, slot: &str, event: &str) -> String {
    format!("if(!{state}||{state}.{slot}!=={event}.pointerId)return;")
}

// Field rollback can be composed in either order. Only recognize the
// exact guard the pointer edit emits, with the handler's actual event.
pub(super) fn guarded(s: &Source<'_>, body: Node<'_>, state: &str) -> bool {
    let (Some(head), Ok(Some(event))) = (body.named_child(0), parameter(body)) else {
        return false;
    };
    let Some(rest) = s.get(head).strip_prefix(&format!("if(!{state}||{state}.")) else {
        return false;
    };
    let Some((slot, _)) = rest.split_once("!==") else {
        return false;
    };
    identifier(slot).is_ok() && !inherited(slot) && s.get(head) == gate(state, slot, s.get(event))
}

fn prepend(s: &Source<'_>, head: Node<'_>, guard: &str) -> Edit {
    let space = s
        .indent(head)
        .map(|indent| format!("\n{indent}"))
        .unwrap_or_default();
    Edit::insert(head.start_byte(), format!("{guard}{space}"))
}

fn event_name(
    s: &Source<'_>,
    body: Node<'_>,
    fallback: &str,
    edits: &mut Vec<Edit>,
) -> Result<String> {
    if let Some(id) = parameter(body)? {
        stable(s, body, id)?;
        return Ok(s.get(id).to_owned());
    }
    let params = field(body.parent().ok_or("missing handler")?, "parameters")?;
    if s.get(params) != "()" {
        return Err("expected a plain empty parameter list".into());
    }
    let mut name = fallback.to_owned();
    while nodes(body, "identifier")
        .chain(nodes(body, "shorthand_property_identifier"))
        .chain(nodes(body, "shorthand_property_identifier_pattern"))
        .any(|id| s.get(id) == name)
    {
        name.push('_');
    }
    edits.push(Edit::replace(params, &name));
    Ok(name)
}

pub(in crate::operations) fn bind(
    s: &Source<'_>,
    g: &mut Evidence,
    state: &str,
    element: &str,
    slot: &str,
) -> Result<Vec<Edit>> {
    identifier(slot)?;
    if inherited(slot) {
        return Err("use a fresh pointer data property".into());
    }
    let start = interaction(s, g, state)?;
    surface(s, g, element)?;
    let down = handler(s, g, element, "onpointerdown")?;
    let movement = handler(s, g, element, "onpointermove")?;
    let up = handler(s, g, element, "onpointerup")?;
    let cancel = handler(s, g, element, "onpointercancel")?;
    let id = parameter(down)?.ok_or("pointer down needs an event")?;
    stable(s, down, id)?;
    let event = s.get(id);
    let pointer = format!("{event}.pointerId");
    let capture = g.one(
        "pointer capture",
        nodes(s.root(), "member_expression")
            .filter(|&n| s.is(n, "object", element) && s.is(n, "property", "setPointerCapture")),
    )?;
    let call = capture.parent().ok_or("missing pointer capture call")?;
    let stmt = call.parent().ok_or("missing pointer capture statement")?;
    if call.kind() != "call_expression"
        || call.child_by_field_name("function") != Some(capture)
        || !matches!(children(field(call,"arguments")?).as_slice(), [arg] if s.get(*arg)==pointer)
        || stmt.kind() != "expression_statement"
        || stmt.parent() != Some(down)
        || stmt.next_named_sibling() != start.parent()
        || owner(start) != down.parent()
    {
        return Err(
            "capture the initiating pointer immediately before starting the interaction".into(),
        );
    }
    s.check_reachable(capture)?;

    let mut edits = vec![];
    let object = field(start, "right")?;
    let items = children(object);
    let stored = items.iter().find(|&&item| key(s, item) == Ok(slot));
    if let Some(&existing) = stored {
        if !s.is(existing, "value", &pointer) {
            return Err("the requested pointer property is occupied".into());
        }
    } else {
        let comma = if items.is_empty() { "" } else { "," };
        edits.push(Edit::insert(
            object.start_byte() + 1,
            format!("{slot}:{pointer}{comma}"),
        ));
    }

    let first = down.named_child(0).ok_or("empty pointer down")?;
    let active = format!("if({state})return;");
    if s.get(first) != active {
        edits.push(prepend(s, first, &active));
    }
    let mut checked = Vec::new();
    for (body, finish) in [(movement, false), (up, true), (cancel, true)] {
        let name = event_name(s, body, event, &mut edits)?;
        let guard = gate(state, slot, &name);
        let items = children(body);
        let head = *items.first().ok_or("empty pointer handler")?;
        let already = s.get(head) == guard;
        if finish {
            let last = *items.last().unwrap();
            let cleanup = last.named_child(0).ok_or("missing pointer cleanup")?;
            if last.kind() != "expression_statement"
                || cleanup.kind() != "assignment_expression"
                || !s.is(cleanup, "left", state)
                || !s.is(cleanup, "right", "undefined")
                || nodes(body, "return_statement")
                    .chain(nodes(body, "throw_statement"))
                    .any(|n| owner(n) == body.parent() && !(already && inside(head, n)))
            {
                return Err(
                    "release and cancellation must finish by clearing the interaction".into(),
                );
            }
        }
        if already {
            checked.push(head);
        } else if !finish && s.get(head) == format!("if(!{state})return;") {
            edits.push(Edit::replace(head, guard));
        } else {
            edits.push(prepend(s, head, &guard));
        }
    }

    let cancel_fn = cancel.parent().ok_or("missing cancellation handler")?;
    let shared = cancel_fn
        .parent()
        .ok_or("missing cancellation assignment")?;
    let lost = format!("{element}.onlostpointercapture");
    let paired = s.is(shared, "left", &lost);
    let mut uses = 0;
    for n in nodes(s.root(), "member_expression") {
        if s.is(n, "object", state)
            && s.is(n, "property", slot)
            && !checked.iter().any(|&h| inside(h, n))
        {
            return Err("the requested pointer property is already used".into());
        }
        if s.is(n, "object", element) && s.is(n, "property", "onlostpointercapture") {
            uses += 1;
        }
    }
    if uses != usize::from(paired) || stored.is_some() != paired || paired && checked.len() != 3 {
        return Err("expected fresh storage and no independent loss-of-capture handler".into());
    }
    if !paired {
        edits.push(Edit::insert(cancel_fn.start_byte(), format!("{lost}=")));
    }
    g.operands(&sha(&format!("{state}\0{slot}\0{}", s.get(call))), None)?;
    g.observe(
        "CodePointerOwner",
        &[
            ("element", element),
            ("state", state),
            ("field", slot),
            ("pointer", &pointer),
            (
                "capture_line",
                &(capture.start_position().row + 1).to_string(),
            ),
            ("guarded", &checked.len().to_string()),
            (
                "lost_capture",
                if paired {
                    "linked"
                } else {
                    "link to cancellation"
                },
            ),
        ],
    )?;
    Ok(edits)
}
