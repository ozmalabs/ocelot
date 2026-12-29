//! Resolve an additive Python API request into related edit sites.
//! The caller names a public member and its owner. Every other binding
//! must be visible in the original source. No ticket expression is run.
use super::{Binding, Change, Context};
use crate::{
    operations::{public_name, python_declaration},
    source::*,
};
use tree_sitter::Node;

mod exceptions;
mod fallback;
mod keyword;
mod predicate;
mod rename;
pub(super) use keyword::rejected_keyword;
mod result;
mod writer;

#[derive(Clone, Debug, Eq, PartialEq)]
enum Effect {
    Fallback,
    Predicate,
    Handle(bool),
    Field,
    Keyword,
    Writer(&'static str),
    Rename {
        old: String,
        observed: String,
        inherited: Vec<(String, String, usize)>,
    },
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Proof {
    pub owner: String,
    pub name: String,
    pub uses: Vec<(&'static str, usize)>,
    effect: Effect,
}

fn instruction(ticket: &str) -> Result<Option<Proof>> {
    let mut lines = ticket
        .lines()
        .map(str::trim)
        .filter(|s| !s.is_empty() && !s.starts_with("Merge pull request #"));
    let Some(line) = lines.next() else {
        return Ok(None);
    };
    if lines.next().is_some() {
        return Ok(None);
    }
    let terms: Vec<_> = line
        .trim_end_matches('.')
        .split_whitespace()
        .map(|w| w.trim_matches('`'))
        .collect();
    let [action, rest @ ..] = terms.as_slice() else {
        return Ok(None);
    };
    if !matches!(
        action.to_ascii_lowercase().as_str(),
        "add" | "added" | "expose"
    ) {
        return Ok(None);
    }
    let (owner, name, effect) = match rest {
        [name, "parameter" | "option" | "flag", "to" | "on", owner] => {
            let components: Vec<_> = name.split('_').collect();
            let capture = match components.as_slice() {
                ["catch" | "capture" | "handle", "errors" | "exceptions"] => true,
                ["propagate" | "raise", "errors" | "exceptions"]
                | ["raise", "on", "error"]
                | ["reraise"] => false,
                _ => return Ok(None),
            };
            (*owner, *name, Effect::Handle(capture))
        }
        [name, "attribute" | "field", "to" | "on", owner]
        | ["field" | "attribute", name, "to" | "on", owner] => (*owner, *name, Effect::Field),
        ["exc_info", "to" | "on", owner] => (*owner, "exc_info", Effect::Field),
        _ => return Ok(None),
    };
    public_name(name)?;
    let owner = owner.trim_end_matches("()");
    if let Some((class, method)) = owner.split_once('.') {
        public_name(class)?;
        public_name(method)?;
        if effect == Effect::Field {
            return Err("name the class that stores the field".into());
        }
    } else {
        public_name(owner)?;
    }
    if matches!(
        name,
        "self" | "cls" | "object" | "sys" | "Exception" | "BaseException"
    ) || owner == name
    {
        return Err("new member conflicts with a required name".into());
    }
    Ok(Some(Proof {
        owner: owner.into(),
        name: name.into(),
        uses: vec![],
        effect,
    }))
}

fn statements(block: Node<'_>) -> Vec<Node<'_>> {
    children(block)
        .into_iter()
        .filter(|n| !n.is_extra())
        .collect()
}

fn one<'n>(mut options: impl Iterator<Item = Node<'n>>, key: &str) -> Result<Node<'n>> {
    options
        .next()
        .filter(|_| options.next().is_none())
        .ok_or_else(|| format!("expected one {key} for the requested API change"))
}

fn plain(s: &Source<'_>, owner: Node<'_>) -> Result<()> {
    s.check_reachable(owner)?;
    if owner
        .parent()
        .is_some_and(|p| p.kind() == "decorated_definition")
        || nodes(owner, "yield").next().is_some()
        || nodes(owner, "global_statement").next().is_some()
        || nodes(owner, "nonlocal_statement").next().is_some()
        || nodes(owner, "function_definition").any(|m| m != owner)
        || !s.get(owner).starts_with("def ")
    {
        return Err("select a plain function without nested scopes".into());
    }
    Ok(())
}

fn has(s: &Source<'_>, scope: Node<'_>, name: &str) -> bool {
    nodes(scope, "identifier").any(|id| s.get(id) == name)
}

struct Build<'s> {
    src: &'s Source<'s>,
    proof: Proof,
    nl: &'static str,
    edits: Vec<Edit>,
}

impl Build<'_> {
    fn replace(&mut self, anchor: Node<'_>, role: &'static str, value: String) -> Result<()> {
        self.src.check_reachable(anchor)?;
        self.proof
            .uses
            .push((role, anchor.start_position().row + 1));
        self.edits.push(Edit {
            range: anchor.byte_range(),
            value,
        });
        Ok(())
    }
    fn insert(
        &mut self,
        anchor: Node<'_>,
        role: &'static str,
        at: usize,
        code: String,
    ) -> Result<()> {
        self.src.check_reachable(anchor)?;
        self.proof
            .uses
            .push((role, anchor.start_position().row + 1));
        self.edits.push(Edit::insert(at, code));
        Ok(())
    }

