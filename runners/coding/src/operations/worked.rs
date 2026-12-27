//! Repeat one complete line edit in an explicitly selected source. Parse
//! both examples in situ, so a continuation is never treated as a new
//! statement, and syntax inside a comment or string cannot be a match.
mod records;
mod scope;
mod sequence;

use crate::{
    evidence::Evidence,
    example::{self, MAX_LINE},
    sha,
    source::{Edit, Language, Result, Source},
};
use std::{
    collections::{BTreeMap, BTreeSet},
    ops::Range,
};

#[derive(PartialEq, Eq)]
struct Role {
    kind: &'static str,
    parent: &'static str,
    field: Option<&'static str>,
    previous: Option<&'static str>,
}

struct Atom<'a> {
    role: Role,
    text: &'a str,
    column: usize,
}

struct Line<'a> {
    code: &'a str,
    offset: usize,
    chain: Option<String>,
    tokens: Vec<Atom<'a>>,
    blocked: bool,
}

impl Line<'_> {
    fn span(&self) -> Range<usize> {
        self.offset..self.offset + self.code.len()
    }
}

fn lines<'a>(src: &Source<'a>) -> Vec<Line<'a>> {
    let mut offset = 0;
    let mut rows: Vec<_> = src
        .text
        .split('\n')
        .map(|raw| {
            let code = raw.trim_start_matches([' ', '\t']);
            let start = offset + raw.len() - code.len();
            offset += raw.len() + 1;
            Line {
                code,
                offset: start,
                chain: None,
                tokens: Vec::new(),
                blocked: code.is_empty() || code.len() > MAX_LINE || code.trim_end() != code,
            }
        })
        .collect();
    let mut cursor = src.root().walk();
    loop {
        let node = cursor.node();
        let kind = node.kind();
        let excluded = node.is_extra()
            || kind.contains("comment")
            || matches!(kind, "template_string" | "regex" | "jsx_text");
        let literal = matches!(
            kind,
            "string" | "string_literal" | "raw_string_literal" | "char_literal"
        );
        if !excluded && !literal && cursor.goto_first_child() {
            continue;
        }
        let start = node.start_position().row;
        let end = node.end_position().row;
        if excluded || start != end {
            for row in &mut rows[start..=end] {
                row.blocked = true;
            }
        } else {
            let row = &mut rows[start];
            if !row.blocked && node.end_byte() > node.start_byte() {
                if let Some(column) = node.start_byte().checked_sub(row.offset) {
                    if column == 0 && kind == "." {
                        row.chain = scope::receiver(src, node);
                        row.blocked = row.chain.is_none();
                    }
                    let parent = node.parent().map_or("", |n| n.kind());
                    let role = Role {
                        kind,
                        parent,
                        field: cursor.field_name(),
                        // At the start of a continuation, the previous
                        // operand can be on a different physical line.
                        previous: if column == 0 {
                            node.prev_sibling().map(|n| n.kind())
                        } else {
                            None
                        },
                    };
                    row.tokens.push(Atom {
                        role,
                        text: src.get(node),
                        column,
                    });
                } else {
                    row.blocked = true;
                }
            }
        }
        while !cursor.goto_next_sibling() {
            if !cursor.goto_parent() {
                return rows;
            }
        }
    }
}

fn variable(atom: &Atom<'_>) -> bool {
    let role = &atom.role;
    role.kind == "identifier"
        && !matches!(
            role.field,
            Some(
                "function" | "object" | "attribute" | "name" | "property" | "path" | "module_name"
            )
        )
        && !matches!(
            role.parent,
            "import_statement" | "dotted_name" | "scoped_identifier" | "use_declaration"
        )
        && !matches!(atom.text, "self" | "cls" | "super" | "undefined" | "_")
        && atom.text.starts_with(|c: char| c.is_ascii_lowercase())
}

fn slots<'a>(old: &Line<'a>, new: &Line<'a>) -> BTreeSet<&'a str> {
    // Do not turn an arbitrary assignment or condition into a wildcard.
    // A varying value needs an independent fixed name such as a call,
    // member or type on the original line.
    if !old.tokens.iter().any(|t| {
        t.role.kind.ends_with("identifier")
            && !variable(t)
            && t.text.len() >= 3
            && !matches!(t.text, "self" | "cls" | "undefined")
    }) {
        return BTreeSet::new();
    }
    let eligible = |line: &Line<'_>, key: &str| {
        let mut count = 0;
        for atom in &line.tokens {
            if atom.text == key {
                if !variable(atom) {
                    return 0;
                }
                count += 1;
            }
        }
        count
    };
    old.tokens
        .iter()
        .filter_map(|atom| {
            let key = atom.text;
            let count = eligible(old, key);
            (count > 0 && count == eligible(new, key)).then_some(key)
        })
        .collect()
}

// A qualified name may have acquired a common prefix. Restrict a
// propagation to the same complete initial word in the same namespace.
struct Prefix<'a> {
    index: usize,
    stem: &'a str,
    added: &'a str,
}

