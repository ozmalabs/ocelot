//! The planner adds one result to the selector. The preview uses a
//! separate validator of the same selection. Infer their common projection.
use super::*;

pub(super) struct Selection<'s> {
    pub name: &'s str,
    pub signature: Signature<'s>,
    pub result: &'s str,
    pub pins: &'s str,
    pub fixed: BTreeSet<&'s str>,
    pub fields: BTreeSet<&'s str>,
}

fn check_source(a: &Signature<'_>, gate: &Gate<'_>) -> Result<()> {
    if a.positional != [gate.store, gate.subject] {
        return Err("selector and gate use different resources".into());
    }
    Ok(())
}

pub(super) fn selector<'s>(
    s: &Source<'s>,
    g: &mut Evidence,
    f: Node<'_>,
    gate: &Gate<'_>,
) -> Result<Selection<'s>> {
    let signature = Signature::read(s, f)?;
    check_source(&signature, gate)?;
    let result = returned(s, f)?;
    let [spread, extra] = statements(result)[..] else {
        return Err("expected an extension of a selection".into());
    };
    if result.kind() != "dictionary" || spread.kind() != "dictionary_splat" {
        return Err("expected the original selection with one added field".into());
    }
    let id = public(
        s.get(spread)
            .strip_prefix("**")
            .ok_or("missing selection")?,
    )?;
    let field_name = public(fields::key(s, extra)?)?;
    let input = assigned(s, f, result, id)?;
    let name = public(s.get(field(input, "function")?))?;
    let picker = local(s, g, name)?;
    let sig = Signature::read(s, picker)?;
    check_source(&sig, gate)?;
    let pins = signature.extra(&sig)?;
    sig.forwarding(s, f, input)?;
    let output = returned(s, picker)?;
    if output.kind() != "dictionary" {
        return Err("expected a named selection result".into());
    }
    let mut fixed = BTreeSet::new();
    let mut fields = BTreeSet::new();
    for pair in statements(output) {
        let key = public(fields::key(s, pair)?)?;
        let value = field(pair, "value")?;
        if !fields.insert(key) || key == field_name {
            return Err("repeated selection field".into());
        }
        if literal(s, value).ok() == Some("none") {
            fixed.insert(key);
        }
    }
    if gate.fixed != fixed || (fields.contains("authority") && !fixed.contains("authority")) {
        return Err("the selection and gate have different inert fields".into());
    }
    if !nodes(f, "subscript").any(|n| s.is(n, "value", pins))
        || !nodes(f, "if_statement").any(|n| {
            rejects(n)
                && n.child_by_field_name("condition").is_some_and(|cmp| {
                    let [second, prior] = statements(cmp)[..] else {
                        return false;
                    };
                    s.get(second) == s.get(input)
                        && s.get(prior) == id
                        && s.text[second.end_byte()..prior.start_byte()].trim() == "!="
                        && cmp.start_byte() > input.end_byte()
                })
        })
    {
        return Err("expected a planner with per-key reviews and a separate recheck".into());
    }
    Ok(Selection {
        name,
        signature: sig,
        result: field_name,
        pins,
        fixed,
        fields,
    })
}

fn rejects(n: Node<'_>) -> bool {
    n.kind() == "if_statement"
        && n.child_by_field_name("alternative").is_none()
        && n.child_by_field_name("consequence").is_some_and(
            |b| matches!(statements(b).as_slice(), [stmt] if stmt.kind() == "raise_statement"),
        )
}

pub(super) struct Projection<'s> {
    pub argument: &'s str,
    pub items: &'s str,
    pub key: &'s str,
    pub value: &'s str,
    pub validator: &'s str,
}

fn sub<'s>(s: &Source<'s>, n: Node<'_>, var: &str) -> Result<&'s str> {
    if n.kind() != "subscript" || !s.is(n, "value", var) || n.named_child_count() != 2 {
        return Err("expected a field of the selected row".into());
    }
    literal(s, field(n, "subscript")?)
}

pub(super) fn validated<'s>(
    s: &Source<'s>,
    checker: Node<'_>,
    a: &Signature<'s>,
    pick: &Selection<'s>,
) -> Result<Projection<'s>> {
    let result = returned(s, checker)?;
    let id = public(s.get(result))?;
    let read = assigned(s, checker, result, id)?;
    if !s.is(read, "function", pick.name) {
        return Err("preview must repeat the original selection".into());
    }
    pick.signature.forwarding(s, checker, read)?;
    let mut projections = vec![];
    for (local, comp) in assignments(checker)? {
        if comp.kind() != "dictionary_comprehension" || comp.start_byte() < read.end_byte() {
            continue;
        }
        let [pair, source] = statements(comp)[..] else {
            continue;
        };
        if !s.is(field(source, "right")?, "value", id) {
            continue;
        }
        let row = public(s.get(field(source, "left")?))?;
        let items = sub(s, field(source, "right")?, id)?;
        let key = sub(s, field(pair, "key")?, row)?;
        let value = sub(s, field(pair, "value")?, row)?;
        if !pick.fields.contains(items) || pick.fixed.contains(items) || key == value {
            return Err("invalid projection of selected rows".into());
        }
        for stmt in statements(field(checker, "body")?)
            .into_iter()
            .filter(|&n| rejects(n))
        {
            if stmt.start_byte() < comp.end_byte() {
                continue;
            }
            let mut tests = vec![];
            split(s, field(stmt, "condition")?, &mut tests)?;
            for cmp in tests {
                let [lhs, rhs] = statements(cmp)[..] else {
                    continue;
                };
                let arg = s.get(lhs);
                if cmp.kind() == "comparison_operator"
                    && a.keys.contains(&arg)
                    && !pick.signature.keys.contains(&arg)
                    && s.get(rhs) == s.get(local)
                    && s.text[lhs.end_byte()..rhs.start_byte()].trim() == "!="
                    && assigned(s, checker, cmp, s.get(local))? == comp
                {
                    s.check_reachable(stmt)?;
                    projections.push(Projection {
                        argument: arg,
                        items,
                        key,
                        value,
                        validator: s.get(field(checker, "name")?),
                    });
                }
            }
        }
    }
    if projections.len() != 1 {
        return Err("expected one check against a complete projection".into());
    }
    Ok(projections.pop().unwrap())
}

fn split<'n>(s: &Source<'_>, n: Node<'n>, terms: &mut Vec<Node<'n>>) -> Result<()> {
    let n = ungroup(n);
    if n.kind() == "boolean_operator" && s.is(n, "operator", "or") {
        split(s, field(n, "left")?, terms)?;
        split(s, field(n, "right")?, terms)?;
    } else {
        terms.push(n);
    }
    Ok(())
}
