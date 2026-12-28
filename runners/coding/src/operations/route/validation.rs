//! Establish the meaning and lifetime of the existing argument before
//! reusing its checks. Moving a free local or copying an arbitrary block
//! out of the workspace would change which environment evaluates it.
use super::super::file_limit::checked_workspace;
use super::*;
use signature::{body, count, optional, unique_name};

pub(super) struct Guard {
    pub receiver: String,
    numeric: String,
    require: Option<String>,
}

impl Guard {
    pub(super) fn precondition(&self, s: &Source<'_>, graph: &mut Evidence, n: Node<'_>) -> bool {
        checked_call(s, n).is_ok_and(|(name, condition)| {
            (self.require.as_deref() == Some(name) || check_predicate(s, graph, name).is_ok())
                && nodes(condition, "call").next().is_none()
                && nodes(condition, "subscript").next().is_none()
        })
    }

    pub(super) fn destination(&self, key: &str, rules: &Rules, enabled: &str) -> String {
        let (flag, reason) = &rules.exclude;
        let message = &rules.require;
        let extra = if let Some(f) = &self.require {
            format!("{f}(not {flag}, '{reason}')\n{f}({enabled}, '{message}')")
        } else {
            format!("if {flag}:\n    raise ValueError('{reason}')\nif not ({enabled}):\n    raise ValueError('{message}')")
        };
        format!(
            "if {key} is not None:\n    {}",
            format!("{}\n{extra}", self.numeric).replace('\n', "\n    ")
        )
    }
}

fn plain(s: &Source<'_>, value: Node<'_>) -> Result<()> {
    if value.kind() != "string"
        || !s.get(value).starts_with(['\'', '"'])
        || s.get(value).contains(['\n', '\r', '\\'])
        || nodes(value, "interpolation").next().is_some()
    {
        return Err("expected a literal validation message".into());
    }
    Ok(())
}

fn numeric(s: &Source<'_>, n: Node<'_>, key: &str, positive: bool) -> Result<()> {
    let prefix = if positive {
        format!("type({key}) is int and 0 <= {key} < 2**")
    } else {
        format!("type({key}) is not int or not 0 <= {key} < 2**")
    };
    if !s
        .get(n)
        .strip_prefix(&prefix)
        .and_then(|v| v.parse::<u8>().ok())
        .is_some_and(|bits| (1..=64).contains(&bits))
    {
        return Err("expected an exact integer check and a nonnegative bounded range".into());
    }
    Ok(())
}

pub(super) fn checked_call<'s, 'n>(s: &Source<'s>, stmt: Node<'n>) -> Result<(&'s str, Node<'n>)> {
    let call = stmt.named_child(0).ok_or("missing validation call")?;
    let name = field(call, "function")?;
    let [test, message] = children(field(call, "arguments")?)[..] else {
        return Err("expected a condition and a message".into());
    };
    if stmt.kind() != "expression_statement" || call.kind() != "call" || name.kind() != "identifier"
    {
        return Err("expected a plain validation call".into());
    }
    plain(s, message)?;
    Ok((s.get(name), test))
}

fn check_predicate(s: &Source<'_>, g: &mut Evidence, name: &str) -> Result<()> {
    let f = signature::function(s, g, name)?;
    predicate(s, f)
}

fn predicate(s: &Source<'_>, f: Node<'_>) -> Result<()> {
    let params = field(f, "parameters")?;
    let [input, msg] = children(params)[..] else {
        return Err("expected two validation arguments".into());
    };
    let label = if msg.kind() == "default_parameter" {
        field(msg, "name")?
    } else {
        msg
    };
    let [reject] = body(f)?[..] else {
        return Err("unexpected validation effects".into());
    };
    let [arm] = statements(field(reject, "consequence")?)[..] else {
        return Err("unexpected failure path".into());
    };
    if input.kind() != "identifier"
        || label.kind() != "identifier"
        || reject.kind() != "if_statement"
        || reject.child_by_field_name("alternative").is_some()
        || !s.is(reject, "condition", &format!("not {}", s.get(input)))
        || s.get(arm) != format!("raise ValueError({})", s.get(label))
    {
        return Err("expected the validation helper to raise ValueError when false".into());
    }
    Ok(())
}

pub(super) fn raising<'n>(s: &Source<'_>, stmt: Node<'n>) -> Result<Node<'n>> {
    let [arm] = statements(field(stmt, "consequence")?)[..] else {
        return Err("expected a validation error".into());
    };
    let error = arm.named_child(0).ok_or("missing validation error")?;
    let [reason] = children(field(error, "arguments")?)[..] else {
        return Err("missing error message".into());
    };
    if stmt.kind() != "if_statement"
        || stmt.child_by_field_name("alternative").is_some()
        || arm.kind() != "raise_statement"
        || arm.named_child_count() != 1
        || !s.is(error, "function", "ValueError")
        || s.indent(arm)? != format!("{}    ", s.indent(stmt)?)
    {
        return Err("expected a simple four-space conditional raise".into());
    }
    plain(s, reason)?;
    field(stmt, "condition")
}