fn word(name: &str) -> Option<&str> {
    let end = name
        .char_indices()
        .skip(1)
        .find(|(_, c)| *c == '_' || c.is_ascii_uppercase())?
        .0;
    (end >= 3).then(|| &name[..end])
}

fn prefix<'a>(old: &Line<'a>, new: &Line<'a>) -> Option<Prefix<'a>> {
    if old.tokens.len() != new.tokens.len() {
        return None;
    }
    let mut diff = old
        .tokens
        .iter()
        .zip(&new.tokens)
        .enumerate()
        .filter(|(_, (a, b))| a.text != b.text || a.role != b.role);
    let (index, (left, right)) = diff.next()?;
    if diff.next().is_some()
        || left.role != right.role
        || index < 2
        || !matches!(old.tokens[index - 1].text, "::" | ".")
        || !left.role.kind.ends_with("identifier")
    {
        return None;
    }
    let added = right.text.strip_suffix(left.text)?;
    if added.is_empty()
        || !(added.ends_with('_') || left.text.starts_with(|c: char| c.is_ascii_uppercase()))
    {
        return None;
    }
    Some(Prefix {
        index,
        stem: word(left.text)?,
        added,
    })
}

struct Rule<'a, 'b> {
    before: &'b Line<'a>,
    after: &'b Line<'a>,
    slots: BTreeSet<&'a str>,
    prefix: Option<Prefix<'a>>,
}

impl Rule<'_, '_> {
    // Return the complete line that would result. Substitutions never
    // reach punctuation, comments or an arbitrary substring of a name.
    fn render(&self, row: &Line<'_>, complete: bool) -> Option<String> {
        let pattern = if complete { self.after } else { self.before };
        if row.blocked || row.chain != pattern.chain || row.tokens.len() != pattern.tokens.len() {
            return None;
        }
        let mut bindings = BTreeMap::new();
        let mut family = None;
        for (i, (expected, actual)) in pattern.tokens.iter().zip(&row.tokens).enumerate() {
            if expected.role != actual.role {
                return None;
            }
            if let Some(p) = self.prefix.as_ref().filter(|p| p.index == i) {
                let name = if complete {
                    actual.text.strip_prefix(p.added)?
                } else {
                    actual.text
                };
                if word(name)? != p.stem || name.starts_with(p.added) {
                    return None;
                }
                family = Some(format!("{}{name}", p.added));
            } else if self.slots.contains(expected.text) {
                if !variable(actual)
                    || bindings
                        .insert(expected.text, actual.text)
                        .is_some_and(|prev| prev != actual.text)
                {
                    return None;
                }
            } else if actual.text != expected.text {
                return None;
            }
        }
        let names: BTreeSet<_> = bindings.values().copied().collect();
        if names.len() != bindings.len()
            || self
                .before
                .tokens
                .iter()
                .chain(&self.after.tokens)
                .any(|t| names.contains(t.text) && !self.slots.contains(t.text))
        {
            return None;
        }
        let mut rendered = self.after.code.to_owned();
        for (i, part) in self.after.tokens.iter().enumerate().rev() {
            let value = if self.prefix.as_ref().is_some_and(|p| p.index == i) {
                family.as_deref()
            } else {
                bindings.get(part.text).copied()
            };
            if let Some(value) = value {
                rendered.replace_range(part.column..part.column + part.text.len(), value);
            }
        }
        Some(rendered)
    }
}

