//! Read only the names of two adjacent result fields from a failing
//! assertion. Direction and tie policy come from the ticket, and the
//! recurrence must already be present in the executed code.
use super::{summary, Context, Reading, Result, Source};
use crate::{
    operations::{public_name, recurrences, Recurrence},
    repair::{ticket, Checks},
    source::{children, enclosing, field, nodes},
    Request, Snapshot,
};
use std::collections::BTreeSet;

pub(crate) struct Extremum {
    pub request: Request,
    pub pattern: Recurrence,
    pub record: String,
    pub example: String,
    pub assertion: usize,
    pub value: String,
    pub position: String,
}

fn asks(ticket: &str) -> Option<(&'static str, &'static str)> {
    let subject = ticket.to_ascii_lowercase();
    let words = subject
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '\'')
        .collect::<BTreeSet<_>>();
    let has = |terms: &[&str]| terms.iter().any(|w| words.contains(w));
    if !has(&[
        "add",
        "report",
        "expose",
        "track",
        "include",
        "give",
        "show",
        "return",
        "derive",
        "compute",
        "calculate",
    ]) || has(&[
        "not", "no", "don't", "never", "avoid", "remove", "skip", "without", "ignore", "except",
        "omit",
    ]) || ticket.trim().lines().count() != 1
    {
        return None;
    }
    let tie = match (has(&["first", "earliest"]), has(&["last", "latest"])) {
        (true, false) => "first",
        (false, true) => "last",
        _ => return None,
    };
    // A minimal ceiling for a history is its peak. A bare minimum
    // instead requests the lowest value reached.
    let high = has(&["peak", "highest", "greatest", "maximum"]);
    let low = has(&["trough", "lowest", "least"])
        || (has(&["minimum"]) && !(has(&["peak"]) && has(&["ceiling"])));
    let direction = match (high, low) {
        (true, false) => "maximum",
        (false, true) => "minimum",
        _ => return None,
    };
    Some((tie, direction))
}

fn pair(
    s: &Source<'_>,
    class: &str,
    method: &str,
    missing: &str,
) -> Result<Option<(String, usize)>> {
    let mut found = BTreeSet::new();
    for call in nodes(s.root(), "call").filter(|&n| s.is(n, "function", "self.assertEqual")) {
        if !enclosing(call, "class_definition").is_some_and(|c| s.is(c, "name", class))
            || !enclosing(call, "function_definition").is_some_and(|f| s.is(f, "name", method))
        {
            continue;
        }
        let [actual, expected] = children(field(call, "arguments")?)[..] else {
            continue;
        };
        if actual.kind() != "tuple"
            || expected.kind() != "tuple"
            || actual.named_child_count() != expected.named_child_count()
        {
            continue;
        }
        let attrs = children(actual);
        if attrs.len() < 2 || !attrs.iter().all(|n| n.kind() == "attribute") {
            continue;
        }
        let value = attrs[attrs.len() - 2];
        let index = attrs[attrs.len() - 1];
        let obj = field(value, "object")?;
        if obj.kind() != "identifier"
            || !s.is(value, "attribute", missing)
            || !attrs.iter().all(|&a| s.is(a, "object", s.get(obj)))
        {
            continue;
        }
        let position = public_name(s.get(field(index, "attribute")?))?;
        // Require separate evidence that the second field is a
        // position. Two integer fields alone need not be an extremum.
        let is_position = |name: &str| {
            name.split('_').any(|n| {
                matches!(
                    n,
                    "index" | "position" | "step" | "tick" | "offset" | "ordinal" | "at"
                )
            })
        };
        let labelled = expected
            .named_child(expected.named_child_count() - 1)
            .is_some_and(|n| n.kind() == "identifier" && is_position(s.get(n)));
        if position != missing && (is_position(position) || labelled) {
            found.insert((position.to_owned(), call.start_position().row + 1));
        }
    }
    if found.iter().map(|(n, _)| n).collect::<BTreeSet<_>>().len() != 1 {
        return Ok(None);
    }
    Ok(found.pop_first())
}

pub(in crate::repair) fn diagnose(
    ctx: &Context<'_>,
    checks: &Checks,
    reading: &Reading,
) -> Result<Option<Extremum>> {
    let (Some(files), Some((record, value)), Some((tie, direction))) =
        (&checks.records, summary::missing(reading), asks(ctx.ticket))
    else {
        return Ok(None);
    };
    if reading.passed.is_empty() {
        return Err("include a passing check for the original report".into());
    }
    public_name(value)?;
    public_name(record)?;
    let mut witness = None;
    for name in &reading.failed {
        let parts = name.split('.').collect::<Vec<_>>();
        let [module, class, method] = parts[..] else {
            return Ok(None);
        };
        let Some(file) = files
            .iter()
            .find(|f| f.path.strip_suffix(".py") == Some(module))
        else {
            return Ok(None);
        };
        let s = Source::snapshot(&file.path, &file.text)?;
        let Some((position, line)) = pair(&s, class, method, value)? else {
            return Ok(None);
        };
        let (prior, _, _) = witness.get_or_insert((position.clone(), file.path.clone(), line));
        if &position != prior {
            return Err("examples disagree about the position field".into());
        }
    }
    let Some((position, example, assertion)) = witness else {
        return Ok(None);
    };
    let mut candidates = vec![];
    for path in ticket::paths(ctx)? {
        let reached = |line| {
            reading.failed.iter().all(|name| {
                reading
                    .traces
                    .iter()
                    .any(|t| t.check == *name && t.path == path && t.lines.contains(&line))
            })
        };
        let code = ctx.files[path];
        if !code.contains(record)
            || !reading
                .traces
                .iter()
                .any(|t| t.path == path && reading.failed.contains(&t.check))
        {
            continue;
        }
        let s = Source::snapshot(path, code)?;
        if !nodes(s.root(), "class_definition").any(|n| s.is(n, "name", record)) {
            continue;
        }
        for pattern in recurrences(&s, record, direction)? {
            if reached(pattern.line) && reached(pattern.returned) {
                candidates.push((path, pattern));
            }
        }
    }
    if candidates.len() != 1 {
        return Err(
            "expected one exercised traversal comparing both measurements to the same bound".into(),
        );
    }
    let (path, pattern) = candidates.pop().unwrap();
    let instructions = format!(
        "Track {tie} {direction} {} from {} as {value} and {position} on {record} in {}",
        pattern.measured, pattern.seed, pattern.factory
    );
    let request = Request {
        instructions,
        sources: vec![Snapshot {
            path: path.into(),
            text: ctx.files[path].into(),
        }],
    };
    Ok(Some(Extremum {
        record: record.into(),
        value: value.into(),
        pattern,
        request,
        position,
        example,
        assertion,
    }))
}
