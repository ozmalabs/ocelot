//! Locate the route from a filtered claim table to the concrete per-slot
//! data passed to the renderer. Only a renderer asking for a slot will
//! evaluate the new provider. Check the same binding again after the call.
use super::*;

#[derive(serde::Serialize, Eq, PartialEq)]
pub(super) struct Channel {
    pub keyword: String,
    index: String,
    table: String,
    filtered: String,
    subject: String,
    control: String,
    receiver: String,
    claims: String,
    action: String,
    authority: String,
}

fn render<'n>(s: &'n Source<'_>, g: &Goal, scope: &Scope) -> Result<(Node<'n>, Node<'n>)> {
    let host = top(s, "class_definition", &g.host)?;
    let entry = method(s, host, &g.entry)?;
    let source = member_import(s, &g.render, &module(&scope.view)?)?;
    let call = one(
        nodes(entry, "call").filter(|&n| s.is(n, "function", &g.render)),
        "renderer call",
    )?;
    let stmt = enclosing(call, "expression_statement").ok_or("expected renderer assignment")?;
    if source.parent() != Some(s.root())
        || source.end_byte() >= host.start_byte()
        || stmt.parent() != entry.child_by_field_name("body")
        || call.parent().is_none_or(|p| {
            p.kind() != "assignment" || p.child_by_field_name("right") != Some(call)
        })
    {
        return Err("expected direct projection through a sibling renderer".into());
    }
    s.check_reachable(call)?;
    Ok((entry, call))
}

fn argument<'n>(s: &Source<'_>, call: Node<'n>, key: &str) -> Result<Node<'n>> {
    one(
        children(field(call, "arguments")?)
            .into_iter()
            .filter(|&n| n.kind() == "keyword_argument" && s.is(n, "name", key)),
        key,
    )
}

fn instance<'s>(s: &Source<'s>, n: Node<'_>) -> Result<&'s str> {
    if !s.is(n, "object", "self") {
        return Err("expected an instance member".into());
    }
    name(s, field(n, "attribute")?)
}

fn assigned<'n>(s: &Source<'_>, m: Node<'n>, target: &str) -> Result<Node<'n>> {
    let assign = one(
        nodes(m, "assignment").filter(|&n| s.is(n, "left", target)),
        target,
    )?;
    field(assign, "right")
}

fn claim_record(s: &Source<'_>, g: &Goal, action: &str) -> Result<String> {
    let mut records = vec![];
    for node in nodes(s.root(), "class_definition") {
        let typ = name(s, field(node, "name")?)?;
        if let Ok(fields) = authority::record(s, typ) {
            if fields.len() == 3
                && fields.get(g.version.as_str()) == Some(&"int")
                && fields.contains_key(action)
            {
                let binding = one(
                    fields.keys().filter(|&&v| v != g.version && v != action),
                    "claim authority",
                )?;
                records.push(public(binding)?.to_owned());
            }
        }
    }
    one(
        records.into_iter(),
        "claim record with a version and action",
    )
}

