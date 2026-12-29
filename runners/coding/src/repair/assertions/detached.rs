//! A dynamic attribute lookup can manufacture a mapping when Python
//! asks for a copy hook. Look for a paired experiment: the same mutation
//! is visible through a shallow copy and isolated through a deep copy.
use super::*;
use examples::{equal, expression, field_path, fresh, module_import};

pub(super) fn requested(ticket: &str) -> bool {
    let lower = ticket.to_ascii_lowercase();
    let words = lower
        .split(|c: char| !c.is_ascii_alphabetic())
        .filter(|p| !p.is_empty())
        .collect::<Vec<_>>();
    let terms = match words.as_slice() {
        ["merge", "branch", namespace, rest @ ..]
            if !matches!(*namespace, "not" | "skip" | "revert") =>
        {
            rest
        }
        rest => rest,
    };
    let command = |w: &str| matches!(w, "fix" | "repair" | "implement" | "support" | "define");
    matches!(terms,[action,"deepcopy"] | [action,"deep","copy"] if command(action))
}

#[derive(PartialEq, Eq)]
enum Mutation {
    ChangeBoolean(bool),
    Append,
}

struct Case {
    path: String,
    class: String,
    control: bool,
    kind: Mutation,
    field: Vec<String>,
    fact: Fact,
}

fn assignment<'n>(n: Node<'n>) -> Option<(Node<'n>, Node<'n>)> {
    let step = expression(n, "assignment")?;
    Some((
        step.child_by_field_name("left")?,
        step.child_by_field_name("right")?,
    ))
}

fn boolean(s: &Source<'_>, n: Node<'_>) -> Option<bool> {
    match s.get(n) {
        "True" => Some(true),
        "False" => Some(false),
        _ => None,
    }
}

// Follow a boolean field set on a mutable object, bound into the input
// mapping, and then changed through the copy.
fn flag<'s>(
    s: &Source<'s>,
    before: &[Node<'_>],
    original: &str,
    replica: &str,
    control: bool,
    change: Node<'_>,
    check: Node<'_>,
) -> Option<(Mutation, Vec<&'s str>)> {
    let (place, value) = assignment(change)?;
    let value = boolean(s, value)?;
    let parts = field_path(s, place, replica)?;
    let (field, parent) = parts.split_last()?;
    let (at, item) = one(before.iter().enumerate().filter_map(|(i, &stmt)| {
        let (target, item) = assignment(stmt)?;
        (field_path(s, target, original)? == parent).then_some((i, item))
    }))?;
    let item = id(s, item)?;
    let initial = one(before[..at].iter().filter_map(|&stmt| {
        let (target, initial) = assignment(stmt)?;
        (field_path(s, target, item)? == [*field]).then_some(initial)
    }))?;
    if boolean(s, initial)? == value {
        return None;
    }
    if let Some((lhs, rhs)) = equal(s, check) {
        if field_path(s, lhs, original)? != parts {
            return None;
        }
        let matches = if control {
            field_path(s, rhs, replica) == Some(parts.clone()) || boolean(s, rhs) == Some(value)
        } else {
            boolean(s, rhs) == Some(!value)
        };
        if !matches {
            return None;
        }
    } else {
        let call = expression(check, "call")?;
        let expected = if control { value } else { !value };
        let [arg] = children(call.child_by_field_name("arguments")?)[..] else {
            return None;
        };
        if !s.is(
            call,
            "function",
            if expected {
                "self.assertTrue"
            } else {
                "self.assertFalse"
            },
        ) || field_path(s, arg, original)? != parts
        {
            return None;
        }
    }
    Some((Mutation::ChangeBoolean(value), parts))
}

