//! Use the identity of a key across a save and write, a reported attribute,
//! or the explicit and expanded arguments of a call. The replacement is
//! computed only from source bindings. A diagnostic can select a binding.
use super::{edits, offer, Change, Rewrite, Site};
use crate::{
    repair::Reading,
    source::{children, enclosing, identifier, nodes, Edit, Source},
};
use std::collections::BTreeMap;
use tree_sitter::Node;

struct Match<'a> {
    edit: Rewrite,
    evidence: Evidence<'a>,
}

enum Evidence<'a> {
    Write(usize),
    Missing(&'a str),
    Duplicate(&'a str, &'a str),
}

fn simple(src: &Source<'_>, n: Node<'_>) -> bool {
    n.kind() == "identifier" && identifier(src.get(n)).is_ok()
}

fn direct(src: &Source<'_>, n: Node<'_>) -> bool {
    simple(src, n)
        || (n.kind() == "attribute"
            && n.child_by_field_name("object")
                .is_some_and(|v| simple(src, v)))
}

fn index(n: Node<'_>) -> Option<(Node<'_>, Node<'_>)> {
    (n.kind() == "subscript" && n.named_child_count() == 2).then_some((
        n.child_by_field_name("value")?,
        n.child_by_field_name("subscript")?,
    ))
}

/// A[k] = B.get(v) followed by B[k] = v for a single (k, v)
/// binding. Only the index of the saved value can change.
fn save<'a>(src: &Source<'a>, a: Node<'_>) -> Option<Match<'a>> {
    let (saved, key) = index(a.child_by_field_name("left")?)?;
    let rhs = a.child_by_field_name("right")?;
    let (table, value) = if rhs.kind() == "call" {
        let attr = rhs.child_by_field_name("function")?;
        if attr.kind() != "attribute" || !src.is(attr, "attribute", "get") {
            return None;
        }
        let args = children(rhs.child_by_field_name("arguments")?);
        let [arg] = args.as_slice() else { return None };
        (attr.child_by_field_name("object")?, *arg)
    } else {
        index(rhs)?
    };
    let each = enclosing(a, "for_statement")?;
    let body = each.child_by_field_name("body")?;
    let pattern = each.child_by_field_name("left")?;
    let pair = children(pattern);
    let [first, second] = pair.as_slice() else {
        return None;
    };
    if !matches!(pattern.kind(), "pattern_list" | "tuple_pattern")
        || ![saved, table].iter().all(|&v| direct(src, v))
        || ![key, value, *first, *second]
            .iter()
            .all(|&v| simple(src, v))
        || src.get(saved) == src.get(table)
        || src.get(key) == src.get(value)
        || src.get(key) != src.get(*first)
        || src.get(value) != src.get(*second)
        || a.parent()?.parent()? != body
        || body.end_byte() - body.start_byte() > 8192
    {
        return None;
    }
    // Do not infer identity through a rebinding or a nested scope.
    let mut written = None;
    for assign in nodes(body, "assignment").filter(|&n| n != a) {
        let (dest, slot) = index(assign.child_by_field_name("left")?)?;
        if written.is_some()
            || assign.start_byte() <= a.end_byte()
            || src.get(dest) != src.get(table)
            || src.get(slot) != src.get(key)
            || !src.is(assign, "right", src.get(value))
        {
            return None;
        }
        written = Some(assign.start_position().row + 1);
    }
    if [
        "function_definition",
        "class_definition",
        "for_statement",
        "with_item",
        "named_expression",
        "augmented_assignment",
        "as_pattern",
        "match_statement",
    ]
    .into_iter()
    .any(|kind| nodes(body, kind).next().is_some())
    {
        return None;
    }
    Some(Match {
        edit: Rewrite {
            supports: vec![],
            rule: "save_before_write",
            value: format!("{}[{}]", src.get(table), src.get(key)),
            line: value.start_position().row + 1,
            edits: vec![Edit {
                range: value.byte_range(),
                value: src.get(key).to_owned(),
            }],
        },
        evidence: Evidence::Write(written?),
    })
}

fn label<'a>(src: &Source<'a>, pair: Node<'_>, name: &str) -> Option<&'a str> {
    let key = pair.child_by_field_name("key")?;
    let text = src.get(key);
    (key.kind() == "string" && (text == format!("'{name}'") || text == format!("\"{name}\"")))
        .then_some(text)
}

