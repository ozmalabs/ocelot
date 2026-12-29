//! Optional example evidence. A public test supplies a relationship,
//! never replacement text. Bind each example to its measured test ID and
//! require that test to exercise the relevant production declaration.
use super::{
    forward,
    hierarchy::{self, code, method},
    ticket, Binding, Change, Context, Reading,
};
use crate::{
    discovery,
    operations::python_declaration,
    source::{children, enclosing, identifier, nodes, Edit, Result, Source},
    Snapshot,
};
use std::collections::BTreeSet;
use tree_sitter::Node;

mod constructor;
mod detached;
mod examples;
mod identity;
mod roundtrip;
use examples::Example;

pub(super) struct Suite {
    pub digest: String,
    prefix: String,
    files: Vec<Snapshot>,
}

impl Suite {
    pub(super) fn validate(&self, reading: &Reading) -> Result<()> {
        let sizes = self
            .files
            .iter()
            .map(|f| (&f.path, f.text.lines().count()))
            .collect::<std::collections::BTreeMap<_, _>>();
        let mut seen = BTreeSet::new();
        let mut count = 0;
        for t in &reading.assertion_traces {
            let max = *sizes
                .get(&t.path)
                .ok_or("test trace outside the staged assertion modules")?;
            count += t.lines.len() + t.frames.len();
            if count > 250_000
                || !t.visits.is_empty()
                || !seen.insert((&t.path, &t.check))
                || !(reading.failed.contains(&t.check)
                    || reading.passed.contains(&t.check) && t.frames.is_empty())
                || t.lines.windows(2).any(|a| a[0] >= a[1])
                || t.lines.iter().chain(&t.frames).any(|&n| n == 0 || n > max)
            {
                return Err("invalid test coverage for the staged assertions".into());
            }
        }
        Ok(())
    }

    pub(super) fn read(mut files: Vec<Snapshot>, prefix: &str, ctx: &Context<'_>) -> Result<Self> {
        if !(1..=128).contains(&files.len())
            || files.iter().map(|v| v.text.len()).sum::<usize>() > 4 << 20
        {
            return Err("supply 1–128 separate Python assertion files up to 4 MiB".into());
        }
        let (_, digest) = discovery::index(&mut files)?;
        for file in &files {
            let stem = file
                .path
                .strip_suffix(".py")
                .ok_or("expected an assertion module")?;
            identifier(stem)?;
            if ctx
                .files
                .contains_key(format!("{prefix}{}", file.path).as_str())
            {
                return Err("keep the assertion modules separate from editable sources".into());
            }
            Source::snapshot(&file.path, &file.text)?;
        }
        Ok(Self {
            digest,
            prefix: prefix.into(),
            files,
        })
    }
}

fn one<T>(mut items: impl Iterator<Item = T>) -> Option<T> {
    let first = items.next()?;
    items.next().is_none().then_some(first)
}

fn id<'s>(s: &Source<'s>, n: Node<'_>) -> Option<&'s str> {
    (n.kind() == "identifier").then(|| identifier(s.get(n)).ok())?
}

