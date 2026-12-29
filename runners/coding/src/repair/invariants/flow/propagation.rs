//! The caller catches a named control exception. A lower method wraps
//! every Exception except those it already re-raises. Follow that edge
//! back through the observed stack before widening the re-raise clause.
use super::*;
use state::{member, method};

pub(in crate::repair::invariants) struct Route<'s> {
    pub(in crate::repair::invariants) rule: Rewrite,
    exception: &'s str,
    frames: Vec<usize>,
}

impl Route<'_> {
    pub(super) fn observed(&self, path: &str, reading: &Reading) -> bool {
        reading.traces.iter().any(|t| {
            t.path == path
                && t.frames.ends_with(&self.frames)
                && t.lines.contains(&self.rule.line)
                && reading
                    .diagnostics
                    .get(&t.check)
                    .and_then(|msg| msg.split_once(':'))
                    .is_some_and(|(class, _)| class == self.exception)
        })
    }
}

fn named(ticket: &str, name: &str) -> bool {
    let words: Vec<_> = ticket
        .lines()
        .next()
        .unwrap_or_default()
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .collect();
    words.contains(&name)
        && words.iter().any(|w| {
            matches!(
                w.to_ascii_lowercase().as_str(),
                "fix" | "fixed" | "restore" | "propagate" | "preserve" | "reraise" | "support"
            )
        })
        && !words.iter().any(|w| {
            matches!(
                w.to_ascii_lowercase().as_str(),
                "not"
                    | "never"
                    | "prevent"
                    | "avoid"
                    | "remove"
                    | "stop"
                    | "suppress"
                    | "ignore"
                    | "don"
                    | "disable"
                    | "except"
            )
        })
}

fn chain(s: &Source<'_>, methods: Node<'_>, block: Node<'_>, target: &str) -> Option<Vec<usize>> {
    let mut candidates = nodes(block, "call").filter_map(|call| {
        let name = member(s, call.child_by_field_name("function")?)?;
        if name == target {
            return Some(vec![line(call)]);
        }
        let bridge = method(s, methods, name)?;
        if !plain_scope(s, bridge) {
            return None;
        }
        let ret = unique(nodes(bridge, "return_statement"))?;
        if ret.parent() != bridge.child_by_field_name("body") {
            return None;
        }
        let next = ret.named_child(0)?;
        if next.kind() != "call" || member(s, next.child_by_field_name("function")?)? != target {
            return None;
        }
        Some(vec![line(call), line(next)])
    });
    let first = candidates.next()?;
    candidates.next().is_none().then_some(first)
}

pub(in crate::repair::invariants) fn derive<'s>(
    s: &Source<'s>,
    stmt: Node<'_>,
    ticket: &str,
) -> Option<Route<'s>> {
    let block = stmt.parent()?;
    let catch = block.parent()?;
    if stmt.kind() != "raise_statement" || catch.kind() != "except_clause" || suite(block) != [stmt]
    {
        return None;
    }
    let [_, passthrough, all] = suite(catch.parent()?)[..] else {
        return None;
    };
    if all != catch || passthrough.kind() != "except_clause" {
        return None;
    }
    let [previous, action] = suite(passthrough)[..] else {
        return None;
    };
    let existing = s.get(previous);
    if previous.kind() != "identifier"
        || matches!(existing, "Exception" | "BaseException")
        || !matches!(suite(action).as_slice(),[v] if s.get(*v)=="raise")
    {
        return None;
    }
    let binding = catch.child_by_field_name("value")?;
    if binding.kind() != "as_pattern" || s.get(binding.named_child(0)?) != "Exception" {
        return None;
    }
    let cause = s.get(binding.child_by_field_name("alias")?);
    let call = stmt.named_child(0)?;
    let wrapping = call.child_by_field_name("function")?;
    if wrapping.kind() != "identifier"
        || stmt.named_child_count() != 1
        || !children(call.child_by_field_name("arguments")?)
            .iter()
            .any(|&a| s.get(a) == cause)
    {
        return None;
    }
    let f = enclosing(stmt, "function_definition")?;
    let methods = f.parent()?;
    let name = s.get(f.child_by_field_name("name")?);
    if methods.parent()?.kind() != "class_definition"
        || methods.parent()?.parent()? != s.root()
        || s.get(methods).len() > 65536
        || method(s, methods, name)? != f
        || !plain_scope(s, f)
        || !stable(s, s.root(), "Exception")
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return None;
    }
    let handler = unique(nodes(methods, "except_clause").filter(|c| {
        c.child_by_field_name("value")
            .is_some_and(|v| v.kind() == "identifier" && named(ticket, s.get(v)))
    }))?;
    let [protected, single] = suite(handler.parent()?)[..] else {
        return None;
    };
    let [class, consequence] = suite(handler)[..] else {
        return None;
    };
    let control = s.get(class);
    let caller = enclosing(handler, "function_definition")?;
    if single != handler
        || caller == f
        || !plain_scope(s, caller)
        || method(s, methods, s.get(caller.child_by_field_name("name")?))? != caller
        || !matches!(suite(consequence).as_slice(), [v] if matches!(s.get(*v),"pass"|"continue"))
        || control == existing
        || control == s.get(wrapping)
    {
        return None;
    }
    let definition = exceptions::declaration(s, s.root(), control)?;
    if definition.kind() != "class_definition"
        || !s.is(definition, "superclasses", "(Exception)")
        || !matches!(suite(definition.child_by_field_name("body")?).as_slice(),[v] if s.get(*v)=="pass")
    {
        return None;
    }
    let mut frames = chain(s, methods, protected, name)?;
    let mut supports = vec![
        ("control exception", line(definition)),
        ("caller handles control", line(handler)),
        ("existing re-raise", line(passthrough)),
        ("wrap other exceptions", line(stmt)),
    ];
    supports.extend(frames.iter().map(|&at| ("caller on failure path", at)));
    frames.push(line(stmt));
    Some(Route {
        exception: s.get(wrapping),
        frames,
        rule: Rewrite {
            rule: "propagate_handled_exception",
            line: line(passthrough),
            supports,
            value: control.into(),
            edits: vec![Edit::replace(previous, format!("({existing}, {control})"))],
        },
    })
}