/// A return record contains a missing attribute named like its field and
/// exactly one earlier, already evaluated local value available as a fallback.
/// Demand a traceback at this read and test the inferred fallback.
fn fallback<'a>(src: &Source<'a>, attr: Node<'_>) -> Option<Match<'a>> {
    let field = src.get(attr.child_by_field_name("attribute")?);
    let receiver = attr.child_by_field_name("object")?;
    if !simple(src, receiver) || field.starts_with('_') {
        return None;
    }
    let member = attr.parent()?;
    let key = label(src, member, field)?;
    let record = member.parent()?;
    if record.kind() != "dictionary"
        || record.parent()?.kind() != "return_statement"
        || member.child_by_field_name("value")? != attr
    {
        return None;
    }
    let mut donor = None;
    for pair in children(record) {
        if pair.kind() != "pair" {
            return None;
        }
        if pair == member {
            continue;
        }
        let value = pair.child_by_field_name("value")?;
        if pair.start_byte() > member.start_byte()
            || donor.is_some()
            || !simple(src, value)
            || src.get(value) == src.get(receiver)
            || src.get(value) == field
        {
            return None;
        }
        label(src, pair, src.get(value))?;
        donor = Some(src.get(value));
    }
    let donor = donor?;
    if !edits::builtin_at(src, "getattr", attr) {
        return None;
    }
    Some(Match {
        edit: Rewrite {
            supports: vec![],
            rule: "missing_record_attribute",
            value: format!("{donor} if {field} is missing"),
            line: attr.start_position().row + 1,
            edits: vec![Edit {
                range: attr.byte_range(),
                value: format!("getattr({}, {key}, {donor})", src.get(receiver)),
            }],
        },
        evidence: Evidence::Missing(field),
    })
}

/// The expansion belongs to the current function. With no other use of
/// its fresh **kwargs, consuming one option here cannot mutate the caller's
/// mapping or deprive another call of it. Keep the default lazy.
fn duplicate<'a>(src: &Source<'a>, keyword: Node<'_>) -> Option<Match<'a>> {
    let name = identifier(src.get(keyword.child_by_field_name("name")?)).ok()?;
    let value = keyword.child_by_field_name("value")?;
    let args = keyword.parent()?;
    let call = args.parent()?;
    let f = call.child_by_field_name("function")?;
    let callee = src.get(f.child_by_field_name("attribute").unwrap_or(f));
    let entries = children(args);
    let spread = *entries.last()?;
    let local = spread.named_child(0)?;
    let owner = enclosing(call, "function_definition")?;
    let body = owner.child_by_field_name("body")?;
    if body.start_byte() > call.start_byte() || src.get(body).len() > 32768 {
        return None;
    }
    let params = owner.child_by_field_name("parameters")?;
    let parameter = params.named_child(params.named_child_count().checked_sub(1)?)?;
    if args.kind() != "argument_list"
        || call.kind() != "call"
        || !direct(src, f)
        || !simple(src, local)
        || spread.kind() != "dictionary_splat"
        || parameter.kind() != "dictionary_splat_pattern"
        || src.get(parameter.named_child(0)?) != src.get(local)
        || entries
            .iter()
            .filter(|n| n.kind() == "dictionary_splat")
            .count()
            != 1
        || src.get(value).contains(['\n', '\r'])
        || src.get(value).len() > 256
        || src.get(local) == name
        || name.starts_with("__")
        || nodes(value, "named_expression").next().is_some()
        || nodes(body, "identifier")
            .filter(|&n| src.get(n) == src.get(local))
            .count()
            != 1
    {
        return None;
    }
    if std::iter::successors(call.parent(), |n| n.parent())
        .take_while(|&n| n != owner)
        .any(|n| {
            matches!(
                n.kind(),
                "for_statement"
                    | "while_statement"
                    | "lambda"
                    | "generator_expression"
                    | "list_comprehension"
                    | "set_comprehension"
                    | "dictionary_comprehension"
                    | "class_definition"
            )
        })
    {
        return None;
    }
    let options = src.get(local);
    Some(Match {
        edit: Rewrite {
            supports: vec![],
            rule: "consume_forwarded_option",
            value: format!("{options}[{name}]"),
            line: keyword.start_position().row + 1,
            edits: vec![Edit {
                range: value.byte_range(),
                value: format!(
                    "{options}.pop('{name}') if '{name}' in {options} else {}",
                    src.get(value)
                ),
            }],
        },
        evidence: Evidence::Duplicate(callee, name),
    })
}

fn infer<'a>(src: &Source<'a>, n: Node<'_>) -> Option<Match<'a>> {
    match n.kind() {
        "assignment" => save(src, n),
        "attribute" => fallback(src, n),
        "keyword_argument" => duplicate(src, n),
        _ => None,
    }
}