    fn parameter(&mut self, func: Node<'_>, default: &str) -> Result<()> {
        let s = self.src;
        let params = field(func, "parameters")?;
        let items = children(params);
        let Some(&last) = items.last() else {
            return Err("expected an existing parameter".into());
        };
        if has(s, func, &self.proof.name)
            || items.iter().any(|p| {
                !matches!(
                    p.kind(),
                    "identifier"
                        | "default_parameter"
                        | "typed_parameter"
                        | "typed_default_parameter"
                        | "dictionary_splat_pattern"
                        | "keyword_separator"
                )
            })
        {
            return Err("conflicting name or unsupported parameter list".into());
        }
        let option = format!("{}={default}", self.proof.name);
        if last.kind() == "dictionary_splat_pattern" {
            self.insert(
                params,
                "parameter",
                last.start_byte(),
                format!("{option}, "),
            )
        } else {
            self.insert(params, "parameter", last.end_byte(), format!(", {option}"))
        }
    }
}

impl Proof {
    fn targets<'n>(&self, s: &'n Source<'_>) -> Vec<Node<'n>> {
        match self.effect {
            Effect::Predicate | Effect::Field | Effect::Writer(_) | Effect::Rename { .. } => {
                nodes(s.root(), "class_definition")
                    .filter(|&c| {
                        c.child_by_field_name("name")
                            .is_some_and(|id| s.get(id).eq_ignore_ascii_case(&self.owner))
                    })
                    .collect()
            }
            Effect::Fallback | Effect::Handle(_) | Effect::Keyword => {
                let (owner, member) = self
                    .owner
                    .rsplit_once('.')
                    .map_or((None, self.owner.as_str()), |(c, m)| (Some(c), m));
                nodes(s.root(), "function_definition")
                    .filter(|&m| {
                        s.is(m, "name", member)
                            && owner.is_none_or(|name| {
                                enclosing(m, "class_definition")
                                    .is_some_and(|c| s.is(c, "name", name))
                            })
                    })
                    .collect()
            }
        }
    }

    fn build<'s>(&self, s: &'s Source<'s>) -> Result<(Build<'s>, Node<'s>)> {
        let mut plan = Build {
            src: s,
            nl: if s.text.contains('\r') { "\r\n" } else { "\n" },
            proof: Proof {
                uses: vec![],
                ..self.clone()
            },
            edits: vec![],
        };
        let target = one(self.targets(s).into_iter(), &self.owner)?;
        let site = match self.effect {
            Effect::Fallback => fallback::forward(&mut plan, target)?,
            Effect::Predicate => predicate::forward(&mut plan, target)?,
            Effect::Field => result::forward(&mut plan, target)?,
            Effect::Handle(capture) => exceptions::policy(&mut plan, target, capture)?,
            Effect::Keyword => keyword::extend(&mut plan, target)?,
            Effect::Writer(_) => writer::forward(&mut plan, target)?,
            Effect::Rename { .. } => rename::forward(&mut plan, target)?,
        };
        Ok((plan, site))
    }
}

pub(super) fn requested(ctx: &Context<'_>, paths: &[&str]) -> Result<Option<Change>> {
    let Some(goal) = instruction(ctx.ticket)? else {
        return Ok(None);
    };
    resolve(ctx, paths, goal).map(Some)
}

/// A common missing-attribute observation may locate an existing
/// unforwarded local. Only consider an identifier also in the brief
/// and bound in the producer, with every failing test at its return.
pub(super) fn diagnosed(
    ctx: &Context<'_>,
    paths: &[&str],
    reading: &super::Reading,
) -> Result<Option<Change>> {
    if let Some(change) = fallback::diagnosed(ctx, paths, reading)? {
        return Ok(Some(change));
    }
    if let Some(proof) = predicate::diagnosed(ctx.ticket, reading) {
        return resolve(ctx, paths, proof).map(Some);
    }
    if let Some(proof) = keyword::diagnosed(ctx.ticket, reading) {
        return resolve(ctx, paths, proof).map(Some);
    }
    if let Some(proof) = writer::diagnosed(ctx.ticket, reading) {
        return resolve(ctx, paths, proof).map(Some);
    }
    if let Some(proof) = rename::diagnosed(ctx.ticket, reading) {
        return resolve(ctx, paths, proof).map(Some);
    }
    if rename::request(ctx.ticket).is_some() {
        return Err("a method rename needs the same missing attribute on a matching receiver in all failing checks".into());
    }
    Ok(missing_field(ctx, paths, reading))
}

