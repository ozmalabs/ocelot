//! Recover a control decision from the uses of a value. A changed
//! statement must have run in the matching failing check. Supporting
//! examples are syntax facts, not a claim that the example executed.
use super::*;
use crate::operations::python_declaration;
use crate::repair::Reading;

pub(super) mod affix;
mod branch;
mod consumer;
mod coordinates;
pub(super) mod delimiter;
mod distinct;
mod generator;
pub(super) mod identity;
mod index;
mod instance;
pub(super) mod interface;
pub(super) mod iteration;
mod keyed;
mod mapping;
mod membership;
mod padding;
mod paired;
pub(super) mod parallel;
mod positions;
mod prefix;
mod projection;
pub(super) mod propagation;
mod roles;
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
    scope(s, f, None)
}

fn scope(s: &Source<'_>, f: Node<'_>, removal: Option<Node<'_>>) -> bool {
    scope_except(s, f, |n| Some(n) == removal)
}

fn scope_except<'a>(s: &Source<'_>, f: Node<'a>, permit: impl Fn(Node<'a>) -> bool) -> bool {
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
        .all(|k| nodes(f, k).all(|n| n == f || permit(n)))
        && !nodes(f, "call").any(|n| {
            n.child_by_field_name("function")
                .is_some_and(|v| matches!(s.get(v), "exec" | "eval" | "locals" | "vars" | "dir"))
        })
}

fn stable(s: &Source<'_>, scope: Node<'_>, name: &str) -> bool {
    !nodes(scope, "identifier").any(|id| s.get(id) == name && python_declaration(id))
}

fn pattern_module<'n>(s: &'n Source<'_>, f: Node<'_>) -> Option<Node<'n>> {
    let import = unique(
        children(s.root())
            .into_iter()
            .filter(|&n| s.get(n) == "import re"),
    )?;
    if import.end_byte() > f.start_byte()
        || nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "identifier").any(|n| {
            s.get(n) == "re"
                && python_declaration(n)
                && enclosing(n, "import_statement") != Some(import)
        })
    {
        return None;
    }
    Some(import)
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

