//! A reported exception or malformed token can constrain a change without
//! giving the editor the answer text. Every replacement element is a grammar
//! primitive or a complete binding already present in the affected module.
use super::{edits::replaceable, trace::Site, Change, Context, Reading, Result};
use crate::source::{children, enclosing, identifier, nodes, Source};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

pub(super) struct Signals<'a> {
    empty: Vec<&'static str>,
    joins: BTreeSet<&'a str>,
    absent: Option<&'a str>,
    metadata: bool,
    ticket: &'a str,
}

fn absent_symbols(text: &str) -> impl Iterator<Item = &str> {
    text.split("NameError: name '").skip(1).filter_map(|s| {
        let (symbol, _) = s.split_once("' is not defined")?;
        identifier(symbol).ok()
    })
}

impl<'a> Signals<'a> {
    pub(super) fn new(ticket: &'a str, observation: Option<&'a Reading>) -> Self {
        let lower = ticket.to_ascii_lowercase();
        let negated = [
            "do not ",
            "don't ",
            "shouldn't ",
            "must not ",
            "should not ",
            "never ",
            "avoid ",
            "not a missing ",
            "no missing ",
            "is not missing",
            "not missing",
            "not return ",
            "without adding ",
        ]
        .iter()
        .any(|phrase| lower.contains(phrase));
        let empty = ["min", "max"]
            .into_iter()
            .filter(|_| !negated)
            .filter(|name| {
                let description = format!("{name}() arg is an empty sequence");
                ticket.contains(&description)
                    && (ticket.contains("return None") || ticket.contains("default=None"))
                    || observation
                        .is_some_and(|r| r.diagnostics.values().any(|s| s.contains(&description)))
            })
            .collect();
        let mut joins = BTreeSet::new();
        if !negated
            && [
                "missing space",
                "space is missing",
                "space missing",
                "missing a space",
                "needs a space",
                "insert a space",
            ]
            .iter()
            .any(|cue| lower.contains(cue))
        {
            let words: BTreeSet<_> = ticket
                .split(|c: char| !c.is_ascii_alphabetic())
                .filter(|w| (2..=64).contains(&w.len()))
                .map(str::to_ascii_lowercase)
                .collect();
            for word in ticket
                .split(|c: char| !c.is_ascii_alphabetic())
                .filter(|w| (5..=64).contains(&w.len()))
            {
                for pos in 3..=word.len() - 2 {
                    if words.contains(&word[..pos].to_ascii_lowercase())
                        && words.contains(&word[pos..].to_ascii_lowercase())
                    {
                        joins.insert(&word[..pos]);
                    }
                }
            }
        }
        let names = absent_symbols(ticket)
            .chain(
                observation
                    .into_iter()
                    .flat_map(|r| r.diagnostics.values())
                    .flat_map(|s| absent_symbols(s)),
            )
            .collect::<BTreeSet<_>>();
        let absent = names.first().copied().filter(|name| {
            !negated
                && names.len() == 1
                && (observation.is_some()
                    || lower.contains("import")
                        && (lower.contains("generat") || ticket.contains(&format!("{name}."))))
        });
        Self {
            empty,
            joins,
            absent,
            metadata: !negated
                && (super::metadata::reported(ticket)
                    || observation.is_some_and(|o| {
                        o.diagnostics.values().any(|s| super::metadata::reported(s))
                    })),
            ticket,
        }
    }

    fn possible(&self, text: &str) -> bool {
        self.empty.iter().any(|name| text.contains(name))
            || self.metadata && text.contains("partial(") && text.contains("wraps")
            || self.joins.iter().any(|name| text.contains(name))
            || self
                .absent
                .is_some_and(|name| text.contains(name) && text.contains("import"))
    }

