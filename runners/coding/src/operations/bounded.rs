//! Add a limited sibling to an existing tree operation. Keep the original
//! public interface, factor the method once and transfer a local example
//! of pre-decode accounting into its tail reader.
mod inspection;
mod reader;

use super::{
    regression::public,
    tail::{declares, method, parameters, top_level},
    transition::text,
};
use crate::{evidence::Evidence, sha, source::*};
use serde::Deserialize;
use std::collections::BTreeSet;
use tree_sitter::Node;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Spec {
    via: String,
    edges: String,
    leaf_bytes: String,
    invalid: String,
    slot: Slot,
    local: String,
    inspection: Inspection,
    tail: String,
    read: Read,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Slot {
    method: String,
    arguments: Vec<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Inspection {
    function: String,
    flag: String,
    limit: usize,
    cost: usize,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Read {
    like: String,
    size: usize,
    height: usize,
    edge_error: String,
    leaf_error: String,
}

impl Read {
    fn argument<'a>(&self, names: &[&'a str], position: usize) -> Result<&'a str> {
        names
            .get(position - 1)
            .copied()
            .ok_or_else(|| "invalid size or height position in the example reader".into())
    }
}

fn parse(raw: &str, original: &str, new: &str) -> Result<Spec> {
    if raw.len() > 4096 {
        return Err("source budget specification exceeds 4 KiB".into());
    }
    let spec: Spec =
        serde_json::from_str(raw).map_err(|err| format!("invalid source budget: {err}"))?;
    let (read, inspection) = (&spec.read, &spec.inspection);
    for label in [
        &spec.invalid,
        &spec.local,
        &read.edge_error,
        &read.leaf_error,
    ] {
        text(label)?;
    }
    let mut names = BTreeSet::from([
        "self",
        "read_source",
        "inspection_cost",
        "min",
        "int",
        "type",
        "len",
        "_",
    ]);
    for name in [
        original,
        new,
        &spec.via,
        &spec.tail,
        &spec.slot.method,
        &spec.edges,
        &spec.leaf_bytes,
        &inspection.function,
        &inspection.flag,
    ] {
        if name.starts_with('_') {
            identifier(name)?;
        } else {
            public(name)?;
        }
        if !names.insert(name) || name.starts_with("__") || name.len() > 80 {
            return Err("use distinct, non-reserved method and budget names".into());
        }
    }
    if !spec.via.starts_with('_')
        || spec.slot.arguments.is_empty()
        || [inspection.limit, inspection.cost, read.size, read.height].contains(&0)
        || read.size == read.height
    {
        return Err(
            "use a private worker, slot arguments and distinct one-based read positions".into(),
        );
    }
    Ok(spec)
}

fn plain_assignment<'a>(s: &Source<'_>, stmt: Node<'a>, name: &str) -> Result<Node<'a>> {
    super::tail::assignment(stmt)
        .filter(|(left, _)| s.get(*left) == name)
        .map(|(_, rhs)| rhs)
        .ok_or_else(|| format!("expected an assignment to {name}"))
}

fn owner<'a>(s: &'a Source<'_>, g: &mut Evidence, class: &str, roles: &[&str]) -> Result<Node<'a>> {
    let c = top_level(s, g, class)?;
    if let Some(bases) = c.child_by_field_name("superclasses") {
        let names = children(bases);
        let [base] = names.as_slice() else {
            return Err("expected a single local base class".into());
        };
        let parent = super::tail::owner(s, g, s.get(*base))?;
        if parent.start_byte() >= c.start_byte()
            || nodes(parent, "identifier").any(|n| {
                (roles.contains(&s.get(n)) || s.get(n) == "__init_subclass__") && declares(n)
            })
        {
            return Err("the local base may change the requested interface".into());
        }
    }
    Ok(c)
}

fn body_start(s: &Source<'_>, function: Node<'_>) -> Result<usize> {
    let body = field(function, "body")?;
    let first = body.named_child(0).ok_or("empty method")?;
    let head = if first.kind() == "expression_statement"
        && first.named_child(0).is_some_and(|n| n.kind() == "string")
    {
        first.next_named_sibling().ok_or("expected a method body")?
    } else {
        first
    };
    if s.indent(head)? != "        "
        || s.indent(function)? != "    "
        || function.child_by_field_name("return_type").is_some()
    {
        return Err("expected ordinary four-space instance methods".into());
    }
    Ok(head.start_byte())
}

struct Signature {
    private: String,
    bounded: String,
    forwarded: String,
}

fn signature(s: &Source<'_>, entry: Node<'_>, new: &str, spec: &Spec) -> Result<Signature> {
    let params = field(entry, "parameters")?;
    let names = parameters(s, entry)?;
    let mut args = Vec::new();
    let mut keywords = false;
    for node in children(params).into_iter().skip(1) {
        let name = match node.kind() {
            "identifier" => s.get(node),
            "default_parameter"
                if matches!(
                    field(node, "value")?.kind(),
                    "none" | "integer" | "true" | "false" | "string"
                ) && nodes(node, "interpolation").next().is_none() =>
            {
                s.get(field(node, "name")?)
            }
            "keyword_separator" if !keywords => {
                keywords = true;
                continue;
            }
            _ => return Err("use plain parameters with immutable defaults".into()),
        };
        args.push(if keywords {
            format!("{name}={name}")
        } else {
            name.into()
        });
    }
    if args.is_empty()
        || spec
            .slot
            .arguments
            .iter()
            .any(|n| !names[1..].contains(&n.as_str()))
    {
        return Err("slot arguments must be bound by the original interface".into());
    }
    let mut prefix = s
        .get(params)
        .strip_suffix(')')
        .ok_or("invalid method signature")?
        .to_string();
    if prefix.ends_with(',') || prefix.contains('\n') {
        return Err("expected a single-line parameter list".into());
    }
    if !keywords {
        prefix.push_str(", *");
    }
    let (via, edges, bytes) = (&spec.via, &spec.edges, &spec.leaf_bytes);
    Ok(Signature {
        private: format!("def {via}{prefix}, {edges}=None, {bytes}=None):"),
        bounded: format!("def {new}{prefix}, {edges}, {bytes}):"),
        forwarded: args.join(", "),
    })
}