fn statements(f: Node<'_>) -> Option<Vec<Node<'_>>> {
    let mut body = suite(f.child_by_field_name("body")?);
    if body.first().is_some_and(|v| {
        v.kind() == "expression_statement" && v.named_child(0).is_some_and(|s| s.kind() == "string")
    }) {
        body.remove(0);
    }
    Some(body)
}

fn stable_parameter<'s>(s: &Source<'s>, f: Node<'_>, position: usize) -> Option<&'s str> {
    let item = children(f.child_by_field_name("parameters")?)
        .get(position)
        .copied()?;
    let id = match item.kind() {
        "identifier" => item,
        "typed_parameter" => item.named_child(0)?,
        "default_parameter" | "typed_default_parameter" => item.child_by_field_name("name")?,
        _ => return None,
    };
    let name = s.get(id);
    (argument(s, f, name)? == id && stable(s, f.child_by_field_name("body")?, name)).then_some(name)
}

pub(super) fn derive(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    if stmt.kind() == "call" {
        return coordinates::derive(s, stmt);
    }
    if stmt.kind() == "for_statement" {
        return positions::removal(s, stmt).or_else(|| branch::early_loop(s, stmt));
    }
    if stmt.kind() == "while_statement" {
        return positions::backward(s, stmt);
    }
    if stmt.kind() == "return_statement" {
        return projection::comparison(s, stmt)
            .or_else(|| membership::checked_index(s, stmt))
            .or_else(|| branch::combined(s, stmt))
            .or_else(|| distinct::result(s, stmt))
            .or_else(|| consumer::independent(s, stmt))
            .or_else(|| projection::alphanumeric(s, stmt))
            .or_else(|| projection::empty_mean(s, stmt));
    }
    if stmt.kind() == "raise_statement" {
        return projection::message(s, stmt).or_else(|| index::insertion(s, stmt));
    }
    if stmt.kind() == "if_statement" {
        return paired::lengths(s, stmt)
            .or_else(|| index::branch(s, stmt))
            .or_else(|| mapping::optional_group(s, stmt))
            .or_else(|| prefix::derive(s, stmt))
            .or_else(|| keyed::write(s, stmt))
            .or_else(|| keyed::read(s, stmt))
            .or_else(|| roles::callback(s, stmt));
    }
    if stmt.kind() != "expression_statement" || stmt.named_child_count() != 1 {
        return None;
    }
    let expr = stmt.named_child(0)?;
    match expr.kind() {
        "yield" => generator::remainder(s, stmt).or_else(|| projection::unwrapped(s, stmt)),
        "assignment" => {
            let (_, value) = plain_assignment(stmt)?;
            if value.kind() == "attribute" {
                return instance::display(s, stmt);
            }
            if value.kind() == "binary_operator" {
                return mapping::average(s, stmt).or_else(|| padding::excess(s, stmt));
            }
            if value.kind() == "conditional_expression" {
                return positions::slice_stop(s, stmt);
            }
            if value.kind() != "call" {
                return None;
            }
            consumer::parent(s, stmt)
                .or_else(|| parallel::derive(s, stmt))
                .or_else(|| mapping::stored_field(s, stmt))
                .or_else(|| generator::advance(s, stmt))
                .or_else(|| generator::consume(s, stmt))
                .or_else(|| state::position(s, stmt))
                .or_else(|| instance::builder(s, stmt))
                .or_else(|| projection::flatten(s, stmt))
        }
        _ => None,
    }
}

/// A test name or a diagnostic might mention a result while rejecting it.
/// Bind a new return convention to an affirmative request instead.
pub(super) fn authorized(rule: &str, ticket: &str) -> bool {
    if !matches!(
        rule,
        "keep_alphanumeric"
            | "check_optional_group"
            | "empty_mean_is_nan"
            | "pass_callback_parent"
            | "independent_pattern_checks"
            | "distinct_by_comparison"
    ) {
        return true;
    }
    let heading = ticket
        .lines()
        .next()
        .unwrap_or_default()
        .to_ascii_lowercase();
    let words: Vec<_> = heading
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|w| !w.is_empty())
        .collect();
    if words.iter().any(|w| {
        matches!(
            *w,
            "not" | "never" | "avoid" | "without" | "instead" | "except" | "stop" | "drop" | "don"
        )
    }) {
        return false;
    }
    if rule == "check_optional_group" {
        words
            .iter()
            .any(|w| matches!(*w, "zero" | "0" | "false" | "falsy" | "empty"))
            && words.iter().any(|w| {
                matches!(
                    *w,
                    "reject" | "exclude" | "mutually" | "conflict" | "conflicting"
                )
            })
    } else if rule == "distinct_by_comparison" {
        words
            .iter()
            .any(|w| matches!(*w, "comparator" | "comparison" | "equality"))
            && words
                .iter()
                .any(|w| matches!(*w, "distinct" | "unique" | "deduplicate" | "dedup"))
    } else if rule == "independent_pattern_checks" {
        words.iter().any(|w| {
            matches!(
                *w,
                "separately" | "independently" | "independent" | "individual"
            )
        }) && words
            .iter()
            .any(|w| matches!(*w, "match" | "check" | "compare" | "test"))
            && words
                .iter()
                .any(|w| matches!(*w, "regex" | "regexes" | "patterns" | "expressions"))
    } else if rule == "pass_callback_parent" {
        words.contains(&"parent")
            && words
                .iter()
                .any(|w| matches!(*w, "send" | "pass" | "supply" | "preserve" | "forward"))
            && words.iter().any(|w| {
                matches!(
                    *w,
                    "callback"
                        | "callbacks"
                        | "customizer"
                        | "customizers"
                        | "visitor"
                        | "visitors"
                )
            })
    } else if rule == "keep_alphanumeric" {
        words.contains(&"alphanumeric")
            && words
                .iter()
                .any(|w| matches!(*w, "keep" | "preserve" | "retain" | "allow"))
    } else {
        words.contains(&"empty")
            && (words.contains(&"mean") || words.contains(&"average"))
            && words
                .windows(2)
                .any(|p| matches!(p, ["return" | "returns" | "yield" | "use", "nan"]))
    }
}

