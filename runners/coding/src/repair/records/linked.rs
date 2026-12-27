//! Match repeated expected rows to fields of the input report. A fixture
//! can support a relationship but cannot specify its valid value range.
use super::{
    atom, guard, key, pairs, terms, Atom, Binding, Catalog, Change, Example, Result, Site,
};
use crate::{
    evidence::Evidence,
    source::{children, enclosing, identifier, nodes, Edit, Source},
};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Link {
    pub example: String,
    pub line: usize,
    pub key: String,
    pub field: String,
    pub input: String,
    pub mapping: Vec<(String, String)>,
    pub uses: Vec<(usize, String)>,
    pub rejection: usize,
    pub failures: usize,
}

pub(super) fn parent(src: &Source<'_>, child: Node<'_>) -> Option<(usize, String)> {
    let mut pair = child.parent()?;
    if pair.kind() == "list" && pair.named_child_count() == 1 {
        let outer = pair.parent()?.parent()?;
        pairs(src, outer)?;
        pair = outer.parent()?;
    }
    let container = pair.parent()?;
    (container.kind() == "dictionary").then_some((
        container.start_byte(),
        key(src, pair.child_by_field_name("key")?)?.to_owned(),
    ))
}

fn name<'s>(src: &Source<'s>, node: Node<'_>) -> Option<&'s str> {
    (node.kind() == "identifier").then_some(identifier(src.get(node)).ok()?)
}

fn assignment<'s, 'n>(src: &Source<'s>, statement: Node<'n>) -> Option<(&'s str, Node<'n>)> {
    let assign = statement.named_child(0)?;
    if statement.kind() != "expression_statement"
        || assign.kind() != "assignment"
        || assign.named_child_count() != 2
    {
        return None;
    }
    Some((
        name(src, assign.child_by_field_name("left")?)?,
        assign.child_by_field_name("right")?,
    ))
}

fn read<'s>(src: &Source<'s>, statement: Node<'_>, receiver: &str) -> Option<(&'s str, char)> {
    let (local, call) = assignment(src, statement)?;
    let method = call.child_by_field_name("function")?;
    let args = call.child_by_field_name("arguments")?;
    let arg = args.named_child(0)?;
    (call.kind() == "call"
        && method.kind() == "attribute"
        && src.is(method, "object", receiver)
        && src.is(method, "attribute", "get")
        && args.named_child_count() == 1
        && key(src, arg)? == local)
        .then_some((local, src.get(arg).chars().next()?))
}

fn positive(text: &str) -> bool {
    !text.starts_with('0')
        && (1..=18).contains(&text.len())
        && text.bytes().all(|b| b.is_ascii_digit())
}

struct Row<'s, 'n> {
    key: &'s str,
    field: &'s str,
    id: &'s str,
    companion: String,
    section: &'s str,
    call: Node<'n>,
    target: Node<'n>,
    anchors: BTreeMap<&'s str, Atom>,
}

/// For example, an expected row with order_id = order_west_id and a
/// constant unit_count suggests a possible order_west_count input. Both
/// original keys must already be marked as integer fields by the caller.
fn row<'s, 'n>(src: &Source<'s>, call: Node<'n>) -> Option<Row<'s, 'n>> {
    name(src, call.child_by_field_name("function")?)?;
    let args = children(call.child_by_field_name("arguments")?);
    let [source, expected, integers] = args.as_slice() else {
        return None;
    };
    if integers.kind() != "tuple" || integers.named_child_count() > 32 {
        return None;
    }
    let mut fields = pairs(src, *expected)?;
    let names = children(*integers)
        .into_iter()
        .map(|n| key(src, n))
        .collect::<Option<BTreeSet<_>>>()?;
    let mut identities = names.iter().filter_map(|&k| {
        let (prefix, suffix) = k.rsplit_once('_')?;
        let local = name(src, *fields.get(k)?)?;
        let base = local.strip_suffix(&format!("_{suffix}"))?;
        base.strip_prefix(&format!("{prefix}_"))
            .filter(|role| !role.is_empty())?;
        Some((k, local, base))
    });
    let (key, id, base) = identities.next()?;
    identifier(key).ok()?;
    if identities.next().is_some() {
        return None;
    }
    let mut targets = names.iter().filter_map(|&k| {
        let (_, suffix) = k.rsplit_once('_')?;
        let token = *fields.get(k)?;
        (token.kind() == "integer" && positive(src.get(token)) && identifier(suffix).is_ok())
            .then(|| (k, token, format!("{base}_{suffix}")))
    });
    let (field, target, companion) = targets.next()?;
    identifier(field).ok()?;
    if targets.next().is_some() || companion == id {
        return None;
    }
    fields.remove(key);
    fields.remove(field);
    let anchors: BTreeMap<_, _> = fields
        .into_iter()
        .filter_map(|(k, n)| atom(src, n).map(|v| (k, v)))
        .collect();
    anchors
        .values()
        .any(|a| matches!(a, Atom::Text(_)))
        .then_some(Row {
            key,
            field,
            id,
            companion,
            section: name(src, *source)?,
            call,
            target,
            anchors,
        })
}

