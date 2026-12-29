//! Restore positional information where a caller discards it. Follow a
//! specific imported helper to its implementation in the original corpus.
//! The helper is evidence, never a second edit or an inferred global API.
use super::*;
use crate::repair::forward::import_path;

mod dispatch;
mod literal;
mod pairs;
mod projection;
mod reverse;

type Facts = Vec<(&'static str, usize)>;

#[derive(Clone, Copy, PartialEq)]
enum Intent {
    Literal,
    Project,
    Reverse,
}

fn intent(ticket: &str) -> Option<Intent> {
    let head = ticket.lines().next()?.to_ascii_lowercase();
    let words: Vec<_> = head.split(|c: char| !c.is_ascii_alphanumeric()).collect();
    let has = |options: &[&str]| words.iter().any(|w| options.contains(w));
    if has(&[
        "not", "avoid", "never", "remove", "without", "drop", "don", "ignore", "stop",
    ]) {
        return None;
    }
    if !has(&["index", "indices", "indexes", "position", "positions"]) {
        return (has(&["literal", "exact", "strict"])
            && has(&["key", "keys"])
            && has(&["dict", "dictionary", "mapping", "mappings"])
            && has(&[
                "require",
                "match",
                "compare",
                "matches",
                "comparison",
                "matching",
                "use",
            ]))
        .then_some(Intent::Literal);
    }
    let reverse = has(&["right", "reverse", "reversed", "backward", "backwards"])
        && has(&["preserve", "keep", "retain", "original"]);
    let project = has(&["collection", "sequence", "array", "input", "source", "list"])
        && has(&[
            "callback",
            "iteratee",
            "predicate",
            "visitor",
            "mapper",
            "arguments",
            "args",
        ]);
    match (project, reverse) {
        (true, false) => Some(Intent::Project),
        (false, true) => Some(Intent::Reverse),
        _ => None,
    }
}

fn parameter(s: &Source<'_>, node: Node<'_>) -> Option<String> {
    let n = match node.kind() {
        "identifier" => node,
        "typed_parameter" => node.named_child(0)?,
        "default_parameter" | "typed_default_parameter" => node.child_by_field_name("name")?,
        _ => return None,
    };
    (n.kind() == "identifier").then(|| s.get(n).into())
}

fn params(s: &Source<'_>, f: Node<'_>) -> Option<Vec<String>> {
    let names = children(f.child_by_field_name("parameters")?)
        .into_iter()
        .map(|n| parameter(s, n))
        .collect::<Option<Vec<_>>>()?;
    names
        .iter()
        .enumerate()
        .all(|(i, v)| !names[..i].contains(v))
        .then_some(names)
}

fn body(f: Node<'_>) -> Option<Vec<Node<'_>>> {
    let mut statements = suite(f.child_by_field_name("body")?);
    if statements.first().is_some_and(|n| {
        n.kind() == "expression_statement" && n.named_child(0).is_some_and(|v| v.kind() == "string")
    }) {
        statements.remove(0);
    }
    Some(statements)
}

fn arguments(call: Node<'_>) -> Option<Vec<Node<'_>>> {
    (call.kind() == "call").then_some(())?;
    Some(children(call.child_by_field_name("arguments")?))
}

/// Allow signature-only overloads before the implementation. Reject
/// decorated implementations and any rival module binding.
fn declared<'a>(s: &'a Source<'_>, name: &str) -> Option<Node<'a>> {
    if nodes(s.root(), "wildcard_import").next().is_some() {
        return None;
    }
    let f = unique(
        children(s.root())
            .into_iter()
            .filter(|&n| n.kind() == "function_definition" && s.is(n, "name", name)),
    )?;
    if !plain_scope(s, f) {
        return None;
    }
    for id in nodes(s.root(), "identifier").filter(|&n| s.get(n) == name && python_declaration(n)) {
        if Some(id) == f.child_by_field_name("name") {
            continue;
        }
        let owner = id.parent()?;
        if owner.kind() == "function_definition" && owner.child_by_field_name("name") == Some(id) {
            let wrapper = owner.parent()?;
            if wrapper.kind() == "decorated_definition"
                && wrapper.parent() == Some(s.root())
                && owner.end_byte() <= f.start_byte()
                && matches!(s.get(owner.child_by_field_name("body")?), "..." | "pass")
                && wrapper.named_child_count() == 2
                && overload(s, wrapper.named_child(0)?)
            {
                continue;
            }
            return None;
        }
        enclosing(id, "function_definition")?;
    }
    Some(f)
}

pub(in crate::repair::invariants) fn module_alias<'s>(
    s: &Source<'s>,
    local: &str,
) -> Option<&'s str> {
    let id = unique(
        nodes(s.root(), "identifier").filter(|&id| s.get(id) == local && python_declaration(id)),
    )?;
    let member = id.parent()?;
    let statement = member.parent()?;
    if statement.kind() != "import_statement" || statement.parent() != Some(s.root()) {
        return None;
    }
    Some(s.get(member.child_by_field_name("name").unwrap_or(member)))
}

fn overload(s: &Source<'_>, decorator: Node<'_>) -> bool {
    decorator.named_child(0).is_some_and(|v| match v.kind() {
        "identifier" => imported(s, v, "typing", "overload"),
        "attribute" => {
            s.is(v, "attribute", "overload")
                && v.child_by_field_name("object")
                    .is_some_and(|o| module_alias(s, s.get(o)) == Some("typing"))
        }
        _ => false,
    })
}

struct Library<'a> {
    path: &'a str,
    symbol: String,
    module: String,
    source: Source<'a>,
}

