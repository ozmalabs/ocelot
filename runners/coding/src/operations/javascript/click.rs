//! Amend one click handler's existing failure report and add a successful
//! report only on fall-through. Keep early validation and exceptions intact.
use super::{owner, stable};
use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

fn quoted(text: &str, quote: char) -> Result<String> {
    if text.trim() != text
        || text.is_empty()
        || text.chars().any(char::is_control)
        || text.contains(['\u{2028}', '\u{2029}'])
        || text.len() > 1024
    {
        return Err("expected a single line of feedback".into());
    }
    let escaped = text
        .replace('\\', "\\\\")
        .replace(quote, &format!("\\{quote}"));
    Ok(format!("{quote}{escaped}{quote}"))
}

fn buttons<'a>(src: &'a Source<'_>, id: &'a str) -> impl Iterator<Item = Node<'a>> {
    let single = format!("'{id}'");
    let double = format!("\"{id}\"");
    nodes(src.root(), "assignment_expression").filter(move |assign| {
        let Some(left) = assign.child_by_field_name("left") else {
            return false;
        };
        if left.kind() != "member_expression" || !src.is(left, "property", "onclick") {
            return false;
        }
        let Some(get) = left.child_by_field_name("object") else {
            return false;
        };
        let Some(args) = get.child_by_field_name("arguments") else {
            return false;
        };
        get.kind() == "call_expression"
            && matches!(children(args).as_slice(),
            [arg] if arg.kind()=="string" && (src.get(*arg)==single || src.get(*arg)==double))
    })
}

/// Match a browser lookup, or a stable local shorthand for that lookup.
/// A string passed to an arbitrary factory is not evidence of a DOM id.
pub(super) fn lookup(
    src: &Source<'_>,
    g: &mut Evidence,
    context: Node<'_>,
    call: Node<'_>,
) -> Result<()> {
    let get = field(call, "function")?;
    if nodes(src.root(), "identifier")
        .any(|id| src.get(id) == "document" && super::binds_or_writes(id))
    {
        return Err("document may be shadowed".into());
    }
    if src.get(get) == "document.getElementById" {
        return Ok(());
    }
    let name = identifier(src.get(get))?;
    let decl = g.one(
        &format!("element lookup {name}"),
        nodes(src.root(), "variable_declarator").filter(|&n| src.is(n, "name", name)),
    )?;
    stable(src, src.root(), field(decl, "name")?)?;
    let arrow = field(decl, "value")?;
    let inner = field(arrow, "body")?;
    let param = arrow
        .child_by_field_name("parameter")
        .or_else(|| {
            arrow
                .child_by_field_name("parameters")
                .filter(|args| args.named_child_count() == 1)
                .and_then(|args| args.named_child(0))
        })
        .ok_or("expected one lookup parameter")?;
    if owner(decl) != owner(context)
        || decl.start_byte() > context.start_byte()
        || arrow.kind() != "arrow_function"
        || param.kind() != "identifier"
        || inner.kind() != "call_expression"
        || !src.is(inner, "function", "document.getElementById")
        || !matches!(children(field(inner,"arguments")?).as_slice(),[v] if src.get(*v)==src.get(param))
    {
        return Err("expected a stable single-argument DOM id lookup".into());
    }
    Ok(())
}

pub(in crate::operations) fn contains(src: &Source<'_>, id: &str) -> bool {
    buttons(src, id).next().is_some()
}

fn message<'a>(src: &Source<'_>, stmt: Node<'a>, notify: &str) -> Option<Node<'a>> {
    let call = stmt.named_child(0)?;
    if stmt.kind() != "expression_statement"
        || call.kind() != "call_expression"
        || !src.is(call, "function", notify)
    {
        return None;
    }
    let args = children(call.child_by_field_name("arguments")?);
    match args.as_slice() {
        [a] if a.kind() == "string" => Some(*a),
        _ => None,
    }
}