pub(super) fn repeat(
    src: &Source<'_>,
    graph: &mut Evidence,
    number: &str,
    before: &str,
    after: &str,
    options: &[&str],
) -> Result<Vec<Edit>> {
    let (options, count, selected) = match options {
        ["at", "lines", values @ ..] => {
            let lines = example::line_numbers(values)?;
            (&[][..], Some(lines.len()), Some(lines))
        }
        [rest @ .., "at", n, "matches"] => (rest, Some(super::match_count(n)?), None),
        _ => (options, None, None),
    };
    let filter = match options {
        ["in", "functions", "matching", word] => Some(*word),
        [] | ["in", "matching", "lists"] => None,
        _ => {
            return Err(
                "expected a function word, matching lists, a match count or selected lines".into(),
            )
        }
    };
    let path = match src.language {
        Language::Python => "example.py",
        Language::JavaScript => "example.mjs",
        Language::Rust => "example.rs",
        _ => return Err("line examples support Python, JavaScript and Rust".into()),
    };
    if src.text.len() > example::MAX_FILE {
        return Err("use a file up to 256 KiB".into());
    }
    example::check(before, after)?;
    let index = number
        .parse::<usize>()
        .ok()
        .and_then(|n| n.checked_sub(1))
        .ok_or("use a positive example line number")?;
    let includes = |i| {
        selected
            .as_ref()
            .is_none_or(|lines| lines.contains(&(i + 1)))
    };
    if !includes(index) {
        return Err("the selected lines must include the example".into());
    }
    let rows = lines(src);
    let example = rows.get(index).ok_or("the example is outside the file")?;
    let complete = example.code == after;
    if !(complete || example.code == before) {
        return Err("the example line differs from both supplied versions".into());
    }
    let mut other = src.text.to_owned();
    other.replace_range(example.span(), if complete { before } else { after });
    let other_src = Source::snapshot(path, &other)?;
    let other_rows = lines(&other_src);
    let alternate = other_rows.get(index).ok_or("missing alternate example")?;
    let (old, new) = if complete {
        (alternate, example)
    } else {
        (example, alternate)
    };
    if [old, new]
        .iter()
        .any(|row| row.blocked || row.tokens.is_empty())
        || old
            .tokens
            .iter()
            .map(|t| t.text)
            .eq(new.tokens.iter().map(|t| t.text))
    {
        return Err(
            "expected a syntax change on a code line without comments or multiline literals".into(),
        );
    }
    if old
        .tokens
        .iter()
        .all(|a| a.role.kind == a.text && !a.text.chars().any(char::is_alphanumeric))
    {
        return Err("punctuation alone does not identify an expression to repeat".into());
    }
    if options == ["in", "matching", "lists"] {
        let found = sequence::find(src, example, old, new, complete)
            .ok_or("expected one changed string after a stable list prefix")?;
        let count = count.ok_or_else(|| found.question())?;
        return found.apply(graph, number, count);
    }
    let scope = scope::Scope::new(src, example, old, new, filter)?;
    let family = prefix(old, new);
    let slots = if family.is_some() {
        BTreeSet::new()
    } else {
        slots(old, new)
    };
    let rule = Rule {
        before: old,
        after: new,
        slots,
        prefix: family,
    };
    let mut edits = Vec::new();
    let mut sites = Vec::new();
    let mut outputs = String::new();
    let related = if src.language == Language::Python {
        records::related(src, graph, &rows, index, old, new)?
    } else {
        None
    };
    if related.as_ref().is_some_and(|(i, _)| !includes(*i)) {
        return Err("the selection omits the corresponding record check".into());
    }
    let check_text = count.is_none() && filter.is_none() && scope::text_only(old, new);
    let mut other_function = false;
    for (i, row) in rows.iter().enumerate() {
        if !includes(i) {
            continue;
        }
        let (input, output) = if let Some((_, target)) = related.as_ref().filter(|(j, _)| i == *j) {
            if row.code == target {
                (None, Some(target.clone()))
            } else {
                (Some(target.clone()), None)
            }
        } else {
            (rule.render(row, false), rule.render(row, true))
        };
        if (input.is_some() || output.is_some()) && !scope.includes(src, row, count.is_some())? {
            continue;
        }
        let expected = match (input, output) {
            (None, None) if i != index => continue,
            (Some(revised), None) if revised != row.code => {
                other_function |= check_text && scope::crosses_function(src, example, row);
                edits.push(Edit {
                    range: row.span(),
                    value: revised.clone(),
                });
                revised
            }
            (None, Some(_)) => row.code.to_owned(),
            _ => {
                return Err(
                    "the two examples do not define distinct source and result patterns".into(),
                )
            }
        };
        sites.push((i + 1).to_string());
        outputs.push_str(&format!(
            "{}\0{}\0{expected}\0",
            i + 1,
            row.chain.as_deref().unwrap_or("")
        ));
        if sites.len() > 64 {
            return Err("more than 64 matching lines, use a narrower example".into());
        }
    }
    if selected
        .as_ref()
        .is_some_and(|lines| lines.len() != sites.len())
    {
        return Err("each selected line must match the example or its result".into());
    }
    if sites.len() < 2 || (!complete && edits.len() == 1) {
        if filter.is_none() && count.is_none() {
            if let Some(found) = sequence::find(src, example, old, new, complete) {
                return Err(found.question());
            }
        }
        return Err("no additional matching line to change".into());
    }
    if count.is_some_and(|n| n != sites.len()) {
        return Err(format!(
            "found {} matching lines including the example, check the scope",
            sites.len()
        ));
    }
    if count.is_none() && !edits.is_empty() {
        let reason = scope::confirm(old, new)
            .or_else(|| other_function.then_some("the same text occurs in different functions"));
        if let Some(reason) = reason {
            graph.observe(
                "CodeWorkedLineChoice",
                &[
                    ("line", number),
                    ("sites", &sites.join(", ")),
                    ("pending", &edits.len().to_string()),
                    ("reason", reason),
                ],
            )?;
            return Err(format!(
                "{reason}. Check lines {}. Use 'at lines' followed by the intended line numbers including {number}, or 'at {} matches' for all",
                sites.join(", "),
                sites.len()
            ));
        }
    }
    graph.operands(&sha(&outputs), None)?;
    graph.observe(
        "CodeWorkedLine",
        &[
            ("line", number),
            ("scope", filter.unwrap_or("")),
            ("selection", if selected.is_some() { "lines" } else { "" }),
            ("sites", &sites.join(", ")),
            ("pending", &edits.len().to_string()),
            (
                "slots",
                &rule.slots.into_iter().collect::<Vec<_>>().join(", "),
            ),
            ("family", rule.prefix.as_ref().map_or("", |p| p.stem)),
        ],
    )?;
    Ok(edits)
}