fn inspect(
    s: &Source<'_>,
    graph: &mut Evidence,
    n: Node<'_>,
    key: &str,
    receiver: String,
) -> Result<Guard> {
    if n.kind() != "if_statement"
        || !s.is(n, "condition", &format!("{key} is not None"))
        || n.child_by_field_name("alternative").is_some()
        || nodes(n, "comment").next().is_some()
    {
        return Err("expected an optional pair of checks on the workspace argument".into());
    }
    let [bounds, available] = statements(field(n, "consequence")?)[..] else {
        return Err("expected a numeric and a receiver check".into());
    };
    if s.indent(n)? != "        "
        || s.indent(bounds)? != "            "
        || s.indent(available)? != "            "
    {
        return Err("expected four-space indentation in the workspace".into());
    }
    s.line(n)?;
    let require = if bounds.kind() == "if_statement" {
        numeric(s, raising(s, bounds)?, key, false)?;
        if s.get(raising(s, available)?) != format!("{receiver} is None") {
            return Err("different writer in availability check".into());
        }
        None
    } else {
        let (helper, expr) = checked_call(s, bounds)?;
        numeric(s, expr, key, true)?;
        let (second, test) = checked_call(s, available)?;
        if second != helper
            || s.get(test) != format!("{receiver} is not None")
            || s.get(bounds).contains('\n')
        {
            return Err("different availability check or writer".into());
        }
        check_predicate(s, graph, helper)?;
        Some(helper.to_owned())
    };
    Ok(Guard {
        numeric: s.get(bounds).replace("\n            ", "\n"),
        require,
        receiver,
    })
}

pub(super) fn source(steps: &mut Steps<'_, '_>, class: Node<'_>) -> Result<Guard> {
    let s = steps.s;
    let goal = steps.goal;
    let key = &goal.option;
    let name = goal.entry();
    unique_name(s, class)?;
    let (method, opening, receiver) = checked_workspace(s, &goal.owner, &goal.source, key)?;
    optional(s, method, key, "None")?;
    tail::parameters(s, method)?;
    let site = opening
        .prev_named_sibling()
        .ok_or("missing workspace validation")?;
    let wrapper = method.parent().ok_or("missing workspace decorator")?;
    s.check_reachable(site)?;
    if s.indent(wrapper)? != "    "
        || s.indent(site)? != "        "
        || nodes(field(method, "body")?, "identifier")
            .any(|id| s.get(id) == "self" && tail::declares(id))
    {
        return Err("expected a stable workspace receiver and four-space indents".into());
    }
    let shared = site.kind() != "if_statement";
    let via = matches!(goal.pathway, Pathway::Via { .. });
    if via && shared != steps.installed {
        return Err("an incomplete workspace route needs review".into());
    }
    let mut helper = goal.helper();
    let guard = if shared {
        let invoke = site.named_child(0).ok_or("missing check call")?;
        let target = field(invoke, "function")?;
        let attr = s.get(field(target, "attribute")?);
        if !attr.starts_with('_')
            || (via && attr != helper)
            || s.get(site) != format!("self.{attr}({key})")
        {
            return Err("expected a dedicated workspace check".into());
        }
        helper = attr.into();
        let f = tail::method(s, steps.graph, class, attr)?;
        let [single] = body(f)?[..] else {
            return Err("workspace check has other effects".into());
        };
        if !s.is(f, "parameters", &format!("(self, {key})")) || nodes(f, "string").count() != 2 {
            return Err("expected a dedicated validation method".into());
        }
        count(s, method, key, 3)?;
        count(s, class, attr, 2)?;
        single
    } else {
        count(s, method, key, 5)?;
        site
    };
    let gate = inspect(s, steps.graph, guard, key, receiver)?;
    if via {
        for f in statements(s.root())
            .into_iter()
            .filter(|n| n.kind() == "function_definition")
        {
            if s.get(f).starts_with("def ") && predicate(s, f).is_ok() && unique_name(s, f).is_ok()
            {
                steps
                    .graph
                    .validation_predicate(s.get(field(f, "name")?), f)?;
            }
        }
        if !shared {
            count(s, s.root(), &helper, 0)?;
            let code = format!(
                "def {helper}(self, {key}):\n        {}\n\n    ",
                s.get(site)
            );
            steps.edits.push(Edit::insert(wrapper.start_byte(), code));
            steps
                .edits
                .push(Edit::replace(site, format!("self.{helper}({key})")));
        }
        steps
            .graph
            .option_use(key, &name, "receive", "keyword-only", method)?;
        steps
            .graph
            .option_use(key, &name, "validate", &helper, site)?;
    }
    Ok(gate)
}
