//! Transfer a project's collection access convention to a consumer.
//! Require a visible implementation that reads the raw field, another
//! method iterating its result, and observed use of each loop we change.
use super::{trace::Site, Binding, Change, Context, Reading};
use crate::source::{children, enclosing, identifier, nodes, Edit, Result, Source};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Access {
    pub path: String,
    pub class: String,
    pub declaration: usize,
    pub example: usize,
    pub lines: Vec<usize>,
}

struct Getter {
    proof: Access,
    name: String,
    field: String,
    argument: Option<String>,
}

fn line(n: Node<'_>) -> usize {
    n.start_position().row + 1
}

fn same_name(name: &str) -> String {
    name.replace('_', "").to_ascii_lowercase()
}

fn parameter<'s>(src: &Source<'s>, arg: Node<'_>) -> Option<&'s str> {
    let n = match arg.kind() {
        "identifier" => arg,
        "typed_parameter" => arg.named_child(0)?,
        _ => return None,
    };
    identifier(src.get(n)).ok()
}

/// Recognize a member read returned directly or through a local accumulator.
/// Consumers teach both the method spelling and whether a context is passed.
fn getter(src: &Source<'_>, path: &str, class: Node<'_>, f: Node<'_>) -> Option<Getter> {
    let name = src.get(f.child_by_field_name("name")?);
    let field = name
        .strip_prefix("get_")
        .or_else(|| name.strip_prefix("iter_"))?;
    identifier(field).ok()?;
    if f.child(0)?.kind() == "async"
        || children(class.child_by_field_name("body")?)
            .into_iter()
            .filter(|&s| {
                let member = match s.kind() {
                    "expression_statement" => s.named_child(0).unwrap_or(s),
                    "decorated_definition" => s.child_by_field_name("definition").unwrap_or(s),
                    _ => s,
                };
                src.is(member, "name", name) || src.is(member, "left", name)
            })
            .count()
            != 1
    {
        return None;
    }
    let args = children(f.child_by_field_name("parameters")?);
    let argument = match args.as_slice() {
        [one] if parameter(src, *one)? == "self" => None,
        [one, two] if parameter(src, *one)? == "self" => Some(parameter(src, *two)?),
        _ => return None,
    };
    let body = f.child_by_field_name("body")?;
    let raw = format!("self.{field}");
    let mut reads = nodes(body, "attribute")
        .filter(|&n| src.get(n) == raw && enclosing(n, "function_definition") == Some(f));
    let read = reads.next()?;
    let origin = read.parent()?;
    if origin.kind() == "assignment" && origin.child_by_field_name("right")? == read {
        let local = origin.child_by_field_name("left")?;
        if local.kind() != "identifier"
            || origin.parent()?.parent()? != body
            || nodes(body, "assignment").any(|later| {
                later != origin
                    && src.is(later, "left", src.get(local))
                    && !later.child_by_field_name("right").is_some_and(|rhs| {
                        nodes(rhs, "identifier").any(|v| src.get(v) == src.get(local))
                    })
            })
            || !nodes(body, "return_statement").any(|r| {
                r.start_byte() > origin.end_byte()
                    && enclosing(r, "function_definition") == Some(f)
                    && r.named_child(0)
                        .is_some_and(|v| src.get(v) == src.get(local))
            })
        {
            return None;
        }
    } else if origin.kind() != "return_statement" && origin.kind() != "yield" {
        return None;
    }
    if !["assignment", "augmented_assignment"]
        .into_iter()
        .all(|kind| nodes(body, kind).all(|a| !src.is(a, "left", &raw)))
    {
        return None;
    }
    let call = format!("self.{name}({})", argument.unwrap_or(""));
    let example = nodes(class, "for_statement").find(|&other| {
        enclosing(other, "class_definition") == Some(class)
            && enclosing(other, "function_definition")
                .is_some_and(|g| g != f && g.parent() == class.child_by_field_name("body"))
            && src.is(other, "right", &call)
            && src.check_reachable(other).is_ok()
    })?;
    Some(Getter {
        proof: Access {
            path: path.to_owned(),
            class: src.get(class.child_by_field_name("name")?).to_owned(),
            declaration: line(f),
            example: line(example),
            lines: vec![],
        },
        name: name.to_owned(),
        field: field.to_owned(),
        argument: argument.map(str::to_owned),
    })
}

#[derive(Default)]
pub(super) struct Catalog {
    by_class: BTreeMap<String, Option<Vec<Getter>>>,
}

impl Catalog {
    // A second binding even in another file invalidates the name heuristic.
    // If we cannot finish the inventory, never use a partial index.
    fn read(ctx: &Context<'_>) -> Option<Self> {
        let mut index = Self::default();
        let sources = ctx
            .files
            .iter()
            .filter(|(path, text)| ctx.editable(path) && text.contains("class"))
            .collect::<Vec<_>>();
        if sources.iter().map(|(_, text)| text.len()).sum::<usize>() > 8 << 20 {
            return None;
        }
        let mut methods = 0;
        for (&path, &text) in sources {
            let src = Source::snapshot(path, text).ok()?;
            for class in nodes(src.root(), "class_definition") {
                let name = same_name(src.get(class.child_by_field_name("name")?));
                let mut values = Vec::new();
                if class.parent()? == src.root() {
                    let body = class.child_by_field_name("body")?;
                    for f in children(body)
                        .into_iter()
                        .filter(|n| n.kind() == "function_definition")
                    {
                        methods += 1;
                        if methods > 8192 {
                            return None;
                        }
                        if let Some(g) = getter(&src, path, class, f) {
                            values.push(g);
                        }
                    }
                }
                index
                    .by_class
                    .entry(name)
                    .and_modify(|entry| *entry = None)
                    .or_insert(Some(values));
            }
        }
        Some(index)
    }
}