impl<'a> Library<'a> {
    fn resolve(ctx: &'a Context<'_>, path: &str, s: &Source<'_>, use_at: Node<'_>) -> Option<Self> {
        if use_at.kind() != "identifier" {
            return None;
        }
        let name = s.get(use_at);
        let id = unique(
            nodes(s.root(), "identifier").filter(|&id| s.get(id) == name && python_declaration(id)),
        )?;
        let entry = id.parent()?;
        let module = s.get(entry.parent()?.child_by_field_name("module_name")?);
        let symbol = s.get(entry.child_by_field_name("name").unwrap_or(entry));
        if !imported(s, use_at, module, symbol) {
            return None;
        }
        let target = import_path(ctx, path, module)?;
        if target == path || ctx.files[target].len() > 512 * 1024 {
            return None;
        }
        Some(Self {
            path: target,
            module: module.to_owned(),
            symbol: symbol.to_owned(),
            source: Source::snapshot(target, ctx.files[target]).ok()?,
        })
    }

    fn support(&self, def: Node<'_>, supports: Facts) -> Dependency {
        Dependency {
            kind: "iterator",
            path: self.path.into(),
            sha256: crate::sha(self.source.text),
            symbol: self.symbol.clone(),
            line: line(def),
            supports,
        }
    }
}

/// A forwarding wrapper may exchange the two inputs instead of repairing
/// the consumer. A change in lexical rank must not hide this alternative.
fn forwarded(s: &Source<'_>, stmt: Node<'_>) -> Option<Facts> {
    let owner = enclosing(stmt, "function_definition")?;
    let target = s.get(owner.child_by_field_name("name")?);
    let mut sites = Vec::new();
    for call in nodes(s.root(), "call").filter(|&n| s.is(n, "function", target)) {
        let Some(caller) = enclosing(call, "function_definition") else {
            continue;
        };
        if caller == owner
            || caller.parent() != Some(s.root())
            || call.parent()?.kind() != "return_statement"
            || !stable(s, caller, target)
        {
            continue;
        }
        let [x, y] = arguments(call)?[..] else {
            continue;
        };
        if s.get(x) != s.get(y)
            && [x, y]
                .iter()
                .all(|&v| v.kind() == "identifier" && argument(s, caller, s.get(v)).is_some())
        {
            sites.push((
                "direct forwarding caller",
                line(call.child_by_field_name("arguments")?),
            ));
        }
    }
    Some(sites)
}

