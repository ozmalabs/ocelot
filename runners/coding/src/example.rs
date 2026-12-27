//! Convert exactly one working edit to the existing explicit instruction.
//! The CLI supplies two snapshots. The usual planner still checks syntax,
//! binds the operation to the working bytes and verifies the second pass.
use crate::{
    sha,
    source::{Language, Result},
    words, Snapshot,
};
use serde::{Deserialize, Serialize};

pub(crate) const MAX_LINE: usize = 512;
pub(crate) const MAX_FILE: usize = 256 * 1024;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Change {
    pub original: Snapshot,
    pub working: Snapshot,
    pub scope: Option<String>,
}

#[derive(Serialize)]
pub struct Example {
    pub engine: &'static str,
    pub path: String,
    pub original_sha256: String,
    pub working_sha256: String,
    pub line: usize,
    pub instructions: String,
}

/// Both working edits and saved questions can take a space-separated
/// answer or the comma-separated line list shown in the question.
pub(crate) fn line_numbers(values: &[&str]) -> Result<Vec<usize>> {
    let error = "list 2 to 64 positive line numbers in increasing order, including the example";
    let joined = values.join(" ");
    let values = if joined.contains(',') {
        joined.split(',').map(str::trim).collect::<Vec<_>>()
    } else {
        values.to_vec()
    };
    if !(2..=64).contains(&values.len()) {
        return Err(error.into());
    }
    let mut numbers = Vec::with_capacity(values.len());
    for value in values {
        let n = value.parse::<usize>().map_err(|_| error)?;
        if n <= numbers.last().copied().unwrap_or(0) || n.to_string() != value {
            return Err(error.into());
        }
        numbers.push(n);
    }
    Ok(numbers)
}

pub(crate) fn scope(input: &str) -> Option<String> {
    let input = input.trim_end_matches('.');
    if input.len() > MAX_LINE
        || !input
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, ' ' | ','))
    {
        return None;
    }
    let parts = words(input).ok()?;
    let suffix: Vec<_> = parts.iter().map(String::as_str).collect();
    if let ["at", "lines", values @ ..] = suffix.as_slice() {
        line_numbers(values).ok()?;
        return Some(parts.join(" "));
    }
    if input.contains(',') {
        return None;
    }
    matches!(
        suffix.as_slice(),
        ["in", "matching", "lists", "at", _, "matches"]
            | ["in", "functions", "matching", _]
            | ["in", "functions", "matching", _, "at", _, "matches"]
            | ["at", _, "matches"]
    )
    .then(|| parts.join(" "))
}

pub(crate) fn check(before: &str, after: &str) -> Result<()> {
    if before == after
        || [before, after].iter().any(|line| {
            line.len() > MAX_LINE
                || line.trim() != *line
                || line.is_empty()
                || line.chars().any(char::is_control)
        })
    {
        return Err("give two distinct unindented lines of up to 512 bytes".into());
    }
    Ok(())
}

fn parts(text: &str) -> (&str, &str) {
    let body = text.trim_start_matches([' ', '\t']);
    (&text[..text.len() - body.len()], body)
}

pub fn instruction(change: Change) -> Result<Example> {
    let Change {
        original,
        working,
        scope: answer,
    } = change;
    if original.path != working.path
        || original.text.len().max(working.text.len()) > MAX_FILE
        || !matches!(
            Language::of(&working.path)?,
            Language::Python | Language::JavaScript | Language::Rust
        )
    {
        return Err("use the same Python, JavaScript or Rust file of up to 256 KiB".into());
    }
    let (before, crlf) = original.normalized()?;
    let (after, new_crlf) = working.normalized()?;
    let expected = "change exactly one existing line without changing indentation or line endings";
    let left = before.split('\n');
    let right = after.split('\n');
    if crlf != new_crlf || left.clone().count() != right.clone().count() {
        return Err(expected.into());
    }
    let mut changes = left.zip(right).enumerate().filter(|(_, (a, b))| a != b);
    let (index, (a, b)) = changes.next().ok_or(expected)?;
    let (old_indent, old) = parts(a);
    let (new_indent, new) = parts(b);
    if changes.next().is_some() || old_indent != new_indent {
        return Err(expected.into());
    }
    check(old, new)?;
    if old.contains('`') || new.contains('`') {
        return Err("line examples cannot contain backticks".into());
    }
    let line = index + 1;
    let mut instructions = format!("Repeat line {line} from `{old}` to `{new}`");
    if let Some(answer) = answer {
        let suffix = scope(&answer)
            .ok_or("supply a function filter, list scope, match count or selected lines")?;
        instructions.push(' ');
        instructions.push_str(&suffix);
    }
    instructions.push('.');
    Ok(Example {
        engine: "ocelot:code/1",
        path: working.path,
        original_sha256: sha(&original.text),
        working_sha256: sha(&working.text),
        line,
        instructions,
    })
}
