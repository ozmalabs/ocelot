//! An explicit request for additional serialization options, corroborated
//! by a rejected writer keyword. Keep the read path and file-opening
//! policy unchanged. A missing keyword by itself never warrants **kwargs.
use super::*;
use crate::repair::Reading;

fn rejection(reading: &Reading) -> Option<(&str, &'static str)> {
    let diagnostic = reading.diagnostics.get(reading.failed.first()?)?;
    if !reading
        .failed
        .iter()
        .all(|id| reading.diagnostics.get(id) == Some(diagnostic))
    {
        return None;
    }
    let (class, option) = diagnostic
        .strip_prefix("TypeError: ")?
        .strip_suffix('\'')?
        .split_once(".__init__() got an unexpected keyword argument '")?;
    let known = [
        "sort_keys",
        "indent",
        "ensure_ascii",
        "allow_nan",
        "check_circular",
        "separators",
        "skipkeys",
    ]
    .into_iter()
    .find(|&v| v == option)?;
    Some((public_name(class).ok()?, known))
}

pub(super) fn matches(proof: &Proof, reading: &Reading) -> bool {
    matches!(proof.effect,Effect::Writer(key) if rejection(reading)==Some((&proof.owner,key)))
}

pub(super) fn diagnosed(ticket: &str, reading: &Reading) -> Option<Proof> {
    let (owner, option) = rejection(reading)?;
    requested(ticket, owner).then(|| Proof {
        owner: owner.into(),
        name: "kwargs".into(),
        effect: Effect::Writer(option),
        uses: vec![],
    })
}

pub(super) fn requested(ticket: &str, owner: &str) -> bool {
    target(ticket).is_some_and(|name| owner.eq_ignore_ascii_case(&name))
}

fn target(ticket: &str) -> Option<String> {
    let mut lines = ticket
        .lines()
        .map(str::trim)
        .filter(|l| !l.is_empty() && !l.starts_with("Merge pull request #"));
    let request = lines.next()?.trim_end_matches('.').to_ascii_lowercase();
    if lines.next().is_some() {
        return None;
    }
    let (action, target) = [" for ", " to ", " on "]
        .iter()
        .find_map(|p| request.split_once(p))?;
    let action = action
        .replace(" users to specify", "")
        .replace(" keyword arguments", " arguments");
    let terms = action.split_whitespace().collect::<Vec<_>>();
    let target = target
        .strip_prefix("the ")
        .unwrap_or(target)
        .trim_matches('`');
    if !matches!(
        terms.as_slice(),
        [
            "allow" | "add" | "support" | "accept" | "forward",
            "extra" | "additional",
            "arguments" | "options"
        ]
    ) {
        return None;
    }
    Some(target.replace(' ', ""))
}

// Accept a direct json import, or the common optional compatible
// implementation with a standard-library fallback. Refuse rebinding.
fn imports(s: &Source<'_>, class: Node<'_>) -> Result<()> {
    let import = one(
        nodes(s.root(), "import_statement").filter(|&n| s.get(n) == "import json"),
        "JSON import",
    )?;
    let mut allowed = vec![import];
    if import.parent() != Some(s.root()) {
        let block = import.parent().ok_or("missing import suite")?;
        let handler = block.parent().ok_or("missing import handler")?;
        let choice = handler.parent().ok_or("missing import alternative")?;
        let [body, fallback] = statements(choice)[..] else {
            return Err("unexpected import alternatives".into());
        };
        let [fast] = statements(body)[..] else {
            return Err("unexpected optional import".into());
        };
        if choice.parent() != Some(s.root())
            || choice.kind() != "try_statement"
            || handler != fallback
            || !s.is(handler, "value", "ImportError")
            || !matches!(
                s.get(fast),
                "import ujson as json" | "import simplejson as json"
            )
            || statements(block) != [import]
        {
            return Err("unknown serialization provider".into());
        }
        allowed.push(fast);
    }
    if import.end_byte() >= class.start_byte()
        || nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "identifier").any(|id| {
            s.get(id) == "json"
                && python_declaration(id)
                && !allowed
                    .iter()
                    .any(|&a| enclosing(id, "import_statement") == Some(a))
        })
    {
        return Err("ambiguous JSON binding".into());
    }
    Ok(())
}

