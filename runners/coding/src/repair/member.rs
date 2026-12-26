//! Ground a pair of natural field names in two real reads. A supplied
//! role describes a field to look for, never an arbitrary replacement.
use super::{edits::replaceable, ticket, Binding, Change, Context, Result};
use crate::source::{enclosing, identifier, nodes, Source};
use std::collections::BTreeSet;
use tree_sitter::Node;

fn role(text: &str) -> Option<String> {
    let words = text
        .trim()
        .trim_start_matches("the ")
        .split_whitespace()
        .collect::<Vec<_>>();
    if !(1..=4).contains(&words.len()) || words.iter().any(|w| identifier(w).is_err()) {
        return None;
    }
    let name = words.join("_");
    (name.len() <= 80 && !name.starts_with('_')).then_some(name)
}

fn direction(ticket: &str) -> Result<Option<(String, String)>> {
    let mut pairs = BTreeSet::new();
    for line in ticket.lines().take(16) {
        let text = line.to_ascii_lowercase().replace('`', "");
        let Some((before, after)) = text
            .split_once(" instead of ")
            .or_else(|| text.split_once(" rather than "))
        else {
            continue;
        };
        let Some((prefix, target)) = ["using ", "use ", "select ", "read "]
            .into_iter()
            .filter_map(|verb| before.rsplit_once(verb))
            .filter(|(prefix, _)| prefix.is_empty() || prefix.ends_with(' '))
            .max_by_key(|(prefix, _)| prefix.len())
        else {
            continue;
        };
        let Some(old) = role(
            after
                .split(['.', ',', ';', ':', '!', '?'])
                .next()
                .unwrap_or_default(),
        ) else {
            continue;
        };
        let Some(new) = role(target) else { continue };
        if old == new
            || prefix
                .split_whitespace()
                .any(|w| matches!(w, "not" | "never" | "avoid" | "don't" | "shouldn't"))
        {
            return Err("specify one positive field substitution".into());
        }
        pairs.insert((old, new));
    }
    if pairs.len() > 1 {
        return Err("conflicting field substitutions".into());
    }
    Ok(pairs.pop_first())
}

fn class_name<'a>(src: &Source<'a>, n: Node<'_>) -> Option<&'a str> {
    enclosing(n, "class_definition")?
        .child_by_field_name("name")
        .map(|id| src.get(id))
}

fn receiver<'a>(src: &Source<'a>, n: Node<'_>) -> Option<&'a str> {
    let object = n.child_by_field_name("object")?;
    let name = src.get(object);
    (name.len() <= 160 && name.split('.').all(|w| identifier(w).is_ok())).then_some(name)
}

fn read(n: Node<'_>) -> bool {
    replaceable(n)
        && !n
            .parent()
            .is_some_and(|p| p.child_by_field_name("function") == Some(n))
}

struct Site {
    change: Change,
    receiver: String,
    class: Option<String>,
}

impl Site {
    fn accepts(&self, path: &str, src: &Source<'_>, n: Node<'_>) -> bool {
        let Some(other) = receiver(src, n) else {
            return false;
        };
        // Transferring between modules needs two matching field components
        // in the access path. A bare name alone requires the same method.
        let target = self.receiver.as_str();
        if !target.contains('.') {
            return other == target
                && path == self.change.path
                && if matches!(target, "self" | "cls") {
                    self.class.is_some() && class_name(src, n) == self.class.as_deref()
                } else {
                    enclosing(n, "function_definition").is_some_and(|f| {
                        f.start_byte() <= self.change.start && self.change.end <= f.end_byte()
                    })
                };
        }
        if path == self.change.path
            && target == other
            && class_name(src, n) == self.class.as_deref()
        {
            return true;
        }
        let parts = target.split('.').collect::<Vec<_>>();
        if parts.len() < 3 || path.split('/').next() != self.change.path.split('/').next() {
            return false;
        }
        let tail = &parts[parts.len() - 2..];
        other.ends_with(&format!(".{}.{}", tail[0], tail[1]))
    }
}

pub(super) fn bind(ctx: &Context<'_>, paths: &[&str]) -> Result<Option<Change>> {
    let Some(scope) = ticket::subject(ctx.ticket) else {
        return Ok(None);
    };
    let Some((old, new)) = direction(ctx.ticket)? else {
        return Ok(None);
    };
    let mut target = None;
    let mut budget = 96usize;
    for &path in paths {
        let text = ctx.files[path];
        if !text.contains(&old) || !text.contains(&format!("def {}(", scope.1)) {
            continue;
        }
        budget = budget.checked_sub(1).ok_or("narrow the field search")?;
        let src = Source::snapshot(path, text)?;
        for n in
            nodes(src.root(), "attribute").filter(|&n| read(n) && ticket::within(&src, n, scope))
        {
            let Some(id) = n.child_by_field_name("attribute") else {
                continue;
            };
            let Some(object) = receiver(&src, n) else {
                continue;
            };
            let field = src.get(id);
            if field.trim_start_matches('_') != old || field.starts_with("__") {
                continue;
            }
            if target.is_some() {
                return Err("identify a single read of the requested field".into());
            }
            let replacement = format!("{}{new}", field.strip_suffix(&old).unwrap());
            target = Some(Site {
                receiver: object.to_string(),
                class: class_name(&src, n).map(str::to_owned),
                change: Change {
                    binding: None,
                    path: path.to_owned(),
                    line: id.start_position().row + 1,
                    start: id.start_byte(),
                    end: id.end_byte(),
                    replacement,
                    priority: 0,
                    operation: "requested_member",
                },
            });
        }
    }
    let Some(mut site) = target else {
        return Ok(None);
    };
    let member = site.change.replacement.clone();
    let needle = format!(".{member}");
    for (&path, &text) in &ctx.files {
        if !ctx.editable(path) || !text.contains(&needle) {
            continue;
        }
        budget = budget.checked_sub(1).ok_or("narrow the field evidence")?;
        let Ok(src) = Source::snapshot(path, text) else {
            continue;
        };
        for n in nodes(src.root(), "attribute") {
            if src.is(n, "attribute", &member)
                && read(n)
                && site.accepts(path, &src, n)
                && src.check_reachable(n).is_ok()
            {
                site.change.binding = Some(Box::new(Binding::Member {
                    path: path.to_string(),
                    line: n.start_position().row + 1,
                    example: src.get(n).to_owned(),
                    receiver: site.receiver,
                }));
                return Ok(Some(site.change));
            }
        }
    }
    Err("no matching read establishes the requested field on that receiver".into())
}