fn list<'s>(
    s: &Source<'s>,
    before: &[Node<'_>],
    original: &str,
    replica: &str,
    control: bool,
    change: Node<'_>,
    check: Node<'_>,
) -> Option<(Mutation, Vec<&'s str>)> {
    let append = expression(change, "call")?;
    let func = append.child_by_field_name("function")?;
    if !s.is(func, "attribute", "append") {
        return None;
    }
    let [value] = children(append.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    let parts = field_path(s, func.child_by_field_name("object")?, replica)?;
    let initial = one(before.iter().filter_map(|&stmt| {
        let (target, initial) = assignment(stmt)?;
        (field_path(s, target, original)? == parts).then_some(initial)
    }))?;
    let (lhs, rhs) = equal(s, check)?;
    if field_path(s, lhs, original)? != parts || initial.kind() != "list" || rhs.kind() != "list" {
        return None;
    }
    let mut wanted = children(initial);
    if control {
        wanted.push(value);
    }
    if !wanted
        .iter()
        .all(|n| matches!(n.kind(), "integer" | "string"))
        || !wanted
            .iter()
            .map(|&n| s.get(n))
            .eq(children(rhs).iter().map(|&n| s.get(n)))
    {
        return None;
    }
    Some((Mutation::Append, parts))
}

fn witness(ctx: &Context<'_>, suite: &Suite, e: &Example<'_>) -> Option<Case> {
    let s = e.src;
    if !module_import(s, "copy") {
        return None;
    }
    let steps = code(e.body);
    let (offset, original, class) = one(steps.iter().enumerate().filter_map(|(offset, &stmt)| {
        let (name, class) = fresh(s, stmt)?;
        suite.source(ctx, s, class)?;
        Some((offset, name, class))
    }))?;
    let (at, replica) =
        one(steps
            .iter()
            .enumerate()
            .skip(offset + 1)
            .filter_map(|(index, &stmt)| {
                let (to, read) = assignment(stmt)?;
                let expected = if e.passed {
                    format!("{original}.copy()")
                } else {
                    format!("copy.deepcopy({original})")
                };
                (s.get(read) == expected).then_some((index, id(s, to)?))
            }))?;
    if replica == original
        || steps.len() > 64
        || nodes(e.body, "identifier").any(|n| {
            if ![replica, original].contains(&s.get(n)) || !python_declaration(n) {
                return false;
            }
            n.parent()
                .and_then(|p| p.parent())
                .is_none_or(|p| p != steps[offset] && p != steps[at])
        })
    {
        return None;
    }
    let (kind, field, observed) = one(steps[at + 1..].windows(2).filter_map(|pair| {
        let (kind, parts) = flag(
            s,
            &steps[..at],
            original,
            replica,
            e.passed,
            pair[0],
            pair[1],
        )
        .or_else(|| {
            list(
                s,
                &steps[..at],
                original,
                replica,
                e.passed,
                pair[0],
                pair[1],
            )
        })?;
        Some((kind, parts.iter().map(|v| v.to_string()).collect(), pair[1]))
    }))?;
    let fact = e.fact(
        observed,
        if e.passed {
            "a shared child in an ordinary copy"
        } else {
            "a detached child after deep copying"
        },
        0,
    );
    Some(Case {
        path: suite.source(ctx, s, class)?.into(),
        class: class.into(),
        control: e.passed,
        kind,
        field,
        fact,
    })
}

pub(super) fn derive(ctx: &Context<'_>, suite: &Suite, tests: &[(String, bool)]) -> Option<Plan> {
    let mut pair = suite.collect(tests, |e| witness(ctx, suite, e))?;
    let [first, second] = pair.as_slice() else {
        return None;
    };
    if first.control == second.control
        || first.path != second.path
        || first.class != second.class
        || first.kind != second.kind
        || first.field != second.field
    {
        return None;
    }
    let path = first.path.clone();
    let name = first.class.clone();
    let source = Source::snapshot(&path, ctx.files[path.as_str()]).ok()?;
    let s = &source;
    let cls = mapping(
        s,
        &name,
        &[
            "__deepcopy__",
            "__slots__",
            "__dict__",
            "__getstate__",
            "__setstate__",
            "__reduce__",
            "__reduce_ex__",
            "items",
        ],
    )?;
    let pattern = lookup(s, cls, &name)?;
    let ordinary = method(s, cls, "copy")?;
    let ret = one(nodes(ordinary, "return_statement"))?;
    if !s.is(ordinary, "parameters", "(self)")
        || !nodes(ret, "identifier").any(|n| s.get(n) == "self")
        || !unbound(s, "type")
        || !unbound(s, "id")
        || !unbound(s, "object")
        || !unbound(s, "vars")
        || nodes(cls, "assignment").any(|n| {
            n.child_by_field_name("left")
                .is_some_and(|p| p.kind() == "attribute" && s.is(p, "object", "self"))
        })
        || ctx.files.keys().any(|k| {
            k.ends_with("/copy.py")
                || k.ends_with("/copy/__init__.py")
                || matches!(*k, "copy.py" | "copy/__init__.py")
        })
    {
        return None;
    }
    if pattern.via_setter && method(s, cls, "__setitem__").is_none() {
        return None;
    }
    for e in &mut pair {
        e.fact.reached = if e.control {
            ret.start_position().row + 1
        } else {
            pattern.allocate
        };
    }
    // Re-entering a normalising __setitem__ can duplicate an already-copied
    // child or recurse forever. Write the values returned from the same memo.
    let text = r#"    def __deepcopy__(self, memo):
        from copy import deepcopy
        result = dict.__new__(type(self))
        memo[id(self)] = result
        object.__setattr__(result, "__dict__", deepcopy(vars(self), memo))
        for key, value in dict.items(self):
            dict.__setitem__(result, deepcopy(key, memo), deepcopy(value, memo))
        return result"#;
    let method = insert_method(s, cls, text)?;
    let proof = Proof {
        owner: name,
        member: "__deepcopy__",
        rule: "detach mutable children and keep shared references within one copy",
        digest: suite.digest.clone(),
        facts: pair.into_iter().map(|e| e.fact).collect(),
    };
    Some(Plan {
        path,
        proof,
        operation: "detach_mapping_children",
        edits: vec![method],
    })
}
