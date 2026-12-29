//! Compare fields in literal dictionaries or infer a pair of properties
//! from explicit test examples. No runtime locals, exception text or
//! executable test terms become replacement code.
mod batch;
pub(super) use batch::diagnose as batch;
pub(crate) use batch::Batch;
mod decision;
pub(super) use decision::diagnose as decision;
pub(crate) use decision::Decision;
mod extreme;
pub(super) use extreme::diagnose as extreme;
pub(crate) use extreme::Extremum;
mod linked;
mod pair;
mod schedule;
pub(super) use schedule::diagnose as schedule;
pub(crate) use schedule::Schedule;
mod structured;
pub(super) mod summary;

use super::{trace::Site, Binding, Change, Context, Reading, Result};
use crate::{
    discovery,
    source::{children, identifier, nodes, ungroup, Source},
    Snapshot,
};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

pub(crate) use linked::Link;
pub(super) use linked::{confirm, validate};
pub(crate) use structured::Step;
pub(super) use structured::{edits, extend, LIMIT};

#[derive(Debug, Eq, PartialEq)]
enum Atom {
    Number(String),
    Text(String),
}

struct Example {
    file: String,
    line: usize,
    start: usize,
    // The containing record and top-level key for a direct child
    // or the sole member of a nested list.
    parent: Option<(usize, String)>,
    values: BTreeMap<String, Atom>,
}

pub(super) struct Catalog {
    pub digest: String,
    examples: Vec<Example>,
    fixtures: structured::Fixtures,
}

fn quoted<'a>(src: &Source<'a>, node: Node<'_>) -> Option<&'a str> {
    let text = src.get(node);
    let quote = text.chars().next()?;
    let inner = text.strip_prefix(quote)?.strip_suffix(quote)?;
    (node.kind() == "string"
        && matches!(quote, '\'' | '"')
        && (1..=256).contains(&inner.len())
        && !inner.contains(['\\', '\'', '"'])
        && inner.bytes().all(|b| b.is_ascii_graphic() || b == b' '))
    .then_some(inner)
}

fn segments(node: Node<'_>) -> Vec<Node<'_>> {
    let value = ungroup(node);
    if value.kind() == "concatenated_string" && value.named_child_count() <= 8 {
        children(value)
    } else {
        vec![value]
    }
}

fn atom(src: &Source<'_>, value: Node<'_>) -> Option<Atom> {
    let n = ungroup(value);
    let text = src.get(n);
    if n.kind() == "integer" && text.len() <= 18 && text.bytes().all(|b| b.is_ascii_digit()) {
        return Some(Atom::Number(text.to_owned()));
    }
    let value = segments(n)
        .into_iter()
        .map(|part| quoted(src, part))
        .collect::<Option<String>>()?;
    (value.len() <= 256).then_some(Atom::Text(value))
}

fn key<'a>(src: &Source<'a>, node: Node<'_>) -> Option<&'a str> {
    let name = quoted(src, node)?;
    (name.len() <= 80
        && name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"_-.".contains(&b)))
    .then_some(name)
}

fn pairs<'s, 'n>(src: &Source<'s>, node: Node<'n>) -> Option<BTreeMap<&'s str, Node<'n>>> {
    if node.kind() != "dictionary" || node.named_child_count() > 256 {
        return None;
    }
    let mut values = BTreeMap::new();
    for pair in children(node).into_iter().filter(|n| !n.is_extra()) {
        let name = key(src, pair.child_by_field_name("key")?)?;
        if values
            .insert(name, pair.child_by_field_name("value")?)
            .is_some()
        {
            return None;
        }
    }
    Some(values)
}

fn literal_record(src: &Source<'_>, node: Node<'_>) -> Option<BTreeMap<String, Atom>> {
    if node.named_child_count() < 3 {
        return None;
    }
    let mut values = BTreeMap::new();
    for (name, token) in pairs(src, node)? {
        if let Some(value) = atom(src, token) {
            values.insert(name.to_owned(), value);
        }
    }
    (values.len() >= 3).then_some(values)
}

struct Field<'a> {
    receiver: &'a str,
    key: &'a str,
    value: Atom,
    rhs: Node<'a>,
    line: usize,
    isolated: bool,
}

