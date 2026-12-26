//! Read integer examples in ordinary Python assertions without running them.
//! Use the same synthesizer, overflow checks and veto as the instructed editor.
use super::{Change, Context, Evidence, Result};
use crate::{
    operations,
    source::{children, field, identifier, nodes, Source},
};

fn assertion(line: &str) -> Result<(String, Vec<i64>)> {
    let src = Source::parse("example.py", line)?;
    let parts = children(src.root());
    let [stmt] = parts.as_slice() else {
        return Err("provide one assertion per line".into());
    };
    let test = stmt.named_child(0).ok_or("missing assertion condition")?;
    if stmt.kind() != "assert_statement"
        || stmt.named_child_count() != 1
        || test.kind() != "comparison_operator"
        || test.child_count() != 3
        || test.child(1).is_none_or(|op| src.get(op) != "==")
    {
        return Err("expected assert f(1, 2) == 3".into());
    }
    let call = test.child(0).ok_or("expected function call")?;
    if call.kind() != "call" {
        return Err("plain function call required".into());
    }
    let name = identifier(src.get(field(call, "function")?))?;
    let mut row = children(field(call, "arguments")?);
    row.push(test.child(2).ok_or("expected an integer result")?);
    let values = row
        .into_iter()
        .map(|n| {
            src.get(n)
                .parse::<i64>()
                .map_err(|_| "expected decimal integers in the assertion")
        })
        .collect::<std::result::Result<_, _>>()?;
    Ok((name.to_owned(), values))
}

pub(super) fn from_examples(
    ctx: &Context<'_>,
    graph: &mut Evidence,
    paths: &[&str],
) -> Result<Option<Change>> {
    let examples = ctx
        .ticket
        .lines()
        .map(|line| line.trim().trim_matches('`'))
        .filter(|line| line.starts_with("assert "))
        .collect::<Vec<_>>();
    if examples.is_empty() {
        return Ok(None);
    }
    if !(3..=33).contains(&examples.len()) {
        return Err("provide 3–33 distinct integer examples, with the last for checking".into());
    }
    let (owner, first) = assertion(examples[0])?;
    let mut rows = vec![first];
    for line in &examples[1..] {
        let (function, row) = assertion(line)?;
        if function != owner {
            return Err("examples name different functions".into());
        }
        rows.push(row);
    }
    let mut files = paths.iter().filter(|&&path| {
        let text = ctx.files[path];
        text.contains(&owner)
            && text.lines().any(|l| {
                l.trim_start()
                    .strip_prefix("def ")
                    .and_then(|s| s.strip_prefix(&owner))
                    .is_some_and(|tail| tail.trim_start().starts_with('('))
            })
    });
    let path = *files
        .next()
        .ok_or("the examples do not name a supplied definition")?;
    if files.next().is_some() {
        return Err("multiple possible definitions for the examples".into());
    }
    let src = Source::snapshot(path, ctx.files[path])?;
    let (veto, examples) = rows.split_last().ok_or("missing examples")?;
    let training = serde_json::to_string(examples).map_err(|e| e.to_string())?;
    let checking = serde_json::to_string(&[veto]).map_err(|e| e.to_string())?;
    let mut changes = operations::fit_from_examples(&src, graph, &owner, &training, &checking)?;
    let edit = changes
        .pop()
        .ok_or("the current function already satisfies the examples")?;
    let row = nodes(src.root(), "return_statement")
        .find(|n| n.start_byte() <= edit.range.start && n.end_byte() >= edit.range.end)
        .ok_or("expected a bound return expression")?;
    Ok(Some(Change {
        binding: None,
        path: path.to_owned(),
        line: row.start_position().row + 1,
        start: edit.range.start,
        end: edit.range.end,
        replacement: edit.value,
        operation: "fit_assertions",
        priority: 0,
    }))
}
