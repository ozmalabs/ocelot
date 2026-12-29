//! Reconstruct edits whose scope comes from a relationship between declarations.
//! A successful check alone cannot select the members of a multi-site edit.
//! Require the same source witnesses at diagnosis, trial and release.
use super::{
    hierarchy::{self, code, method},
    Binding, Change, Context, Reading,
};
use crate::source::{children, enclosing, nodes, Edit, Result, Source};
use tree_sitter::Node;

mod guard;
mod shallow;
mod wrapper;
pub(crate) use wrapper::Callback;

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Site {
    pub role: &'static str,
    pub member: String,
    pub line: usize,
    pub required: bool,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Proof {
    pub owner: String,
    pub subject: String,
    pub sites: Vec<Site>,
    pub callback: Option<Callback>,
}

impl Proof {
    fn site(&mut self, role: &'static str, name: &str, node: Node<'_>, required: bool) {
        self.sites.push(Site {
            role,
            member: name.into(),
            line: node.start_position().row + 1,
            required,
        });
    }
    pub(crate) fn supported(&self, reading: &Reading, path: &str) -> bool {
        if let Some(callback) = &self.callback {
            return callback.supported(reading, path);
        }
        let lines = self
            .sites
            .iter()
            .filter(|s| s.required)
            .map(|s| s.line)
            .collect::<Vec<_>>();
        !lines.is_empty() && reading.all_failures_reach(path, &lines)
    }
}

struct Plan<'n> {
    anchor: Node<'n>,
    replacement: String,
    proof: Proof,
    edits: Vec<Edit>,
    operation: &'static str,
}

impl Plan<'_> {
    fn change(&self, path: &str) -> Change {
        Change {
            operation: self.operation,
            path: path.into(),
            priority: 0,
            line: self.anchor.start_position().row + 1,
            start: self.anchor.start_byte(),
            end: self.anchor.end_byte(),
            replacement: self.replacement.clone(),
            binding: Some(Box::new(Binding::Relation(self.proof.clone()))),
        }
    }
}

fn unique<T>(mut it: impl Iterator<Item = T>) -> Option<T> {
    let item = it.next()?;
    it.next().is_none().then_some(item)
}

fn summary(ticket: &str) -> Option<&str> {
    unique(ticket.lines().map(str::trim).filter(|l| {
        !l.is_empty() && !l.starts_with("Merge pull request #") && !l.starts_with("Co-authored-by:")
    }))
}

#[derive(Clone, Copy)]
enum Rule {
    Guard,
    Shallow,
    Wrapper,
}

impl Rule {
    fn requested(ticket: &str) -> Option<Self> {
        let summary = summary(ticket)?;
        if guard::requested(summary) {
            return Some(Self::Guard);
        }
        if shallow::requested(summary) {
            return Some(Self::Shallow);
        }
        if wrapper::requested(summary).is_some() {
            return Some(Self::Wrapper);
        }
        None
    }
    fn kind(self) -> &'static str {
        match self {
            Self::Wrapper => "function_definition",
            _ => "class_definition",
        }
    }
    fn derive<'n>(
        self,
        ctx: &Context<'_>,
        path: &str,
        s: &'n Source<'_>,
        definition: Node<'n>,
        focus: impl Fn(usize) -> bool,
    ) -> Option<Plan<'n>> {
        if definition.parent() != Some(s.root()) {
            return None;
        }
        s.check_reachable(definition).ok()?;
        match self {
            Self::Wrapper => wrapper::derive(ctx, path, s, definition, focus),
            _ if hierarchy::class(s, s.root(), s.get(definition.child_by_field_name("name")?))
                != Some(definition) =>
            {
                None
            }
            Self::Guard => guard::derive(s, definition),
            Self::Shallow => shallow::derive(ctx, s, definition),
        }
    }
}

pub(super) fn diagnosed(
    ctx: &Context<'_>,
    paths: &[&str],
    reading: &Reading,
) -> Result<Option<Change>> {
    let Some(rule) = Rule::requested(ctx.ticket) else {
        return Ok(None);
    };
    let mut result = None;
    let mut budget = 128;
    for &path in paths {
        let text = ctx.files[path];
        if !text.contains(if matches!(rule, Rule::Wrapper) {
            "def "
        } else {
            "class "
        }) || !reading
            .traces
            .iter()
            .any(|t| t.path == path && reading.failed.contains(&t.check))
        {
            continue;
        }
        let s = Source::snapshot(path, text)?;
        for cls in nodes(s.root(), rule.kind()).filter(|n| n.parent() == Some(s.root())) {
            if budget == 0 {
                return Err("narrow the repair to one module".into());
            }
            budget -= 1;
            let reached = |line| {
                reading.traces.iter().any(|t| {
                    t.path == path && reading.failed.contains(&t.check) && t.lines.contains(&line)
                })
            };
            let Some(plan) = rule.derive(ctx, path, &s, cls, reached) else {
                continue;
            };
            if !plan.proof.supported(reading, path) {
                continue;
            }
            if result.replace(plan.change(path)).is_some() {
                return Err("multiple declarations fit the requested relationship".into());
            }
        }
    }
    let request = match rule {
        Rule::Wrapper => "show a method decorator with one plain callback default and exercise every wrapper",
        _ => "show one matching class and exercise its related methods together in every failing check",
    };
    result.map(Some).ok_or_else(|| request.into())
}

pub(super) fn materialize(
    s: &Source<'_>,
    change: &Change,
    proof: &Proof,
    ctx: &Context<'_>,
) -> Result<String> {
    if s.text.contains('\r') && s.text.replace("\r\n", "").contains(['\r', '\n']) {
        return Err("mixed line endings".into());
    }
    let rule = Rule::requested(ctx.ticket).ok_or("changed relationship request")?;
    let plan = unique(
        nodes(s.root(), rule.kind())
            .filter(|&n| n.parent() == Some(s.root()) && s.is(n, "name", &proof.owner)),
    )
    .and_then(|cls| rule.derive(ctx, &change.path, s, cls, |line| line == change.line))
    .filter(|p| p.change(&change.path) == *change)
    .ok_or("declaration relationship changed before release")?;
    let text = s.rewrite(plan.edits)?;
    let after = Source::snapshot(&change.path, &text)?;
    match rule {
        Rule::Guard => guard::verify(s, &after, change, proof)?,
        Rule::Shallow => super::edits::check_shape(s, &after, change, Some(ctx))?,
        Rule::Wrapper => wrapper::verify(s, &after, proof)?,
    }
    Ok(text)
}