fn comparison<'a>(src: &'a Source<'_>, part: Node<'a>, op: &str) -> Option<Field<'a>> {
    if part.kind() != "comparison_operator"
        || part.child_count() != 3
        || src.get(part.child(1)?) != op
    {
        return None;
    }
    let read = ungroup(part.child(0)?);
    let (object, arg) = match read.kind() {
        "call" => {
            let attr = read.child_by_field_name("function")?;
            let args = read.child_by_field_name("arguments")?;
            if attr.kind() != "attribute"
                || !src.is(attr, "attribute", "get")
                || args.named_child_count() != 1
            {
                return None;
            }
            (attr.child_by_field_name("object")?, args.named_child(0)?)
        }
        "subscript" if read.named_child_count() == 2 => (
            read.child_by_field_name("value")?,
            read.child_by_field_name("subscript")?,
        ),
        _ => return None,
    };
    let rhs = part.child(2)?;
    (object.kind() == "identifier").then_some(Field {
        receiver: src.get(object),
        key: key(src, arg)?,
        value: atom(src, rhs)?,
        rhs,
        line: part.start_position().row + 1,
        isolated: false,
    })
}

fn terms<'n>(src: &Source<'_>, root: Node<'n>, join: &str) -> Vec<Node<'n>> {
    let mut pending = vec![root];
    let mut terms = vec![];
    while let Some(n) = pending.pop() {
        let term = ungroup(n);
        if term.kind() == "boolean_operator" && src.is(term, "operator", join) {
            pending.extend(term.child_by_field_name("right"));
            pending.extend(term.child_by_field_name("left"));
        } else {
            terms.push(term);
        }
    }
    terms
}

/// Flatten only the outer rejection. Comparisons inside other Boolean
/// expressions or calls cannot support a direct equality obligation.
fn fields<'a>(src: &'a Source<'_>, condition: Node<'a>) -> Vec<Field<'a>> {
    let condition = ungroup(condition);
    let (root, join, op) = if condition.kind() == "not_operator" {
        let Some(child) = condition.named_child(0) else {
            return Vec::new();
        };
        (child, "and", "==")
    } else {
        (condition, "or", "!=")
    };
    let terms = terms(src, root, join);
    terms
        .iter()
        .enumerate()
        .filter_map(|(i, &term)| {
            let mut field = comparison(src, term, op)?;
            // Coverage at line granularity cannot distinguish two tests on one line.
            field.isolated = (i == 0
                || terms[i - 1].end_position().row < term.start_position().row)
                && terms
                    .get(i + 1)
                    .is_none_or(|next| next.start_position().row > term.end_position().row);
            Some(field)
        })
        .collect()
}

fn guard<'a>(src: &Source<'_>, statement: Node<'a>) -> Option<(Node<'a>, usize)> {
    let condition = statement.child_by_field_name("condition")?;
    let block = statement.child_by_field_name("consequence")?;
    let raise = block.named_child(0)?;
    let exception = raise.named_child(0)?;
    (src.get(condition).len() <= 16_384
        && statement.child_by_field_name("alternative").is_none()
        && block.named_child_count() == 1
        && raise.kind() == "raise_statement"
        && exception.kind() == "call"
        && (src.is(exception, "function", "ValueError")
            || src.is(exception, "function", "AssertionError")))
    .then_some((condition, raise.start_position().row + 1))
}

/// Keep the original quotes, grouping and all unchanged segments. Reject
/// a change that spans two tokens or could be assigned to either of them.
fn segment_change<'a>(
    src: &Source<'_>,
    field: &Field<'a>,
    new: &str,
) -> Option<(Node<'a>, String)> {
    let Atom::Text(old) = &field.value else {
        return None;
    };
    let mut offset = 0;
    let mut edit = None;
    for token in segments(field.rhs) {
        let size = quoted(src, token)?.len();
        if let Some(body) = new
            .strip_prefix(&old[..offset])
            .and_then(|s| s.strip_suffix(&old[offset + size..]))
            .filter(|s| !s.is_empty())
        {
            if edit.is_some() {
                return None;
            }
            let q = &src.get(token)[..1];
            edit = Some((token, format!("{q}{body}{q}")));
        }
        offset += size;
    }
    edit
}

