//! Set the literal value of a keyword on a uniquely named call. Selection
//! must be independent of old text, formatting and whether an edit is safe.
use super::python;
use crate::{evidence::Evidence, sha, source::*};
use tree_sitter::Node;

fn calls<'a>(
    s: &'a Source<'_>,
    owner: Node<'a>,
    callee: &'a str,
) -> impl Iterator<Item = Node<'a>> + 'a {
    owner
        .child_by_field_name("body")
        .into_iter()
        .flat_map(|body| nodes(body, "call"))
        .filter(move |call| {
            s.is(*call, "function", callee)
                && std::iter::successors(call.parent(), |n| n.parent())
                    .take_while(|n| *n != owner)
                    .all(|n| {
                        !matches!(
                            n.kind(),
                            "function_definition"
                                | "class_definition"
                                | "lambda"
                                | "decorated_definition"
                                | "list_comprehension"
                                | "set_comprehension"
                                | "dictionary_comprehension"
                                | "generator_expression"
                        )
                    })
        })
}

pub(super) fn contains(s: &Source<'_>, owner: &str, callee: &str) -> bool {
    nodes(s.root(), "function_definition")
        .any(|f| s.is(f, "name", owner) && calls(s, f, callee).next().is_some())
}

// Read only ordinary quoted strings. The writer escapes backslashes and
// the delimiter. Read both back literally, never interpret other escapes.
fn read(s: &Source<'_>, value: Node<'_>) -> Result<(char, String, usize)> {
    let value = ungroup(value);
    let pieces = if value.kind() == "concatenated_string" {
        children(value)
    } else {
        vec![value]
    };
    let plain = "expected plain string literals without comments or expressions";
    let mut delimiter = None;
    let mut text = String::new();
    for piece in &pieces {
        if piece.kind() != "string" {
            return Err(plain.into());
        }
        let literal = s.get(*piece);
        let quote = literal
            .chars()
            .next()
            .filter(|c| matches!(c, '\'' | '"'))
            .ok_or(plain)?;
        delimiter.get_or_insert(quote);
        let mut body = literal[1..].strip_suffix(quote).ok_or(plain)?.chars();
        while let Some(c) = body.next() {
            match c {
                '\\' => text.push(
                    body.next()
                        .filter(|&x| x == quote || x == '\\')
                        .ok_or("unsupported escape in the keyword value")?,
                ),
                _ if c == quote || c.is_control() => return Err(plain.into()),
                _ => text.push(c),
            }
        }
    }
    Ok((delimiter.ok_or(plain)?, text, pieces.len()))
}

// Only wrap a keyword that starts its own line. Keep the separating
// spaces in the preceding string and align continuation quotes. Never
// split a word or rewrite other arguments to meet the width target.
fn render(s: &Source<'_>, keyword: Node<'_>, value: Node<'_>, quote: char, text: &str) -> String {
    let encoded = text
        .replace('\\', "\\\\")
        .replace(quote, &format!("\\{quote}"));
    let single = || format!("{quote}{encoded}{quote}");
    let start = value.start_position();
    let tail = s.text[value.end_byte()..].split('\n').next().unwrap_or("");
    if start.row != keyword.start_position().row
        || start.column + encoded.len() + 2 + tail.len() <= 80
        || start.column >= 77
        || !s
            .indent(keyword)
            .is_ok_and(|spaces| spaces.bytes().all(|b| b == b' '))
    {
        return single();
    }
    let width = 80 - start.column - 3;
    let mut lines = Vec::new();
    let mut line = String::new();
    let mut parts = encoded.split_inclusive(' ').peekable();
    while let Some(part) = parts.next() {
        let suffix = if parts.peek().is_none() {
            1 + tail.len()
        } else {
            0
        };
        if !line.is_empty() && line.len() + part.len() + suffix > width {
            lines.push(std::mem::take(&mut line));
        }
        line.push_str(part);
    }
    lines.push(line);
    if lines.len() == 1 {
        return single();
    }
    let separator = format!("{quote}\n{}{quote}", " ".repeat(start.column + 1));
    format!("({quote}{}{quote})", lines.join(&separator))
}