pub(in crate::operations) fn report(
    src: &Source<'_>,
    g: &mut Evidence,
    id: &str,
    notify: &str,
    old: &str,
    new: &str,
    success: &str,
) -> Result<Vec<Edit>> {
    identifier(notify)?;
    if id.is_empty()
        || !id
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"_.-:".contains(&c))
        || old == new
        || success == new
    {
        return Err("specify a button and distinct messages".into());
    }
    let assignment = g.one(&format!("onclick for #{id}"), buttons(src, id))?;
    lookup(
        src,
        g,
        assignment,
        field(field(assignment, "left")?, "object")?,
    )?;
    let handler = field(assignment, "right")?;
    let body = field(handler, "body")?;
    if !matches!(handler.kind(), "arrow_function" | "function_expression")
        || body.kind() != "statement_block"
        || assignment
            .parent()
            .is_none_or(|p| p.kind() != "expression_statement")
    {
        return Err("expected a block click handler".into());
    }
    let declaration = g.one(
        &format!("feedback function {notify}"),
        nodes(src.root(), "function_declaration")
            .chain(nodes(src.root(), "variable_declarator"))
            .filter(|&n| src.is(n, "name", notify)),
    )?;
    if owner(declaration) != owner(assignment)
        || declaration.kind() == "variable_declarator"
            && !matches!(
                field(declaration, "value")?.kind(),
                "arrow_function" | "function_expression"
            )
    {
        return Err("feedback has no matching function binding".into());
    }
    stable(src, src.root(), field(declaration, "name")?)?;
    let statements = children(body);
    let attempt = g.one(
        "top-level try in click",
        statements
            .iter()
            .copied()
            .filter(|n| n.kind() == "try_statement"),
    )?;
    let catch = field(field(attempt, "handler")?, "body")?;
    let failure = children(catch);
    let [report, exit] = failure.as_slice() else {
        return Err("expected a report followed by an immediate return".into());
    };
    if exit.kind() != "return_statement"
        || exit.named_child_count() != 0
        || attempt.child_by_field_name("finalizer").is_some()
        || field(attempt, "body")?.named_child_count() == 0
    {
        return Err("expected a simple failing path with an early return".into());
    }
    let prev = message(src, *report, notify).ok_or("expected one literal failure message")?;
    let quote = src.get(prev).chars().next().ok_or("missing feedback")?;
    let value = quoted(new, quote)?;
    let mut edits = vec![];
    if src.get(prev) != value {
        if src.get(prev) != quoted(old, quote)? {
            return Err("failure text differs from the supplied text".into());
        }
        edits.push(Edit {
            range: prev.byte_range(),
            value,
        });
    }
    let tail = statements.last().ok_or("missing success path")?;
    let ok = quoted(success, quote)?;
    let on_success = nodes(body, "call_expression")
        .filter(|&n| {
            owner(n) == Some(handler)
                && n.start_byte() >= attempt.end_byte()
                && src.is(n, "function", notify)
        })
        .count();
    let guarded = field(attempt, "body")?;
    if nodes(guarded, "return_statement").any(|n| owner(n) == Some(handler))
        || nodes(guarded, "call_expression")
            .any(|n| owner(n) == Some(handler) && src.is(n, "function", notify))
        || statements
            .iter()
            .filter(|n| n.start_byte() >= attempt.end_byte())
            .any(|n| n.kind() != "expression_statement")
    {
        return Err("success must reach the end of the click handler".into());
    }
    if on_success == 0 {
        let close = body
            .child(body.child_count() - 1)
            .ok_or("missing block terminator")?;
        let indent = src.indent(attempt)?;
        let outer = src.indent(close)?;
        if !indent.starts_with(outer) || indent == outer {
            return Err("expected one indented handler body".into());
        }
        let insert = close.start_byte() - outer.len();
        edits.push(Edit::insert(insert, format!("{indent}{notify}({ok});\n")));
    } else if on_success != 1 || message(src, *tail, notify).is_none_or(|arg| src.get(arg) != ok) {
        return Err("conflicting status on the successful path".into());
    }
    g.observe(
        "CodeClickFeedback",
        &[
            ("button", id),
            ("function", notify),
            ("failure_line", &(prev.start_position().row + 1).to_string()),
        ],
    )?;
    Ok(edits)
}
