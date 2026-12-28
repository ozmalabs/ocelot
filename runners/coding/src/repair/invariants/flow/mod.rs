//! Recover a control decision from the uses of a value. A changed
//! statement must have run in the matching failing check. Supporting
//! examples are syntax facts, not a claim that the example executed.
use super::*;
use crate::operations::python_declaration;
use crate::repair::Reading;

pub(super) mod affix;
mod generator;
mod index;
mod paired;
mod projection;
mod state;

fn line(n: Node<'_>) -> usize {
    n.start_position().row + 1
}

fn unique<'a>(mut items: impl Iterator<Item = Node<'a>>) -> Option<Node<'a>> {
    let value = items.next()?;
    items.next().is_none().then_some(value)
}

fn suite(block: Node<'_>) -> Vec<Node<'_>> {
    children(block)
        .into_iter()
        .filter(|v| v.kind() != "comment")
        .collect()
}

fn simple(s: &Source<'_>, n: Node<'_>) -> Option<()> {
    s.line(n).ok()?;
    (!s.get(n).contains(['\r', '\n', '#', ';']) && s.get(n).len() <= 512).then_some(())
}

fn unit<'s>(s: &Source<'s>, parent: Node<'_>) -> Option<&'s str> {
    // Use the existing indentation convention. Refuse inline suites.
    let block = parent.parent()?;
    let head = block.parent()?;
    let prefix = s.indent(parent).ok()?.strip_prefix(s.indent(head).ok()?)?;
    (prefix == "\t" || (1..=8).contains(&prefix.len()) && prefix.bytes().all(|b| b == b' '))
        .then_some(prefix)
}

fn plain_scope(s: &Source<'_>, f: Node<'_>) -> bool {
    f.end_byte() - f.start_byte() <= 16384
        && s.get(f).starts_with("def ")
        && [
            "function_definition",
            "class_definition",
            "lambda",
            "nonlocal_statement",
            "global_statement",
            "delete_statement",
            "named_expression",
            "match_statement",
        ]
        .iter()
        .all(|k| nodes(f, k).all(|n| n == f))
        && !nodes(f, "call").any(|n| {
            n.child_by_field_name("function")
                .is_some_and(|v| matches!(s.get(v), "exec" | "eval" | "locals" | "vars" | "dir"))
        })
}

fn stable(s: &Source<'_>, scope: Node<'_>, name: &str) -> bool {
    !nodes(scope, "identifier").any(|id| s.get(id) == name && python_declaration(id))
}

fn argument<'n>(s: &Source<'_>, f: Node<'n>, name: &str) -> Option<Node<'n>> {
    let params = f.child_by_field_name("parameters")?;
    unique(children(params).into_iter().filter_map(|p| {
        let id = match p.kind() {
            "identifier" => p,
            "list_splat_pattern" | "typed_parameter" => p.named_child(0)?,
            "default_parameter" | "typed_default_parameter" => p.child_by_field_name("name")?,
            _ => return None,
        };
        (id.kind() == "identifier" && s.get(id) == name).then_some(id)
    }))
}

pub(super) fn derive(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    if stmt.kind() == "raise_statement" {
        return projection::message(s, stmt).or_else(|| index::insertion(s, stmt));
    }
    if stmt.kind() == "if_statement" {
        return paired::lengths(s, stmt).or_else(|| index::branch(s, stmt));
    }
    if stmt.kind() != "expression_statement" || stmt.named_child_count() != 1 {
        return None;
    }
    let expr = stmt.named_child(0)?;
    match expr.kind() {
        "yield" => generator::remainder(s, stmt).or_else(|| projection::unwrapped(s, stmt)),
        "assignment" => {
            let (_, value) = plain_assignment(stmt)?;
            if value.kind() != "call" {
                return None;
            }
            generator::advance(s, stmt)
                .or_else(|| generator::consume(s, stmt))
                .or_else(|| state::position(s, stmt))
                .or_else(|| projection::flatten(s, stmt))
        }
        _ => None,
    }
}

fn supported(rule: &Rewrite, path: &str, reading: &Reading, words: &Vocabulary) -> bool {
    reading
        .traces
        .iter()
        .filter(|t| t.path == path && t.lines.contains(&rule.line))
        .any(|t| {
            let Some(msg) = reading.diagnostics.get(&t.check) else {
                return false;
            };
            let seen = |role| {
                rule.supports
                    .iter()
                    .any(|&(r, n)| r == role && t.lines.contains(&n))
            };
            let assertion = msg.starts_with("AssertionError:");
            match rule.rule {
                "extend_affix_case" | "preserve_affix" => assertion && seen("checked affix"),
                "insert_at_beginning" => {
                    msg.starts_with("IndexError:")
                        && t.frames.last() == Some(&rule.line)
                        && seen("negative offset")
                        && seen("coordinate lookup")
                        && ["negative", "beginning", "start", "clamp"]
                            .iter()
                            .any(|term| words.mentions(term))
                }
                "normalize_negative_subscript" => {
                    (assertion || msg.starts_with("IndexError:"))
                        && words.mentions("negative")
                        && (seen("upper bound") || seen("indexed result"))
                }
                "compare_original_coordinate" => {
                    assertion && seen("remove width") && seen("original index")
                }
                "slice_visible_elements" => {
                    assertion
                        && seen("second bound")
                        && seen("slice of live view")
                        && ["slice", "slicing", "bounds", "indices"]
                            .iter()
                            .any(|word| words.mentions(word))
                }
                "describe_accepted_interval" => {
                    assertion
                        && msg.contains(&rule.value)
                        && ["message", "wording", "inclusive", "exclusive"]
                            .iter()
                            .any(|word| words.mentions(word))
                }
                "flatten_one_level" => {
                    seen("iterate result")
                        && (assertion
                            || msg.starts_with("TypeError:") && msg.contains("unhashable"))
                        && ["flatten", "flattening", "multiple", "iterables"]
                            .iter()
                            .any(|word| words.mentions(word))
                }
                "materialize_unsplit_input" => {
                    assertion
                        && seen("zero bound")
                        && (msg.contains("[[[")
                            || msg.contains("Lists differ:")
                            || words.mentions("nested"))
                }
                "compare_materialized_lengths" => {
                    t.frames.last() == Some(&rule.line)
                        && msg.starts_with("TypeError: object of type ")
                        && msg.ends_with("has no len()")
                }
                "finish_on_exhaustion" => {
                    msg == "RuntimeError: generator raised StopIteration"
                        && seen("yield before advance")
                }
                "omit_empty_remainder" => {
                    assertion
                        && seen("earlier output")
                        && (msg
                            .split_once("First extra element ")
                            .is_some_and(|(_, tail)| {
                                tail.lines().nth(1).is_some_and(|v| v.trim() == "[]")
                            })
                            || (words.mentions("empty")
                                && (words.mentions("extra") || words.mentions("omit"))))
                }
                "release_before_suspension" => {
                    assertion
                        && seen("conditional yield")
                        && ["lifecycle", "memory", "lifetime", "retained", "retention"]
                            .iter()
                            .any(|w| words.mentions(w))
                }
                "reuse_stored_position" => {
                    assertion && seen("store argument") && seen("apply adjustment")
                }
                _ => false,
            }
        })
}

pub(super) fn enumerate(
    path: &str,
    s: &Source<'_>,
    sites: &[Site],
    words: &Vocabulary,
    reading: &Reading,
    ticket: &str,
    out: &mut Vec<Change>,
) {
    let requested = affix::parse(ticket);
    for site in sites.iter().take(512) {
        if out.len() >= 16384 {
            return;
        }
        let offset = site.offset
            + s.text[site.offset..]
                .bytes()
                .take_while(|b| matches!(b, b' ' | b'\t'))
                .count();
        let Some(node) = s.root().descendant_for_byte_range(offset, offset + 1) else {
            continue;
        };
        let Some(stmt) = std::iter::successors(Some(node), |n| n.parent())
            .take_while(|n| n.start_byte() == offset)
            .find(|n| {
                matches!(
                    n.kind(),
                    "expression_statement"
                        | "if_statement"
                        | "raise_statement"
                        | "return_statement"
                )
            })
        else {
            continue;
        };
        let Some(rule) = requested
            .as_ref()
            .and_then(|a| a.derive(s, stmt))
            .or_else(|| derive(s, stmt))
        else {
            continue;
        };
        if supported(&rule, path, reading, words) {
            if let Some(change) = offer(s, stmt, rule, path, site.priority + 185) {
                out.push(change);
            }
        }
    }
}

#[cfg(test)]
mod tests;