fn integer<'a>(record: &'a Example, field: &str) -> Option<&'a str> {
    match record.values.get(field)? {
        Atom::Number(n) if positive(n) => Some(n),
        _ => None,
    }
}

/// Every relevant example must agree. Identify each expected record by
/// its own section and static fields before comparing the two numbers.
fn corroborate<'a>(
    catalog: &'a Catalog,
    rows: &[Row<'_, '_>],
    ids: &BTreeMap<&str, &str>,
    old: &str,
) -> Option<&'a Example> {
    let mut found = None;
    for root in &catalog.examples {
        if !ids.keys().all(|&k| root.values.contains_key(k)) {
            continue;
        }
        let mut values = BTreeSet::new();
        for r in rows {
            let value = integer(root, &r.companion)?;
            if integer(root, r.id)? != ids[r.id] || value == old {
                return None;
            }
            values.insert(value);
            let mut nested = catalog.examples.iter().filter(|e| {
                e.file == root.file
                    && e.parent
                        .as_ref()
                        .is_some_and(|(start, k)| *start == root.start && k == r.section)
            });
            let entry = nested.next()?;
            if nested.next().is_some()
                || integer(entry, r.key)? != ids[r.id]
                || integer(entry, r.field)? != value
                || !r
                    .anchors
                    .iter()
                    .all(|(k, v)| entry.values.get(*k) == Some(v))
            {
                return None;
            }
        }
        if values.len() != ids.len() {
            return None;
        }
        found.get_or_insert(root);
    }
    found
}

struct Plan {
    link: Link,
    first: usize,
    required: Vec<usize>,
    condition_end: usize,
    first_end: usize,
    start: usize,
    end: usize,
    replacement: String,
}

impl Plan {
    fn change(self, path: &str, priority: i32) -> Change {
        Change {
            path: path.to_owned(),
            line: self.first,
            start: self.start,
            end: self.end,
            replacement: self.replacement,
            operation: "linked_record_fields",
            priority,
            binding: Some(Box::new(Binding::Linked(self.link))),
        }
    }
}

fn receiver<'s>(src: &Source<'s>, function: Node<'_>) -> Option<&'s str> {
    let args = function.child_by_field_name("parameters")?;
    let one = args.named_child(0)?;
    if args.named_child_count() != 1 {
        return None;
    }
    name(
        src,
        if one.kind() == "typed_parameter" {
            one.named_child(0)?
        } else {
            one
        },
    )
}

/// Only reads from the same unmodified parameter may serve as inputs.
/// Reassignment or separated identity reads leave the insertion site unclear.
fn inputs<'s, 'n>(
    src: &Source<'s>,
    function: Node<'n>,
    before: Node<'n>,
    input: &str,
    roles: &BTreeMap<&str, &str>,
    sections: &BTreeSet<&str>,
) -> Option<Vec<(&'s str, char, Node<'n>)>> {
    let mut seen = BTreeSet::new();
    let mut reads = vec![];
    let mut present = BTreeSet::new();
    for stmt in children(function.child_by_field_name("body")?) {
        if stmt == before {
            break;
        }
        match stmt.kind() {
            "comment" => continue,
            "if_statement" if guard(src, stmt).is_some() => continue,
            "function_definition" => {
                let n = name(src, stmt.child_by_field_name("name")?)?;
                if !seen.insert(n) || n == input || matches!(n, "int" | "type") {
                    return None;
                }
            }
            "expression_statement" => {
                let (local, rhs) = assignment(src, stmt)?;
                if !seen.insert(local)
                    || local == input
                    || matches!(local, "int" | "type")
                    || rhs.kind() == "assignment"
                {
                    return None;
                }
                if let Some((local, quote)) = read(src, stmt, input) {
                    present.insert(local);
                    if roles.contains_key(local) {
                        reads.push((local, quote, stmt));
                    }
                }
            }
            _ => return None,
        }
    }
    if reads.len() != roles.len()
        || !sections.is_subset(&present)
        || reads
            .windows(2)
            .any(|w| w[0].2.next_named_sibling() != Some(w[1].2))
        || ["global_statement", "nonlocal_statement", "named_expression"]
            .iter()
            .any(|kind| nodes(function, kind).next().is_some())
    {
        return None;
    }
    Some(reads)
}