struct Target<'s> {
    class: &'s str,
    field: &'s str,
    receiver: &'s str,
    argument: Option<&'s str>,
    root: &'s str,
}

fn target<'s>(src: &Source<'s>, attr: Node<'_>) -> Option<Target<'s>> {
    if attr.kind() != "attribute" {
        return None;
    }
    let field = identifier(src.get(attr.child_by_field_name("attribute")?)).ok()?;
    let receiver = attr.child_by_field_name("object")?;
    let (class, argument) = match receiver.kind() {
        "identifier" if src.get(receiver) == "self" => (
            src.get(enclosing(receiver, "class_definition")?.child_by_field_name("name")?),
            None,
        ),
        "identifier" => (src.get(receiver), None),
        "attribute" => (
            src.get(receiver.child_by_field_name("attribute")?),
            Some(identifier(src.get(receiver.child_by_field_name("object")?)).ok()?),
        ),
        _ => return None,
    };
    let receiver = src.get(receiver);
    Some(Target {
        class,
        field,
        receiver,
        argument,
        root: argument.unwrap_or(receiver),
    })
}

/// Revisit all matching loops in the same lexical body. Never edit a
/// second function on the strength of a failure here.
fn loops<'t>(src: &Source<'_>, first: Node<'t>, root: &str) -> Option<Vec<Node<'t>>> {
    let owner = enclosing(first, "function_definition")?;
    let body = owner.child_by_field_name("body")?;
    if src.get(body).len() > 32768 {
        return None;
    }
    let group: Vec<_> = nodes(body, "for_statement")
        .filter(|&n| enclosing(n, "function_definition") == Some(owner))
        .filter_map(|n| n.child_by_field_name("right"))
        .filter(|&n| src.get(n) == src.get(first))
        .collect();
    if !(1..=8).contains(&group.len()) || !group.contains(&first) {
        return None;
    }
    for kind in [
        "assignment",
        "augmented_assignment",
        "named_expression",
        "for_statement",
        "as_pattern",
    ] {
        if nodes(body, kind).any(|n| {
            n.start_byte() > group[0].start_byte()
                && ["left", "name", "alias"]
                    .iter()
                    .filter_map(|k| n.child_by_field_name(k))
                    .any(|v| nodes(v, "identifier").any(|x| src.get(x) == root))
        }) {
            return None;
        }
    }
    Some(group)
}

fn infer(
    path: &str,
    src: &Source<'_>,
    attr: Node<'_>,
    hint: Target<'_>,
    catalog: &Catalog,
    covered: &BTreeSet<usize>,
    site: &Site,
) -> Option<Change> {
    let methods = catalog.by_class.get(&same_name(hint.class))?.as_ref()?;
    let mut choices = methods.iter().filter(|g| {
        g.field == hint.field
            && g.argument
                .as_deref()
                .is_none_or(|v| Some(v) == hint.argument)
    });
    let g = choices.next()?;
    let owner = enclosing(attr, "function_definition")?;
    if choices.next().is_some() || (path == g.proof.path && line(owner) == g.proof.declaration) {
        return None;
    }
    let group = loops(src, attr, hint.root)?;
    let mut proof = g.proof.clone();
    proof.lines = group.iter().copied().map(line).collect();
    if proof.lines.iter().any(|l| !covered.contains(l)) {
        return None;
    }
    let call = format!(
        "{}.{}({})",
        hint.receiver,
        g.name,
        g.argument.as_deref().unwrap_or("")
    );
    Some(Change {
        path: path.to_owned(),
        line: site.line,
        start: group[0].start_byte(),
        end: group[0].end_byte(),
        replacement: call,
        operation: "iterate_through_accessor",
        priority: site.priority + 90,
        binding: Some(Box::new(Binding::Access(proof))),
    })
}

pub(super) fn enumerate(
    ctx: &Context<'_>,
    path: &str,
    src: &Source<'_>,
    sites: &[Site],
    reading: &Reading,
    index: &mut Option<Catalog>,
    changes: &mut Vec<Change>,
) {
    let active = sites
        .iter()
        .filter(|s| s.faults.assertion)
        .map(|s| (s.line, s))
        .collect::<BTreeMap<_, _>>();
    if active.is_empty() {
        return;
    }
    let covered = reading
        .traces
        .iter()
        .filter(|t| t.path == path)
        .flat_map(|t| t.lines.iter().copied())
        .collect::<BTreeSet<_>>();
    for n in nodes(src.root(), "for_statement").take(1024) {
        let Some(site) = active.get(&line(n)) else {
            continue;
        };
        let Some(attr) = n.child_by_field_name("right") else {
            continue;
        };
        let Some(hint) = target(src, attr) else {
            continue;
        };
        let catalog = index.get_or_insert_with(|| Catalog::read(ctx).unwrap_or_default());
        if let Some(change) = infer(path, src, attr, hint, catalog, &covered, site) {
            changes.push(change);
        }
    }
}

pub(super) fn edits(src: &Source<'_>, change: &Change, proof: &Access) -> Result<Vec<Edit>> {
    let bind = || {
        let first = src
            .root()
            .named_descendant_for_byte_range(change.start, change.end)?;
        let hint = target(src, first)?;
        let group = loops(src, first, hint.root)?;
        (group
            .iter()
            .copied()
            .map(line)
            .eq(proof.lines.iter().copied())
            && proof.lines.contains(&change.line))
        .then_some(group)
    };
    let group = bind().ok_or("collection consumers changed")?;
    Ok(group
        .into_iter()
        .map(|n| Edit::replace(n, &change.replacement))
        .collect())
}
