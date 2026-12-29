//! Use a sibling branch only when the request names both operations.
//! Re-derive the guard, arguments and order from the parent tree.
use super::*;

fn predicate<'n>(n: Node<'n>) -> Option<(Node<'n>, Node<'n>, Node<'n>)> {
    if n.kind() != "call" {
        return None;
    }
    let function = n.child_by_field_name("function")?;
    let arg = one_arg(n)?;
    if arg.kind() != "identifier" || function.kind() != "attribute" {
        return None;
    }
    let receiver = function.child_by_field_name("object")?;
    if receiver.kind() != "identifier" {
        return None;
    }
    Some((receiver, function.child_by_field_name("attribute")?, arg))
}

fn level<'n>(s: &Source<'_>, branch: Node<'n>) -> Option<(Node<'n>, u32)> {
    let condition = branch.child_by_field_name("condition")?;
    if condition.kind() != "comparison_operator"
        || condition.child_count() != 3
        || s.get(condition.child(1)?) != "=="
        || condition.child(0)?.kind() != "identifier"
        || condition.child(2)?.kind() != "integer"
    {
        return None;
    }
    Some((
        condition.child(0)?,
        s.get(condition.child(2)?).parse().ok()?,
    ))
}

pub(super) fn combined(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let current = stmt.named_child(0)?;
    if current.kind() != "not_operator" {
        return None;
    }
    let (receiver, name, arg) = predicate(current.child_by_field_name("argument")?)?;
    let branch = stmt.parent()?.parent()?;
    let first = branch.parent()?;
    if branch.kind() != "elif_clause"
        || first.kind() != "if_statement"
        || first.child_by_field_name("alternative")? != branch
        || suite(branch.child_by_field_name("consequence")?) != [stmt]
    {
        return None;
    }
    let (flag, lvl) = level(s, first)?;
    let (other, next) = level(s, branch)?;
    let [previous] = suite(first.child_by_field_name("consequence")?)[..] else {
        return None;
    };
    if previous.kind() != "return_statement"
        || s.get(flag) != s.get(other)
        || lvl.checked_add(1)? != next
    {
        return None;
    }
    let earlier = previous.named_child(0)?;
    let (object, required, item) = predicate(earlier)?;
    if s.get(object) != s.get(receiver)
        || s.get(arg) != s.get(item)
        || s.get(name) == s.get(required)
    {
        return None;
    }
    simple(s, previous)?;
    simple(s, stmt)?;
    Some(Rewrite {
        rule: "require_previous_predicate",
        line: line(stmt),
        value: format!("{} {}", s.get(required), s.get(name)),
        supports: vec![
            ("preceding predicate", line(previous)),
            ("next level", line(branch)),
        ],
        edits: vec![Edit::insert(
            current.start_byte(),
            format!("{} and ", s.get(earlier)),
        )],
    })
}

pub(super) fn requested(value: &str, ticket: &str) -> bool {
    let Some((left, right)) = value.split_once(' ') else {
        return false;
    };
    let mut valid = false;
    for sentence in ticket.split(['.', '!', '?', '\n']) {
        let tokens: Vec<_> = sentence
            .split(|ch: char| !(ch.is_ascii_alphanumeric() || ch == '_'))
            .filter(|s| !s.is_empty())
            .collect();
        if !tokens.contains(&left) && !tokens.contains(&right) {
            continue;
        }
        if tokens.iter().any(|w| {
            matches!(
                w.to_ascii_lowercase().as_str(),
                "avoid"
                    | "not"
                    | "never"
                    | "remove"
                    | "skip"
                    | "don"
                    | "instead"
                    | "without"
                    | "either"
            )
        }) {
            return false;
        }
        valid |= tokens
            .windows(5)
            .any(|w| w == [left, "in", "addition", "to", right])
            && tokens.iter().any(|w| {
                matches!(
                    w.to_ascii_lowercase().as_str(),
                    "require" | "check" | "use" | "call" | "add" | "include"
                )
            });
        if tokens
            .windows(4)
            .any(|w| w == ["both", left, "and", right] || w == ["both", right, "and", left])
            && tokens
                .iter()
                .any(|w| matches!(w.to_ascii_lowercase().as_str(), "require" | "check" | "use"))
        {
            valid = true;
        }
    }
    valid
}

/// Recognize a branch which prepares an iterator and consumes it before
/// the shared dispatch. Demand an identical loop in the fallback and a
/// separate consumer of the same iterator in the other arm.
fn iterator(s: &Source<'_>, expression: Node<'_>) -> bool {
    if expression.kind() == "generator_expression" {
        return true;
    }
    if expression.kind() != "call" {
        return false;
    }
    let Some(func) = expression.child_by_field_name("function") else {
        return false;
    };
    if matches!(s.get(func), "iter" | "zip" | "map" | "filter" | "enumerate") {
        return edits::builtin_at(s, s.get(func), expression);
    }
    if func.kind() != "attribute"
        || !s.is(func, "object", "itertools")
        || !func.child_by_field_name("attribute").is_some_and(|name| {
            matches!(
                s.get(name),
                "permutations"
                    | "combinations"
                    | "combinations_with_replacement"
                    | "chain"
                    | "product"
                    | "islice"
                    | "pairwise"
            )
        })
    {
        return false;
    }
    children(s.root()).iter().any(|n| {
        n.kind() == "import_statement"
            && s.get(*n) == "import itertools"
            && n.end_byte() < expression.start_byte()
    }) && !nodes(s.root(), "identifier").any(|id| {
        s.get(id) == "itertools"
            && python_declaration(id)
            && enclosing(id, "import_statement").is_none()
    })
}

