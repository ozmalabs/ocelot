//! A module-scoped request can cover callers outside a single failing
//! execution. Bind every call to a real, anchored re.Pattern. Change only
//! its method name, leaving the expression, argument and pattern intact.
use super::{ticket, Binding, Change, Context, Edit, Reading, Result};
use crate::source::{children, enclosing, field, identifier, nodes, Source};
use std::collections::BTreeMap;
use tree_sitter::Node;

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Call {
    pub receiver: String,
    pub line: usize,
    start: usize,
}

impl Call {
    pub(crate) fn reached(&self, path: &str, parent: &Reading) -> bool {
        parent.traces.iter().any(|t| {
            t.path == path
                && parent.failed.contains(&t.check)
                && (t.lines.contains(&self.line) || t.frames.contains(&self.line))
        })
    }
}

// Only accept descriptions of a past false positive. In particular do
// not treat an exception, negation or second instruction as background.
fn context(text: &str) -> bool {
    if text.is_empty() {
        return true;
    }
    let (symptom, credit) = text.split_once("; found by ").unwrap_or((text, ""));
    let observed = symptom.is_empty()
        || symptom
            .strip_prefix(" (")
            .and_then(|s| s.strip_suffix(')'))
            .is_some_and(|s| {
                matches!(
                    s.split(' ').collect::<Vec<_>>().as_slice(),
                    [
                        "a" | "the",
                        "final" | "trailing" | "extra",
                        "newline" | "suffix" | "character" | "space",
                        "passed" | "matched"
                    ] | [
                        "a" | "the",
                        "final" | "trailing" | "extra",
                        "newline" | "suffix" | "character" | "space",
                        "was",
                        "accepted"
                    ]
                )
            });
    observed
        && (credit.is_empty() && symptom == text
            || (1..=100).contains(&credit.len())
                && credit.split(' ').all(|s| {
                    !s.is_empty()
                        && s.chars().all(|c| c.is_ascii_alphanumeric())
                        && !matches!(
                            s.to_ascii_lowercase().as_str(),
                            "and"
                                | "or"
                                | "not"
                                | "also"
                                | "except"
                                | "never"
                                | "only"
                                | "but"
                                | "ignore"
                                | "without"
                                | "excluding"
                                | "skip"
                        )
                }))
}

fn scope(ticket: &str) -> Result<Option<(&str, String)>> {
    let title = ticket.trim().trim_end_matches('.');
    let Some((module, request)) = title.split_once(": ") else {
        return Ok(None);
    };
    let Some((noun, rest)) = request.split_once(" must match in full") else {
        return Ok(None);
    };
    let bad = "specify one module and one family of patterns to match in full";
    let noun = noun.to_ascii_lowercase();
    let name = if ["ss", "us", "is"].iter().any(|s| noun.ends_with(s)) {
        &noun
    } else {
        noun.strip_suffix('s').unwrap_or(&noun)
    };
    if !(2..=48).contains(&name.len())
        || !name.chars().all(|c| c.is_ascii_lowercase() || c == '_')
        || name.starts_with('_')
        || name.ends_with('_')
        || module
            .split('/')
            .any(|p| identifier(p.strip_suffix(".py").unwrap_or(p)).is_err())
        || module.contains('/') && !module.ends_with(".py")
        || !context(rest)
    {
        return Err(bad.into());
    }
    Ok(Some((module, name.to_ascii_uppercase())))
}

fn anchored(src: &Source<'_>, n: Node<'_>) -> bool {
    let text = src.get(n);
    let text = text.strip_prefix(['r', 'R']).unwrap_or(text);
    let Some(quote @ ('"' | '\'')) = text.chars().next() else {
        return false;
    };
    let Some(body) = text
        .strip_prefix(quote)
        .and_then(|v| v.strip_suffix(quote))
        .and_then(|v| v.strip_prefix('^'))
        .and_then(|v| v.strip_suffix('$'))
    else {
        return false;
    };
    n.kind() == "string"
        && !body.is_empty()
        && body.len() <= 2048
        && !body.contains(['\r', '\n', '|', '$', '^', quote])
        && !body.contains("(?")
        && !body.ends_with('\\')
}

fn direct<'a>(n: Node<'a>, kind: &str, role: &str) -> Option<Node<'a>> {
    n.parent()
        .filter(|p| p.kind() == kind && p.child_by_field_name(role) == Some(n))
}

fn definition(src: &Source<'_>, id: Node<'_>) -> Option<usize> {
    let assignment = direct(id, "assignment", "left")?;
    let stmt = assignment.parent()?;
    if stmt.kind() != "expression_statement"
        || stmt.parent()? != src.root()
        || assignment.child_by_field_name("type").is_some()
    {
        return None;
    }
    let call = assignment.child_by_field_name("right")?;
    let args = children(call.child_by_field_name("arguments")?);
    (call.kind() == "call"
        && src.is(call, "function", "re.compile")
        && matches!(args.as_slice(), [n] if anchored(src, *n)))
    .then_some(assignment.end_byte())
}

