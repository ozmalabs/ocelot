use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

pub(super) fn function<'a>(s: &'a Source<'_>, g: &mut Evidence, name: &str) -> Result<Node<'a>> {
    identifier(name)?;
    g.one(
        &format!("function {name}"),
        nodes(s.root(), "function_definition").filter(|n| s.is(*n, "name", name)),
    )
}

fn conjunction<'a>(s: &Source<'_>, n: Node<'a>, out: &mut Vec<Node<'a>>) -> Result<()> {
    let mut todo = vec![n];
    while let Some(term) = todo.pop() {
        if term.kind() == "boolean_operator" && s.is(term, "operator", "and") {
            todo.push(field(term, "right")?);
            todo.push(field(term, "left")?);
        } else {
            out.push(term);
        }
    }
    Ok(())
}

fn covers(s: &Source<'_>, cmp: Node<'_>, collection: &str, key: &str, expected: &str) -> bool {
    if cmp.kind() != "comparison_operator" {
        return false;
    }
    let parts = children(cmp);
    let [set, reference] = parts.as_slice() else {
        return false;
    };
    if set.kind() != "set_comprehension"
        || s.get(*reference) != expected
        || s.text[set.end_byte()..reference.start_byte()].trim() != "=="
    {
        return false;
    }
    let set_parts = children(*set);
    let [lookup, iteration] = set_parts.as_slice() else {
        return false;
    };
    if iteration.kind() != "for_in_clause" || !s.is(*iteration, "right", collection) {
        return false;
    }
    let Some(row) = iteration.child_by_field_name("left") else {
        return false;
    };
    let Some(method) = lookup.child_by_field_name("function") else {
        return false;
    };
    let Some(args) = lookup.child_by_field_name("arguments") else {
        return false;
    };
    let args = children(args);
    s.is(method, "object", s.get(row))
        && s.is(method, "attribute", "get")
        && matches!(args.as_slice(),[v] if [format!("'{key}'"),format!("\"{key}\"")].contains(&s.get(*v).to_owned()))
}

// A set projection is surjective onto the expected set. The additional
// cardinality constraint makes it injective as well, without reindexing.
pub(super) fn cardinality(
    s: &Source<'_>,
    g: &mut Evidence,
    name: &str,
    key: &str,
    expected: &str,
    collections: &[&str],
) -> Result<Vec<Edit>> {
    let owner = function(s, g, name)?;
    identifier(expected)?;
    identifier(key)?;
    let mut edits = vec![];
    for collection in collections {
        identifier(collection)?;
        let cardinality = format!("len({collection}) == len({expected})");
        let mut candidates = vec![];
        for call in
            nodes(owner, "call").filter(|n| enclosing(*n, "function_definition") == Some(owner))
        {
            let args = field(call, "arguments")?;
            let Some(condition) = args.named_child(0) else {
                continue;
            };
            let mut terms = vec![];
            conjunction(s, condition, &mut terms)?;
            for (i, t) in terms.iter().enumerate() {
                if !covers(s, *t, collection, key, expected) {
                    continue;
                }
                let guards=terms[..i].iter().filter(|v|{
                    if !s.is(**v,"function","isinstance"){return false;}
                    let Ok(a)=field(**v,"arguments") else{return false;};
                    matches!(children(a).as_slice(),[list,typ] if s.get(*list)==*collection && s.get(*typ)=="list")
                }).copied().collect::<Vec<_>>();
                let [guard] = guards.as_slice() else {
                    continue;
                };
                let present = terms.iter().any(|v| s.get(*v) == cardinality);
                candidates.push((*guard, present));
            }
        }
        let guard = g.one(
            &format!("list guard and exact {key} coverage of {collection} against {expected}"),
            candidates.iter().map(|(n, _)| *n),
        )?;
        if !candidates[0].1 {
            edits.push(Edit::insert(
                guard.end_byte(),
                format!(" and {cardinality}"),
            ));
        }
    }
    Ok(edits)
}

fn gets(s: &Source<'_>, n: Node<'_>, key: &str) -> bool {
    let Ok(method) = field(n, "function") else {
        return false;
    };
    let Ok(args) = field(n, "arguments") else {
        return false;
    };
    if !s.is(method, "attribute", "get") {
        return false;
    }
    let args = children(args);
    matches!(args.as_slice(),[v] if s.get(*v)==format!("'{key}'") || s.get(*v)==format!("\"{key}\""))
}

fn uses_key(s: &Source<'_>, condition: Node<'_>, key: &str) -> bool {
    let quoted = [format!("'{key}'"), format!("\"{key}\"")];
    let matches = |n: Node<'_>| quoted.iter().any(|k| s.get(n) == k);
    nodes(condition, "call").any(|call| {
        field(call, "function").is_ok_and(|m| s.is(m, "attribute", "get"))
            && field(call, "arguments").is_ok_and(|a| a.named_child(0).is_some_and(matches))
    }) || nodes(condition, "subscript").any(|n| field(n, "subscript").is_ok_and(matches))
}

