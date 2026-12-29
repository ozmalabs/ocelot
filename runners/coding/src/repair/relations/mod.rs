//! Reconstruct edits whose scope comes from a relationship between methods.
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
        None
    }
    fn derive<'n>(self, ctx: &Context<'_>, s: &'n Source<'_>, cls: Node<'n>) -> Option<Plan<'n>> {
        if cls.parent() != Some(s.root())
            || hierarchy::class(s, s.root(), s.get(cls.child_by_field_name("name")?)) != Some(cls)
        {
            return None;
        }
        s.check_reachable(cls).ok()?;
        match self {
            Self::Guard => guard::derive(s, cls),
            Self::Shallow => shallow::derive(ctx, s, cls),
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
        if !text.contains("class ")
            || !reading
                .traces
                .iter()
                .any(|t| t.path == path && reading.failed.contains(&t.check))
        {
            continue;
        }
        let s = Source::snapshot(path, text)?;
        for cls in nodes(s.root(), "class_definition") {
            if budget == 0 {
                return Err("narrow the repair to one module".into());
            }
            budget -= 1;
            let Some(plan) = rule.derive(ctx, &s, cls) else {
                continue;
            };
            if !plan.proof.supported(reading, path) {
                continue;
            }
            if result.replace(plan.change(path)).is_some() {
                return Err("multiple classes fit the requested relationship".into());
            }
        }
    }
    result.map(Some).ok_or_else(||{
        "show one matching class and exercise its related methods together in every failing check".into()
    })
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
    let rule = Rule::requested(ctx.ticket).ok_or("changed class request")?;
    let plan = hierarchy::class(s, s.root(), &proof.owner)
        .and_then(|cls| rule.derive(ctx, s, cls))
        .filter(|p| p.change(&change.path) == *change)
        .ok_or("class relationship changed before release")?;
    let text = s.rewrite(plan.edits)?;
    let after = Source::snapshot(&change.path, &text)?;
    match rule {
        Rule::Guard => guard::verify(s, &after, change, proof)?,
        Rule::Shallow => super::edits::check_shape(s, &after, change, Some(ctx))?,
    }
    Ok(text)
}
