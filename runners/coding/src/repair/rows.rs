//! Recover a module constant loaded before per-test tracing starts. Both
//! the name of the failing check and the ordered Python len values must
//! identify the rows. The diagnostic never supplies replacement bytes.
use super::{edits, sha, ticket, Binding, Change, Context, Reading, Result};
use crate::source::{children, nodes, Source};
use tree_sitter::Node;

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Proof {
    pub symbol: String,
    pub check: String,
    pub digest: String,
    pub widths: Vec<usize>,
    pub row: usize,
    pub removed: usize,
}

fn widths(message: &str) -> Option<Vec<usize>> {
    let assertion = message
        .lines()
        .next()?
        .strip_prefix("AssertionError: ")?
        .to_ascii_lowercase();
    let (label, data) = assertion.split_once('[')?;
    let words = label
        .trim_end_matches([' ', ':', ','])
        .split_whitespace()
        .map(|s| s.trim_end_matches([',', ':']))
        .collect::<Vec<_>>();
    let words = words.strip_prefix(&["all"]).unwrap_or(&words);
    let words = match words {
        [label @ .., "got" | "actual"] => label,
        _ => words,
    };
    if !matches!(
        words,
        [
            "lines" | "rows",
            "should" | "must",
            "have",
            "equal",
            "lengths" | "length" | "width" | "widths"
        ] | ["unequal", "line" | "row", "lengths" | "widths"]
    ) {
        return None;
    }
    let sizes = data
        .strip_suffix(']')?
        .split(',')
        .map(|part| {
            let part = part.trim();
            (part.len() <= 3 && part.bytes().all(|c| c.is_ascii_digit()))
                .then(|| part.parse().ok())?
        })
        .collect::<Option<Vec<usize>>>()?;
    (3..=64).contains(&sizes.len()).then_some(sizes)
}

impl Proof {
    pub(crate) fn supported_by(&self, parent: &Reading) -> bool {
        parent.failed == [self.check.as_str()]
            && parent.diagnostics.get(&self.check).is_some_and(|msg| {
                self.digest == sha(msg) && widths(msg).as_deref() == Some(self.widths.as_slice())
            })
    }
}

fn names(check: &str) -> Option<Vec<String>> {
    let test = check.rsplit(['.', ':']).next()?.strip_prefix("test_")?;
    let subject = [
        "_are_aligned",
        "_aligned",
        "_alignment",
        "_have_equal_lengths",
        "_have_equal_widths",
    ]
    .into_iter()
    .find_map(|suffix| test.strip_suffix(suffix))?;
    let shorter = subject
        .strip_suffix("_rows")
        .or_else(|| subject.strip_suffix("_lines"));
    Some(
        std::iter::once(subject)
            .chain(shorter)
            .filter(|s| {
                s.len() <= 96
                    && (2..=6).contains(&s.split('_').count())
                    && s.split('_')
                        .all(|p| !p.is_empty() && p.bytes().all(|b| b.is_ascii_alphanumeric()))
            })
            .map(str::to_ascii_uppercase)
            .collect(),
    )
}

// Require all name components in order. A module qualifier and words
// about layout may disambiguate the prose but cannot select another edit.
fn describes(request: &str, path: &str, symbol: &str) -> bool {
    let Some(stem) = path.rsplit('/').next().and_then(|s| s.strip_suffix(".py")) else {
        return false;
    };
    let mut names = symbol.split('_').peekable();
    for word in request.split([' ', '_']) {
        if names
            .peek()
            .is_some_and(|name| name.eq_ignore_ascii_case(word))
        {
            names.next();
        } else if !matches!(word, "the" | "of" | "in" | "rows" | "lines")
            && !stem.split('_').any(|s| s == word)
        {
            return false;
        }
    }
    names.next().is_none()
}

fn constant<'a>(src: &'a Source<'_>, name: &str) -> Option<Node<'a>> {
    if nodes(src.root(), "wildcard_import").next().is_some() {
        return None;
    }
    let mut value = None;
    for id in nodes(src.root(), "identifier").filter(|id| src.get(*id) == name) {
        let parent = id.parent()?;
        match parent.kind() {
            "assignment"
                if value.is_none()
                    && parent.child_by_field_name("left") == Some(id)
                    && parent.parent()?.kind() == "expression_statement"
                    && parent.parent()?.parent()? == src.root() =>
            {
                value = Some(parent.child_by_field_name("right")?);
            }
            "return_statement" if value.is_some() => {}
            "argument_list" if value.is_some() => {
                let function = parent.parent()?.child_by_field_name("function")?;
                if !edits::builtin_at(src, "len", id) {
                    return None;
                }
                match (src.get(function), children(parent).as_slice()) {
                    ("len", [item]) if *item == id => {}
                    ("map", [op, item])
                        if src.get(*op) == "len"
                            && *item == id
                            && edits::builtin_at(src, "map", id) => {}
                    _ => return None,
                }
            }
            _ => return None,
        }
    }
    value.filter(|v| matches!(v.kind(), "list" | "tuple"))
}