fn only_effect(s: &Source<'_>, walk: Node<'_>) -> Option<()> {
    let mut body = unique(suite(walk.child_by_field_name("body")?).into_iter())?;
    if body.kind() == "if_statement" && body.child_by_field_name("alternative").is_none() {
        body = unique(suite(body.child_by_field_name("consequence")?).into_iter())?;
    }
    let name = s.get(walk.child_by_field_name("left")?);
    (body.kind() == "expression_statement"
        && body.named_child(0)?.kind() == "call"
        && nodes(body, "identifier").any(|n| s.get(n) == name))
    .then_some(())
}

pub(super) fn early_loop(s: &Source<'_>, walk: Node<'_>) -> Option<Rewrite> {
    let stream = walk.child_by_field_name("right")?;
    let item = walk.child_by_field_name("left")?;
    let preparation = walk.parent()?.parent()?;
    if stream.kind() != "identifier"
        || item.kind() != "identifier"
        || preparation.kind() != "if_statement"
        || walk.next_named_sibling().is_some()
        || walk.prev_named_sibling().is_none()
        || walk.child_by_field_name("alternative").is_some()
        || s.get(walk).len() > 1024
        || nodes(walk, "comment").next().is_some()
    {
        return None;
    }
    let choice = preparation.next_named_sibling()?;
    if choice.kind() != "if_statement"
        || choice.child_by_field_name("condition")?.kind() != "identifier"
    {
        return None;
    }
    let fallback = choice.child_by_field_name("alternative")?;
    if fallback.kind() != "else_clause" {
        return None;
    }
    let other = unique(suite(fallback.child_by_field_name("body")?).into_iter())?;
    if other.kind() != "for_statement" || s.indent(walk).ok()? != s.indent(other).ok()? {
        return None;
    }
    let tail = s.get(other).strip_prefix(s.get(walk))?.trim_start();
    if !tail.is_empty() && (!tail.starts_with('#') || tail.contains(['\n', '\r'])) {
        return None;
    }
    only_effect(s, walk)?;
    let name = s.get(stream);
    let owner = enclosing(walk, "function_definition")?;
    if !plain_scope(s, owner) || name == s.get(item) {
        return None;
    }
    let first = preparation.child_by_field_name("consequence")?;
    let alt = preparation.child_by_field_name("alternative")?;
    if alt.kind() != "else_clause" || first != walk.parent()? {
        return None;
    }
    let mut supports = vec![
        ("shared decision", line(choice)),
        ("same fallback loop", line(other)),
    ];
    for (block, role) in [
        (first, "iterator source"),
        (alt.child_by_field_name("body")?, "alternate iterator"),
    ] {
        let bindings = nodes(block, "identifier")
            .filter(|&id| s.get(id) == name && python_declaration(id))
            .take(9)
            .collect::<Vec<_>>();
        if !(1..=8).contains(&bindings.len()) {
            return None;
        }
        for id in bindings {
            let assign = id.parent()?;
            if assign.kind() != "assignment"
                || !s.is(assign, "left", name)
                || !iterator(s, assign.child_by_field_name("right")?)
            {
                return None;
            }
            supports.push((role, line(id)));
        }
    }
    let arm = choice.child_by_field_name("consequence")?;
    let consumer = nodes(arm, "for_statement")
        .find(|n| s.is(*n, "right", name))
        .or_else(|| {
            nodes(arm, "call").find(|n| {
                s.is(*n, "function", "next")
                    && one_arg(*n).is_some_and(|arg| s.get(arg) == name)
                    && edits::builtin_at(s, "next", *n)
            })
        })?;
    if nodes(choice, "identifier").any(|id| s.get(id) == name && python_declaration(id))
        || nodes(owner, "identifier").any(|id| {
            id.start_byte() >= choice.end_byte() && [name, s.get(item)].contains(&s.get(id))
        })
    {
        return None;
    }
    supports.push(("alternate consumer", line(consumer)));
    Some(Rewrite {
        rule: "defer_duplicate_traversal",
        value: name.into(),
        line: line(walk),
        supports,
        edits: vec![Edit {
            range: s.line(walk).ok()?,
            value: String::new(),
        }],
    })
}

pub(super) fn remove_duplicate(ticket: &str) -> bool {
    let lower = ticket.to_ascii_lowercase();
    let mut requested = false;
    for clause in lower.split(['.', '!', '?', '\n']) {
        let words: Vec<_> = clause
            .split(|c: char| !c.is_ascii_alphanumeric())
            .filter(|w| !w.is_empty())
            .collect();
        if !words.iter().any(|w| {
            matches!(
                *w,
                "duplicate" | "premature" | "extra" | "redundant" | "early"
            )
        }) {
            continue;
        }
        if words
            .iter()
            .any(|w| matches!(*w, "keep" | "preserve" | "never" | "not" | "don" | "retain"))
        {
            return false;
        }
        requested |= words
            .iter()
            .any(|w| matches!(*w, "remove" | "avoid" | "skip" | "defer" | "drop"));
    }
    requested
}