fn free_names(
    s: &Source<'_>,
    entry: Node<'_>,
    tail: Node<'_>,
    spec: &Spec,
    check: &str,
    done: bool,
) -> Result<()> {
    let reserved = ["min", "int", "type", "len"];
    if nodes(s.root(), "identifier").any(|n| {
        reserved.contains(&s.get(n)) && declares(n) && enclosing(n, "function_definition").is_none()
    }) {
        return Err("a required Python builtin is shadowed".into());
    }
    let avoid = [
        spec.edges.as_str(),
        spec.leaf_bytes.as_str(),
        "inspection_cost",
        "read_source",
    ];
    if avoid.contains(&check)
        || [entry, tail].into_iter().any(|method| {
            nodes(method, "identifier").any(|id| {
                let name = s.get(id);
                !done && avoid.contains(&name)
                    || (reserved.contains(&name) || name == check) && declares(id)
            })
        })
    {
        return Err("a method would shadow a limit, checker or generated local".into());
    }
    Ok(())
}

pub(super) fn add(
    s: &Source<'_>,
    g: &mut Evidence,
    class: &str,
    original: &str,
    new: &str,
    raw: &str,
) -> Result<Vec<Edit>> {
    let spec = parse(raw, original, new)?;
    let (via, edges, bytes) = (&spec.via, &spec.edges, &spec.leaf_bytes);
    let c = owner(s, g, class, &[original, new, via, &spec.tail])?;
    let entry = method(s, g, c, original)?;
    let tail = method(s, g, c, &spec.tail)?;
    let slot = method(s, g, c, &spec.slot.method)?;
    if parameters(s, slot)?.len() != spec.slot.arguments.len() + 1 {
        return Err("wrong number of slot arguments".into());
    }
    let done = nodes(c, "identifier").any(|n| s.get(n) == new || s.get(n) == via);
    let worker = if done {
        let limited = method(s, g, c, new)?;
        let shared = method(s, g, c, via)?;
        if entry.next_named_sibling() != Some(limited)
            || limited.next_named_sibling() != Some(shared)
        {
            return Err("the new interface or worker conflicts with an existing member".into());
        }
        shared
    } else {
        entry
    };
    let model = reader::learn(s, g, c, &spec)?;
    let check = model.check;
    free_names(s, worker, tail, &spec, check, done)?;
    let sig = signature(s, entry, new, &spec)?;
    let inspection = inspection::bind(s, g, worker, &spec, &model, done)?;
    let head = &s.text[entry.start_byte()..body_start(s, entry)?];
    let original_body = inspection.worker_body(s, worker, body_start(s, worker)?, &spec, done)?;
    let call = format!("self.{via}({}", sig.forwarded);
    let wrappers = format!(
        "{head}return {call})\n\n\
         {i}{bounded}\n\
         {j}\"\"\"Like {original}, with separate source edge and leaf byte limits.\"\"\"\n\
         {j}{check}(type({edges}) is int and {edges} >= 0 and\n\
         {j}         type({bytes}) is int and {bytes} >= 0, '{invalid}')\n\
         {j}{local}\n\
         {j}self.{slot}({args})\n\
         {j}return {call},\n\
         {j}       {edges}={edges}, {bytes}={bytes})\n\n\
         {i}{private}\n\
         {j}{original_body}",
        i = " ".repeat(4),
        j = " ".repeat(8),
        bounded = sig.bounded,
        private = sig.private,
        invalid = spec.invalid,
        local = inspection.local,
        slot = spec.slot.method,
        args = spec.slot.arguments.join(", ")
    );
    let params = field(tail, "parameters")?;
    let suffix = format!(", *, {edges}=None, {bytes}=None)");
    let before = s
        .get(params)
        .strip_suffix(if done { &suffix } else { ")" })
        .ok_or("the tail limits changed")?;
    if before.contains(['*', '\n']) || before.ends_with(',') || s.indent(tail)? != "    " {
        return Err("expected positional parameters on the original tail method".into());
    }
    let extended = format!("{before}{suffix}");
    let body = field(tail, "body")?;
    if s.indent(body)? != "        " || body_start(s, tail)? != body.start_byte() {
        return Err("expected a direct tail implementation".into());
    }
    let guarded = model.apply(s, g, tail, body, done)?;
    let digest = sha(&format!(
        "{wrappers}\0{extended}\0{guarded}\0{}",
        s.get(slot)
    ));
    g.operands(&digest, None)?;
    g.observe(
        "CodeBoundedVariant",
        &[
            ("class", class),
            ("original", original),
            ("bounded", new),
            ("worker", via),
            ("edges", edges),
            ("leaf_bytes", bytes),
            ("tail", &spec.tail),
            ("slot", &spec.slot.method),
        ],
    )?;
    if done {
        if s.text[entry.start_byte()..worker.end_byte()] != wrappers || s.get(body) != guarded {
            return Err(
                "the existing limits, wrapper or tail differ from the requested change".into(),
            );
        }
        return Ok(vec![]);
    }
    Ok(vec![
        Edit::replace(entry, wrappers),
        Edit::replace(params, extended),
        Edit::replace(body, guarded),
    ])
}
