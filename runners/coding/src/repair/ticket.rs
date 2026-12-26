//! Ticket text can describe a proposed change. Only an unambiguous, complete
//! before/after pair can stand on its own. No ticket text is sent for execution.
use super::{release, Action, Change, Context, Evidence, NodeID, Result, Revision};
use std::collections::BTreeSet;

#[derive(Debug, Eq, PartialEq, Ord, PartialOrd)]
struct Pair<'a> {
    old: &'a str,
    new: &'a str,
    whole_line: bool,
}

fn wording(line: &str) -> Option<Pair<'_>> {
    let pieces = line.split('`').collect::<Vec<_>>();
    let [intro, a, between, b, rest] = pieces.as_slice() else {
        return None;
    };
    let intro = intro.trim().to_ascii_lowercase();
    let between = between.trim().to_ascii_lowercase();
    if !rest.trim_matches([' ', '.', ':', '!']).is_empty() {
        return None;
    }
    let (old, new) = match (intro.as_str(), between.as_str()) {
        ("replace", "with") | ("change", "to") | ("", "should be") | ("", "should become") => {
            (*a, *b)
        }
        ("use", "instead of") => (*b, *a),
        _ => return None,
    };
    Some(Pair {
        old,
        new,
        whole_line: false,
    })
}

fn pairs(ticket: &str) -> Vec<Pair<'_>> {
    let mut found = BTreeSet::new();
    let mut minus = None;
    for raw in ticket.lines() {
        let line = raw.trim();
        if line.starts_with("--- ") || line.starts_with("+++ ") {
            continue;
        }
        if let Some(old) = line.strip_prefix('-') {
            if minus.is_some() {
                return vec![];
            }
            minus = Some(old.trim());
        } else if let Some(new) = line.strip_prefix('+') {
            let Some(old) = minus.take() else {
                return vec![];
            };
            found.insert(Pair {
                old,
                new: new.trim(),
                whole_line: true,
            });
        } else {
            minus = None;
            if let Some(pair) = wording(line) {
                found.insert(pair);
            }
        }
    }
    found.into_iter().collect()
}

fn paths<'a>(ctx: &'a Context<'_>) -> Result<Vec<&'a str>> {
    let mut named = BTreeSet::new();
    for line in ctx.ticket.lines().map(str::trim) {
        if let Some(file) = line
            .strip_prefix("--- a/")
            .or_else(|| line.strip_prefix("+++ b/"))
        {
            named.insert(file);
        } else if !line.starts_with("diff --git ") {
            for word in line.split(|c: char| !c.is_ascii_alphanumeric() && !"_./-".contains(c)) {
                let name = word.trim_end_matches('.');
                if name.ends_with(".py") {
                    named.insert(name.strip_prefix("./").unwrap_or(name));
                }
            }
        }
    }
    if named.len() > 1
        || named
            .iter()
            .any(|&p| !ctx.files.contains_key(p) || !ctx.editable(p))
    {
        return Err("the ticket does not identify a single available source".into());
    }
    Ok(ctx
        .files
        .keys()
        .copied()
        .filter(|p| ctx.editable(p) && (named.is_empty() || named.contains(*p)))
        .collect())
}

fn matches(ctx: &Context<'_>, pair: &Pair<'_>) -> Result<Vec<Change>> {
    if pair.new.is_empty()
        || pair.old.is_empty()
        || pair.old == pair.new
        || pair.old.len().max(pair.new.len()) > 1024
        || pair.old.trim() != pair.old
        || pair.new.trim() != pair.new
        || pair.new.contains([';', '#', '\\'])
    {
        return Err("supply a single nonempty expression replacement".into());
    }
    let mut candidates = Vec::new();
    let mut remaining = 64usize;
    for path in paths(ctx)? {
        let text = ctx.files[path];
        if !text.contains(pair.old) {
            continue;
        }
        let mut offset = 0;
        for (row, raw) in text.split_inclusive('\n').enumerate() {
            if !pair.whole_line || raw.trim() == pair.old {
                for (col, _) in raw.match_indices(pair.old) {
                    let start = offset + col;
                    let end = start + pair.old.len();
                    let ident = |c: char| c.is_alphanumeric() || c == '_';
                    if text[..start].ends_with(ident) && pair.old.starts_with(ident)
                        || text[end..].starts_with(ident) && pair.old.ends_with(ident)
                    {
                        continue;
                    }
                    remaining = remaining.checked_sub(1).ok_or("too many candidate sites")?;
                    let edit = Change {
                        path: path.to_owned(),
                        line: row + 1,
                        start,
                        end,
                        replacement: pair.new.to_owned(),
                        operation: "ticket_replacement",
                        priority: 0,
                    };
                    if ctx.materialize(&edit).is_ok() {
                        candidates.push(edit);
                        if candidates.len() == 2 {
                            return Ok(candidates);
                        }
                    }
                }
            }
            offset += raw.len();
        }
    }
    Ok(candidates)
}

pub(super) fn preview(
    ctx: &Context<'_>,
    graph: &mut Evidence,
    goal: NodeID,
) -> Result<(String, Revision)> {
    let pairs = pairs(ctx.ticket);
    let [pair] = pairs.as_slice() else {
        return Err(
            "provide one unambiguous before/after expression or a trusted failing test".into(),
        );
    };
    let changes = matches(ctx, pair)?;
    if changes.is_empty() {
        return Err(
            "cannot bind the requested replacement to a live, valid Python statement".into(),
        );
    }
    graph.repair_candidates(goal, &changes, None)?;
    let Action::Release(id, index) = graph.next_repair(goal)? else {
        return Err("the repair still needs an observation".into());
    };
    release(ctx, graph, id, &changes[index])
}
