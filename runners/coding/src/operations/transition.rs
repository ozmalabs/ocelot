//! Add a guarded, repeatable state change by reusing the class's own
//! reader, version comparison and writer. Every writer argument needs a
//! source. No part of the scenario is parsed as a Python expression.
use super::{
    blocks::python_label,
    fields::key,
    regression::public,
    tail::{assignment, declares, lookup, method, owner, parameters, supported, unchanged},
};
use crate::{evidence::Evidence, sha, source::*};
use serde::Deserialize;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Transition {
    from: String,
    #[serde(default)]
    keep: Vec<String>,
    #[serde(default)]
    clear: Vec<String>,
    #[serde(default)]
    empty: BTreeMap<String, String>,
    error: String,
    doc: Option<String>,
}

fn scenario(raw: &str) -> Result<Transition> {
    if raw.len() > 4096 {
        return Err("transition scenario exceeds 4 KiB".into());
    }
    serde_json::from_str(raw).map_err(|err| format!("invalid transition: {err}"))
}

pub(super) fn entry(raw: &str) -> Result<String> {
    Ok(scenario(raw)?.from)
}

pub(super) fn text(value: &str) -> Result<&str> {
    if !(1..=256).contains(&value.len())
        || value.trim() != value
        || !value.bytes().all(|b| b.is_ascii_graphic() || b == b' ')
        || value.contains(['\'', '"', '\\'])
    {
        return Err("expected a short plain message without quotes or escapes".into());
    }
    Ok(value)
}

struct Read<'s> {
    first: &'s str,
    prior: &'s str,
    lookup: &'s str,
    version: &'s str,
    expected: &'s str,
    quote: char,
}

/// Bind the read and version check to three consecutive statements. The
/// original method may omit its version. The new transition requires it.
fn read<'s>(
    s: &Source<'s>,
    g: &mut Evidence,
    c: Node<'_>,
    entry: Node<'_>,
    body: &[Node<'_>],
) -> Result<Read<'s>> {
    let [first, head, guard, ..] = body else {
        return Err("expected a state read and version check".into());
    };
    let (name, call) = assignment(*first).ok_or("expected a local state read")?;
    let prior = public(s.get(name))?;
    let member = field(call, "function")?;
    if member.kind() != "attribute"
        || !s.is(member, "object", "self")
        || !s.is(call, "arguments", "()")
    {
        return Err("read state with an unqualified method on self".into());
    }
    let reader = method(s, g, c, s.get(field(member, "attribute")?))?;
    if reader == entry
        || children(field(reader, "parameters")?)
            .iter()
            .skip(1)
            .any(|n| !matches!(n.kind(), "default_parameter" | "typed_default_parameter"))
    {
        return Err("the state reader needs extra arguments".into());
    }
    let (local, base) = lookup(s, *head)?;
    let subscript = field(assignment(*head).ok_or("missing read")?.1, "right")?;
    let quoted = s.get(field(subscript, "subscript")?);
    let version = &quoted[1..quoted.len() - 1];
    let quote = quoted.chars().next().ok_or("missing version key")?;
    let params = children(field(entry, "parameters")?);
    let [.., star, last] = params.as_slice() else {
        return Err("expected a keyword-only version".into());
    };
    let expected = public(s.get(field(*last, "name")?))?;
    let block = field(*guard, "consequence")?;
    let raise = block.named_child(0).ok_or("missing stale version error")?;
    if prior != base
        || local == prior
        || [prior, local, expected]
            .iter()
            .any(|&id| matches!(id, "self" | "ValueError"))
        || !unchanged(s, &body[2..body.len() - 1], &[prior, local])
        || expected == prior
        || expected == local
        || star.kind() != "keyword_separator"
        || !s.is(*last, "value", "None")
        || !s.is(
            *guard,
            "condition",
            &format!("{expected} is not None and {local} != {expected}"),
        )
        || guard.child_by_field_name("alternative").is_some()
        || block.named_child_count() != 1
        || raise.kind() != "raise_statement"
        || raise
            .named_child(0)
            .is_none_or(|v| !s.is(v, "function", "ValueError"))
    {
        return Err("expected a checked optional version before the write".into());
    }
    g.one(
        "prior state version",
        nodes(reader, "pair").filter(|&n| {
            key(s, n) == Ok(version)
                && n.parent()
                    .and_then(|p| p.parent())
                    .is_some_and(|p| p.kind() == "return_statement")
                && enclosing(n, "function_definition") == Some(reader)
        }),
    )?;
    Ok(Read {
        first: s.get(*first),
        prior,
        lookup: s.get(subscript),
        version,
        expected,
        quote,
    })
}

struct Writer<'s, 'n> {
    name: &'s str,
    method: Node<'n>,
    state: &'s str,
    params: Vec<&'s str>,
    stored: Node<'n>,
}