fn unbound(s: &Source<'_>, name: &str) -> bool {
    nodes(s.root(), "wildcard_import").next().is_none()
        && !nodes(s.root(), "identifier").any(|n| s.get(n) == name && python_declaration(n))
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct Fact {
    pub test: String,
    pub file: String,
    pub line: usize,
    pub relation: &'static str,
    pub passed: bool,
    pub reached: usize,
}

impl Fact {
    fn observed(&self, reading: &Reading) -> bool {
        reading.assertion_traces.iter().any(|t| {
            t.path == self.file && t.check == self.test && t.lines.binary_search(&self.line).is_ok()
        })
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct Proof {
    pub owner: String,
    pub member: &'static str,
    pub rule: &'static str,
    pub digest: String,
    pub facts: Vec<Fact>,
}

impl Proof {
    // A failure can precede the assertion that states its postcondition.
    // After repair the test must reach that line and enter the new method.
    pub(super) fn executed(&self, reading: &Reading, revision: &crate::Revision) -> Result<usize> {
        let updated = revision
            .updated
            .as_deref()
            .ok_or("missing revised method")?;
        let s = Source::snapshot(&revision.path, updated)?;
        let first = hierarchy::class(&s, s.root(), &self.owner)
            .and_then(|cls| method(&s, cls, self.member))
            .and_then(|func| func.child_by_field_name("body"))
            .and_then(|body| code(body).first().copied())
            .ok_or("missing method body in assertion-guided repair")?
            .start_position()
            .row
            + 1;
        for f in &self.facts {
            if !reading.passed.contains(&f.test) || !f.observed(reading) {
                return Err(format!(
                    "the revised check must reach {} line {}",
                    f.file, f.line
                ));
            }
            if !f.passed
                && !reading.traces.iter().any(|t| {
                    t.path == revision.path && t.check == f.test && t.lines.contains(&first)
                })
            {
                return Err(format!(
                    "the revised check must execute {}.{}",
                    self.owner, self.member
                ));
            }
        }
        Ok(first)
    }

    pub(crate) fn supported(&self, reading: &Reading, path: &str) -> bool {
        self.facts.iter().any(|f| f.passed)
            && !reading.failed.is_empty()
            && reading
                .failed
                .iter()
                .all(|check| self.facts.iter().any(|f| !f.passed && &f.test == check))
            && self.facts.iter().all(|f| {
                let inventory = if f.passed {
                    &reading.passed
                } else {
                    &reading.failed
                };
                inventory.contains(&f.test)
                    && (!f.passed || f.observed(reading))
                    && reading.traces.iter().any(|t| {
                        t.path == path && t.check == f.test && t.lines.contains(&f.reached)
                    })
            })
    }
}

struct Plan {
    path: String,
    proof: Proof,
    operation: &'static str,
    edits: Vec<Edit>,
}

impl Plan {
    fn change(&self) -> Option<Change> {
        let edit = self.edits.first()?;
        let failed = self.proof.facts.iter().find(|x| !x.passed)?;
        Some(Change {
            path: self.path.clone(),
            operation: self.operation,
            priority: 0,
            line: failed.reached,
            start: edit.range.start,
            end: edit.range.end,
            replacement: edit.value.clone(),
            binding: Some(Box::new(Binding::Assertion(self.proof.clone()))),
        })
    }
}

fn newline(s: &Source<'_>) -> &'static str {
    if s.text.contains("\r\n") {
        "\r\n"
    } else {
        "\n"
    }
}

fn insert_method(s: &Source<'_>, owner: Node<'_>, text: &str) -> Option<Edit> {
    if owner.parent() != Some(s.root())
        || s.text.contains('\r') && s.text.replace("\r\n", "").contains(['\r', '\n'])
    {
        return None;
    }
    let body = owner.child_by_field_name("body")?;
    let last = code(body).pop()?;
    if s.indent(last).ok()? != "    " || last.end_byte() != owner.end_byte() {
        return None;
    }
    let end = s.line(last).ok()?.end;
    if !s.text[last.end_byte()..end].trim().is_empty() {
        return None;
    }
    Some(Edit::insert(
        owner.end_byte(),
        format!("\n\n{text}").replace('\n', newline(s)),
    ))
}

enum Goal {
    Identity(identity::Operator),
    Detached,
    Constructor(constructor::Order),
    RoundTrip,
}

impl Goal {
    fn request(ticket: &str) -> Option<Self> {
        if let Some(order) = constructor::requested(ticket) {
            return Some(Self::Constructor(order));
        }
        let summary = one(ticket.lines().map(str::trim).filter(|l| {
            !l.is_empty()
                && !l.starts_with("Merge pull request #")
                && !l.starts_with("Co-authored-by:")
        }))?;
        if detached::requested(summary) {
            return Some(Self::Detached);
        }
        if roundtrip::requested(summary) {
            return Some(Self::RoundTrip);
        }
        identity::requested(summary).map(Self::Identity)
    }

    fn derive(&self, ctx: &Context<'_>, suite: &Suite, tests: &[(String, bool)]) -> Option<Plan> {
        match self {
            Self::Identity(op) => identity::derive(*op, ctx, suite, tests),
            Self::Detached => detached::derive(ctx, suite, tests),
            Self::Constructor(order) => constructor::derive(*order, ctx, suite, tests),
            Self::RoundTrip => roundtrip::derive(ctx, suite, tests),
        }
    }

    fn diagnostic(&self, reading: &Reading, proof: &Proof) -> bool {
        match self {
            Self::Identity(op) => op.diagnostic(reading, proof),
            Self::Constructor(_) => constructor::diagnostic(reading, proof),
            Self::RoundTrip => roundtrip::diagnostic(reading),
            Self::Detached => {
                let expected = format!("TypeError: '{}' object is not callable", proof.owner);
                reading
                    .failed
                    .iter()
                    .all(|n| reading.diagnostics.get(n) == Some(&expected))
            }
        }
    }

    fn question(&self) -> &'static str {
        match self {
            Self::Identity(_) => "show an empty path, a populated mapping and an existing number",
            Self::Detached => "compare a mutable child after copying and deep copying a mapping",
            Self::RoundTrip => "show the cache before and after a pickle round trip and a working comparison for the same tuple builder",
            Self::Constructor(_) => {
                "show a working mapping and rejected scalar and short inputs to the constructor"
            }
        }
    }
}

pub(super) fn diagnosed(
    ctx: &Context<'_>,
    reading: &Reading,
    graph: &mut crate::evidence::Evidence,
) -> Result<Option<Change>> {
    let (Some(suite), Some(goal)) = (&ctx.assertions, Goal::request(ctx.ticket)) else {
        return Ok(None);
    };
    let tests = reading
        .failed
        .iter()
        .map(|k| (k.clone(), false))
        .chain(reading.passed.iter().map(|k| (k.clone(), true)))
        .collect::<Vec<_>>();
    let plan = goal.derive(ctx, suite, &tests).ok_or(goal.question())?;
    if !ticket::paths(ctx)?.contains(&plan.path.as_str())
        || !plan.proof.supported(reading, &plan.path)
        || !goal.diagnostic(reading, &plan.proof)
    {
        return Err(
            "the examples must agree with the failing diagnosis and exercise the same declaration"
                .into(),
        );
    }
    if matches!(goal, Goal::Constructor(constructor::Order::Unknown)) {
        return constructor::ask(graph, &plan);
    }
    plan.change()
        .map(Some)
        .ok_or_else(|| "missing an assertion-guided edit".into())
}

pub(super) fn materialize(
    s: &Source<'_>,
    change: &Change,
    proof: &Proof,
    ctx: &Context<'_>,
) -> Result<String> {
    let error = "the protocol, assertion or source relationship changed";
    let suite = ctx.assertions.as_ref().ok_or(error)?;
    let goal = Goal::request(ctx.ticket).ok_or(error)?;
    let mut seen = BTreeSet::new();
    let tests = proof
        .facts
        .iter()
        .filter(|f| seen.insert(&f.test))
        .map(|f| (f.test.clone(), f.passed))
        .collect::<Vec<_>>();
    let mut plan = goal.derive(ctx, suite, &tests).ok_or(error)?;
    if plan.change().as_ref() != Some(change)
        || ctx.files.get(change.path.as_str()) != Some(&s.text)
    {
        return Err(error.into());
    }
    plan.edits.sort_by_key(|e| e.range.start);
    let text = s.rewrite(plan.edits.clone())?;
    let after = Source::snapshot(&change.path, &text)?;
    let cls = hierarchy::class(&after, after.root(), &proof.owner).ok_or(error)?;
    method(&after, cls, proof.member).ok_or(error)?;
    let mut undo = vec![];
    let mut delta = 0isize;
    for e in plan.edits {
        let start = e.range.start.checked_add_signed(delta).ok_or(error)?;
        let end = start.checked_add(e.value.len()).ok_or(error)?;
        if text.get(start..end) != Some(e.value.as_str()) {
            return Err(error.into());
        }
        delta += e.value.len() as isize - e.range.len() as isize;
        undo.push(Edit {
            range: start..end,
            value: s.text[e.range].into(),
        });
    }
    if after.rewrite(undo)? != s.text {
        return Err("could not reverse protocol changes".into());
    }
    Ok(text)
}

// A dynamic attribute lookup must reach an existing item read. Bind the
// missing-key write and the ordinary read separately.
struct Lookup {
    forward: usize,
    allocate: usize,
    via_setter: bool,
}

fn lookup(s: &Source<'_>, owner: Node<'_>, class: &str) -> Option<Lookup> {
    let attr = method(s, owner, "__getattr__")?;
    let index = method(s, owner, "__getitem__")?;
    let [_, field] = children(attr.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    let [_, argument] = children(index.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    let field = id(s, field)?;
    let name = id(s, argument)?;
    let [forward] = code(attr.child_by_field_name("body")?)[..] else {
        return None;
    };
    if s.get(forward) != format!("return self.__getitem__({field})")
        && s.get(forward) != format!("return self[{field}]")
    {
        return None;
    }
    let [guard, read] = code(index.child_by_field_name("body")?)[..] else {
        return None;
    };
    if guard.kind() != "if_statement"
        || !s.is(guard, "condition", &format!("{name} not in self"))
        || guard.child_by_field_name("alternative").is_some()
    {
        return None;
    }
    let [create] = code(guard.child_by_field_name("consequence")?)[..] else {
        return None;
    };
    let set = examples::expression(create, "assignment")?;
    if !s.is(set, "left", &format!("self[{name}]"))
        || ![
            format!("return super({class}, self).__getitem__({name})"),
            format!("return super().__getitem__({name})"),
            format!("return dict.__getitem__(self, {name})"),
        ]
        .iter()
        .any(|x| s.get(read) == *x)
    {
        return None;
    }
    let via_setter = s.is(set, "right", "{}");
    if !via_setter
        && !s.is(set, "right", &format!("{class}()"))
        && !s.is(set, "right", "type(self)()")
    {
        return None;
    }
    Some(Lookup {
        forward: forward.start_position().row + 1,
        allocate: create.start_position().row + 1,
        via_setter,
    })
}

fn mapping<'n>(s: &'n Source<'_>, name: &str, absent: &[&str]) -> Option<Node<'n>> {
    let owner = hierarchy::class(s, s.root(), name)?;
    if !s.is(owner, "superclasses", "(dict)")
        || !unbound(s, "dict")
        || [
            "__getattribute__",
            "__missing__",
            "__new__",
            "__len__",
            "__bool__",
        ]
        .iter()
        .chain(absent)
        .any(|&key| {
            hierarchy::member(s, owner, key).is_some()
                || nodes(owner, "identifier").any(|n| s.get(n) == key && python_declaration(n))
        })
    {
        return None;
    }
    Some(owner)
}
