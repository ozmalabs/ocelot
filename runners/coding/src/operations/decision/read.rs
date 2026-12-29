//! Infer the result vocabulary of a reader and the snapshot/pause check
//! used by another instance method. No code is taken from a test fixture.
use super::*;

pub(super) struct Reader {
    pub key: String,
    pub states: BTreeSet<String>,
    pub fields: BTreeSet<String>,
    pub constants: BTreeMap<String, String>,
    pub parameter: String,
    pub store: String,
    pub subject: String,
    pub snapshot: String,
    pub paused: String,
}

impl Reader {
    pub fn output(&self, key: &str, value: &str) -> String {
        let mut attrs = vec![format!("'{key}': {value}")];
        for (name, fixed) in &self.constants {
            attrs.push(format!("'{name}': '{fixed}'"));
        }
        format!("{{{}}}", attrs.join(", "))
    }
}

pub(super) fn on_self<'s>(s: &Source<'s>, n: Node<'_>) -> Result<&'s str> {
    if n.kind() != "attribute" || !s.is(n, "object", "self") {
        return Err("expected a direct instance attribute".into());
    }
    public(s.get(field(n, "attribute")?))
}

fn observe<'s>(
    s: &Source<'s>,
    g: &mut Evidence,
    f: Node<'_>,
) -> Result<(&'s str, &'s str, &'s str, &'s str)> {
    let snapshot = g.one(
        "initial state read",
        statements(field(f, "body")?)
            .into_iter()
            .filter_map(|stmt| {
                let (_, rhs) = tail::assignment(stmt)?;
                let target = rhs.child_by_field_name("function")?;
                let object = target.child_by_field_name("object")?;
                (rhs.kind() == "call" && on_self(s, object).is_ok()).then_some(rhs)
            }),
    )?;
    let read = field(snapshot, "function")?;
    let store = on_self(s, field(read, "object")?)?;
    let method = public(s.get(field(read, "attribute")?))?;
    let [arg] = statements(field(snapshot, "arguments")?)[..] else {
        return Err("expected a snapshot of one instance member".into());
    };
    let subject = on_self(s, arg)?;
    let paused = g.one(
        "pause predicate in the reader",
        nodes(f, "if_statement").filter_map(|stmt| {
            let test = stmt.child_by_field_name("condition")?;
            let func = test.child_by_field_name("function")?;
            (test.kind() == "call" && on_self(s, func).is_ok() && s.is(test, "arguments", "()"))
                .then_some(func)
        }),
    )?;
    Ok((store, subject, method, on_self(s, paused)?))
}

fn stable(
    s: &Source<'_>,
    g: &mut Evidence,
    class: Node<'_>,
    target: &str,
    r: &Reader,
    key: &str,
) -> Result<()> {
    let guard = tail::method(s, g, class, &r.paused)?;
    tail::supported(s, guard)?;
    if s.get(field(guard, "parameters")?) != "(self)"
        || !nodes(guard, "return_statement")
            .any(|n| n.parent() == guard.child_by_field_name("body"))
        || nodes(guard, "assignment").any(|n| {
            n.child_by_field_name("left")
                .is_none_or(|lhs| lhs.kind() != "identifier")
        })
        || nodes(guard, "augmented_assignment").next().is_some()
    {
        return Err("expected a zero-argument pause reader".into());
    }
    let check = g.one(
        "precedent for the final stability check",
        nodes(class, "if_statement").filter(|&stmt| {
            let Some(f) = enclosing(stmt, "function_definition") else {
                return false;
            };
            if s.is(f, "name", target) || f.parent() != class.child_by_field_name("body") {
                return false;
            }
            let Some(test) = stmt.child_by_field_name("condition") else {
                return false;
            };
            let Ok(body) = field(f, "body") else {
                return false;
            };
            if stmt.parent() != Some(body)
                || stmt.child_by_field_name("alternative").is_some()
                || !stmt.child_by_field_name("consequence").is_some_and(|b| {
                    matches!(statements(b).as_slice(), [n] if matches!(n.kind(), "raise_statement" | "return_statement"))
                })
            {
                return false;
            }
            statements(body).iter().any(|&n| {
                let Some((name, read)) = tail::assignment(n) else {
                    return false;
                };
                n.start_byte() < stmt.start_byte()
                    && !nodes(body, "identifier").any(|id| {
                        id != name && s.get(id) == s.get(name) && tail::declares(id)
                    })
                    && s.get(read) == r.snapshot
                    && s.get(test).replace('"', "'")
                        == format!(
                            "self.{}() or {}['{key}'] != {}['{key}']",
                            r.paused,
                            r.snapshot,
                            s.get(name)
                        )
            })
        }),
    )?;
    s.check_reachable(check)?;
    g.observe(
        "CodeStateGuard",
        &[
            ("snapshot", &r.snapshot),
            ("paused", &r.paused),
            ("key", key),
            ("line", &(check.start_position().row + 1).to_string()),
        ],
    )
}

