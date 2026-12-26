//! Reconcile two sides of a commutative Python operation. Only consider
//! relaxing a type guard when a public traceback identifies the rejected
//! operand and its implementation already requires the same Boolean flag
//! on both arguments before using this exact operation.
use super::{edits::builtin, hierarchy, trace::Site, Binding, Change, Context, Reading};
use crate::source::{children, enclosing, identifier, nodes, Source};
use tree_sitter::Node;

fn object(message: &str) -> Option<(&str, &str)> {
    let repr = message
        .strip_prefix("TypeError: <")?
        .split_once(" object at ")?
        .0;
    let (module, name) = repr.rsplit_once('.')?;
    if module.split('.').any(|part| identifier(part).is_err()) {
        return None;
    }
    Some((module, identifier(name).ok()?))
}

fn parameters<'a>(src: &Source<'a>, f: Node<'_>) -> Option<(&'a str, &'a str)> {
    if f.kind() != "function_definition" {
        return None;
    }
    let args = children(f.child_by_field_name("parameters")?);
    let [obj, value, ..] = args.as_slice() else {
        return None;
    };
    if obj.kind() != "identifier" || value.kind() != "identifier" {
        return None;
    }
    Some((src.get(*obj), src.get(*value)))
}

fn flag<'a>(src: &Source<'a>, call: Node<'_>, receiver: &str) -> Option<&'a str> {
    if call.kind() != "call" || !src.is(call, "function", "getattr") {
        return None;
    }
    let args = children(call.child_by_field_name("arguments")?);
    let [obj, attr, default] = args.as_slice() else {
        return None;
    };
    if src.get(*obj) != receiver || attr.kind() != "string" || default.kind() != "false" {
        return None;
    }
    identifier(src.get(*attr).trim_matches(['\'', '"'])).ok()
}

fn marker(src: &Source<'_>, member: Node<'_>) -> bool {
    if member.kind() == "assignment" {
        return src.is(member, "right", "True");
    }
    if member.kind() != "decorated_definition"
        || member.named_child_count() != 2
        || !member
            .named_child(0)
            .is_some_and(|n| src.get(n) == "@property")
    {
        return false;
    }
    let mut results = nodes(member, "return_statement");
    let Some(value) = results.next().and_then(|r| r.named_child(0)) else {
        return false;
    };
    results.next().is_none()
        && (value.kind() == "true"
            || value.kind() == "call"
                && src.is(value, "function", "isinstance")
                && builtin(src, "isinstance"))
}

/// Check that the other implementation explicitly adapts each input to
/// the guarded class and calls the same operator under a symmetric check.
fn partner<'a>(
    src: &'a Source<'_>,
    class: Node<'a>,
    dunder: &str,
    op: &str,
    adapter: &str,
) -> Option<(String, usize)> {
    let f = hierarchy::member(src, class, dunder)?;
    let (left, right) = parameters(src, f)?;
    let guard = f.child_by_field_name("body")?.named_child(0)?;
    let cond = guard.child_by_field_name("condition")?;
    if !src.is(cond, "operator", "and") {
        return None;
    }
    let name = flag(src, cond.child_by_field_name("left")?, left)?;
    if flag(src, cond.child_by_field_name("right")?, right)? != name
        || !marker(src, hierarchy::member(src, class, name)?)
    {
        return None;
    }
    let ret = guard.child_by_field_name("consequence")?.named_child(0)?;
    let expr = ret.named_child(0)?;
    if ret.kind() != "return_statement"
        || expr.kind() != "binary_operator"
        || !src.is(expr, "operator", op)
    {
        return None;
    }
    for (side, param) in [("left", left), ("right", right)] {
        let value = expr.child_by_field_name(side)?;
        if !src.is(value, "function", adapter) || !src.is(value, "arguments", &format!("({param})"))
        {
            return None;
        }
    }
    Some((name.to_owned(), guard.start_position().row + 1))
}

fn delegates<'a>(src: &'a Source<'_>, class: Node<'a>, dunder: &str, helper: &str) -> bool {
    let Some(f) = hierarchy::member(src, class, dunder) else {
        return false;
    };
    let Some((obj, value)) = parameters(src, f) else {
        return false;
    };
    let Some(ret) = f.child_by_field_name("body").and_then(|b| b.named_child(0)) else {
        return false;
    };
    let Some(call) = ret.named_child(0) else {
        return false;
    };
    ret.kind() == "return_statement"
        && src.is(call, "function", &format!("{obj}.{helper}"))
        && call
            .child_by_field_name("arguments")
            .and_then(|args| args.named_child(0))
            .is_some_and(|v| src.get(v) == value)
}

struct Failure<'a> {
    partner_path: String,
    partner_name: &'a str,
    frame: usize,
}

