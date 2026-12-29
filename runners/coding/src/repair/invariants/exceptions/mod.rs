//! Infer a change to how an existing public operation rejects input.
//! Declarations and precedents supply code. A measured exception can
//! corroborate a proposal, but never provide a new name or expression.
mod decorator;
mod origin;
mod raise;

use super::*;
use crate::operations::python_declaration;
use crate::repair::Reading;
pub(super) use origin::declaration;
use origin::Origin;

fn unique<T>(mut items: impl Iterator<Item = T>) -> Option<T> {
    let one = items.next()?;
    items.next().is_none().then_some(one)
}

fn line(node: Node<'_>) -> usize {
    node.start_position().row + 1
}

enum Task<'a> {
    Class(&'a str),
    Reject(&'a str, &'a str),
}

fn request(ticket: &str) -> Option<Task<'_>> {
    let subject = ticket.lines().next()?;
    let words: Vec<_> = subject
        .split(|ch: char| !ch.is_ascii_alphanumeric() && !matches!(ch, '_' | '.'))
        .map(|w| w.trim_matches('.'))
        .filter(|word| !word.is_empty())
        .collect();
    let at = unique(
        words
            .iter()
            .enumerate()
            .filter_map(|(i, w)| w.eq_ignore_ascii_case("raise").then_some(i)),
    )?;
    if words[..at].iter().any(|word| {
        matches!(
            word.to_ascii_lowercase().as_str(),
            "not"
                | "never"
                | "avoid"
                | "don"
                | "without"
                | "skip"
                | "disable"
                | "shouldn"
                | "cannot"
                | "stop"
                | "remove"
                | "no"
        )
    }) || words[at..].iter().any(|w| w.eq_ignore_ascii_case("or"))
    {
        return None;
    }
    let tail = &words[at + 1..];
    if let ["on", category, rest @ ..] = tail {
        let name = unique(
            rest.windows(2)
                .filter(|p| matches!(p[0], "in" | "for"))
                .map(|p| p[1]),
        )?;
        let function = crate::operations::public_name(name.rsplit('.').next()?).ok()?;
        return Some(Task::Reject(category, function));
    }
    let target = *tail.first()?;
    let name = crate::operations::public_name(target.rsplit('.').next()?).ok()?;
    name.as_bytes()[0]
        .is_ascii_uppercase()
        .then_some(Task::Class(target))
}

pub(super) fn derive(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    anchor: Node<'_>,
    priority: i32,
) -> Option<Change> {
    match request(ctx.ticket)? {
        Task::Class(target) if anchor.kind() == "raise_statement" => {
            raise::change(ctx, path, s, anchor, priority, target)
        }
        Task::Reject(label, func) => decorator::change(ctx, path, s, anchor, priority, label, func),
        _ => None,
    }
}

pub(super) fn enumerate(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    sites: &[Site],
    reading: &Reading,
    out: &mut Vec<Change>,
) {
    let Some(task) = request(ctx.ticket) else {
        return;
    };
    let anchor = match task {
        Task::Class(_) => {
            let Some(stmt) = unique(nodes(s.root(), "raise_statement").filter(|&n| {
                let Some(callee) = n
                    .named_child(0)
                    .and_then(|v| v.child_by_field_name("function"))
                else {
                    return false;
                };
                let name = s.get(callee).rsplit('.').next().unwrap_or_default();
                reading.traces.iter().any(|t| {
                    t.path == path
                        && t.frames.last() == Some(&line(n))
                        && reading
                            .diagnostics
                            .get(&t.check)
                            .and_then(|msg| msg.split_once(':'))
                            .is_some_and(|(actual, _)| actual == name)
                })
            })) else {
                return;
            };
            stmt
        }
        Task::Reject(_, func) => {
            let Some(n) = decorator::anchor(s, func) else {
                return;
            };
            n
        }
    };
    let Some(site) = sites.iter().find(|v| v.line == line(anchor)) else {
        return;
    };
    let Some(change) = derive(ctx, path, s, anchor, site.priority + 205) else {
        return;
    };
    if matches!(task, Task::Reject(..)) && !decorator::observed(reading, &change) {
        return;
    }
    out.push(change);
}

#[cfg(test)]
mod tests;