fn plain(text: &str) -> Option<&str> {
    let quote @ ('"' | '\'') = text.chars().next()? else {
        return None;
    };
    let body = text.strip_prefix(quote)?.strip_suffix(quote)?;
    (!body.trim().is_empty()
        && !body.contains([quote, '\\'])
        && !body.chars().any(char::is_control))
    .then_some(body)
}

fn bind(src: &Source<'_>, path: &str, mut proof: Proof) -> Option<Change> {
    let rows = children(constant(src, &proof.symbol)?);
    let target = *proof.widths.iter().min()?;
    if rows.len() != proof.widths.len() || !(1..=512).contains(&target) {
        return None;
    }
    let mut edit = None;
    for (index, (&node, &width)) in rows.iter().zip(&proof.widths).enumerate() {
        let text = src.get(node);
        let body = plain(text)?;
        if node.kind() != "string" || width != body.chars().count() {
            return None;
        }
        if width != target {
            let trim = width - target;
            if edit.is_some() || trim > 8 || !body.ends_with(&" ".repeat(trim)) {
                return None;
            }
            proof.row = index + 1;
            proof.removed = trim;
            let mut revised = text.to_owned();
            revised.replace_range(text.len() - 1 - trim..text.len() - 1, "");
            edit = Some((node, revised));
        }
    }
    let (node, replacement) = edit?;
    Some(Change {
        path: path.into(),
        line: node.start_position().row + 1,
        start: node.start_byte(),
        end: node.end_byte(),
        replacement,
        binding: Some(Box::new(Binding::MeasuredRows(proof))),
        operation: "trim_row_padding",
        priority: 0,
    })
}

pub(super) fn validate(src: &Source<'_>, edit: &Change, proof: &Proof) -> Result<()> {
    if bind(src, &edit.path, proof.clone()).as_ref() != Some(edit) {
        return Err("the measured row no longer matches the source".into());
    }
    Ok(())
}

pub(super) fn diagnosed(ctx: &Context<'_>, reading: &Reading) -> Result<Option<Change>> {
    let request = ctx.ticket.trim().trim_end_matches('.').to_ascii_lowercase();
    let Some(request) = request.strip_prefix("align ") else {
        return Ok(None);
    };
    let Some((check, message, widths)) = reading
        .diagnostics
        .iter()
        .find_map(|(check, message)| Some((check, message, widths(message)?)))
    else {
        return Ok(None);
    };
    let bad = "identify one constant and one row of excess space from the reported lengths";
    if reading.failed.len() != 1 {
        return Err(bad.into());
    }
    let names = names(check).ok_or(bad)?;
    let request = if let Some((subject, tests)) = request.split_once(" and test ") {
        if tests.split(' ').any(|s| {
            s.is_empty()
                || !s.bytes().all(|b| b.is_ascii_alphanumeric())
                || matches!(s, "and" | "or" | "except" | "but" | "not" | "never")
        }) {
            return Err(bad.into());
        }
        subject
    } else {
        request
    };
    let mut matched = None;
    for path in ticket::paths(ctx)? {
        let text = ctx.files[path];
        for symbol in &names {
            if !text.contains(symbol) || !describes(request, path, symbol) {
                continue;
            }
            let src = Source::snapshot(path, text)?;
            if !nodes(src.root(), "assignment").any(|a| src.is(a, "left", symbol)) {
                continue;
            }
            if matched.is_some() {
                return Err(bad.into());
            }
            let proof = Proof {
                symbol: symbol.clone(),
                check: check.clone(),
                widths: widths.clone(),
                digest: sha(message),
                row: 0,
                removed: 0,
            };
            matched = Some(bind(&src, path, proof).ok_or(bad)?);
        }
    }
    matched.ok_or_else(|| bad.to_string()).map(Some)
}