fn reported<'a>(ctx: &Context<'_>, path: &str, reading: &'a Reading) -> Option<Failure<'a>> {
    let lower = ctx.ticket.to_ascii_lowercase();
    if !["commutative", "either order", "both orders"]
        .iter()
        .any(|p| lower.contains(p))
        || ["not commutative", "shouldn't", "avoid ", "do not "]
            .iter()
            .any(|p| lower.contains(p))
    {
        return None;
    }
    let [failed] = reading.failed.as_slice() else {
        return None;
    };
    let (module, name) = object(reading.diagnostics.get(failed)?)?;
    if !ctx.ticket.contains(name) {
        return None;
    }
    let frame = *reading
        .traces
        .iter()
        .find(|t| t.path == path && t.check == *failed)?
        .frames
        .last()?;
    let partner_path = format!("{}.py", module.replace('.', "/"));
    if path == partner_path || !ctx.editable(&partner_path) {
        return None;
    }
    Some(Failure {
        partner_path,
        partner_name: name,
        frame,
    })
}

fn reconcile<'t>(
    src: &'t Source<'_>,
    guard: Node<'t>,
    path: &str,
    ctx: &Context<'_>,
    sites: &[Site],
    failure: &Failure<'_>,
) -> Option<Change> {
    let line = guard.start_position().row + 1;
    let rank = sites.iter().find(|s| s.line == line)?.priority;
    let test = guard.child_by_field_name("condition")?;
    let call = test.child_by_field_name("argument")?;
    let err = guard.child_by_field_name("consequence")?.named_child(0)?;
    let owner = enclosing(guard, "function_definition")?;
    let class = enclosing(owner, "class_definition")?;
    let helper = src.get(owner.child_by_field_name("name")?);
    let adapter = src.get(class.child_by_field_name("name")?);
    let (_, value) = parameters(src, owner)?;
    if test.kind() != "not_operator"
        || hierarchy::class(src, src.root(), adapter)? != class
        || hierarchy::member(src, class, helper)? != owner
        || guard
            .child_by_field_name("consequence")?
            .named_child_count()
            != 1
        || guard.child_by_field_name("alternative").is_some()
        || !src.is(call, "function", "isinstance")
        || !src.is(call, "arguments", &format!("({value}, {adapter})"))
        || err.kind() != "raise_statement"
        || err.start_position().row + 1 != failure.frame
        || src.get(err) != format!("raise TypeError({value})")
        || !ctx.ticket.contains(adapter)
        || !builtin(src, "isinstance")
        || !builtin(src, "getattr")
        || !builtin(src, "TypeError")
    {
        return None;
    }
    let other = Source::snapshot(
        &failure.partner_path,
        ctx.files.get(failure.partner_path.as_str())?,
    )
    .ok()?;
    let import = format!(
        "from {} import {adapter}",
        path.strip_suffix(".py")?.replace('/', ".")
    );
    if !children(other.root())
        .into_iter()
        .any(|n| n.kind() == "import_from_statement" && other.get(n) == import)
        || nodes(other.root(), "identifier")
            .filter(|&n| other.get(n) == adapter && crate::operations::binds_name(n))
            .count()
            != 1
        || !builtin(&other, "getattr")
    {
        return None;
    }
    let counterpart = hierarchy::class(&other, other.root(), failure.partner_name)?;
    let mut matched = None;
    for (symbol, method) in [
        ("+", "__add__"),
        ("*", "__mul__"),
        ("&", "__and__"),
        ("|", "__or__"),
        ("^", "__xor__"),
    ] {
        if !ctx.ticket.contains(symbol) || !delegates(src, class, method, helper) {
            continue;
        }
        let (flag, source_line) = partner(&other, counterpart, method, symbol, adapter)?;
        let local = hierarchy::member(src, class, &flag)?;
        if !src.is(local, "right", "True")
            || matched.as_ref().is_some_and(|(seen, _, _)| seen != &flag)
        {
            return None;
        }
        matched.get_or_insert((flag, source_line, method));
    }
    let (flag, source_line, method) = matched?;
    Some(Change {
        path: path.to_owned(),
        line,
        start: test.start_byte(),
        end: test.end_byte(),
        replacement: format!(
            "not ({} or getattr({value}, '{flag}', False) is True)",
            src.get(call)
        ),
        operation: "symmetric_operand",
        priority: rank + 145,
        binding: Some(Box::new(Binding::Protocol {
            path: failure.partner_path.clone(),
            line: source_line,
            method: method.to_string(),
            flag,
            operand: failure.partner_name.to_owned(),
        })),
    })
}

pub(super) fn enumerate(
    ctx: &Context<'_>,
    path: &str,
    src: &Source<'_>,
    sites: &[Site],
    reading: &Reading,
    out: &mut Vec<Change>,
) {
    let Some(failure) = reported(ctx, path, reading) else {
        return;
    };
    for guard in nodes(src.root(), "if_statement") {
        if let Some(change) = reconcile(src, guard, path, ctx, sites, &failure) {
            out.push(change);
        }
    }
}
