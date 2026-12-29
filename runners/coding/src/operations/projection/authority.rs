//! Bind the caller's current() policy to the actor and version on its
//! actual returned record. Reuse that check at runtime without modifying it.
use super::*;

#[derive(serde::Serialize, Eq, PartialEq)]
pub(super) struct Lease {
    pub line: usize,
    pub action: String,
    record: String,
    gate: String,
}

pub(super) fn record<'s>(s: &Source<'s>, typ: &str) -> Result<BTreeMap<&'s str, &'s str>> {
    let cls = one(
        nodes(s.root(), "class_definition").filter(|&n| s.is(n, "name", typ)),
        typ,
    )?;
    let decorated = cls.parent().ok_or("missing record declaration")?;
    if decorated.kind() != "decorated_definition"
        || decorated.parent() != Some(s.root())
        || cls.child_by_field_name("superclasses").is_some()
        || decorated.named_child_count() != 2
        || !matches!(
            s.get(decorated.named_child(0).ok_or("missing decorator")?),
            "@dataclass(frozen=True)" | "@dataclass(frozen=True, eq=False)"
        )
    {
        return Err(format!("expected a frozen record {typ}"));
    }
    let mut fields = BTreeMap::new();
    for item in statements(field(cls, "body")?) {
        let assignment = item.named_child(0).ok_or("expected a field")?;
        let key = name(s, field(assignment, "left")?)?;
        if assignment.kind() != "assignment"
            || fields
                .insert(key, s.get(field(assignment, "type")?))
                .is_some()
        {
            return Err(format!("ambiguous record {typ}"));
        }
    }
    Ok(fields)
}

// A call used for logging, negated, or optional cannot prove admission. The
// one supported exception is a dispatch guard for unrelated action types.
fn requires_action(
    s: &Source<'_>,
    scope: &Scope,
    gate: Node<'_>,
    predicate: Node<'_>,
) -> Result<()> {
    let body = field(gate, "body")?;
    let ret = one(nodes(body, "return_statement"), "admission result")?;
    let mut part = predicate
        .parent()
        .filter(|n| n.kind() == "call")
        .ok_or("expected an action predicate")?;
    let receiver = field(predicate, "object")?;
    let error = "action eligibility must be required for this provider";
    if ret.parent() != Some(body) || statements(body) != [ret] {
        return Err(error.into());
    }
    loop {
        let parent = part.parent().ok_or(error)?;
        if parent == ret {
            return Ok(());
        }
        match parent.kind() {
            "parenthesized_expression" => (),
            "boolean_operator" if s.is(parent, "operator", "and") => (),
            "boolean_operator"
                if s.is(parent, "operator", "or") && field(parent, "right")? == part =>
            {
                let negation = ungroup(field(parent, "left")?);
                let test = negation.named_child(0).ok_or(error)?;
                if negation.kind() != "not_operator" || !s.is(test, "function", "isinstance") {
                    return Err(error.into());
                }
                let [obj, base] = children(field(test, "arguments")?)[..] else {
                    return Err(error.into());
                };
                if s.get(obj) != s.get(receiver) || s.get(base) != scope.base {
                    return Err(error.into());
                }
                stable(s, s.root(), &["isinstance"])?;
                let import = member_import(s, &scope.base, &module(&scope.parent)?)?;
                if import.parent() != Some(s.root()) || import.end_byte() >= gate.start_byte() {
                    return Err(error.into());
                }
            }
            _ => return Err(error.into()),
        }
        part = parent;
    }
}

