//! Recover an affirmative status query from the checks that stop several
//! mutations. Require independent boolean readers and writes for each flag.
use super::*;
use crate::repair::{edits::builtin_at, hierarchy, records::summary, Reading};
use std::collections::BTreeSet;

pub(super) fn requested(ticket: &str, owner: &str, name: &str) -> bool {
    let line = ticket.trim().trim_end_matches('.');
    let line = line.strip_prefix("feat:").unwrap_or(line).trim();
    let terms = line.split_whitespace().collect::<Vec<_>>();
    let ([action, target, "method"] | [action, target]) = terms[..] else {
        return false;
    };
    action.eq_ignore_ascii_case("add")
        && matches!(name, "is_active" | "is_ready" | "is_running")
        && target
            .trim_matches('`')
            .strip_suffix("()")
            .and_then(|v| v.split_once('.'))
            == Some((owner, name))
}

pub(super) fn diagnosed(ticket: &str, reading: &Reading) -> Option<Proof> {
    let (owner, name) = summary::missing(reading)?;
    requested(ticket, owner, name).then(|| Proof {
        owner: owner.into(),
        name: name.into(),
        uses: vec![],
        effect: Effect::Predicate,
    })
}

fn body(f: Node<'_>) -> Result<Vec<Node<'_>>> {
    let mut steps = statements(field(f, "body")?);
    if steps.first().is_some_and(|n| {
        n.kind() == "expression_statement" && n.named_child(0).is_some_and(|v| v.kind() == "string")
    }) {
        steps.remove(0);
    }
    Ok(steps)
}

// The inverse of an early disjunction is an ordered conjunction. Do not
// invert arbitrary expressions or repeat calls with possible side effects.
fn permit<'s>(s: &Source<'s>, condition: Node<'_>) -> Result<Vec<(&'s str, bool)>> {
    let mut stack = vec![condition];
    let mut flags = vec![];
    while let Some(next) = stack.pop() {
        let next = ungroup(next);
        if next.kind() == "boolean_operator" && s.is(next, "operator", "or") {
            if stack.len() >= 4 {
                return Err("too many conditions for a status query".into());
            }
            stack.push(field(next, "right")?);
            stack.push(field(next, "left")?);
            continue;
        }
        let positive = next.kind() == "not_operator";
        let n = if positive {
            ungroup(next.named_child(0).ok_or("missing negated flag")?)
        } else {
            next
        };
        if !s.is(n, "object", "self") || flags.len() >= 4 {
            return Err("expected one to four boolean instance flags".into());
        }
        let key = identifier(s.get(field(n, "attribute")?))?;
        if flags.iter().any(|&(k, _)| k == key) {
            return Err("repeated state flag".into());
        }
        flags.push((key, positive));
    }
    Ok(flags)
}

fn flag<'n>(s: &Source<'_>, class: Node<'n>, name: &str, fields: &[Node<'n>]) -> Result<Node<'n>> {
    let mut values = BTreeSet::new();
    let mut initialized = false;
    let mut reader = None;
    for &access in fields {
        if !s.is(access, "attribute", name) || !s.is(access, "object", "self") {
            continue;
        }
        let parent = access.parent().ok_or("missing flag context")?;
        let f = enclosing(access, "function_definition").ok_or("class-level state")?;
        if f.parent() != class.child_by_field_name("body") {
            return Err("indirect flag access".into());
        }
        match parent.kind() {
            "assignment" if parent.child_by_field_name("left") == Some(access) => {
                let value = s.get(field(parent, "right")?);
                if !matches!(value, "True" | "False") {
                    return Err("non-boolean assignment to status flag".into());
                }
                values.insert(value);
                if s.is(f, "name", "__init__") {
                    if initialized
                        || parent.parent().and_then(|n| n.parent()) != f.child_by_field_name("body")
                    {
                        return Err("ambiguous status flag initialization".into());
                    }
                    initialized = true;
                }
            }
            "return_statement" if body(f)? == [parent] && s.is(f, "parameters", "(self)") => {
                plain(s, f)?;
                if reader.replace(f).is_some() {
                    return Err("multiple readers for a state flag".into());
                }
            }
            "delete_statement"
            | "augmented_assignment"
            | "pattern_list"
            | "list_pattern"
            | "tuple_pattern"
            | "for_statement"
            | "for_in_clause"
            | "as_pattern_target" => return Err("unsupported flag mutation".into()),
            _ => {}
        }
    }
    if !initialized || values.len() != 2 {
        return Err("need observed declarations of both flag values".into());
    }
    reader.ok_or_else(|| "status flag is missing an independent reader".into())
}