impl Catalog {
    pub fn read(files: &mut [Snapshot], prefix: &str, ctx: &Context<'_>) -> Result<Self> {
        if !(1..=128).contains(&files.len())
            || files.iter().map(|s| s.text.len()).sum::<usize>() > 4 << 20
            || files.iter().any(|s| {
                s.path
                    .strip_suffix(".py")
                    .is_none_or(|stem| identifier(stem).is_err())
                    || ctx
                        .files
                        .contains_key(format!("{prefix}{}", s.path).as_str())
            })
        {
            return Err("supply 1–128 separate Python example files up to 4 MiB".into());
        }
        let (_, digest) = discovery::index(files)?;
        let mut examples = Vec::new();
        let mut fixtures = structured::Fixtures::default();
        for file in files {
            let src = Source::snapshot(&file.path, &file.text)?;
            for record in nodes(src.root(), "dictionary") {
                fixtures.insert(&file.path, &src, record)?;
                if let Some(values) = literal_record(&src, record) {
                    if examples.len() >= 512 {
                        return Err("supply at most 512 literal example records".into());
                    }
                    examples.push(Example {
                        file: file.path.clone(),
                        line: record.start_position().row + 1,
                        start: record.start_byte(),
                        parent: linked::parent(&src, record),
                        values,
                    });
                }
            }
        }
        Ok(Self {
            digest,
            examples,
            fixtures,
        })
    }

    /// Require agreement on every other literal field that this receiver
    /// checks. Identical examples may corroborate one value. A competing
    /// complete record, including one matching the original, blocks it.
    fn difference(&self, group: &[&Field<'_>]) -> Option<(usize, &str, &Example)> {
        let mut change = None;
        for record in &self.examples {
            if !group.iter().all(|f| record.values.contains_key(f.key)) {
                continue;
            }
            let mut differing = group
                .iter()
                .enumerate()
                .filter(|(_, f)| record.values[f.key] != f.value);
            let (index, field) = differing.next()?;
            let Atom::Text(value) = &record.values[field.key] else {
                return None;
            };
            if differing.next().is_some() {
                return None;
            }
            if let Some((prior, proposed, _)) = change {
                if prior != index || proposed != value.as_str() {
                    return None;
                }
            } else {
                change = Some((index, value.as_str(), record));
            }
        }
        change
    }

    pub fn enumerate(
        &self,
        path: &str,
        src: &Source<'_>,
        sites: &[Site],
        reading: &Reading,
        out: &mut Vec<Change>,
    ) {
        let failures: BTreeSet<_> = reading.failed.iter().collect();
        let mut thrown = BTreeMap::new();
        for trace in &reading.traces {
            if trace.path == path && failures.contains(&trace.check) {
                for &line in trace.frames.iter().collect::<BTreeSet<_>>() {
                    thrown
                        .entry(line)
                        .or_insert_with(Vec::new)
                        .push(&trace.lines);
                }
            }
        }
        structured::enumerate(self, path, src, reading, sites, out);
        for statement in nodes(src.root(), "if_statement") {
            let Some((condition, rejection)) = guard(src, statement) else {
                continue;
            };
            let Some(hits) = thrown.get(&rejection) else {
                continue;
            };
            if src.check_reachable(statement).is_err() {
                continue;
            }
            if let Some(change) = linked::candidate(self, src, statement, hits, path, sites) {
                out.push(change);
            }
            let tests = fields(src, condition);
            let mut groups = BTreeMap::new();
            for term in &tests {
                groups
                    .entry(term.receiver)
                    .or_insert_with(Vec::new)
                    .push(term);
            }
            for (receiver, group) in groups {
                if !(3..=64).contains(&group.len())
                    || group.iter().map(|f| f.key).collect::<BTreeSet<_>>().len() != group.len()
                {
                    continue;
                }
                let Some((index, value, example)) = self.difference(&group) else {
                    continue;
                };
                let field = group[index];
                if !field.isolated {
                    continue;
                }
                let Some((token, replacement)) = segment_change(src, field, value) else {
                    continue;
                };
                let line = token.start_position().row + 1;
                let Some(site) = sites
                    .iter()
                    .find(|s| s.line == line || s.line == field.line)
                else {
                    continue;
                };
                // A repeated call might have reached a later field in the
                // same test. Such coverage cannot identify this comparison.
                let last = field.rhs.end_position().row + 1;
                let end = condition.end_position().row + 1;
                if hits.iter().any(|lines| {
                    !lines.iter().any(|&n| (field.line..=last).contains(&n))
                        || lines.iter().any(|&n| n > last && n <= end)
                }) {
                    continue;
                }
                let agreements = group
                    .iter()
                    .filter(|t| t.key != field.key)
                    .map(|t| t.key.to_owned())
                    .collect();
                out.push(Change {
                    path: path.into(),
                    line: site.line,
                    start: token.start_byte(),
                    end: token.end_byte(),
                    operation: "record_string",
                    priority: site.priority,
                    replacement,
                    binding: Some(Box::new(Binding::Record {
                        example: example.file.clone(),
                        line: example.line,
                        receiver: receiver.into(),
                        field: field.key.into(),
                        agreements,
                        rejection,
                        failures: hits.len(),
                    })),
                });
            }
        }
    }
}
