//! Small, directional requests whose effect is determined by a named
//! declaration and a grammar operator. A mention of a bug alone cannot fire.
use super::{Change, Context, Result};
use crate::source::{enclosing, field, nodes, Source};
use std::collections::BTreeSet;
use tree_sitter::Node;

#[derive(Clone, Copy, PartialEq)]
enum Effect {
    Forward,
    Boundary(bool),
    RangeStop(bool),
    Builtin(&'static str, &'static str),
    Absent,
}

fn requested(ticket: &str) -> Result<Option<Effect>> {
    let prose = ticket.replace('`', "").to_lowercase();
    let heading = prose.lines().next().unwrap_or_default();
    if [
        "should honor ",
        "should honour ",
        "should respect ",
        "should propagate ",
    ]
    .iter()
    .any(|cue| heading.contains(cue))
        && !heading
            .split_whitespace()
            .any(|w| matches!(w, "not" | "never" | "don't" | "avoid"))
    {
        return Ok(Some(Effect::Forward));
    }
    let words: BTreeSet<_> = prose
        .split(|c: char| !c.is_alphanumeric() && c != '\'')
        .collect();
    if words.iter().any(|w| {
        matches!(
            *w,
            "not"
                | "don't"
                | "never"
                | "avoid"
                | "instead"
                | "previously"
                | "shouldn't"
                | "currently"
                | "without"
                | "isn't"
        )
    }) {
        return Ok(None);
    }
    let mut effects = vec![];
    let has = |phrase: &str| prose.contains(phrase);
    let directive = [
        "make",
        "use",
        "should",
        "must",
        "allow",
        "keep",
        "change",
        "return",
        "select",
        "treat",
        "test",
        "check",
        "choose",
        "forward",
        "propagate",
        "pass",
    ]
    .iter()
    .any(|w| words.contains(w));
    if !directive {
        return Ok(None);
    }
    if words.contains("forward")
        || words.contains("propagate")
        || words.contains("pass") && words.contains("to")
    {
        effects.push(Effect::Forward);
    }
    let boundary = |include| {
        if words.contains("range")
            && ["end", "stop", "endpoint"]
                .iter()
                .any(|term| words.contains(term))
        {
            Effect::RangeStop(include)
        } else {
            Effect::Boundary(include)
        }
    };
    if words.contains("inclusive") || has("include the endpoint") || has("include the boundary") {
        effects.push(boundary(true));
    }
    if words.contains("exclusive") || has("exclude the endpoint") || has("exclude the boundary") {
        effects.push(boundary(false));
    }
    for (from, to, adjective) in [
        ("min", "max", "maximum"),
        ("max", "min", "minimum"),
        ("any", "all", "all values"),
        ("all", "any", "any value"),
        ("str", "repr", "debug representation"),
        ("repr", "str", "display string"),
    ] {
        if [
            format!("use {to}("),
            format!("use {to} "),
            format!("return the {adjective}"),
            format!("choose the {adjective}"),
            format!("select the {adjective}"),
        ]
        .iter()
        .any(|p| has(p))
        {
            effects.push(Effect::Builtin(from, to));
        }
    }
    if has("only none") || has("only for none") || has("none as missing") && has("preserve") {
        effects.push(Effect::Absent);
    }
    match effects.as_slice() {
        [] => Ok(None),
        [effect] => Ok(Some(*effect)),
        _ => Err("multiple requested effects. Narrow the ticket to one operation".into()),
    }
}