pub(in crate::repair::invariants) fn derive(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    stmt: Node<'_>,
    priority: i32,
) -> Option<Change> {
    let (mut rule, library) = match (stmt.kind(), intent(ctx.ticket)?) {
        ("if_statement", Intent::Reverse) => reverse::recover(ctx, path, s, stmt)?,
        ("expression_statement", Intent::Literal) => literal::recover(ctx, path, s, stmt)?,
        ("expression_statement", Intent::Project) => projection::recover(ctx, path, s, stmt)?,
        _ => return None,
    };
    rule.supports.extend(forwarded(s, stmt)?);
    let mut change = offer(s, stmt, rule, path, priority)?;
    let Binding::Invariant { dependencies, .. } = change.binding.as_deref_mut()? else {
        return None;
    };
    dependencies.push(library);
    Some(change)
}

fn corroborated(change: &Change, reading: &Reading) -> bool {
    let Some(Binding::Invariant {
        supports,
        dependencies,
        ..
    }) = change.binding.as_deref()
    else {
        return false;
    };
    let [helper] = dependencies.as_slice() else {
        return false;
    };
    reading
        .traces
        .iter()
        .filter(|t| t.path == change.path && t.lines.contains(&change.line))
        .any(|t| {
            let Some(msg) = reading.diagnostics.get(&t.check) else {
                return false;
            };
            let seen = |what| {
                supports
                    .iter()
                    .any(|&(role, l)| role == what && t.lines.contains(&l))
            };
            let reached = |what| {
                reading.traces.iter().any(|other| {
                    other.path == helper.path
                        && other.check == t.check
                        && helper
                            .supports
                            .iter()
                            .any(|&(role, l)| role == what && other.lines.contains(&l))
                })
            };
            match change.operation {
                "literal_mapping_keys" => {
                    msg.starts_with("AssertionError:")
                        && seen("pair comparison")
                        && seen("stop on difference")
                        && reached("original mapping keys")
                        && reached("converted fallback")
                }
                "project_callback_arguments" => {
                    msg.starts_with("TypeError:")
                        && msg.contains(" missing ")
                        && msg.contains("required positional argument")
                        && t.frames.last() == Some(&change.line)
                        && seen("callback normalization")
                }
                "preserve_iteration_keys" => {
                    msg.starts_with("AssertionError:")
                        && seen("reversed values")
                        && seen("delegate call")
                        && seen("pair consumption")
                        && seen("index argument")
                        && reached("sequence positions")
                }
                _ => false,
            }
        })
}

pub(in crate::repair::invariants) fn enumerate(
    ctx: &Context<'_>,
    path: &str,
    s: &Source<'_>,
    sites: &[Site],
    reading: &Reading,
    out: &mut Vec<Change>,
) {
    let Some(request) = intent(ctx.ticket) else {
        return;
    };
    let kind = match request {
        Intent::Reverse => "if_statement",
        Intent::Project | Intent::Literal => "expression_statement",
    };
    for site in sites
        .iter()
        .filter(|site| match request {
            Intent::Reverse | Intent::Literal => site.faults.assertion,
            Intent::Project => site.faults.type_error,
        })
        .take(256)
    {
        let offset = site.offset
            + s.text[site.offset..]
                .bytes()
                .take_while(|b| matches!(b, b' ' | b'\t'))
                .count();
        let Some(stmt) = s
            .root()
            .descendant_for_byte_range(offset, offset + 1)
            .and_then(|n| enclosing(n, kind))
            .filter(|&n| n.start_byte() == offset)
        else {
            continue;
        };
        if let Some(change) = derive(ctx, path, s, stmt, site.priority + 185) {
            if corroborated(&change, reading) {
                out.push(change);
            }
        }
    }
}

#[cfg(test)]
mod tests;