/// Tighten all explicit-false failure guards on the requested key. Preserve
/// their failure branches and independent state checks in the same function.
pub(super) fn success(
    s: &Source<'_>,
    g: &mut Evidence,
    key: &str,
    functions: &[&str],
) -> Result<Vec<Edit>> {
    identifier(key)?;
    let mut edits = vec![];
    for name in functions {
        let owner = function(s, g, name)?;
        let mut guards = 0;
        for branch in ["if_statement", "elif_clause", "while_statement"]
            .into_iter()
            .flat_map(|kind| nodes(owner, kind))
            .filter(|n| enclosing(*n, "function_definition") == Some(owner))
        {
            let condition = ungroup(field(branch, "condition")?);
            if !uses_key(s, condition, key) {
                continue;
            }
            s.check_reachable(condition)?;
            let unclear = || format!("cannot establish failure polarity for {key} in {name}");
            let terms = children(condition);
            let [lookup, literal] = terms.as_slice() else {
                return Err(unclear());
            };
            if branch.kind() == "while_statement"
                || condition.kind() != "comparison_operator"
                || !gets(s, *lookup, key)
            {
                return Err(unclear());
            }
            let op = s.text[lookup.end_byte()..literal.start_byte()].trim();
            match (op, literal.kind()) {
                ("is", "false") => edits.push(Edit::replace(
                    condition,
                    format!("{} is not True", s.get(*lookup)),
                )),
                ("is not", "true") => {}
                _ => return Err(unclear()),
            }
            guards += 1;
        }
        if guards == 0 {
            return Err(format!("no failure guard for {key} in {name}"));
        }
    }
    Ok(edits)
}

fn exception<'a>(n: Node<'a>) -> Option<Node<'a>> {
    let f = n.child_by_field_name("value")?;
    if f.kind() == "as_pattern" {
        f.named_child(0)
    } else {
        Some(f)
    }
}

/// Remove a local override only when an explicit broader handler on the
/// same try is available. The requested inheritance relation is a premise.
pub(super) fn delegate(
    s: &Source<'_>,
    g: &mut Evidence,
    general: &str,
    specific: &str,
    after: Option<&str>,
    functions: &[&str],
) -> Result<Vec<Edit>> {
    identifier(general)?;
    identifier(specific)?;
    if general == specific {
        return Err("the two handlers must differ".into());
    }
    if !nodes(s.root(), "identifier")
        .any(|n| s.get(n) == specific && enclosing(n, "except_clause").is_none())
    {
        return Err(format!(
            "expected a reference or declaration for {specific} outside the handlers"
        ));
    }
    let mut edits = vec![];
    for name in functions {
        let owner = function(s, g, name)?;
        let fallback = g.one(
            &format!("{general} handler in {name}"),
            nodes(owner, "except_clause").filter(|n| {
                enclosing(*n, "function_definition") == Some(owner)
                    && exception(*n).is_some_and(|v| s.get(v) == general)
            }),
        )?;
        let parent = fallback.parent().ok_or("missing try statement")?;
        // An intervening handler is a separate precedence decision. Require
        // the instruction to name it and keep it in place on replay.
        let successor = if let Some(name) = after {
            identifier(name)?;
            fallback
                .prev_named_sibling()
                .filter(|n| {
                    n.kind() == "except_clause" && exception(*n).is_some_and(|v| s.get(v) == name)
                })
                .ok_or_else(|| format!("expected {name} before {general}"))?
        } else {
            fallback
        };
        let overrides = nodes(owner, "except_clause")
            .filter(|n| {
                enclosing(*n, "function_definition") == Some(owner)
                    && exception(*n).is_some_and(|v| s.get(v) == specific)
            })
            .collect::<Vec<_>>();
        if nodes(owner, "except_clause").any(|n| {
            enclosing(n, "function_definition") == Some(owner)
                && exception(n).is_some_and(|v| {
                    s.get(v) != specific && nodes(v, "identifier").any(|i| s.get(i) == specific)
                })
        }) {
            return Err("cannot delegate a grouped or qualified exception".into());
        }
        if overrides.is_empty() {
            continue;
        }
        let old = g.one(&format!("{specific} handler in {name}"), overrides)?;
        if old.parent() != Some(parent) || old.next_named_sibling() != Some(successor) {
            return Err("handlers must cover the same try in precedence order".into());
        }
        let block = children(old)
            .into_iter()
            .find(|n| n.kind() == "block")
            .ok_or("missing handler body")?;
        if nodes(old, "comment").next().is_some()
            || !matches!(children(block).as_slice(),[ret] if ret.kind()=="return_statement")
        {
            return Err("refusing to remove a handler with additional statements".into());
        }
        edits.push(Edit {
            range: s.line(old)?,
            value: String::new(),
        });
    }
    Ok(edits)
}