    pub(super) fn collect(
        &self,
        path: &str,
        src: &Source<'_>,
        sites: Option<&[Site]>,
        out: &mut Vec<Change>,
    ) {
        let active: BTreeMap<_, _> = sites
            .into_iter()
            .flatten()
            .map(|s| (s.line, s.priority))
            .collect();
        let mut offer = |n: Node<'_>, replacement: String, operation| {
            let line = n.start_position().row + 1;
            if out.len() >= 16384
                || sites.is_some() && !active.contains_key(&line)
                || n.end_position().row + 1 != line
                || replacement.len() > 512
                || !replaceable(n)
                || src.check_reachable(n).is_err()
                || src.get(n) == replacement
            {
                return;
            }
            out.push(Change {
                path: path.to_owned(),
                line,
                start: n.start_byte(),
                end: n.end_byte(),
                replacement,
                operation,
                priority: active.get(&line).map_or(0, |p| p + 150),
                binding: None,
            });
        };
        for &name in &self.empty {
            if !super::edits::builtin(src, name) {
                continue;
            }
            for call in nodes(src.root(), "call").filter(|&n| src.is(n, "function", name)) {
                if sites.is_none() && !self.ticket.contains(src.get(call)) {
                    continue;
                }
                let Some(args) = call.child_by_field_name("arguments") else {
                    continue;
                };
                let parts = children(args);
                let [input] = parts.as_slice() else {
                    continue;
                };
                if args.kind() != "argument_list"
                    || matches!(
                        input.kind(),
                        "keyword_argument" | "list_splat" | "dictionary_splat" | "comment"
                    )
                {
                    continue;
                }
                offer(
                    args,
                    format!("({}, default=None)", src.get(*input)),
                    "empty_aggregate_default",
                );
            }
        }
        if !self.joins.is_empty() {
            for cond in nodes(src.root(), "conditional_expression") {
                let terms = children(cond);
                let [token, _, fallback] = terms.as_slice() else {
                    continue;
                };
                if token.kind() != "string" || !matches!(src.get(*fallback), "''" | "\"\"") {
                    continue;
                }
                let literal = src.get(*token);
                if literal.len() < 5 || !literal.starts_with(['\'', '"']) {
                    continue;
                }
                let word = &literal[1..literal.len() - 1];
                if self.joins.contains(word) {
                    let quote = &literal[..1];
                    offer(*token, format!("{quote}{word} {quote}"), "separate_tokens");
                }
            }
        }
        if self.metadata && super::metadata::imports(src) {
            for call in nodes(src.root(), "call") {
                if let Some(replacement) = super::metadata::wrapper(src, call) {
                    offer(call, replacement, "preserve_callable_metadata");
                }
            }
        }
        if let Some(name) = self.absent {
            if let Some(statement) = import_for(src, name) {
                for record in nodes(src.root(), "tuple") {
                    if src.get(record).len() > 384 {
                        continue;
                    }
                    if let Some(slot) = import_slot(src, record, name) {
                        offer(slot, format!("['{statement}']"), "carry_import");
                    }
                }
            }
        }
    }
}

fn import_for<'a>(src: &Source<'a>, name: &str) -> Option<&'a str> {
    let mut declarations = children(src.root())
        .into_iter()
        .filter(|n| matches!(n.kind(), "import_statement" | "import_from_statement"))
        .filter(|&n| n.start_position().row == n.end_position().row)
        .filter(|&n| {
            nodes(n, "identifier")
                .any(|id| src.get(id) == name && crate::operations::binds_name(id))
        });
    let declaration = declarations.next()?;
    let stmt = src.get(declaration);
    if declarations.next().is_some()
        || stmt.contains([',', '\'', '"', '\\', '#', ';'])
        || stmt.starts_with("from .")
        || nodes(src.root(), "wildcard_import").next().is_some()
        || nodes(src.root(), "identifier").any(|id| {
            src.get(id) == name
                && !(declaration.start_byte() <= id.start_byte()
                    && id.end_byte() <= declaration.end_byte())
                && (id.start_byte() < declaration.start_byte()
                    || !id.parent().is_some_and(|p| p.kind() == "attribute"))
        })
    {
        return None;
    }
    Some(stmt)
}