/// The checked identities are read in consecutive assignments from a
/// single parameter, then checked in the same order. Insert after these
/// two groups without moving or replacing any of their terms.
fn plan(catalog: &Catalog, src: &Source<'_>, statement: Node<'_>, failures: usize) -> Option<Plan> {
    let (condition, rejection) = guard(src, statement)?;
    let (valid, value) = assignment(src, statement.prev_named_sibling()?)?;
    let function = enclosing(statement, "function_definition")?;
    if src.get(condition) != format!("not {valid}")
        || function.child_by_field_name("body") != statement.parent()
        || src.get(function).len() > 32768
        || src.get(value).len() > 16384
    {
        return None;
    }
    let input = receiver(src, function)?;
    let clauses = terms(src, value, "and");
    let rows: Vec<_> = clauses.iter().filter_map(|&n| row(src, n)).collect();
    if !(4..=16).contains(&rows.len()) {
        return None;
    }
    let first = rows.first()?;
    let old = src.get(first.target);
    let mut roles = BTreeMap::new();
    let mut sections = BTreeSet::new();
    for r in &rows {
        if r.key != first.key
            || r.field != first.field
            || src.get(r.target) != old
            || !sections.insert(r.section)
        {
            return None;
        }
        roles.insert(r.id, r.companion.as_str());
    }
    // Never silently skip a related site with a different shape or key.
    if !(2..=4).contains(&roles.len())
        || nodes(function, "pair")
            .filter(|p| {
                p.child_by_field_name("key")
                    .and_then(|k| key(src, k))
                    .is_some_and(|k| k == first.key || k == first.field)
            })
            .count()
            != 2 * rows.len()
    {
        return None;
    }
    let reads = inputs(
        src,
        function,
        statement.prev_named_sibling()?,
        input,
        &roles,
        &sections,
    )?;
    let end_read = reads.last()?.2;
    src.line(end_read).ok()?;
    let indent = src.indent(end_read).ok()?;
    let where_first = clauses.iter().position(|&c| c == first.call)?;
    let guards = clauses.get(where_first.checked_sub(2 * reads.len())?..where_first)?;
    let end_guard = *guards.last()?;
    if first.call.start_position().row <= end_guard.end_position().row
        || clauses.get(where_first + 1)?.start_position().row <= first.call.end_position().row
    {
        return None;
    }
    let and_prefix = src.text[..end_guard.start_byte()].rsplit('\n').next()?;
    if !and_prefix.strip_suffix("and ")?.trim().is_empty()
        || !src.text[end_guard.end_byte()..]
            .split('\n')
            .next()?
            .trim()
            .is_empty()
    {
        return None;
    }
    let newline = if src.text.contains("\r\n") {
        "\r\n"
    } else {
        "\n"
    };
    let mut declarations = String::new();
    let mut checks = String::new();
    let mut ids = BTreeMap::new();
    let mut mapping = vec![];
    for ((id, q, _), pair) in reads.iter().zip(guards.as_chunks::<2>().0) {
        let companion = roles[id];
        let count = rows.iter().filter(|r| r.id == *id).count();
        if count < 2
            || nodes(function, "identifier")
                .filter(|n| src.get(*n) == *id)
                .count()
                != 3 + count
            || nodes(function, "identifier").any(|n| src.get(n) == companion)
            || src.get(pair[0]) != format!("type({id}) is int")
        {
            return None;
        }
        let expected = src.get(pair[1]).strip_prefix(&format!("{id} == "))?;
        if !positive(expected) || ids.values().any(|v| *v == expected) {
            return None;
        }
        ids.insert(*id, expected);
        declarations.push_str(&format!(
            "{newline}{indent}{companion} = {input}.get({q}{companion}{q})"
        ));
        checks.push_str(&format!(
            "{newline}{and_prefix}type({companion}) is int{newline}{and_prefix}{companion} > 0"
        ));
        mapping.push((id.to_string(), companion.to_string()));
    }
    let example = corroborate(catalog, &rows, &ids, old)?;
    let start = end_read.end_byte();
    let end = rows.last()?.target.end_byte();
    if end.checked_sub(start)? > 16384 {
        return None;
    }
    let mut edits = vec![
        Edit::insert(start, declarations),
        Edit::insert(end_guard.end_byte(), checks),
    ];
    let mut uses = vec![];
    for r in &rows {
        edits.push(Edit::replace(r.target, &r.companion));
        uses.push((r.target.start_position().row + 1, r.companion.clone()));
    }
    let updated = src.rewrite(edits).ok()?;
    let length = updated.len().checked_sub(src.text.len() - end)?;
    Some(Plan {
        first: first.target.start_position().row + 1,
        required: reads
            .iter()
            .map(|(_, _, n)| n.start_position().row + 1)
            .chain(guards.iter().map(|n| n.start_position().row + 1))
            .collect(),
        first_end: first.call.end_position().row + 1,
        condition_end: value.end_position().row + 1,
        start,
        end,
        replacement: updated.get(start..length)?.into(),
        link: Link {
            example: example.file.clone(),
            line: example.line,
            key: first.key.into(),
            field: first.field.into(),
            input: input.into(),
            mapping,
            uses,
            rejection,
            failures,
        },
    })
}

