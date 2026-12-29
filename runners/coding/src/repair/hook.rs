//! In a batch loop, calling a private worker can skip a subclass effect.
//! Follow both public wrappers and the actual override observed in the
//! failing run. Never introduce a second acquisition of an ordinary lock.
use super::{
    edits,
    hierarchy::{self, code, method},
    Binding, Change, Context, Reading,
};
use crate::{operations::public_name, source::*};
use tree_sitter::Node;

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) struct Proof {
    pub owner: String,
    pub batch: String,
    pub method: String,
    pub child: String,
    pub path: String,
    pub delegate: usize,
    pub effect: usize,
    pub wrapper: usize,
    pub outer: usize,
    pub mutex: String,
    pub callback: String,
}

fn requested(ticket: &str) -> bool {
    let mut lines = ticket.lines().map(str::trim).filter(|l| {
        !l.is_empty() && !l.starts_with("Merge pull request #") && !l.starts_with("Co-authored-by:")
    });
    let Some(line) = lines.next() else {
        return false;
    };
    let words = line
        .split(|c: char| !c.is_alphanumeric() && c != '\'')
        .map(str::to_ascii_lowercase)
        .collect::<Vec<_>>();
    let any = |labels: &[&str]| words.iter().any(|w| labels.contains(&w.as_str()));
    lines.next().is_none()
        && any(&["apply", "call", "use", "invoke", "respect", "honor", "run"])
        && any(&["bulk", "batch", "batched"])
        && any(&["hook", "hooks", "overrides"])
        && !any(&[
            "not",
            "don't",
            "never",
            "skip",
            "avoid",
            "without",
            "remove",
            "disable",
            "instead",
            "except",
            "no",
            "shouldn't",
            "mustn't",
            "cannot",
            "ignore",
            "unrelated",
            "only",
        ])
}

fn direct(n: Node<'_>) -> Option<Node<'_>> {
    n.named_child(0)
        .filter(|call| n.kind() == "expression_statement" && call.kind() == "call")
}

fn wrapped<'a, 's>(s: &Source<'s>, f: Node<'a>) -> Option<(&'s str, Vec<Node<'a>>)> {
    let body = code(f.child_by_field_name("body")?);
    let suite = *body.first()?;
    if suite.kind() != "with_statement" {
        return Some(("", body));
    }
    if body.len() != 1 || !s.get(suite).starts_with("with ") {
        return None;
    }
    let clause = suite.named_child(0)?;
    let lock = clause.named_child(0)?.child_by_field_name("value")?;
    if clause.named_child_count() != 1 || !s.is(lock, "object", "self") {
        return None;
    }
    Some((s.get(lock), code(suite.child_by_field_name("body")?)))
}

fn arguments(s: &Source<'_>, f: Node<'_>, call: Node<'_>) -> Option<Vec<String>> {
    let params = children(f.child_by_field_name("parameters")?);
    let values = children(call.child_by_field_name("arguments")?);
    if values.is_empty() || values.len() + 1 != params.len() {
        return None;
    }
    let mut names = Vec::new();
    for (param, value) in params.into_iter().skip(1).zip(values) {
        let name = match param.kind() {
            "identifier" => s.get(param),
            "typed_parameter" => s.get(param.named_child(0)?),
            "default_parameter" | "typed_default_parameter" => {
                s.get(param.child_by_field_name("name")?)
            }
            _ => return None,
        };
        if !(value.kind() == "identifier" && s.get(value) == name
            || value.kind() == "keyword_argument"
                && s.is(value, "name", name)
                && s.is(value, "value", name))
        {
            return None;
        }
        names.push(s.get(value).to_string());
    }
    Some(names)
}

struct Dispatch<'s> {
    owner: &'s str,
    batch: &'s str,
    method: &'s str,
    mutex: &'s str,
    wrapper: usize,
    outer: usize,
    args: Vec<String>,
    signature: &'s str,
}