pub(super) fn forward<'s>(plan: &mut Build<'s>, class: Node<'s>) -> Result<Node<'s>> {
    let s = plan.src;
    let goal = &plan.proof;
    if class.parent() != Some(s.root())
        || class.child_by_field_name("superclasses").is_some()
        || !s.is(class, "name", &goal.owner)
        || hierarchy::class(s, s.root(), &goal.owner) != Some(class)
        || has(s, class, &goal.name)
        // An annotation in a new signature uses the class scope. The
        // bodies and return annotations of sibling methods are disjoint.
        || !builtin_at(s, "bool", field(class,"name")?)
        || nodes(class, "identifier").any(|n| {
            matches!(
                s.get(n),
                "__setattr__"
                    | "__getattr__"
                    | "__slots__"
                    | "__getattribute__"
                    | "setattr"
                    | "delattr"
                    | "__dict__"
            )
        })
    {
        return Err("status queries require a unique class with direct attributes".into());
    }
    let mut guards = Vec::new();
    let mut flags = None;
    for f in statements(field(class, "body")?)
        .into_iter()
        .filter(|v| v.kind() == "function_definition")
    {
        let steps = body(f)?;
        let [guard, effects @ ..] = steps.as_slice() else {
            continue;
        };
        if guard.kind() != "if_statement" || effects.is_empty() {
            continue;
        }
        let consequence = statements(field(*guard, "consequence")?);
        if !matches!(consequence.as_slice(),[r] if r.kind()=="return_statement" && r.named_child_count()==0)
        {
            continue;
        }
        if guard.child_by_field_name("alternative").is_some() {
            return Err("ambiguous status guard".into());
        }
        plain(s, f)?;
        if hierarchy::member(s, class, s.get(field(f, "name")?)) != Some(f) {
            return Err("ambiguous guarded method".into());
        }
        let condition = permit(s, field(*guard, "condition")?)?;
        if flags.as_ref().is_some_and(|before| before != &condition)
            || !effects.iter().any(|&n| {
                nodes(n, "augmented_assignment")
                    .chain(nodes(n, "assignment"))
                    .any(|write| {
                        write
                            .child_by_field_name("left")
                            .is_some_and(|lhs| s.get(lhs).starts_with("self."))
                    })
            })
            || !s.get(field(f, "parameters")?).starts_with("(self,")
                && !s.is(f, "parameters", "(self)")
            || guards.len() >= 16
        {
            return Err("different or uncertain state mutation guards".into());
        }
        guards.push(*guard);
        flags = Some(condition);
    }
    if guards.len() < 2 {
        return Err("need the same guard on at least two state mutations".into());
    }
    let flags = flags.ok_or("missing status condition")?;
    let fields = nodes(class, "attribute").collect::<Vec<_>>();
    let mut readers = Vec::new();
    let mut tests = Vec::new();
    for &(name, positive) in &flags {
        readers.push(flag(s, class, name, &fields)?);
        let op = if positive { "" } else { "not " };
        tests.push(format!("{op}self.{name}"));
    }
    let last = *readers
        .iter()
        .max_by_key(|n| n.end_byte())
        .ok_or("missing readers")?;
    for n in guards {
        s.check_reachable(n)?;
        plan.proof
            .uses
            .push(("shared early return", n.start_position().row + 1));
    }
    for n in readers {
        plan.proof
            .uses
            .push(("boolean accessor", n.start_position().row + 1));
    }
    let nl = plan.nl;
    let indent = s.indent(last)?;
    let deeper = s.indent(body(last)?[0])?;
    s.line(last)?;
    let expression = tests.join(" and ");
    let code = format!(
        "{nl}{nl}{indent}def {}(self) -> bool:{nl}{deeper}return {expression}",
        plan.proof.name
    );
    plan.insert(last, "invert common guard", last.end_byte(), code)?;
    field(last, "name")
}