fn collect(src: &Source<'_>, family: &str) -> Result<Vec<Call>> {
    let bad = "require unambiguous, anchored module patterns and direct single-argument calls";
    let import = "require one unshadowed module-level import re";
    if nodes(src.root(), "wildcard_import").next().is_some() {
        return Err(import.into());
    }
    let key = format!("{family}_RE");
    let suffix = format!("_{key}");
    let mut found = false;
    let mut patterns = BTreeMap::new();
    let mut calls = Vec::new();
    for id in nodes(src.root(), "identifier") {
        let name = src.get(id);
        if name == "re" {
            if let Some(n) = id
                .parent()
                .and_then(|p| p.parent())
                .filter(|n| n.kind() == "import_statement" && src.get(*n) == "import re")
            {
                if found || n.parent() != Some(src.root()) {
                    return Err(import.into());
                }
                found = true;
            } else if !found
                || !direct(id, "attribute", "object").is_some_and(|a| {
                    matches!(src.get(a), "re.compile" | "re.escape")
                        && direct(a, "call", "function").is_some()
                })
            {
                return Err(import.into());
            }
            continue;
        }
        if name != key && !name.ends_with(&suffix) {
            continue;
        }
        if name.len() > 128
            || !name
                .chars()
                .all(|c| c.is_ascii_uppercase() || c.is_ascii_digit() || c == '_')
        {
            return Err(bad.into());
        }
        if let Some(end) = definition(src, id) {
            if !found || patterns.insert(name, (end, false)).is_some() || patterns.len() > 16 {
                return Err(bad.into());
            }
            continue;
        }
        let (end, used) = patterns.get_mut(name).ok_or(bad)?;
        let attr = direct(id, "attribute", "object").ok_or(bad)?;
        let method = field(attr, "attribute")?;
        if id.start_byte() < *end || enclosing(id, "function_definition").is_none() {
            return Err(bad.into());
        }
        if src.get(method) == "pattern"
            && attr.parent().is_some_and(|p| p.kind() == "interpolation")
        {
            continue;
        }
        let call = direct(attr, "call", "function").ok_or(bad)?;
        let args = children(field(call, "arguments")?);
        if !matches!(src.get(method), "match" | "fullmatch")
            || !matches!(args.as_slice(), [value] if value.kind() == "identifier")
            || id.start_position().row != call.end_position().row
            || !matches!(
                call.parent().map(|p| p.kind()),
                Some(
                    "not_operator"
                        | "if_statement"
                        | "elif_clause"
                        | "boolean_operator"
                        | "return_statement"
                )
            )
        {
            return Err(bad.into());
        }
        *used = true;
        if src.get(method) == "match" {
            src.check_reachable(method)?;
            calls.push(Call {
                receiver: name.to_owned(),
                line: method.start_position().row + 1,
                start: method.start_byte(),
            });
            if calls.len() > 32 {
                return Err("narrow the pattern family to at most 32 calls".into());
            }
        }
    }
    if calls.is_empty() || patterns.values().any(|(_, used)| !used) {
        return Err("no complete set of prefix checks for the requested pattern family".into());
    }
    Ok(calls)
}

pub(super) fn requested(ctx: &Context<'_>, parent: Option<&Reading>) -> Result<Option<Change>> {
    let Some((module, family)) = scope(ctx.ticket)? else {
        return Ok(None);
    };
    let expected = format!("{}.py", module.strip_suffix(".py").unwrap_or(module));
    let paths = ticket::paths(ctx)?;
    let mut matches = paths.into_iter().filter(|p| {
        if module.contains('/') {
            *p == expected
        } else {
            p.rsplit('/').next() == Some(expected.as_str())
        }
    });
    let path = matches
        .next()
        .filter(|_| matches.next().is_none())
        .ok_or("name one available module for the pattern checks")?;
    let source = Source::snapshot(path, ctx.files[path])?;
    let calls = collect(&source, &family)?;
    let anchor = calls
        .iter()
        .find(|c| parent.is_none_or(|r| c.reached(path, r)))
        .ok_or("no prefix check in the requested family was reached by a failing test")?;
    Ok(Some(Change {
        path: path.into(),
        line: anchor.line,
        start: anchor.start,
        end: anchor.start + "match".len(),
        replacement: "fullmatch".into(),
        operation: "whole_pattern_match",
        binding: Some(Box::new(Binding::WholeMatch { family, calls })),
        priority: 0,
    }))
}

/// Regenerate all ranges from the pinned syntax before every measurement
/// and release. No intervening source bytes enter the candidate or graph.
pub(super) fn edits(
    src: &Source<'_>,
    edit: &Change,
    family: &str,
    calls: &[Call],
) -> Result<Vec<Edit>> {
    if edit.operation != "whole_pattern_match"
        || edit.replacement != "fullmatch"
        || edit.end != edit.start + "match".len()
        || collect(src, family)? != calls
        || !calls
            .iter()
            .any(|c| c.start == edit.start && c.line == edit.line)
    {
        return Err("incomplete or inconsistent pattern repair".into());
    }
    Ok(calls
        .iter()
        .map(|c| Edit {
            range: c.start..c.start + "match".len(),
            value: edit.replacement.clone(),
        })
        .collect())
}