pub(super) fn set(
    s: &Source<'_>,
    g: &mut Evidence,
    owner: &str,
    callee: &str,
    key: &str,
    text: &str,
) -> Result<Vec<Edit>> {
    identifier(key)?;
    for part in callee.split('.') {
        identifier(part)?;
    }
    if text.chars().any(char::is_control) {
        return Err("supply a single line of display text without control characters".into());
    }
    let function = python::function(s, g, owner)?;
    let call = g.one(
        &format!("call to {callee} in {owner}"),
        calls(s, function, callee),
    )?;
    s.check_reachable(call)?;
    let arguments = children(field(call, "arguments")?);
    if arguments.iter().any(|n| n.kind() == "dictionary_splat") {
        return Err("cannot verify keyword arguments supplied by unpacking".into());
    }
    let keyword = g.one(
        &format!("keyword {key}"),
        arguments
            .iter()
            .copied()
            .filter(|n| n.kind() == "keyword_argument" && s.is(*n, "name", key)),
    )?;
    let value = field(keyword, "value")?;
    let (quote, current, segments) = read(s, value)?;
    // Other steps can change other keywords on this call. Keep their
    // names and the complete positional arguments stable on the recheck.
    let mut shape = format!("{owner}\0{callee}\0{key}");
    for arg in arguments {
        shape.push('\0');
        shape.push_str(arg.kind());
        shape.push('\0');
        shape.push_str(s.get(if arg.kind() == "keyword_argument" {
            field(arg, "name")?
        } else {
            arg
        }));
    }
    g.operands(&sha(&shape), None)?;
    g.observe(
        "CodeCallText",
        &[
            ("function", owner),
            ("callee", callee),
            ("keyword", key),
            ("line", &(keyword.start_position().row + 1).to_string()),
            ("segments", &segments.to_string()),
            ("value_sha256", &sha(&current)),
            ("requested_sha256", &sha(text)),
            (
                "status",
                if current == text {
                    "satisfied"
                } else {
                    "replace"
                },
            ),
        ],
    )?;
    if current == text {
        return Ok(vec![]);
    }
    Ok(vec![Edit::replace(
        value,
        render(s, keyword, value, quote, text),
    )])
}

/// Replace prose only. The old words do not select the call or its owner.
pub(super) fn comment(
    s: &Source<'_>,
    g: &mut Evidence,
    owner: &str,
    callee: &str,
    before: &str,
    after: &str,
) -> Result<Vec<Edit>> {
    if before == after || callee.split('.').any(|n| identifier(n).is_err()) {
        return Err("specify one named call and two different comments".into());
    }
    for line in [before, after] {
        let lower = line.to_ascii_lowercase();
        if !(4..=240).contains(&line.len())
            || line.trim() != line
            || !line
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b" _-/(),.?!'".contains(&b))
            || !line.starts_with(|c: char| c.is_ascii_alphabetic())
            || [
                "noqa", "pragma", "nosec", "pylint", "pyright", "isort", "fmt", "ruff", "mypy",
            ]
            .iter()
            .any(|key| lower.starts_with(key))
        {
            return Err("expected a single plain prose line without a directive".into());
        }
    }
    let function = python::function(s, g, owner)?;
    let call = g.one("call with an attached comment", calls(s, function, callee))?;
    s.check_reachable(call)?;
    let statement = call
        .parent()
        .filter(|n| n.kind() == "expression_statement")
        .ok_or("the comment must precede a standalone call")?;
    let indent = s.indent(statement)?;
    let end = s.line(statement)?.start;
    let mut start = end;
    for line in s.text[..end].split_inclusive('\n').rev().take(8) {
        if !line
            .strip_prefix(indent)
            .is_some_and(|text| text.starts_with("# "))
        {
            break;
        }
        start -= line.len();
    }
    let note = g.one(
        "matching line in the attached comment",
        nodes(function, "comment").filter(|n| {
            (start..end).contains(&n.start_byte())
                && s.get(*n)
                    .strip_prefix("# ")
                    .is_some_and(|text| [before, after].contains(&text))
        }),
    )?;
    let replaced = s.get(note) == format!("# {after}");
    let stable = format!(
        "{}\0{}\0{}",
        &s.text[start..note.start_byte()],
        &s.text[note.end_byte()..end],
        s.get(call)
    );
    g.operands(&sha(&stable), None)?;
    g.observe(
        "CodeCallComment",
        &[
            ("call", callee),
            ("owner", owner),
            ("line", &(note.start_position().row + 1).to_string()),
        ],
    )?;
    Ok(if replaced {
        vec![]
    } else {
        vec![Edit::replace(note, format!("# {after}"))]
    })
}