pub(super) fn derive(src: &Source<'_>, n: Node<'_>) -> Option<Rewrite> {
    Some(infer(src, n)?.edit)
}

pub(super) fn enumerate(
    path: &str,
    src: &Source<'_>,
    sites: &[Site],
    reading: &Reading,
    out: &mut Vec<Change>,
) {
    let active = sites
        .iter()
        .map(|s| (s.line, s.priority))
        .collect::<BTreeMap<_, _>>();
    for kind in ["assignment", "keyword_argument", "attribute"] {
        for n in nodes(src.root(), kind)
            .filter(|n| active.contains_key(&(n.start_position().row + 1)))
            .take(256)
        {
            if out.len() >= 16384 {
                return;
            }
            let Some(m) = infer(src, n) else { continue };
            let line = m.edit.line;
            let Some(priority) = active.get(&line) else {
                continue;
            };
            let observed = reading
                .traces
                .iter()
                .filter(|t| t.path == path && t.lines.contains(&line))
                .any(|t| {
                    let Some(msg) = reading.diagnostics.get(&t.check) else {
                        return false;
                    };
                    match m.evidence {
                        Evidence::Write(write) => {
                            t.lines.contains(&write)
                                && (msg.starts_with("AssertionError:")
                                    || msg.starts_with("KeyError:"))
                        }
                        Evidence::Missing(name) => {
                            t.frames.last() == Some(&line)
                                && msg.starts_with("AttributeError:")
                                && msg.ends_with(&format!(" has no attribute '{name}'"))
                        }
                        Evidence::Duplicate(callee, name) => {
                            let collision = format!(
                                "{callee}() got multiple values for keyword argument '{name}'"
                            );
                            (msg.starts_with("TypeError: ")
                                || msg.starts_with("AssertionError:") && msg.contains("TypeError("))
                                && msg
                                    .match_indices(&collision)
                                    .any(|(i, _)| msg[..i].ends_with([' ', '.', '\'', '"']))
                        }
                    }
                });
            if observed {
                if let Some(change) = offer(src, n, m.edit, path, priority + 125) {
                    out.push(change);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn proposed(code: &str, kind: &str) -> Vec<String> {
        let src = Source::parse("api.py", code).unwrap();
        nodes(src.root(), kind)
            .filter_map(|n| derive(&src, n))
            .map(|rule| src.rewrite(rule.edits).unwrap())
            .collect()
    }

    #[test]
    fn a_pair_must_be_bound_and_actually_written() {
        let source = "def swap(log, state, edits):\n    for k, v in edits:\n        log[k] = state[v]\n        state[k] = v\n";
        assert_eq!(
            proposed(source, "assignment"),
            [source.replace("state[v]", "state[k]")]
        );
        for other in [
            "other[k] = v",
            "state[v] = k",
            "state[k] = k",
            "pass",
            "k = v\n        state[k] = v",
        ] {
            assert!(proposed(&source.replace("state[k] = v", other), "assignment").is_empty());
        }
    }

    #[test]
    fn no_implicit_donor_when_ambiguous_or_effectful() {
        let source = "def show(a, b, obj):\n    return {'a': a, 'b': obj.b}\n";
        assert_eq!(
            proposed(source, "attribute"),
            [source.replace("obj.b", "getattr(obj, 'b', a)")]
        );
        for change in ["'a': read()", "'key': a", "'a': a, 'c': c"] {
            assert!(proposed(&source.replace("'a': a", change), "attribute").is_empty());
        }
        assert!(proposed(&source.replace("a, b,", "a, getattr,"), "attribute").is_empty());
    }

    #[test]
    fn consume_only_a_fresh_single_use_keyword_mapping() {
        let source = "def run(**opts):\n    return format_data(limit=default(), **opts)\n";
        let call = "format_data(limit=default(), **opts)";
        assert_eq!(proposed(source, "keyword_argument").len(), 1);
        for alt in [
            source.replace("**opts):", "opts):"),
            source.replace("return", "print(opts)\n    return"),
            source.replace("default()", "opts['cap']"),
            source.replace("**opts)\n", "**helpers, **opts)\n"),
            source.replace(call, &format!("[{call} for i in xs]")),
            source.replace(call, &format!("lambda: {call}")),
            source.replace("return", "while again():\n        return"),
        ] {
            assert!(proposed(&alt, "keyword_argument").is_empty(), "{alt}");
        }
    }
}