pub(super) fn requested(rule: &Rewrite, ticket: &str) -> bool {
    match rule.rule {
        "snapshot_for_display" | "preserve_receiver_class" => instance::requested(rule, ticket),
        "require_previous_predicate" => branch::requested(&rule.value, ticket),
        "defer_duplicate_traversal" => branch::remove_duplicate(ticket),
        "exclude_counted_padding" => padding::requested(ticket),
        "check_indexed_inputs" => membership::requested(ticket),
        "translate_index_arguments" => coordinates::requested(&rule.value, ticket),
        "bound_parallel_items" => parallel::requested(&rule.value, ticket),
        "expand_normalized_prefix" => prefix::requested(&rule.value, ticket),
        "test_stored_key" | "update_existing_entry" | "read_nullable_entry" => {
            keyed::requested(rule.rule, ticket)
        }
        _ => authorized(rule.rule, ticket),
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
                "include_operation_options" => assertion && seen("factory return"),
                "check_collection_interface" => assertion && seen("guarded consumer"),
                "snapshot_for_display" => assertion && seen("local mutation") && seen("format local list") && seen("read instance list"),
                "preserve_receiver_class" => (assertion || msg.starts_with("TypeError:") || msg.starts_with("AttributeError:"))
                    && seen("instance field") && seen("derive new field") && seen("return new instance"),
                "read_nullable_entry" => msg.starts_with("KeyError:") && seen("missing key")
                    && seen("mapping lookup") && seen("value check") && seen("fallback") && seen("delegated read"),
                "test_stored_key" => assertion && seen("ordered mapping") && seen("write on insertion"),
                "update_existing_entry" => assertion && seen("ordered mapping") && seen("write on insertion") && seen("refresh on update"),
                "extend_suffix_delimiters" => seen("compiled pattern")
                    && (seen("assembled suffix") || seen("compiled suffix"))
                    && (assertion || msg.starts_with("ValueError:") || msg.starts_with("ValidationError:")),
                "expand_normalized_prefix" => seen("canonical token") && seen("original input")
                    && !seen("first replacement")
                    && (assertion || msg.starts_with("ValueError:") || msg.starts_with("ValidationError:")),
                "bound_parallel_items" => assertion && seen("paired output") && (
                    msg.contains("more item") || msg.contains("extra element") || msg.contains("longer")),
                "translate_index_arguments" => t.frames.last()==Some(&rule.line)
                    && (msg.starts_with("KeyError:") || msg.starts_with("AttributeError: 'NoneType' object has no attribute"))
                    && seen("domain size") && seen("index to label") && seen("label to index")
                    && seen("translated peer call") && seen("position range"),
                "check_indexed_inputs" => msg.starts_with("KeyError:") && seen("singleton check")
                    && t.frames.last() == Some(&rule.line),
                "exclude_counted_padding" => {
                    assertion
                        && rule.supports.windows(2).any(|w|matches!(w,[("stored groups",a),("excess group check",b)] if t.lines.contains(a)&&t.lines.contains(b)))
                        && seen("aligned return")
                        && seen("add real group")
                }
                "require_previous_predicate" => assertion && seen("next level"),
                "defer_duplicate_traversal" => {
                    assertion
                        && seen("shared decision")
                        && seen("same fallback loop")
                        && seen("iterator source")
                }
                "restore_callback_arguments" => {
                    t.frames.contains(&rule.line)
                        && (msg.starts_with("TypeError:") || msg.starts_with("AttributeError:"))
                        && seen("callback example")
                        && seen("key and stored value")
                        && seen("shared callback")
                }
                "check_optional_group" => {
                    msg == "Failed: DID NOT RAISE <class 'ValueError'>"
                        || msg == "AssertionError: ValueError not raised"
                }
                "read_stored_keyword" => {
                    t.frames.contains(&rule.line)
                        && msg.starts_with("KeyError:")
                        && seen("tested keys")
                        && seen("initial writer")
                }
                "sum_mapping_values" => {
                    t.frames.last() == Some(&rule.line)
                        && msg.starts_with("TypeError: unsupported operand type(s) for +:")
                }
                "distinct_by_comparison" => assertion && seen("consumed comparison"),
                "pass_callback_parent" => assertion && seen("parent traversal"),
                "independent_pattern_checks" => {
                    seen("individual rules")
                        && (assertion
                            || msg.starts_with("PatternError:")
                            || msg.starts_with("error:"))
                }
                "bounded_backward_search" => {
                    assertion
                        && seen("step toward zero")
                        && ["index", "zero", "first", "position"]
                            .iter()
                            .any(|w| words.mentions(w))
                }
                "clamp_computed_stop" => {
                    assertion
                        && seen("return slice")
                        && ["slice", "slices", "slicing"]
                            .iter()
                            .any(|w| words.mentions(w))
                }
                "subtract_logical_results" => {
                    t.frames.last() == Some(&rule.line)
                        && msg.starts_with("TypeError: unsupported operand type(s) for -:")
                        && [
                            "comparison",
                            "comparisons",
                            "compare",
                            "sorting",
                            "comparator",
                        ]
                        .iter()
                        .any(|w| words.mentions(w))
                }
                "keep_alphanumeric" => assertion && words.mentions("alphanumeric"),
                "empty_mean_is_nan" => {
                    t.frames.last() == Some(&rule.line)
                        && msg.starts_with("ZeroDivisionError:")
                        && words.mentions("nan")
                        && words.mentions("empty")
                }
                "distinct_removal_positions" | "original_removal_positions" => {
                    assertion
                        && seen("remove at index")
                        && ["index", "indices", "indexes", "positions"]
                            .iter()
                            .any(|word| words.mentions(word))
                        && if rule.rule == "distinct_removal_positions" {
                            ["duplicate", "duplicates", "repeated", "unique", "once"]
                                .iter()
                                .any(|word| words.mentions(word))
                        } else {
                            words.mentions("negative") && seen("position inputs")
                        }
                }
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
    ctx: &Context<'_>,
    out: &mut Vec<Change>,
) {
    let ticket = ctx.ticket;
    let requested = affix::parse(ticket);
    let delimiter = delimiter::parse(ticket);
    let identity = identity::parse(ticket);
    let interface = interface::parse(ticket);
    let mut included = std::collections::BTreeSet::new();
    if words.observed("KeyError") || words.observed("AttributeError") {
        for call in nodes(s.root(), "call")
            .filter(|&n| {
                n.child_by_field_name("function")
                    .and_then(|v| v.child_by_field_name("attribute"))
                    .is_some_and(|id| ticket.contains(s.get(id)))
            })
            .take(512)
        {
            let Some(site) = sites.iter().find(|v| v.line == line(call)) else {
                continue;
            };
            let Some(rule) = coordinates::derive(s, call) else {
                continue;
            };
            if self::requested(&rule, ticket)
                && supported(&rule, path, reading, words)
                && out.len() < 16384
            {
                if let Some(change) = offer(s, call, rule, path, site.priority + 185) {
                    out.push(change);
                }
            }
        }
    }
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
                        | "for_statement"
                        | "while_statement"
                        | "if_statement"
                        | "raise_statement"
                        | "return_statement"
                )
            })
        else {
            continue;
        };
        if stmt.kind() == "raise_statement" {
            if let Some(route) = propagation::derive(s, stmt, ticket) {
                if route.observed(path, reading) {
                    if let Some(change) =
                        scoped_offer(s, stmt, route.rule, path, site.priority + 185, Some(ctx))
                    {
                        out.push(change);
                        continue;
                    }
                }
            }
        }
        let Some(rule) = requested
            .as_ref()
            .and_then(|a| a.derive(s, stmt))
            .or_else(|| identity.as_ref()?.derive(s, stmt))
            .or_else(|| interface.as_ref()?.derive(s, stmt))
            .or_else(|| delimiter.as_ref()?.derive(s, stmt))
            .or_else(|| derive(s, stmt))
        else {
            continue;
        };
        if self::requested(&rule, ticket) && supported(&rule, path, reading, words) {
            if let Some(change) = scoped_offer(s, stmt, rule, path, site.priority + 185, Some(ctx))
            {
                // A failing test can exercise both named operations. Count
                // their joint repair only once even with two possible anchors.
                if change.operation == "include_operation_options"
                    && !included.insert(edits(&change).iter().map(|e| e.range.start).min())
                {
                    continue;
                }
                out.push(change);
            }
        }
    }
}

#[cfg(test)]
mod tests;