fn targets<'a>(
    src: &'a Source<'_>,
    function: Node<'a>,
    effect: Effect,
) -> Result<Vec<(Node<'a>, String)>> {
    let mut changes = vec![];
    let mut ranges = 0;
    let kind = match effect {
        Effect::Forward => return Err("forwarding needs a call site".into()),
        Effect::Boundary(_) => "comparison_operator",
        Effect::RangeStop(_) => "call",
        Effect::Builtin(_, _) => "call",
        Effect::Absent => "if_statement",
    };
    for n in nodes(function, kind) {
        if enclosing(n, "function_definition") != Some(function) {
            continue;
        }
        match effect {
            Effect::RangeStop(include) if src.is(n, "function", "range") => {
                ranges += 1;
                if ranges > 1 || enclosing(n, "lambda").is_some() {
                    return Err("specify a single range with an unambiguous stop".into());
                }
                if !super::edits::builtin(src, "range") {
                    return Err("range may be shadowed".into());
                }
                if let Some(edit) = super::sequence::endpoint(src, n, include) {
                    changes.push(edit);
                }
            }
            Effect::Boundary(include) if n.child_count() == 3 => {
                let op = n.child(1).ok_or("missing boundary operator")?;
                let new = match (src.get(op), include) {
                    ("<", true) => "<=",
                    (">", true) => ">=",
                    ("<=", false) => "<",
                    (">=", false) => ">",
                    _ => continue,
                };
                changes.push((op, new.to_owned()));
            }
            Effect::Builtin(from, to) if src.is(n, "function", from) => {
                if matches!(from, "str" | "repr") && !super::edits::unary(n) {
                    continue;
                }
                // A local binding would change the meaning of the replacement.
                if ![from, to]
                    .iter()
                    .all(|name| super::edits::builtin(src, name))
                {
                    return Err("builtin name may be shadowed".into());
                }
                changes.push((field(n, "function")?, to.to_owned()));
            }
            Effect::Absent => {
                let cond = field(n, "condition")?;
                let (value, test) = if cond.kind() == "not_operator" {
                    (field(cond, "argument")?, "is None")
                } else {
                    (cond, "is not None")
                };
                if matches!(value.kind(), "identifier" | "attribute") {
                    changes.push((cond, format!("{} {test}", src.get(value))));
                }
            }
            _ => {}
        }
    }
    Ok(changes)
}

pub(super) fn bind(ctx: &Context<'_>, paths: &[&str]) -> Result<Vec<Change>> {
    let Some(effect) = requested(ctx.ticket)? else {
        return Ok(vec![]);
    };
    if effect == Effect::Forward {
        return super::forward::requested(ctx, paths);
    }
    let scope = super::ticket::directive(ctx.ticket)?;
    let words: BTreeSet<_> = ctx
        .ticket
        .split(|c: char| !c.is_alphanumeric() && c != '_')
        .collect();
    let mut out = Vec::new();
    let mut files = 0;
    for &path in paths {
        let text = ctx.files[path];
        if !text.lines().any(|line| {
            line.trim_start()
                .strip_prefix("def ")
                .and_then(|s| s.split('(').next())
                .is_some_and(|name| words.contains(name.trim()))
        }) {
            continue;
        }
        files += 1;
        if files > 64 {
            return Err("name the file containing the target definition".into());
        }
        let src = Source::snapshot(path, text)?;
        for f in nodes(src.root(), "function_definition") {
            let name = src.get(field(f, "name")?);
            if !words.contains(name)
                || name.len() < 4
                    && !ctx.ticket.contains(&format!("{name}("))
                    && !ctx.ticket.contains(&format!("`{name}`"))
            {
                continue;
            }
            for (n, replacement) in targets(&src, f, effect)? {
                if scope.is_some_and(|owner| !super::ticket::within(&src, n, owner)) {
                    continue;
                }
                let edit = Change {
                    binding: None,
                    path: path.to_owned(),
                    line: n.start_position().row + 1,
                    start: n.start_byte(),
                    end: n.end_byte(),
                    replacement,
                    operation: "requested_effect",
                    priority: 0,
                };
                ctx.materialize(&edit)?;
                out.push(edit);
                if out.len() == 2 {
                    return Ok(out);
                }
            }
        }
    }
    if out.is_empty() && scope.is_some() {
        return Err("the named function has no matching change in the requested direction".into());
    }
    Ok(out)
}