fn direct<'n>(s: &Source<'_>, class: Node<'n>, name: &str) -> Result<Node<'n>> {
    let body = field(class, "body")?;
    let f = one(
        statements(body)
            .into_iter()
            .filter(|&f| f.kind() == "function_definition" && s.is(f, "name", name)),
        name,
    )?;
    plain(s, f)?;
    if !field(f, "parameters")?
        .named_child(0)
        .is_some_and(|v| s.get(v) == "self")
        || nodes(body, "identifier").any(|id| {
            s.get(id) == name
                && python_declaration(id)
                && id.parent() != Some(f)
                && enclosing(id, "function_definition").is_none()
        })
    {
        return Err("ambiguous serializer method".into());
    }
    Ok(f)
}

pub(super) fn forward<'s>(plan: &mut Build<'s>, class: Node<'s>) -> Result<Node<'s>> {
    let s = plan.src;
    if class.parent() != Some(s.root())
        || !s.is(class, "name", &plan.proof.owner)
        || [
            "kwargs",
            "__slots__",
            "__getattribute__",
            "__setattr__",
            "__getattr__",
        ]
        .iter()
        .any(|n| has(s, class, n))
        || plan.proof.name != "kwargs"
    {
        return Err("custom attribute handling or writer options already present".into());
    }
    imports(s, class)?;
    let init = direct(s, class, "__init__")?;
    let params = field(init, "parameters")?;
    let args = children(params);
    let last = *args.last().ok_or("empty constructor")?;
    if args.len() < 2
        || args.iter().any(|p| {
            !matches!(
                p.kind(),
                "identifier" | "typed_parameter" | "default_parameter" | "typed_default_parameter"
            )
        })
        || s.get(params).contains(['\n', '\r', '#'])
        || last.end_byte() + 1 != params.end_byte()
    {
        return Err("expected a simple constructor parameter list".into());
    }
    let load = one(
        nodes(class, "call").filter(|&n| s.is(n, "function", "json.load")),
        "read call",
    )?;
    let dump = one(
        nodes(class, "call").filter(|&n| s.is(n, "function", "json.dump")),
        "write call",
    )?;
    let reader = enclosing(load, "function_definition").ok_or("expected a reader")?;
    let writer = enclosing(dump, "function_definition").ok_or("expected a writer")?;
    if direct(s, class, s.get(field(reader, "name")?))? != reader
        || direct(s, class, s.get(field(writer, "name")?))? != writer
        || reader == writer
        || [reader, writer].contains(&init)
    {
        return Err("require separate read, write and initialization methods".into());
    }
    let arguments = field(dump, "arguments")?;
    let [data, handle] = children(arguments)[..] else {
        return Err("expected data and one output stream".into());
    };
    let [_, payload] = children(field(writer, "parameters")?)[..] else {
        return Err("expected one data argument".into());
    };
    let [source] = children(field(load, "arguments")?)[..] else {
        return Err("expected one input stream".into());
    };
    let statement = dump.parent().ok_or("expected one write")?;
    let stream = s.get(handle);
    if data.kind() != "identifier"
        || s.get(data) != s.get(payload)
        || !s.is(handle, "object", "self")
        || s.get(source) != stream
        || statement.kind() != "expression_statement"
        || statement.parent() != writer.child_by_field_name("body")
        || handle.end_byte() + 1 != arguments.end_byte()
    {
        return Err(
            "expected the same stored stream and a direct write of the supplied data".into(),
        );
    }
    let assigned = one(
        nodes(class, "assignment").filter(|&a| s.is(a, "left", stream)),
        "stored stream",
    )?;
    let store = assigned.parent().ok_or("expected stored stream")?;
    if store.parent() != init.child_by_field_name("body")
        || nodes(class, "augmented_assignment").any(|n| s.is(n, "left", stream))
    {
        return Err("require one unconditional initialization of the stream".into());
    }
    s.line(statement)?;
    let indent = s.indent(store)?;
    plan.insert(
        params,
        "receive extra keywords",
        last.end_byte(),
        ", **kwargs".into(),
    )?;
    plan.insert(
        store,
        "retain writer options",
        store.start_byte(),
        format!("self.kwargs = kwargs{}{indent}", plan.nl),
    )?;
    plan.insert(
        dump,
        "forward options to serializer",
        handle.end_byte(),
        ", **self.kwargs".into(),
    )?;
    plan.proof
        .uses
        .push(("preserve reader", load.start_position().row + 1));
    Ok(params)
}
