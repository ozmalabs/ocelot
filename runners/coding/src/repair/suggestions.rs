//! Bind a proposed Python line to a pre-existing statement. Shared words
//! alone are insufficient. Keep the requested line break and original trivia.
use super::{intent, Change, Context, Result};
use std::collections::BTreeSet;

fn tokens(mut s: &str) -> Vec<&str> {
    let mut out = vec![];
    let ident = |c: char| c.is_alphanumeric() || c == '_';
    while let Some(first) = s.chars().next() {
        let n = if ident(first) {
            s.find(|c| !ident(c)).unwrap_or(s.len())
        } else {
            first.len_utf8()
        };
        if !first.is_whitespace() {
            out.push(&s[..n]);
        }
        s = &s[n..];
    }
    out
}

fn names<'a>(tokens: &[&'a str]) -> BTreeSet<&'a str> {
    tokens
        .iter()
        .copied()
        .filter(|w| {
            w.len() >= 3
                && w.starts_with(|c: char| c == '_' || c.is_alphabetic())
                && !matches!(
                    *w,
                    "self"
                        | "cls"
                        | "return"
                        | "if"
                        | "elif"
                        | "else"
                        | "not"
                        | "and"
                        | "for"
                        | "with"
                        | "None"
                        | "True"
                        | "False"
                )
        })
        .collect()
}

/// One contiguous change, with a stable identifier anchor on the unchanged
/// part. The parsed statement and declaration boundaries are checked later.
fn close(old: &[&str], new: &[&str], scoped: bool) -> bool {
    let start = old.iter().zip(new).take_while(|(a, b)| a == b).count();
    let tail = old[start..]
        .iter()
        .rev()
        .zip(new[start..].iter().rev())
        .take_while(|(a, b)| a == b)
        .count();
    let stable = start + tail;
    let length = old.len().max(new.len());
    if stable < 3 || length > 128 || length - stable > 18 || stable * 2 < length {
        return false;
    }
    let mut anchors = names(&new[..start]);
    anchors.extend(names(&new[new.len() - tail..]));
    anchors.len() >= 2 || scoped && anchors.iter().any(|s| s.len() >= 4)
}

fn cue(raw: &str) -> Option<&str> {
    let line = raw.trim_matches(|c: char| c.is_whitespace() || c == '*');
    let (left, rest) = line.split_once(':').unwrap_or((line, ""));
    let left = left.trim_end().trim_end_matches('.').to_ascii_lowercase();
    if left.split_whitespace().any(|w| {
        matches!(
            w,
            "not" | "never" | "wrong" | "failed" | "avoid" | "incorrect"
        )
    }) {
        return None;
    }
    if matches!(
        left.as_str(),
        "fix" | "solution" | "patch" | "after" | "suggestion" | "corrected code"
    ) || [
        "proposed fix",
        "possible fix",
        "suggested fix",
        "suggested patch",
        "proposed solution",
        "suggested solution",
        "fixed by",
        "fixed with",
        "fix is",
        "fix would be",
        "fix could be",
        "should read",
        "should be changed to",
        "should instead be",
        "should become",
        "should look like",
        "should be",
        "replace it with",
        "change it to",
        "use the following",
        "should return",
    ]
    .iter()
    .any(|ending| left.ends_with(ending))
    {
        Some(rest.trim_start_matches(':').trim())
    } else {
        None
    }
}

fn proposed(ticket: &str) -> Result<Vec<&str>> {
    let mut found = vec![];
    let mut lines = ticket.lines().map(str::trim);
    while let Some(line) = lines.next() {
        let Some(rest) = cue(line) else { continue };
        let mut block = Vec::new();
        if !rest.is_empty() {
            block.push(rest.trim_matches('`'));
        } else {
            for next in lines.by_ref().take(16) {
                if next.starts_with("```")
                    || next.starts_with("{{{")
                    || next.starts_with("#!")
                    || next.starts_with(".. code")
                    || next.is_empty()
                {
                    if block.is_empty() {
                        continue;
                    }
                    break;
                }
                if next.starts_with("}}}") {
                    break;
                }
                if next.starts_with('#') || next == "..." {
                    continue;
                }
                block.push(next.trim_matches('`'));
            }
        }
        for line in block {
            if line.len() > 1024 || line.contains([';', '#', '\\']) {
                return Err("provide an unannotated proposed line".into());
            }
            if line.starts_with("return ")
                || line.starts_with("if ")
                || line.starts_with("elif ")
                || line.contains(['=', '(', '[', '.'])
            {
                found.push(line);
            }
        }
    }
    if found.len() > 12 {
        return Err("limit the suggested excerpt to one local change".into());
    }
    Ok(found)
}

fn from_snippet(ctx: &Context<'_>, paths: &[&str], lines: &[&str]) -> Result<Vec<Change>> {
    let mut found = vec![];
    let mut budget = 64;
    for (index, &target) in lines.iter().enumerate() {
        let new = tokens(target);
        let keywords = names(&new);
        if keywords.is_empty() || new.len() > 128 {
            continue;
        }
        let mut exact = false;
        for &path in paths {
            let text = ctx.files[path];
            if !keywords.iter().any(|&s| text.contains(s)) {
                continue;
            }
            let mut offset = 0;
            let mut prev = "";
            for (row, raw) in text.split_inclusive('\n').enumerate() {
                let begin = offset;
                offset += raw.len();
                let old = raw.split_once("  #").map_or(raw, |(s, _)| s).trim();
                let before = prev;
                prev = old;
                if old.len() > 1024
                    || old.starts_with(['#', '@'])
                    || !keywords.iter().any(|&s| old.contains(s))
                {
                    continue;
                }
                if lines.len() > 1 {
                    // A second suggested edit or missing context is not a
                    // licence to emit one fragment of a larger change.
                    if index > 0 && lines[index - 1] != before {
                        continue;
                    }
                    if index + 1 < lines.len()
                        && text[offset..].lines().next().map(str::trim) != Some(lines[index + 1])
                    {
                        continue;
                    }
                    if lines
                        .iter()
                        .enumerate()
                        .any(|(i, &s)| i != index && !text.contains(s))
                    {
                        continue;
                    }
                }
                let current = tokens(old);
                if current == new {
                    exact = true;
                    continue;
                }
                if !close(&current, &new, paths.len() == 1 || lines.len() > 1) {
                    continue;
                }
                if budget == 0 {
                    return Err("too many possible statement matches".into());
                }
                budget -= 1;
                let start = begin + raw.len() - raw.trim_start().len();
                let change = Change {
                    binding: None,
                    path: path.to_owned(),
                    line: row + 1,
                    start,
                    end: start + old.len(),
                    replacement: target.to_owned(),
                    operation: "suggested_statement",
                    priority: 0,
                };
                if ctx.materialize(&change).is_ok() {
                    found.push(change);
                    if found.len() == 2 {
                        return Ok(found);
                    }
                }
            }
        }
        if exact && found.iter().any(|c| c.replacement == target) {
            return Err(
                "the proposed statement is already present. Identify the intended site".into(),
            );
        }
    }
    Ok(found)
}

pub(super) fn bind(ctx: &Context<'_>, paths: &[&str]) -> Result<Vec<Change>> {
    let lines = proposed(ctx.ticket)?;
    if !lines.is_empty() {
        return from_snippet(ctx, paths, &lines);
    }
    intent::bind(ctx, paths)
}