fn caller<'s>(s: &Source<'s>, id: Node<'_>) -> Option<Dispatch<'s>> {
    let raw = s.get(id);
    let entry = public_name(raw.strip_prefix('_')?).ok()?;
    let attr = id.parent().filter(|&p| s.is(p, "object", "self"))?;
    let invocation = attr
        .parent()
        .filter(|n| n.child_by_field_name("function") == Some(attr))?;
    s.check_reachable(invocation).ok()?;
    let stmt = invocation.parent()?;
    if direct(stmt) != Some(invocation) {
        return None;
    }
    let loop_ = stmt
        .parent()?
        .parent()
        .filter(|n| n.kind() == "for_statement")?;
    let many = enclosing(loop_, "function_definition")?;
    let batch = public_name(s.get(many.child_by_field_name("name")?).strip_prefix('_')?).ok()?;
    let cls = enclosing(many, "class_definition")?;
    let owner = s.get(cls.child_by_field_name("name")?);
    if hierarchy::class(s, s.root(), owner) != Some(cls)
        || cls.parent() != Some(s.root())
        || cls
            .child_by_field_name("superclasses")
            .is_some_and(|n| s.get(n) != "(object)")
        || entry == batch
        || code(many.child_by_field_name("body")?) != [loop_]
        || code(loop_.child_by_field_name("body")?) != [stmt]
        || loop_.child_by_field_name("alternative").is_some()
    {
        return None;
    }
    let public = method(s, cls, entry)?;
    let worker = method(s, cls, raw)?;
    let batch_entry = method(s, cls, batch)?;
    if method(s, cls, &format!("_{batch}"))? != many {
        return None;
    }
    let (mutex, single) = wrapped(s, public)?;
    let (lock, collection) = wrapped(s, batch_entry)?;
    let ([a], [b]) = (single.as_slice(), collection.as_slice()) else {
        return None;
    };
    let (one, all) = (direct(*a)?, direct(*b)?);
    let signature = s.get(public.child_by_field_name("parameters")?);
    if mutex != lock
        || !mutex.is_empty() && hierarchy::reentrant(s, cls, mutex).is_none()
        || !s.is(one, "function", s.get(attr))
        || !s.is(all, "function", &format!("self._{batch}"))
        || !s.is(worker, "parameters", signature)
        || !s.is(
            many,
            "parameters",
            s.get(batch_entry.child_by_field_name("parameters")?),
        )
        || !s.is(
            invocation,
            "arguments",
            s.get(one.child_by_field_name("arguments")?),
        )
    {
        return None;
    }
    let args = arguments(s, public, one)?;
    let params = arguments(s, batch_entry, all)?;
    let bound = loop_.child_by_field_name("left")?;
    let names = nodes(bound, "identifier")
        .map(|n| s.get(n))
        .collect::<Vec<_>>();
    if names.is_empty()
        || names.len() > args.len()
        || names.contains(&"self")
        || !names.iter().zip(&args).all(|(a, b)| *a == b)
        || params[1..] != args[names.len()..]
    {
        return None;
    }
    let source = loop_.child_by_field_name("right")?;
    let input = &params[0];
    if s.get(source) != input
        && !(source.kind() == "call"
            && s.is(source, "arguments", "()")
            && source
                .child_by_field_name("function")
                .is_some_and(|n| s.is(n, "object", input)))
    {
        return None;
    }
    Some(Dispatch {
        owner,
        batch,
        method: entry,
        mutex,
        wrapper: one.start_position().row + 1,
        outer: all.start_position().row + 1,
        args,
        signature,
    })
}

fn unshadowed(s: &Source<'_>, cls: Node<'_>, d: &Dispatch<'_>) -> bool {
    let entry = format!("self.{}", d.method);
    !nodes(cls, "function_definition").any(|node| {
        matches!(
            node.child_by_field_name("name").map(|id| s.get(id)),
            Some("__getattr__" | "__getattribute__" | "__setattr__")
        )
    }) && !nodes(cls, "assignment").any(|n| s.is(n, "left", &entry))
        && !nodes(cls, "identifier").any(|n| matches!(s.get(n), "setattr" | "delattr"))
}

fn override_site(s: &Source<'_>, cls: Node<'_>, d: &Dispatch<'_>, path: &str) -> Option<Proof> {
    let name = s.get(cls.child_by_field_name("name")?);
    if hierarchy::class(s, s.root(), name) != Some(cls)
        || !unshadowed(s, cls, d)
        || nodes(cls, "attribute")
            .any(|n| s.get(n) == d.mutex && !n.parent().is_some_and(|p| p.kind() == "with_item"))
    {
        return None;
    }
    let f = method(s, cls, d.method)?;
    let (mutex, body) = wrapped(s, f)?;
    let [call, effect] = body.as_slice() else {
        return None;
    };
    let (base, extra) = (direct(*call)?, direct(*effect)?);
    let function = extra.child_by_field_name("function")?;
    let callback = s.get(function.child_by_field_name("attribute")?);
    let fields = children(extra.child_by_field_name("arguments")?);
    if mutex != d.mutex
        || !s.is(f, "parameters", d.signature)
        || !s.is(base, "function", &format!("super().{}", d.method))
        || !edits::builtin_at(s, "super", base)
        || arguments(s, f, base)? != d.args
        || !s.is(function, "object", "self")
        || fields.is_empty()
        || !fields
            .iter()
            .all(|&id| id.kind() == "identifier" && d.args.iter().any(|name| name == s.get(id)))
        || [d.method, d.batch].contains(&callback.trim_start_matches('_'))
    {
        return None;
    }
    let hook = method(s, cls, callback)?;
    if nodes(hook, "call").any(|n| {
        n.child_by_field_name("function").is_some_and(|function| {
            function
                .child_by_field_name("attribute")
                .is_some_and(|id| [d.method, d.batch].contains(&s.get(id).trim_start_matches('_')))
        })
    }) {
        return None;
    }
    Some(Proof {
        owner: d.owner.into(),
        batch: d.batch.into(),
        method: d.method.into(),
        mutex: mutex.into(),
        child: name.into(),
        path: path.into(),
        callback: callback.into(),
        delegate: base.start_position().row + 1,
        effect: extra.start_position().row + 1,
        wrapper: d.wrapper,
        outer: d.outer,
    })
}

