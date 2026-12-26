//! Local repair from reported status propagation. A report can identify a
//! missing argument. Only the source supplies the expression to insert.

use super::*;
use crate::sha;
use serde::Deserialize;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Report {
    source_sha256: String,
    notice: String,
    observations: Vec<Observation>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Observation {
    status: u16,
    /// Whether the argument was true at the sender, optional wrapper and renderer.
    flags: Vec<bool>,
    text: String,
}

impl Report {
    fn parse(data: &str) -> Result<Self> {
        serde_json::from_str(data).map_err(|e| format!("invalid status report: {e}"))
    }

    fn loss(&self, code: u16, width: usize) -> Result<usize> {
        if self.notice.trim().is_empty() || !(2..=32).contains(&self.observations.len()) {
            return Err("provide the expected notice and 2 to 32 observations".into());
        }
        let mut lost = None;
        let mut control = false;
        for row in &self.observations {
            if !(100..=599).contains(&row.status)
                || row.flags.len() != width
                || !row.text.is_empty()
            {
                return Err("expected a matching path and an empty observed notice".into());
            }
            if row.status != code {
                if row.flags.contains(&true) {
                    return Err("the control also activates the status flag".into());
                }
                control = true;
                continue;
            }
            let gap = row
                .flags
                .iter()
                .position(|&value| !value)
                .ok_or("the flag reached the renderer, check the notice instead")?;
            if row.flags[gap..].contains(&true) || lost.is_some_and(|i| i != gap) {
                return Err("the observations do not isolate a single lost argument".into());
            }
            lost = Some(gap);
        }
        if !control {
            return Err("supply a different HTTP status as a negative control".into());
        }
        lost.ok_or_else(|| "no failing observation for the requested status".into())
    }
}

fn notices<'a>(s: &'a Source<'_>, message: &str) -> Result<impl Iterator<Item = Node<'a>>> {
    let encoded = serde_json::to_string(message).map_err(|e| e.to_string())?;
    Ok(nodes(s.root(), "assignment_expression").filter(move |&n| {
        property(s, n, "textContent").is_ok()
            && n.child_by_field_name("right")
                .is_some_and(|rhs| s.is(rhs, "consequence", &encoded))
    }))
}

/// Look for the existing notice as well as the handler. Two implementations
/// declaring both still tie, irrespective of which one could be repaired.
pub(in crate::operations) fn declares_notice(s: &Source<'_>, data: &str) -> Result<bool> {
    Ok(notices(s, &Report::parse(data)?.notice)?.next().is_some())
}

fn property<'s>(s: &Source<'s>, assignment: Node<'_>, key: &str) -> Result<&'s str> {
    let lhs = field(assignment, "left")?;
    if !s.is(lhs, "property", key) {
        return Err(format!("expected a {key} assignment"));
    }
    identifier(s.get(field(lhs, "object")?))
}

fn preceding_assignment(n: Node<'_>) -> Result<Node<'_>> {
    std::iter::successors(n.parent(), |stmt| stmt.prev_named_sibling())
        .skip(1)
        .find(|stmt| stmt.kind() != "comment")
        .and_then(|s| s.named_child(0))
        .filter(|x| x.kind() == "assignment_expression")
        .ok_or_else(|| "expected adjacent notice updates".into())
}

/// Recheck the existing renderer with the same obligations used to construct
/// a notice. Neither a passing observation nor a matching string proves it.
fn check_renderer(
    s: &Source<'_>,
    g: &mut Evidence,
    code: &str,
    caller: &str,
    message: &str,
    flag: &str,
) -> Result<()> {
    let update = g.one(
        "status notice matching the reported message",
        notices(s, message)?,
    )?;
    let name = property(s, update, "textContent")?;
    let style = preceding_assignment(update)?;
    let class: String = serde_json::from_str(s.get(field(field(style, "right")?, "consequence")?))
        .map_err(|_| "expected a literal notice class")?;
    let element = property(s, preceding_assignment(style)?, "hidden")?;
    let goal = Reaction {
        code,
        caller,
        message,
        class: &class,
        name,
        element,
        flag,
    };
    if !goal.plan(s, g)?.is_empty() {
        return Err("repair would require another change along the status path".into());
    }
    Ok(())
}

pub(in crate::operations) fn plan(
    s: &Source<'_>,
    g: &mut Evidence,
    code: &str,
    caller: &str,
    data: &str,
) -> Result<Vec<Edit>> {
    let report = Report::parse(data)?;
    let status = code.parse::<u16>().map_err(|_| "expected an HTTP status")?;
    let call = callback_call(s, g, caller)?;
    let relay = owner(call).ok_or("missing sender")?;
    let sender = s.get(field(relay, "name")?);
    let outer = owner(relay).ok_or("missing callback owner")?;
    let (_, input) = callback_site(s, g, outer, s.get(field(call, "function")?))?;
    let params = children(field(relay, "parameters")?);
    let [param] = params[..] else {
        return Err("expected an existing sender flag".into());
    };
    let flag = identifier(s.get(field(param, "left")?))?;
    let wrapped = input.kind() == "arrow_function";
    let gap = report.loss(status, if wrapped { 3 } else { 2 })?;
    let (site, slot, value, stage) = match gap {
        0 => {
            let handler = function(s, g, caller)?;
            let (caught, condition) = caught_status(s, g, handler, sender, caller, code)?;
            (caught, 0, condition, "sender")
        }
        1 => (
            call,
            1,
            flag.to_owned(),
            if wrapped { "wrapper" } else { "renderer" },
        ),
        2 if wrapped => {
            let formals = children(field(input, "parameters")?);
            let [_, argument] = formals[..] else {
                return Err("a forwarding arrow must already receive the flag".into());
            };
            (
                ungroup(field(input, "body")?),
                1,
                identifier(s.get(argument))?.to_owned(),
                "renderer",
            )
        }
        _ => return Err("unrecognised callback path".into()),
    };
    let args = field(site, "arguments")?;
    let edit = extend(s, args, slot, &value)?;
    // On replay, remove exactly our own insertion to reconstruct the observed
    // bytes. This also rejects unrelated edits after the reported failure.
    let mut observed = s.text.to_owned();
    if edit.is_none() {
        let offset = if slot == 0 {
            args.start_byte() + 1
        } else {
            children(args)[0].end_byte()
        };
        let inserted = if slot == 0 {
            value
        } else {
            format!(", {value}")
        };
        if !observed[offset..].starts_with(&inserted) {
            return Err("cannot recover the reported argument boundary".into());
        }
        observed.replace_range(offset..offset + inserted.len(), "");
    }
    if g.revision_digest()? != sha(s.text) {
        observed = observed.replace('\n', "\r\n");
    }
    if sha(&observed) != report.source_sha256 {
        return Err("the observations belong to another source revision".into());
    }
    g.operands(&report.source_sha256, None)?;
    g.observe(
        "CodeStatusPropagation",
        &[
            ("source_sha256", &report.source_sha256),
            ("report_sha256", &sha(data)),
            ("reported_cases", &report.observations.len().to_string()),
            ("first_missing_at", stage),
            ("caller", caller),
            ("sender", sender),
            ("flag", flag),
            (
                "state",
                if edit.is_some() {
                    "missing_argument"
                } else {
                    "argument_present"
                },
            ),
        ],
    )?;
    if let Some(edit) = edit {
        // The normal final pass checks the completed path before release.
        Ok(vec![edit])
    } else {
        check_renderer(s, g, code, caller, &report.notice, flag)?;
        Ok(vec![])
    }
}
