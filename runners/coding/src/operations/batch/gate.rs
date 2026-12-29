//! Recover the non-authorizing result and final invalidation predicate of
//! the method that gates a reviewed selection.
use super::*;

pub(super) struct Gate<'s> {
    pub input: &'s str,
    pub field: &'s str,
    pub states: BTreeSet<&'s str>,
    pub fixed: BTreeSet<&'s str>,
    pub snapshot: &'s str,
    pub store: &'s str,
    pub subject: &'s str,
    pub paused: &'s str,
    pub cursor: &'s str,
}

fn source<'s>(s: &Source<'s>, n: Node<'_>) -> Result<&'s str> {
    if n.kind() != "attribute" || !s.is(n, "object", "self") {
        return Err("expected a direct instance field".into());
    }
    public(s.get(field(n, "attribute")?))
}

pub(super) fn bind<'s>(
    s: &Source<'s>,
    g: &mut Evidence,
    class: Node<'_>,
    gate: Node<'_>,
) -> Result<Gate<'s>> {
    let sig = Signature::read(s, gate)?;
    if sig.positional != ["self"] || sig.keys.len() != 1 || !sig.defaults.is_empty() {
        return Err("expected a decision with one required keyword".into());
    }
    let body = field(gate, "body")?;
    let stmts = statements(body);
    let [.., guard, result] = stmts.as_slice() else {
        return Err("empty decision method".into());
    };
    if result.kind() != "return_statement"
        || guard.kind() != "if_statement"
        || guard.child_by_field_name("alternative").is_some()
    {
        return Err("expected a final state check and a result".into());
    }
    s.check_reachable(*result)?;
    let output = result
        .named_child(0)
        .filter(|n| n.kind() == "dictionary")
        .ok_or("expected decision fields")?;
    let mut fixed = BTreeSet::new();
    let mut choice = None;
    for pair in statements(output) {
        let k = public(fields::key(s, pair)?)?;
        let v = field(pair, "value")?;
        if v.kind() == "identifier" && choice.is_none() {
            choice = Some((k, public(s.get(v))?));
        } else if literal(s, v)? != "none" || !fixed.insert(k) {
            return Err("expected one variable decision with fixed inert fields".into());
        }
    }
    let (key, choice) = choice.ok_or("missing requested decision field")?;
    let [set] = statements(field(*guard, "consequence")?)[..] else {
        return Err("ambiguous veto".into());
    };
    let (name, value) = tail::assignment(set).ok_or("expected a veto of the decision")?;
    let fallback = literal(s, value)?;
    if s.get(name) != choice || fixed.contains(key) || key == "authority" {
        return Err("the selected state must differ from the veto".into());
    }
    let mut states = BTreeSet::new();
    for id in nodes(body, "identifier").filter(|&id| s.get(id) == choice && tail::declares(id)) {
        let stmt = id
            .parent()
            .and_then(|p| p.parent())
            .ok_or("missing decision assignment")?;
        let (lhs, rhs) = tail::assignment(stmt).ok_or("expected a literal decision label")?;
        if id != lhs {
            return Err("unexpected assignment to the decision".into());
        }
        let state = literal(s, rhs)?;
        if state != fallback {
            s.check_reachable(stmt)?;
            states.insert(state);
        }
    }
    if states.is_empty() || states.len() > 16 {
        return Err("expected one to sixteen eligible decisions".into());
    }
    let test = field(*guard, "condition")?;
    let pause = field(test, "left")?;
    let cmp = field(test, "right")?;
    if test.kind() != "boolean_operator"
        || !s.is(test, "operator", "or")
        || !s.is(pause, "arguments", "()")
        || cmp.kind() != "comparison_operator"
    {
        return Err("expected a pause check followed by a state comparison".into());
    }
    let paused = source(s, field(pause, "function")?)?;
    let read_pause = tail::method(s, g, class, paused)?;
    if !s.is(read_pause, "parameters", "(self)") {
        return Err("unexpected pause predicate".into());
    }
    let [later, earlier] = statements(cmp)[..] else {
        return Err("chained snapshot check".into());
    };
    let read = field(later, "value")?;
    let id = public(s.get(field(earlier, "value")?))?;
    let cursor = literal(s, field(earlier, "subscript")?)?;
    if later.kind() != "subscript"
        || earlier.kind() != "subscript"
        || literal(s, field(later, "subscript")?)? != cursor
        || s.text[later.end_byte()..earlier.start_byte()].trim() != "!="
        || s.get(assigned(s, gate, *guard, id)?) != s.get(read)
        || read.kind() != "call"
    {
        return Err("snapshot reads do not agree".into());
    }
    let operation = field(read, "function")?;
    let store = source(s, field(operation, "object")?)?;
    let method = public(s.get(field(operation, "attribute")?))?;
    let [arg] = statements(field(read, "arguments")?)[..] else {
        return Err("expected one resource".into());
    };
    let subject = source(s, arg)?;
    let snapshot = s.get(read);
    if snapshot != format!("self.{store}.{method}(self.{subject})") {
        return Err("expected a simple current state read".into());
    }
    Ok(Gate {
        input: sig.keys[0],
        field: key,
        states,
        fixed,
        snapshot,
        store,
        subject,
        paused,
        cursor,
    })
}