fn evidence(ctx: &Context<'_>, path: &str, s: &Source<'_>, id: Node<'_>) -> Option<Proof> {
    let d = caller(s, id)?;
    if !unshadowed(s, enclosing(id, "class_definition")?, &d) {
        return None;
    }
    let mut found = None;
    for (&p, &text) in &ctx.files {
        if !ctx.editable(p) || !text.contains(d.owner) || !text.contains("class ") {
            continue;
        }
        let child = Source::snapshot(p, text).ok()?;
        for cls in nodes(child.root(), "class_definition") {
            let Some(bases) = cls.child_by_field_name("superclasses") else {
                continue;
            };
            if !nodes(bases, "identifier").any(|id| child.get(id) == d.owner) {
                continue;
            }
            if !children(cls.child_by_field_name("body")?)
                .iter()
                .any(|&item| {
                    let stmt = match item.kind() {
                        "expression_statement" => item.named_child(0),
                        "decorated_definition" => item.child_by_field_name("definition"),
                        _ => Some(item),
                    };
                    stmt.is_some_and(|n| {
                        child.is(n, "name", d.method) || child.is(n, "left", d.method)
                    })
                })
            {
                continue;
            }
            let local = p == path
                && cls.parent() == Some(child.root())
                && child.get(bases) == format!("({})", d.owner)
                && hierarchy::class(&child, child.root(), d.owner)?.end_byte() < cls.start_byte();
            if found.is_some()
                || !(local || hierarchy::sibling_base(ctx, path, p, &child, cls, d.owner))
            {
                return None;
            }
            found = Some(override_site(&child, cls, &d, p)?);
        }
    }
    found
}

impl Proof {
    fn observed(&self, reading: &Reading, path: &str, line: usize) -> bool {
        reading.all_failures_reach(path, &[line, self.wrapper, self.outer])
            && reading.all_failures_reach(&self.path, &[self.delegate, self.effect])
    }
}

pub(super) fn diagnosed(
    ctx: &Context<'_>,
    paths: &[&str],
    reading: &Reading,
) -> Result<Option<Change>> {
    if !requested(ctx.ticket) {
        return Ok(None);
    }
    let mut result = None;
    for &path in paths {
        let Some(trace) = reading
            .traces
            .iter()
            .find(|t| t.path == path && reading.failed.contains(&t.check))
        else {
            continue;
        };
        let s = Source::snapshot(path, ctx.files[path])?;
        for call in nodes(s.root(), "call") {
            let line = call.start_position().row + 1;
            if !trace.lines.contains(&line) {
                continue;
            }
            let Some(id) = call
                .child_by_field_name("function")
                .and_then(|n| n.child_by_field_name("attribute"))
            else {
                continue;
            };
            let Some(proof) = evidence(ctx, path, &s, id) else {
                continue;
            };
            if !proof.observed(reading, path, line) {
                continue;
            }
            if result.is_some() {
                return Err("identify one batch operation and override".into());
            }
            result = Some(Change {
                path: path.into(),
                line,
                start: id.start_byte(),
                end: id.end_byte(),
                operation: "dispatch_batch_hook",
                priority: 0,
                replacement: proof.method.clone(),
                binding: Some(Box::new(Binding::Hook(proof))),
            });
        }
    }
    if result.is_none() {
        return Err("show a batch loop and one compatible override reached by every failing check, with reentrant locking if shared".into());
    }
    Ok(result)
}

pub(super) fn validate(
    before: &Source<'_>,
    after: &Source<'_>,
    change: &Change,
    ctx: &Context<'_>,
    proof: &Proof,
) -> Result<()> {
    let id = before
        .root()
        .named_descendant_for_byte_range(change.start, change.end)
        .ok_or("missing batch call")?;
    let revised = after
        .root()
        .named_descendant_for_byte_range(change.start, change.start + change.replacement.len())
        .ok_or("missing revised batch call")?;
    if id.kind() != "identifier"
        || id.start_byte() != change.start
        || id.end_byte() != change.end
        || evidence(ctx, &change.path, before, id).as_ref() != Some(proof)
        || change.replacement != proof.method
        || revised.kind() != "identifier"
        || after.get(revised) != proof.method
        || !revised
            .parent()
            .is_some_and(|n| after.is(n, "object", "self"))
    {
        return Err("the batch call no longer matches its public wrapper and override".into());
    }
    Ok(())
}