fn writer<'s, 'n>(
    s: &Source<'s>,
    g: &mut Evidence,
    c: Node<'n>,
    entry: Node<'n>,
    body: &[Node<'n>],
    read: &Read<'s>,
) -> Result<Writer<'s, 'n>> {
    let ret = body.last().ok_or("missing return")?;
    let call = ret.named_child(0).ok_or("missing writer call")?;
    let attr = field(call, "function")?;
    if ret.kind() != "return_statement"
        || attr.kind() != "attribute"
        || !s.is(attr, "object", "self")
    {
        return Err("return an instance writer call".into());
    }
    let name = s.get(field(attr, "attribute")?);
    let worker = method(s, g, c, name)?;
    supported(s, worker)?;
    let args = children(field(call, "arguments")?);
    let params = parameters(s, worker)?;
    let initial = s.get(*args.last().ok_or("missing initial label")?);
    let state = public(params.last().ok_or("missing state")?)?;
    if entry.next_named_sibling() != Some(worker)
        || !name.starts_with('_')
        || name.starts_with("__")
        || !(3..=18).contains(&args.len())
        || params.len() != args.len() + 1
        || !children(field(worker, "parameters")?)
            .iter()
            .all(|n| n.kind() == "identifier")
        || params[1] != read.prior
        || state == read.expected
        || state == "ValueError"
        || params.contains(&read.version)
        || !args[..args.len() - 1]
            .iter()
            .zip(&params[1..])
            .all(|(&arg, &p)| arg.kind() == "identifier" && s.get(arg) == p)
        || initial
            .strip_prefix(read.quote)
            .and_then(|v| v.strip_suffix(read.quote))
            .is_none_or(|v| identifier(v).is_err())
    {
        return Err("expected a direct call to a shared writer with a final state label".into());
    }
    let target = field(worker, "body")?;
    if target
        .named_child(0)
        .is_none_or(|s0| s.get(s0) != s.get(body[1]))
        || nodes(target, "identifier").any(|n| declares(n) && params.contains(&s.get(n)))
    {
        return Err("writer must preserve the original version read and inputs".into());
    }
    // All state arguments must appear under their own keys in the record
    // that is actually returned alongside the new version.
    let stored = g.one(
        "returned state fields",
        nodes(worker, "dictionary").filter(|&n| {
            enclosing(n, "function_definition") == Some(worker)
                && params[2..].iter().all(|&p| {
                    children(n)
                        .iter()
                        .any(|&e| key(s, e) == Ok(p) && s.is(e, "value", p))
                })
        }),
    )?;
    let mut seen = BTreeSet::new();
    for item in children(stored) {
        if !seen.insert(key(s, item)?) {
            return Err("duplicate record key".into());
        }
    }
    let returns = g.one(
        "written state return",
        nodes(worker, "return_statement")
            .filter(|&n| enclosing(n, "function_definition") == Some(worker)),
    )?;
    let block = returns.parent().ok_or("expected a writer body")?;
    let (record_id, _) = children(block)
        .into_iter()
        .filter_map(assignment)
        .find(|(_, value)| *value == stored)
        .ok_or("assign the returned record directly in the return block")?;
    let record = identifier(s.get(record_id))?;
    let version = g.one(
        "new version assignment",
        children(block)
            .into_iter()
            .filter(|&stmt| assignment(stmt).is_some_and(|(id, _)| s.get(id) == read.version)),
    )?;
    if record == read.version
        || seen.contains(read.version)
        || stored.end_byte() >= version.start_byte()
        || version.end_byte() >= returns.start_byte()
        || nodes(target, "identifier").any(|n| {
            if python_label(n) {
                return false;
            }
            if s.get(n) == read.version {
                return n.start_byte() != version.start_byte()
                    && (declares(n) || n.start_byte() < version.end_byte());
            }
            s.get(n) == record
                && n != record_id
                && (declares(n)
                    || n.start_byte() < stored.end_byte()
                    || n.parent()
                        .is_some_and(|p| matches!(p.kind(), "subscript" | "attribute")))
        })
    {
        return Err("assign the record and a distinct version once in order".into());
    }
    let expected = format!(
        "{{**{record}, {q}{version}{q}: {version}}}",
        q = read.quote,
        version = read.version
    );
    if returns.named_child(0).is_none_or(|v| s.get(v) != expected) {
        return Err("the result must expose the same state and a new version".into());
    }
    Ok(Writer {
        name,
        method: worker,
        state,
        params,
        stored,
    })
}

fn arguments(
    s: &Source<'_>,
    rule: &Transition,
    read: &Read<'_>,
    worker: &Writer<'_, '_>,
) -> Result<String> {
    let mut assigned = BTreeMap::new();
    let q = read.quote;
    let mut give = |k: &str, v: String| -> Result<()> {
        public(k)?;
        if assigned.insert(k.to_owned(), v).is_some() {
            return Err(format!("multiple dispositions for {k}"));
        }
        Ok(())
    };
    for k in &rule.keep {
        give(k, format!("{}[{q}{k}{q}]", read.prior))?;
    }
    for k in &rule.clear {
        // None can guard a choice or be stored as-is. Do not turn
        // arbitrary attribute, call or numeric uses into a None access.
        if uses(s, worker, k).any(|n| {
            n.parent()
                .is_none_or(|p| p.kind() != "conditional_expression" || p.named_child(1) != Some(n))
        }) {
            return Err(format!("cannot clear a required input {k}"));
        }
        give(k, "None".into())?;
    }
    for (k, field) in &rule.empty {
        public(field)?;
        let lookup = format!("{k}[{q}{field}{q}]");
        let mut reads = uses(s, worker, k).peekable();
        if reads.peek().is_none()
            || !reads.all(|id| {
                id.parent().is_some_and(|n| {
                    n.kind() == "subscript"
                        && s.get(n) == lookup
                        && enclosing(n, "function_definition") == Some(worker.method)
                        && accepts_empty(s, n)
                })
            })
        {
            return Err(format!("expected an existing collection read of {lookup}"));
        }
        give(k, format!("{{{q}{field}{q}: []}}"))?;
    }
    let mut args = vec![read.prior.to_owned()];
    for &param in &worker.params[2..worker.params.len() - 1] {
        args.push(
            assigned
                .remove(param)
                .ok_or_else(|| format!("specify how to set {param}"))?,
        );
    }
    if !assigned.is_empty() {
        return Err("unexpected transition input".into());
    }
    args.push(worker.state.to_owned());
    Ok(args.join(", "))
}

fn accepts_empty(s: &Source<'_>, collection: Node<'_>) -> bool {
    collection.parent().is_some_and(|p| match p.kind() {
        "for_statement" | "for_in_clause" => p.child_by_field_name("right") == Some(collection),
        "argument_list" => {
            p.named_child_count() == 1
                && p.parent().is_some_and(|call| s.is(call, "function", "len"))
        }
        _ => false,
    })
}

// Find uses outside the single, checked, same-name field in the record.
fn uses<'n, 'a>(
    s: &'a Source<'_>,
    worker: &'a Writer<'_, 'n>,
    name: &'a str,
) -> impl Iterator<Item = Node<'n>> + 'a
where
    'n: 'a,
{
    nodes(worker.method, "identifier").filter(move |&id| {
        s.get(id) == name
            && !python_label(id)
            && !id.parent().is_some_and(|p| {
                p.kind() == "parameters"
                    || (p.kind() == "pair"
                        && p.parent() == Some(worker.stored)
                        && key(s, p) == Ok(name)
                        && p.child_by_field_name("value") == Some(id))
            })
    })
}

pub(super) fn add(
    s: &Source<'_>,
    g: &mut Evidence,
    class: &str,
    name: &str,
    raw: &str,
) -> Result<Vec<Edit>> {
    let rule = scenario(raw)?;
    public(name)?;
    let c = owner(s, g, class)?;
    let entry = method(s, g, c, &rule.from)?;
    supported(s, entry)?;
    let body = children(field(entry, "body")?);
    let read = read(s, g, c, entry, &body)?;
    let writer = writer(s, g, c, entry, &body, &read)?;
    let args = arguments(s, &rule, &read, &writer)?;
    let outer = s.indent(entry)?;
    let inner = s.indent(body[0])?;
    let deeper = s.indent(field(body[2], "consequence")?)?;
    if !inner.starts_with(outer)
        || !deeper.starts_with(inner)
        || outer.len() >= inner.len()
        || inner.len() >= deeper.len()
    {
        return Err("expected an indented version guard".into());
    }
    let state = writer.state;
    let expected = read.expected;
    let prior = read.prior;
    let q = read.quote;
    let mut contents = format!("def {name}(self, {state}, *, {expected}):\n");
    if let Some(doc) = &rule.doc {
        contents.push_str(&format!("{inner}\"\"\"{}\"\"\"\n", text(doc)?));
    }
    contents.push_str(&format!(
        "{inner}{}\n{inner}if not {prior} or {} != {expected} or not {state}:\n\
        {deeper}raise ValueError({q}{}{q})\n\
        {inner}if {prior}.get({q}{state}{q}) == {state}:\n\
        {deeper}return {prior}\n\
        {inner}return self.{}({args})",
        read.first,
        read.lookup,
        text(&rule.error)?,
        writer.name
    ));
    g.operands(&sha(&contents), None)?;
    g.observe(
        "CodeStateTransition",
        &[
            ("class", class),
            ("method", name),
            ("writer", writer.name),
            ("version", read.version),
            ("expected", expected),
            ("state", state),
            ("arguments", &args),
        ],
    )?;
    if nodes(c, "identifier").any(|id| s.get(id) == name) {
        let existing = method(s, g, c, name)?;
        if existing.next_named_sibling() != Some(entry) || s.get(existing) != contents {
            return Err(format!("conflicting method {name}"));
        }
        return Ok(vec![]);
    }
    Ok(vec![Edit::insert(
        entry.start_byte(),
        format!("{contents}\n\n{outer}"),
    )])
}