pub(super) fn inspect(s: &Source<'_>, g: &Goal, scope: &Scope) -> Result<Lease> {
    let cls = top(s, "class_definition", &g.owner)?;
    let current = method(s, cls, &g.current)?;
    let body = field(current, "body")?;
    let returns = one(nodes(body, "return_statement"), "current binding return")?;
    let result = returns.named_child(0).ok_or("missing current binding")?;
    if !s.is(current, "parameters", "(self)")
        || !s.is(result, "object", "self")
        || returns.parent() != Some(body)
        || returns.next_named_sibling().is_some()
    {
        return Err("expected a direct current binding".into());
    }
    let binding = s.get(result);
    let actor = format!("{binding}.{}", g.actor);
    let check = one(
        nodes(body, "call").filter(|&n| {
            s.is(n, "arguments", &format!("({actor})"))
                && n.parent().is_some_and(|p| p.kind() == "not_operator")
        }),
        "binding admission check",
    )?;
    let branch = enclosing(check, "if_statement").ok_or("missing admission branch")?;
    let test = field(branch, "condition")?;
    let comparison = ungroup(field(test, "right")?);
    if branch.parent() != Some(body)
        || !s.is(test, "left", binding)
        || !s.is(test, "operator", "and")
        || !s.is(comparison, "operator", "or")
        || field(comparison, "right")? != check.parent().ok_or("missing admission denial")?
        || branch.child_by_field_name("alternative").is_some()
    {
        return Err("expected a binding guarded by expiry and admission".into());
    }
    let func = field(check, "function")?;
    let gate = name(s, field(func, "attribute")?)?;
    let permission = method(s, cls, gate)?;
    let actor_value = name(
        s,
        field(permission, "parameters")?
            .named_child(1)
            .ok_or("missing admission actor")?,
    )?;
    let action = one(
        nodes(permission, "call").filter_map(|call| {
            let receiver = call
                .child_by_field_name("function")?
                .child_by_field_name("object")?;
            if !s.is(receiver, "object", "self")
                || !s.is(call, "arguments", &format!("({actor_value})"))
            {
                return None;
            }
            receiver.child_by_field_name("attribute")
        }),
        "action eligibility check",
    )?;
    let predicate = action
        .parent()
        .and_then(|p| p.parent())
        .ok_or("missing action eligibility method")?;
    requires_action(s, scope, permission, predicate)?;
    if let Some(readers) = &g.readers {
        if !s.is(predicate, "attribute", &readers.permission) {
            return Err("reader must reuse the owner's action eligibility predicate".into());
        }
    }

    let [deny] = statements(field(branch, "consequence")?)[..] else {
        return Err("expected a single invalidation".into());
    };
    let clear = deny.named_child(0).ok_or("missing binding invalidation")?;
    let setter = field(clear, "function")?;
    if !s.is(func, "object", "self")
        || !s.is(setter, "object", "self")
        || !s.is(clear, "arguments", "(None)")
    {
        return Err("denial must invalidate the binding".into());
    }
    let assign = method(s, cls, name(s, field(setter, "attribute")?)?)?;
    let param = name(
        s,
        field(assign, "parameters")?
            .named_child(1)
            .ok_or("missing binding parameter")?,
    )?;
    let write = one(
        nodes(assign, "assignment").filter(|&n| s.is(n, "left", binding)),
        "binding assignment",
    )?;
    let value = field(write, "right")?;
    let [call, condition, none] = children(value)[..] else {
        return Err("expected a conditional binding".into());
    };
    let version = format!("self.{}", g.version);
    let tick = one(
        nodes(assign, "augmented_assignment").filter(|&n| {
            s.is(n, "left", &version) && s.is(n, "operator", "+=") && s.is(n, "right", "1")
        }),
        "binding version advance",
    )?;
    if value.kind() != "conditional_expression"
        || s.get(condition) != param
        || s.get(none) != "None"
        || tick.end_byte() >= write.start_byte()
        || tick.parent().and_then(|p| p.parent()) != assign.child_by_field_name("body")
    {
        return Err("expected a fresh binding version or an empty binding".into());
    }
    let record_name = name(s, field(call, "function")?)?;
    let fields = record(s, record_name)?;
    let actor_type = fields
        .get(g.actor.as_str())
        .ok_or("missing actor on the binding")?;
    let args = children(field(call, "arguments")?);
    let decl = one(
        nodes(s.root(), "class_definition").filter(|&n| s.is(n, "name", record_name)),
        "binding record",
    )?;
    let names = statements(field(decl, "body")?);
    let matches = |key: &str, text: &str| {
        names.iter().zip(&args).any(|(&n, &arg)| {
            n.named_child(0).is_some_and(|f| s.is(f, "left", key)) && s.get(arg) == text
        })
    };
    if !matches(&g.actor, param)
        || !matches(&g.version, &version)
        || fields.get(g.version.as_str()) != Some(&"int")
        || record(s, actor_type)?.get(g.endpoint.as_str()) != Some(&"str")
    {
        return Err("version or destination does not reach the returned record".into());
    }
    Ok(Lease {
        line: check.start_position().row + 1,
        action: name(s, action)?.into(),
        record: record_name.into(),
        gate: gate.into(),
    })
}
