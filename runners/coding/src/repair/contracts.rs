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

pub(super) struct Examples {
    path: String,
    owner: String,
    rows: Vec<Vec<i64>>,
}

impl Examples {
    pub(super) fn bind(
        ctx: &Context<'_>,
        graph: &mut Evidence,
        paths: &[&str],
    ) -> Result<Option<Self>> {
        let lines = ctx
            .ticket
            .lines()
            .map(|s| s.trim().trim_matches('`'))
            .filter(|s| s.starts_with("assert "))
            .collect::<Vec<_>>();
        // Ordinary bug reports include assertions about arbitrary objects.
        // Only opt in to the integer contract for a plain numeric example.
        if !lines.iter().any(|line| assertion(line).is_ok()) {
            return Ok(None);
        }
        if lines.len() > 33 {
            return Err("provide at most 33 integer examples".into());
        }
        let mut rows = Vec::new();
        let mut seen = std::collections::BTreeSet::new();
        let (owner, _) = assertion(lines[0])?;
        for line in lines {
            let (function, row) = assertion(line)?;
            if function != owner {
                return Err("examples name different functions".into());
            }
            if !seen.insert(row[..row.len() - 1].to_vec()) {
                return Err("each example and check needs a distinct input".into());
            }
            rows.push(row);
        }
        let mut files = paths.iter().copied().filter(|&path| {
            let text = ctx.files[path];
            text.contains(&owner)
                && text.lines().any(|l| {
                    l.trim_start()
                        .strip_prefix("def ")
                        .and_then(|s| s.strip_prefix(&owner))
                        .is_some_and(|tail| tail.trim_start().starts_with('('))
                })
        });
        let path = files
            .next()
            .ok_or("the examples do not name a supplied definition")?;
        if files.next().is_some() {
            return Err("multiple possible definitions for the examples".into());
        }
        graph.record(
            "requires_examples",
            "CodeRepairExamples",
            &[
                ("path", path),
                ("function", &owner),
                ("count", &rows.len().to_string()),
                (
                    "examples_sha256",
                    &crate::sha(&serde_json::to_string(&rows).map_err(|e| e.to_string())?),
                ),
            ],
        )?;
        Ok(Some(Self {
            path: path.to_owned(),
            owner,
            rows,
        }))
    }

    pub(super) fn can_fit(&self) -> bool {
        self.rows.len() >= 3
    }

    pub(super) fn fit(&self, ctx: &Context<'_>, graph: &mut Evidence) -> Result<Change> {
        if !self.can_fit() {
            return Err(
                "provide 3–33 distinct integer examples, with the last for checking".into(),
            );
        }
        let path = &self.path;
        let src = Source::snapshot(path, ctx.files[path.as_str()])?;
        let (veto, examples) = self.rows.split_last().ok_or("missing examples")?;
        let training = serde_json::to_string(examples).map_err(|e| e.to_string())?;
        let checking = serde_json::to_string(&[veto]).map_err(|e| e.to_string())?;
        let mut changes =
            operations::fit_from_examples(&src, graph, &self.owner, &training, &checking)?;
        let edit = changes
            .pop()
            .ok_or("the current function already satisfies the examples")?;
        let row = nodes(src.root(), "return_statement")
            .find(|n| n.start_byte() <= edit.range.start && n.end_byte() >= edit.range.end)
            .ok_or("expected a bound return expression")?;
        Ok(Change {
            binding: None,
            path: path.clone(),
            line: row.start_position().row + 1,
            start: edit.range.start,
            end: edit.range.end,
            replacement: edit.value,
            operation: "fit_assertions",
            priority: 0,
        })
    }

    fn accepts(&self, ctx: &Context<'_>, change: &Change) -> Result<bool> {
        if change.path != self.path {
            return Ok(false);
        }
        let (_, revision) = ctx.materialize(change)?;
        let updated = revision.updated.as_deref().ok_or("missing revision")?;
        let src = Source::snapshot(&self.path, updated)?;
        let mut functions =
            nodes(src.root(), "function_definition").filter(|&f| src.is(f, "name", &self.owner));
        let Some(function) = functions.next() else {
            return Ok(false);
        };
        if functions.next().is_some()
            || change.start < function.start_byte()
            || change.start + change.replacement.len() > function.end_byte()
        {
            return Ok(false);
        }
        operations::check_return(&src, function, &self.rows)
    }

    /// One or two observations cannot train a new expression but can
    /// distinguish independently generated proposals before probing them.
    pub(super) fn constrain(&self, ctx: &Context<'_>, changes: &mut Vec<Change>) -> Result<()> {
        changes.retain(|c| self.accepts(ctx, c).unwrap_or(false));
        if changes.is_empty() {
            return Err(
                "no supported repair satisfies the integer examples in the named function".into(),
            );
        }
        Ok(())
    }
}