pub(super) fn candidate(
    catalog: &Catalog,
    src: &Source<'_>,
    statement: Node<'_>,
    hits: &[&Vec<usize>],
    path: &str,
    sites: &[Site],
) -> Option<Change> {
    let plan = plan(catalog, src, statement, hits.len())?;
    let site = sites.iter().find(|s| s.line == plan.first)?;
    if hits.iter().any(|lines| {
        !lines.contains(&plan.first)
            || plan.required.iter().any(|n| !lines.contains(n))
            || lines
                .iter()
                .any(|&n| n > plan.first_end && n <= plan.condition_end)
    }) {
        return None;
    }
    Some(plan.change(path, site.priority))
}

pub(in crate::repair) fn validate(
    catalog: &Catalog,
    before: &Source<'_>,
    after: &Source<'_>,
    change: &Change,
    link: &Link,
) -> Result<()> {
    let expected = nodes(before.root(), "if_statement")
        .find(|&n| guard(before, n).is_some_and(|(_, line)| line == link.rejection))
        .and_then(|n| plan(catalog, before, n, link.failures))
        .map(|p| p.change(&change.path, change.priority))
        .ok_or("could not reconstruct linked fields")?;
    if &expected != change
        || before.rewrite(vec![Edit {
            range: expected.start..expected.end,
            value: expected.replacement,
        }])? != after.text
    {
        return Err("unrelated changes in linked fields".into());
    }
    Ok(())
}

pub(in crate::repair) fn confirm(
    ticket: &str,
    changes: &[Change],
    graph: &mut Evidence,
) -> Result<()> {
    let [change] = changes else {
        return Err("expected one unambiguous comparison or repeated field relationship in the supplied examples".into());
    };
    let answers: Vec<_> = ticket
        .lines()
        .map(str::trim)
        .filter(|s| s.starts_with("Require a positive integer "))
        .collect();
    let Some(Binding::Linked(link)) = change.binding.as_deref() else {
        if matches!(
            change.binding.as_deref(),
            Some(Binding::Record { .. } | Binding::RecordSteps(_) | Binding::Summary(_))
        ) && answers.is_empty()
        {
            return Ok(());
        }
        return Err("record matching cannot apply another kind of edit".into());
    };
    let detail = format!(
        "Require a positive integer {} per {}.",
        link.field, link.key
    );
    if answers == [detail.as_str()]
        && ticket.trim_end().lines().next_back().map(str::trim) == Some(detail.as_str())
    {
        return Ok(());
    }
    let fields = link
        .mapping
        .iter()
        .map(|(_, value)| value.as_str())
        .collect::<Vec<_>>()
        .join(", ");
    graph.record(
        "asks_record_rule",
        "CodeRecordQuestion",
        &[
            ("field", &link.field),
            ("key", &link.key),
            ("inputs", &fields),
            ("uses", &link.uses.len().to_string()),
            ("example", &link.example),
            ("line", &link.line.to_string()),
            ("detail", &detail),
            ("path", &change.path),
        ],
    )?;
    Err(format!("Should {} follow {} by {} in all {} records, accepting only positive integers? If so, answer with --detail \"{}\"",
        link.field,fields,link.key,link.uses.len(),detail))
}