fn values(s: &Source<'_>, f: Node<'_>, name: &str) -> Option<BTreeSet<String>> {
    let mut states = BTreeSet::new();
    for id in nodes(f, "identifier").filter(|&n| s.get(n) == name && tail::declares(n)) {
        let stmt = id.parent()?.parent()?;
        let (left, rhs) = tail::assignment(stmt)?;
        if id != left {
            return None;
        }
        states.insert(literal(s, rhs).ok()?.to_owned());
    }
    (states.len() >= 2).then_some(states)
}

pub(super) fn bind(
    s: &Source<'_>,
    g: &mut Evidence,
    class: Node<'_>,
    f: Node<'_>,
    target: &str,
    watch: &str,
) -> Result<Reader> {
    tail::supported(s, f)?;
    let params = tail::parameters(s, f)?;
    let ["self", parameter] = params.as_slice() else {
        return Err("expected one keyword input on the status reader".into());
    };
    public(parameter)?;
    if s.get(field(f, "parameters")?) != format!("(self, *, {parameter})")
        || [
            "report",
            "choice",
            "snapshot",
            "available",
            "covered",
            "set",
            "any",
        ]
        .contains(parameter)
    {
        return Err("expected a required, unshadowed keyword input".into());
    }
    let output = g.one(
        "dictionary returned by the reader",
        nodes(f, "return_statement"),
    )?;
    if output.parent() != f.child_by_field_name("body") || output.named_child_count() != 1 {
        return Err("expected one direct result dictionary".into());
    }
    let ret = output.named_child(0).ok_or("missing status dictionary")?;
    s.check_reachable(output)?;
    if ret.kind() != "dictionary" {
        return Err("expected a dictionary of named facts".into());
    }
    let mut signal = None;
    let mut fields = BTreeSet::new();
    let mut constants = BTreeMap::new();
    for pair in statements(ret) {
        let field_name = public(fields::key(s, pair)?)?;
        if !fields.insert(field_name.to_owned()) {
            return Err("repeated status field".into());
        }
        let value = field(pair, "value")?;
        if value.kind() == "identifier" {
            if let Some(states) = values(s, f, s.get(value)) {
                if signal.replace((field_name.to_owned(), states)).is_some() {
                    return Err("ambiguous status vocabulary".into());
                }
            } else {
                let id = fields::binding(s, value, s.get(value))?;
                if id.start_byte() >= output.start_byte() {
                    return Err("late status field".into());
                }
            }
        } else if literal(s, value)? == "none" {
            constants.insert(field_name.to_owned(), "none".into());
        } else {
            return Err("only inert constants can be carried into a decision".into());
        }
    }
    let (key, states) = signal.ok_or("missing a status field with literal alternatives")?;
    let (store, subject, reader, paused) = observe(s, g, f)?;
    let snapshot = format!("self.{store}.{reader}(self.{subject})");
    let result = Reader {
        key,
        states,
        fields,
        constants,
        parameter: (*parameter).into(),
        store: store.into(),
        subject: subject.into(),
        snapshot,
        paused: paused.into(),
    };
    // Only a structural read contract. Dynamic dispatch is still reviewed.
    for call in nodes(f, "call") {
        let name = s.get(field(call, "function")?);
        if s.get(call) != result.snapshot
            && s.get(call) != format!("self.{paused}()")
            && !matches!(name, "tuple" | "type" | "bool" | "len" | "set")
            && !(name.ends_with(".get")
                && field(call, "function")?
                    .child_by_field_name("object")
                    .is_some_and(|n| n.kind() == "identifier"))
        {
            return Err(format!("unrecognized read operation {name}"));
        }
    }
    for n in nodes(f, "assignment") {
        if field(n, "left")?.kind() != "identifier" {
            return Err("status method writes through an attribute or item".into());
        }
    }
    if nodes(f, "augmented_assignment").next().is_some() {
        return Err("status method contains an update".into());
    }
    stable(s, g, class, target, &result, watch)?;
    Ok(result)
}