/// Find a code-generation record whose string and live object refer to
/// the same dotted name. The consuming loop must treat its empty slot as
/// the imports of that record, rather than arbitrary metadata.
fn import_slot<'t>(src: &Source<'_>, record: Node<'t>, name: &str) -> Option<Node<'t>> {
    let parts = children(record);
    let [item, text, slot] = parts.as_slice() else {
        return None;
    };
    if item.kind() != "attribute"
        || !src.is(*item, "object", name)
        || text.kind() != "string"
        || src.get(*text).trim_matches(['\'', '"']) != src.get(*item)
        || src.get(*slot) != "[]"
    {
        return None;
    }
    let list = record.parent()?;
    let assignment = list.parent()?;
    if list.kind() != "list" || assignment.kind() != "assignment" {
        return None;
    }
    let table = assignment.child_by_field_name("left")?;
    if table.kind() != "identifier" {
        return None;
    }
    let block = enclosing(assignment, "block")?;
    let consumer = children(block).into_iter().find(|&n| {
        n.kind() == "for_statement"
            && n.start_byte() > assignment.end_byte()
            && src.is(n, "right", src.get(table))
    })?;
    let values = children(consumer.child_by_field_name("left")?);
    if nodes(block, "identifier").any(|n| {
        n.start_byte() >= assignment.end_byte()
            && n.start_byte() < consumer.start_byte()
            && src.get(n) == src.get(table)
    }) || values.len() != parts.len()
        || values.iter().any(|v| v.kind() != "identifier")
        || !src.get(*values.last()?).split('_').any(|w| w == "imports")
    {
        return None;
    }
    let output = src.get(values[1]);
    let imports = src.get(values[2]);
    let body = consumer.child_by_field_name("body")?;
    if output == imports
        || nodes(body, "identifier")
            .any(|id| [output, imports].contains(&src.get(id)) && crate::operations::binds_name(id))
        || !nodes(body, "return_statement").any(|ret| {
            enclosing(ret, "function_definition") == enclosing(record, "function_definition")
                && [output, imports].iter().all(|&name| {
                    nodes(ret, "identifier").any(|n| {
                        src.get(n) == name
                            && !n.parent().is_some_and(|p| {
                                p.kind() == "attribute"
                                    && p.child_by_field_name("attribute") == Some(n)
                            })
                    })
                })
        })
    {
        return None;
    }
    Some(*slot)
}

pub(super) fn direct(ctx: &Context<'_>, paths: &[&str]) -> Result<Vec<Change>> {
    let cues = Signals::new(ctx.ticket, None);
    if cues.empty.is_empty() && cues.joins.is_empty() && cues.absent.is_none() && !cues.metadata {
        return Ok(vec![]);
    }
    let mut changes = vec![];
    let mut scanned = 0;
    for &path in paths {
        let text = ctx.files[path];
        if !cues.possible(text) {
            continue;
        }
        if !cues.empty.iter().any(|&w| {
            text.lines()
                .any(|l| l.contains(w) && !l.trim().is_empty() && ctx.ticket.contains(l.trim()))
        }) && !cues.joins.iter().any(|n| text.contains(*n))
            && !(cues.metadata && text.contains("partial(") && text.contains("wraps"))
            && !cues.absent.is_some_and(|w| {
                text.contains(&format!("{w}.")) && text.contains("imports") && text.contains("[]")
            })
        {
            continue;
        }
        scanned += 1;
        if scanned > 96 {
            return Err("narrow the source of the reported symptom".into());
        }
        if let Ok(src) = Source::snapshot(path, text) {
            cues.collect(path, &src, None, &mut changes);
        }
        if changes.len() > 1 {
            break;
        }
    }
    Ok(changes)
}
