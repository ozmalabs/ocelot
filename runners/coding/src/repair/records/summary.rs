//! A missing result attribute fails at the call site, often outside the
//! editable files. Join the test contract to a covered factory return.
use super::{identifier, pair, Binding, Catalog, Change, Context, Reading, Result, Source};
use crate::{
    operations::infer_summary,
    repair::{ticket, Checks},
};
use std::collections::BTreeSet;

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Proof {
    pub pair: pair::Pair,
    pub record: String,
    pub instruction: String,
    pub failures: usize,
    digest: String,
}

fn requested(ticket: &str, fields: &pair::Pair) -> bool {
    let lower = ticket.to_ascii_lowercase();
    let words = lower
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '\'')
        .filter(|s| !s.is_empty())
        .collect::<BTreeSet<_>>();
    // Both requested quantities must be named. Decline negatives and
    // requests to delete or exempt a field, even with a failing example.
    let verbs = [
        "add",
        "include",
        "expose",
        "give",
        "predict",
        "report",
        "estimate",
        "return",
        "derive",
        "show",
        "compute",
        "calculate",
        "measure",
        "summarize",
        "provide",
        "track",
    ];
    let except = [
        "not", "no", "don't", "never", "avoid", "remove", "skip", "without", "ignore", "except",
    ];
    let last = |name: &str| {
        name.rsplit('_')
            .next()
            .unwrap_or_default()
            .to_ascii_lowercase()
    };
    let count = last(&fields.count);
    let total = last(&fields.total);
    count != total
        && count.len() > 1
        && total.len() > 1
        && words.contains(count.as_str())
        && words.contains(total.as_str())
        && verbs.iter().any(|w| words.contains(w))
        && !except.iter().any(|w| words.contains(w))
}

pub(in crate::repair) fn missing(reading: &Reading) -> Option<(&str, &str)> {
    let msg = reading.diagnostics.get(reading.failed.first()?)?;
    if reading
        .failed
        .iter()
        .any(|name| reading.diagnostics.get(name) != Some(msg))
    {
        return None;
    }
    let (owner, attr) = msg
        .strip_prefix("AttributeError: '")?
        .strip_suffix('\'')?
        .split_once("' object has no attribute '")?;
    Some((identifier(owner).ok()?, identifier(attr).ok()?))
}

pub(in crate::repair) fn diagnosed(
    ctx: &Context<'_>,
    reading: &Reading,
    checks: &Checks,
) -> Result<Option<Change>> {
    let (Some(catalog), Some(files), Some((record, count))) =
        (&ctx.records, &checks.records, missing(reading))
    else {
        return Ok(None);
    };
    let Some((scope, _)) = reading.failed[0].rsplit_once('.') else {
        return Ok(None);
    };
    let Some((module, class)) = scope.split_once('.') else {
        return Ok(None);
    };
    let Some(file) = files
        .iter()
        .find(|f| f.path.strip_suffix(".py") == Some(module))
    else {
        return Ok(None);
    };
    let methods = reading
        .failed
        .iter()
        .filter_map(|f| {
            let (owner, method) = f.rsplit_once('.')?;
            (owner == scope).then_some(method)
        })
        .collect::<BTreeSet<_>>();
    if methods.len() != reading.failed.len() {
        return Ok(None);
    }
    let example = Source::snapshot(&file.path, &file.text)?;
    let Some(pair) = pair::read(&example, &file.path, class, &methods, count) else {
        return Ok(None);
    };
    if !requested(ctx.ticket, &pair) {
        return Ok(None);
    }
    let prefix = checks
        .python_root
        .as_ref()
        .map_or_else(String::new, |r| format!("{r}/"));
    let path = format!("{prefix}{}.py", pair.module.replace('.', "/"));
    if !ticket::paths(ctx)?.contains(&path.as_str()) {
        return Err(
            "the example's factory must be in an editable file within the ticket scope".into(),
        );
    }
    let source = Source::snapshot(&path, ctx.files[path.as_str()])?;
    let plan = infer_summary(&path, &source, &pair.factory, &pair.count, &pair.total)?;
    if plan.record != record
        || !reading.failed.iter().all(|name| {
            reading
                .traces
                .iter()
                .any(|t| t.check == *name && t.path == path && t.lines.contains(&plan.returned))
        })
    {
        return Err("each missing field must follow execution of the same record return".into());
    }
    let proof = Proof {
        pair,
        record: plan.record,
        instruction: plan.instruction,
        failures: methods.len(),
        digest: catalog.digest.clone(),
    };
    Ok(Some(Change {
        path,
        line: plan.returned,
        start: plan.edit.range.start,
        end: plan.edit.range.end,
        replacement: plan.edit.value,
        binding: Some(Box::new(Binding::Summary(proof))),
        operation: "summarize_record",
        priority: 0,
    }))
}

pub(in crate::repair) fn validate(
    catalog: &Catalog,
    before: &Source<'_>,
    after: &Source<'_>,
    change: &Change,
    proof: &Proof,
) -> Result<()> {
    let pair = &proof.pair;
    let plan = infer_summary(
        &change.path,
        before,
        &pair.factory,
        &pair.count,
        &pair.total,
    )?;
    if proof.digest != catalog.digest
        || proof.record != plan.record
        || proof.instruction != plan.instruction
        || change.line != plan.returned
        || plan.edit.range != (change.start..change.end)
        || plan.edit.value != change.replacement
        || before.rewrite(vec![plan.edit])? != after.text
    {
        return Err("the summary no longer matches the observed factory and examples".into());
    }
    Ok(())
}