fn missing_field(ctx: &Context<'_>, paths: &[&str], reading: &super::Reading) -> Option<Change> {
    let (owner, field) = super::records::summary::missing(reading)?;
    let words = ctx
        .ticket
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .filter(|w| !w.is_empty())
        .collect::<Vec<_>>();
    let mentions = |names: &[&str]| {
        words
            .iter()
            .any(|w| names.iter().any(|v| w.eq_ignore_ascii_case(v)))
    };
    if !words.contains(&field)
        || field == "exc_info"
        || !mentions(&[owner])
        || !mentions(&[
            "missing", "add", "expose", "return", "include", "lacks", "needs", "report",
        ])
        || mentions(&[
            "never", "avoid", "not", "remove", "hide", "without", "don", "shouldn", "no",
        ])
    {
        return None;
    }
    let proof = instruction(&format!("Add {field} field to {owner}")).ok()??;
    let change = resolve(ctx, paths, proof).ok()?;
    reading
        .failed
        .iter()
        .all(|name| {
            reading.traces.iter().any(|t| {
                t.check == *name && t.path == change.path && t.lines.contains(&change.line)
            })
        })
        .then_some(change)
}

fn resolve(ctx: &Context<'_>, paths: &[&str], goal: Proof) -> Result<Change> {
    let mut result = None;
    let mut budget = 128;
    for &path in paths {
        let text = ctx.files[path];
        let key = goal.owner.rsplit('.').next().unwrap_or_default();
        if !text
            .as_bytes()
            .windows(key.len())
            .any(|w| w.eq_ignore_ascii_case(key.as_bytes()))
        {
            continue;
        }
        if budget == 0 {
            return Err("narrow the requested API to one module".into());
        }
        budget -= 1;
        let s = Source::snapshot(path, text)?;
        if goal.targets(&s).is_empty() {
            continue;
        }
        if result.is_some() {
            return Err("ambiguous public API declaration".into());
        }
        let mut bound = goal.clone();
        if let Effect::Rename { inherited, .. } = &mut bound.effect {
            *inherited = rename::external(ctx, path, &goal, &s)?;
        }
        let (plan, site) = bound.build(&s)?;
        result = Some(Change {
            operation: match goal.effect {
                Effect::Fallback => "sibling_predicate_default",
                Effect::Predicate => "status_from_guards",
                Effect::Field => "return_field",
                Effect::Handle(_) => "exception_policy",
                Effect::Keyword => "accept_keyword",
                Effect::Writer(_) => "forward_writer_options",
                Effect::Rename { .. } => "rename_method",
            },
            priority: 0,
            path: path.into(),
            line: site.start_position().row + 1,
            start: site.start_byte(),
            end: site.end_byte(),
            replacement: goal.name.clone(),
            binding: Some(Box::new(Binding::Api(plan.proof))),
        });
    }
    result.ok_or_else(|| "requested API was not found in the supplied modules".into())
}

pub(super) fn materialize(
    s: &Source<'_>,
    change: &Change,
    proof: &Proof,
    ctx: &Context<'_>,
) -> Result<String> {
    if rename::external(ctx, &change.path, proof, s)? != proof.inherited() {
        return Err("the imported class hierarchy changed before renaming".into());
    }
    if proof.fallback() && fallback::request(ctx.ticket) != Some((&proof.owner, &proof.name)) {
        return Err("callback request changed before materialization".into());
    }
    if matches!(proof.effect, Effect::Predicate)
        && !predicate::requested(ctx.ticket, &proof.owner, &proof.name)
    {
        return Err("the status query changed before materialization".into());
    }
    if matches!(proof.effect, Effect::Writer(_)) && !writer::requested(ctx.ticket, &proof.owner) {
        return Err("the constructor request changed before materialization".into());
    }
    if s.text.contains('\r') && s.text.replace("\r\n", "").contains(['\r', '\n']) {
        return Err("mixed line endings".into());
    }
    let (plan, site) = proof.build(s)?;
    if plan.proof != *proof
        || site.byte_range() != (change.start..change.end)
        || change.replacement != proof.name
    {
        return Err("API bindings changed during the repair".into());
    }
    let text = s.rewrite(plan.edits)?;
    let after = Source::snapshot(&change.path, &text)?;
    let target = one(proof.targets(&after).into_iter(), &proof.owner)?;
    let names = nodes(target, "identifier")
        .filter(|&id| after.get(id) == proof.name)
        .count();
    let expected = match proof.effect {
        Effect::Fallback => 4,
        Effect::Predicate => 1,
        Effect::Field => 3,
        Effect::Writer(_) => 4,
        Effect::Rename { .. } => {
            rename::verify(s, &after, proof)?;
            return Ok(text);
        }
        Effect::Handle(_) => 2,
        Effect::Keyword => {
            if proof.uses.iter().any(|(role, _)| *role == "pass keyword") {
                3
            } else {
                2
            }
        }
    };
    if names != expected {
        return Err("introduced parameter or use has a different binding".into());
    }
    Ok(text)
}