pub(super) fn inspect(s: &Source<'_>, g: &Goal, scope: &Scope) -> Result<Channel> {
    let (entry, call) = render(s, g, scope)?;
    let target = field(argument(s, call, &g.audience)?, "value")?;
    if !s.is(target, "attribute", &g.audience) {
        return Err("renderer does not receive the endpoint audience".into());
    }
    let receiver = name(s, field(target, "object")?)?;
    let endpoint = assigned(s, entry, receiver)?;
    let index = instance(s, field(endpoint, "value")?)?;
    let subject = name(s, field(endpoint, "subscript")?)?;
    if !children(field(entry, "parameters")?)
        .iter()
        .any(|&p| s.get(p) == subject)
    {
        return Err("the endpoint must be selected by the caller".into());
    }
    let control = one(
        nodes(entry, "call").filter_map(|check| {
            let [who, key, flag] = children(check.child_by_field_name("arguments")?)[..] else {
                return None;
            };
            if s.get(who) != subject
                || key.kind() != "identifier"
                || flag.kind() != "true"
                || enclosing(check, "dictionary_comprehension").is_none()
            {
                return None;
            }
            instance(s, check.child_by_field_name("function")?).ok()
        }),
        "control eligibility check",
    )?;
    method(s, top(s, "class_definition", &g.host)?, control)?;
    let invoke = one(
        nodes(entry, "call").filter(|&n| {
            n.child_by_field_name("function")
                .is_some_and(|f| s.is(f, "attribute", &g.limits))
        }),
        "per-slot provider",
    )?;
    let reference = field(field(invoke, "function")?, "object")?;
    let action = name(s, field(reference, "attribute")?)?;
    let token = name(s, field(reference, "object")?)?;
    let authority = claim_record(s, g, action)?;
    let slot = name(
        s,
        field(invoke, "arguments")?
            .named_child(0)
            .ok_or("missing provider slot")?,
    )?;
    let hint = name(s, field(invoke.parent().ok_or("missing result")?, "left")?)?;
    let walk = enclosing(invoke, "for_statement").ok_or("expected a loop over selected claims")?;
    let [k, v] = children(field(walk, "left")?)[..] else {
        return Err("expected slot and claim bindings".into());
    };
    if s.get(k) != slot || s.get(v) != token || walk.end_byte() >= call.start_byte() {
        return Err("wrong slot or claim in provider loop".into());
    }
    let items = one(
        nodes(field(walk, "right")?, "attribute").filter(|&n| s.is(n, "attribute", "items")),
        "selected claims",
    )?;
    let claims = name(s, field(items, "object")?)?;
    let selected = assigned(s, entry, claims)?;
    if selected.kind() != "dictionary_comprehension" {
        return Err("missing filtered claims".into());
    }
    let predicate = one(nodes(selected, "if_clause"), "claim filter")?;
    let membership = one(
        nodes(predicate, "comparison_operator").filter(|n| {
            n.child_count() == 3
                && n.child(1).is_some_and(|op| s.get(op) == "==")
                && n.child(2).is_some_and(|p| s.get(p) == subject)
        }),
        "claim holder check",
    )?;
    let key = field(selected, "body")?;
    let vars = field(
        one(nodes(selected, "for_in_clause"), "claim iteration")?,
        "left",
    )?;
    let names = nodes(vars, "identifier")
        .map(|n| s.get(n))
        .collect::<Vec<_>>();
    if names.len() != 3
        || !s.is(key, "key", names[0])
        || !s.is(key, "value", names[2])
        || membership.child(0).is_none_or(|p| s.get(p) != names[1])
        || nodes(predicate, "boolean_operator").any(|n| !s.is(n, "operator", "and"))
    {
        return Err("the claim must belong to the selected destination".into());
    }
    let items = one(
        nodes(selected, "attribute").filter(|&n| s.is(n, "attribute", "items")),
        "live claim table",
    )?;
    let table = instance(s, field(items, "object")?)?;
    let stored = one(
        nodes(walk, "assignment").filter_map(|assign| {
            let left = assign.child_by_field_name("left")?;
            (left.kind() == "subscript"
                && s.is(left, "subscript", slot)
                && s.is(assign, "right", hint))
            .then_some(left)
        }),
        "per-slot adjustment map",
    )?;
    let filtered = name(s, field(stored, "value")?)?;
    if s.get(assigned(s, entry, filtered)?) != "{}" {
        return Err("expected fresh per-view adjustments".into());
    }
    let send = one(
        children(field(call, "arguments")?)
            .into_iter()
            .filter(|&p| p.kind() == "keyword_argument" && s.is(p, "value", filtered)),
        "adjustment argument",
    )?;
    let keyword = name(s, field(send, "name")?)?;
    let mut ids = BTreeSet::new();
    if [claims, filtered, receiver, subject]
        .iter()
        .any(|&v| !ids.insert(v) || v.starts_with("_row_") || v == g.callback())
    {
        return Err("colliding projection locals".into());
    }
    Ok(Channel {
        index: index.into(),
        table: table.into(),
        filtered: filtered.into(),
        subject: subject.into(),
        control: control.into(),
        receiver: receiver.into(),
        claims: claims.into(),
        action: action.into(),
        authority,
        keyword: keyword.into(),
    })
}

pub(super) fn route(s: &Source<'_>, plan: &Plan, installed: bool) -> Result<Piece> {
    let g = &plan.goal;
    let c = &plan.channel;
    let (entry, call) = render(s, g, &plan.scope)?;
    if &inspect(s, g, &plan.scope)? != c {
        return Err("renderer arguments no longer agree".into());
    }
    let callback = g.callback();
    let at = argument(s, call, &c.keyword)?;
    let start = enclosing(call, "expression_statement").ok_or("missing rendering site")?;
    if s.indent(start)? != "        "
        || !installed && nodes(entry, "identifier").any(|n| s.get(n) == callback)
    {
        return Err("expected an available callback at a plain rendering site".into());
    }
    stable(s, s.root(), &["getattr"])?;
    let reader = g.reader();
    let option = &g.option;
    let audience = &g.audience;
    let eligible = &g.eligible;
    let version = &g.version;
    let actor = &g.actor;
    let destination = &g.endpoint;
    let current = &g.current;
    let operation = &plan.lease.action;
    let Channel {
        index,
        table,
        filtered,
        subject,
        control,
        receiver,
        claims,
        action,
        authority,
        ..
    } = c;
    let text = format!(
        r#"        def {callback}(_row_slot):
            if {receiver}.{audience} != '{eligible}' or _row_slot not in {filtered}:
                return None
            _row_claim = {claims}.get(_row_slot)
            if _row_claim is None or getattr(_row_claim.{action}, '_{option}', None) is None:
                return None

            def _row_binding():
                _row_owner = _row_claim.{authority}
                _row_active = _row_owner.{current}()
                _row_live = self.{table}.get(_row_slot)
                if (_row_active is not None and _row_active.{version} == _row_claim.{version}
                        and _row_active.{actor}.{destination} == {subject}
                        and _row_owner.{operation} is _row_claim.{action}
                        and _row_live is not None and _row_live[0] == {subject} and _row_live[1] is _row_claim
                        and self.{index}.get({subject}) is {receiver} and {receiver}.{audience} == '{eligible}'
                        and self.{control}({subject}, _row_slot[0], True)):
                    return _row_active
                return None

            _row_selected = _row_binding()
            if _row_selected is None:
                return None
            _row_result = _row_claim.{action}.{reader}(_row_selected.{actor}, _row_slot)
            return _row_result if _row_binding() is _row_selected else None

"#
    );
    Ok(Piece::at(
        call,
        vec![
            Fragment::before(s.line(start)?.start, text),
            Fragment::before(at.start_byte(), format!("{callback}={callback}, ")),
        ],
    ))
}
