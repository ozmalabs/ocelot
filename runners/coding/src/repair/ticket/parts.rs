//! A public failure may exercise just one part of a multi-part request.
//! Only count explicit actions with a unique real declaration. Narrative
//! mentions or repeated requests about one declaration add no scope.
use super::*;
use crate::source::nodes;

fn requested(clause: &str) -> Option<BTreeSet<&str>> {
    let clause = clause.trim();
    let words: Vec<_> = clause
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .filter(|w| !w.is_empty())
        .collect();
    let mut words = words.into_iter();
    let first = words.next()?;
    let action = if first.eq_ignore_ascii_case("code") {
        words.next()?
    } else {
        first
    }
    .to_ascii_lowercase();
    if !matches!(
        action.as_str(),
        "fix"
            | "change"
            | "update"
            | "modify"
            | "adjust"
            | "add"
            | "redo"
            | "rewrite"
            | "replace"
            | "remove"
            | "refactor"
            | "simplify"
            | "correct"
            | "include"
            | "support"
            | "restore"
            | "handle"
            | "simplification"
            | "cleanup"
            | "refactoring"
    ) {
        return None;
    }
    Some(words.collect())
}

#[derive(Eq, PartialEq, Ord, PartialOrd)]
struct Owner<'a> {
    path: &'a str,
    name: &'a str,
    start: usize,
    end: usize,
    line: usize,
}

impl Owner<'_> {
    fn covered(&self, change: &Change) -> bool {
        if self.path != change.path {
            return false;
        }
        let contains = |pos| (self.start..self.end).contains(&pos);
        contains(change.start)
            || matches!(change.binding.as_deref(),
            Some(Binding::Invariant { sites, .. }) if sites.iter().copied().any(contains))
    }
}

pub(super) fn constrain(
    ctx: &Context<'_>,
    paths: &[&str],
    changes: &mut Vec<Change>,
    graph: &mut Evidence,
) -> Result<()> {
    let heading = ctx.ticket.trim_start().lines().next().unwrap_or_default();
    if !heading.contains(';') {
        return Ok(());
    }
    let clauses: Vec<_> = heading.split(';').filter_map(requested).collect();
    if clauses.len() < 2 {
        return Ok(());
    }
    let mut owners: Vec<Vec<_>> = vec![];
    owners.resize_with(clauses.len(), Vec::new);
    for &path in paths {
        let Ok(src) = Source::snapshot(path, ctx.files[path]) else {
            continue;
        };
        for kind in ["class_definition", "function_definition"] {
            for n in
                nodes(src.root(), kind).filter(|&n| enclosing(n, "function_definition").is_none())
            {
                let Some(id) = n.child_by_field_name("name") else {
                    continue;
                };
                let name = src.get(id);
                for (words, found) in clauses.iter().zip(&mut owners) {
                    if found.len() < 2 && words.contains(name) {
                        found.push(Owner {
                            path,
                            name,
                            start: n.start_byte(),
                            end: n.end_byte(),
                            line: n.start_position().row + 1,
                        });
                    }
                }
            }
        }
    }
    let named: BTreeSet<_> = owners
        .into_iter()
        .filter(|v| v.len() == 1)
        .flatten()
        .collect();
    if named.len() < 2 {
        return Ok(());
    }
    let mut labels = Vec::new();
    for item in named.iter().take(8) {
        labels.push(item.name);
        graph.record(
            "requests_declaration",
            "CodeRequestedDeclaration",
            &[
                ("path", item.path),
                ("name", item.name),
                ("line", &item.line.to_string()),
            ],
        )?;
    }
    changes.retain(|change| named.iter().all(|item| item.covered(change)));
    if changes.is_empty() {
        return Err(format!("separate changes requested for {}. No candidate covers them together. Split the request and provide a check for each change", labels.join(", ")));
    }
    Ok(())
}
