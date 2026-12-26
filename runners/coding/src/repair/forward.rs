//! Follow an omitted option from a wrapper to a statically identifiable
//! declaration. Resolve an explicit local import by path, never by executing it.
use super::{
    edits::replaceable,
    trace::{Site, Vocabulary},
    Change, Context, Result,
};
use crate::source::{children, enclosing, nodes, Source};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) enum Binding {
    Member {
        path: String,
        line: usize,
        receiver: String,
        example: String,
    },
    Call {
        caller: String,
        callee: String,
        parameter: String,
        argument: String,
        declaration: String,
        line: usize,
    },
    Example {
        line: usize,
        variable: String,
        bound: String,
        member: String,
    },
}

#[derive(Clone)]
struct Parameter {
    name: String,
    keyword_only: bool,
    required: bool,
}

fn parameters(src: &Source<'_>, f: Node<'_>) -> Option<Vec<Parameter>> {
    let mut args = vec![];
    let mut keyword_only = false;
    let mut seen = BTreeSet::new();
    for p in children(f.child_by_field_name("parameters")?) {
        let name = match p.kind() {
            "keyword_separator" => {
                keyword_only = true;
                continue;
            }
            "identifier" => p,
            "typed_parameter" => p.named_child(0)?,
            "typed_default_parameter" | "default_parameter" => p.child_by_field_name("name")?,
            _ => return None,
        };
        if name.kind() != "identifier" || !seen.insert(src.get(name)) {
            return None;
        }
        args.push(Parameter {
            name: src.get(name).to_owned(),
            keyword_only,
            required: p.child_by_field_name("value").is_none(),
        });
    }
    Some(args)
}

#[derive(Clone)]
struct Declaration {
    path: String,
    line: usize,
    name: String,
    params: Vec<Parameter>,
}

fn declaration(path: &str, src: &Source<'_>, f: Node<'_>) -> Option<Declaration> {
    Some(Declaration {
        path: path.to_owned(),
        line: f.start_position().row + 1,
        name: src.get(f.child_by_field_name("name")?).to_owned(),
        params: parameters(src, f)?,
    })
}

#[derive(Clone)]
enum Definition {
    Local(Declaration),
    Import(String, String),
}

type Functions = BTreeMap<String, Option<Definition>>;
fn insert(map: &mut Functions, key: &str, value: Option<Definition>) {
    map.entry(key.to_owned())
        .and_modify(|entry| *entry = None)
        .or_insert(value);
}

fn definitions(ctx: &Context<'_>, path: &str, src: &Source<'_>) -> Functions {
    let mut map = Functions::new();
    for node in children(src.root()) {
        match node.kind() {
            "function_definition" | "class_definition" | "decorated_definition" => {
                let f = node.child_by_field_name("definition").unwrap_or(node);
                if let Some(name) = f.child_by_field_name("name") {
                    let value = if node.kind() == "function_definition" {
                        declaration(path, src, f)
                    } else if node.kind() == "class_definition" {
                        constructor(path, src, f)
                    } else {
                        None
                    };
                    insert(&mut map, src.get(name), value.map(Definition::Local));
                }
            }
            "import_from_statement" => {
                let Some(module) = node.child_by_field_name("module_name") else {
                    continue;
                };
                let target = import_path(ctx, path, src.get(module));
                for member in children(node).into_iter().filter(|&n| n != module) {
                    let name = src.get(member.child_by_field_name("name").unwrap_or(member));
                    let key = src.get(member.child_by_field_name("alias").unwrap_or(member));
                    if member.kind() == "wildcard_import" {
                        return Functions::new();
                    }
                    insert(
                        &mut map,
                        key,
                        target.map(|p| Definition::Import(p.to_owned(), name.to_owned())),
                    );
                }
            }
            "expression_statement" => {
                if let Some(left) = node
                    .named_child(0)
                    .and_then(|n| n.child_by_field_name("left"))
                {
                    insert(&mut map, src.get(left), None);
                }
            }
            "import_statement" => {
                for n in children(node) {
                    let local = n.child_by_field_name("alias").unwrap_or(n);
                    insert(
                        &mut map,
                        src.get(local).split('.').next().unwrap_or_default(),
                        None,
                    );
                }
            }
            _ => (),
        }
    }
    map
}

fn import_path<'a>(ctx: &'a Context<'_>, current: &str, name: &str) -> Option<&'a str> {
    let tail = name.trim_start_matches('.');
    let dots = name.len() - tail.len();
    let mut dirs = vec![];
    if dots > 0 {
        dirs.extend(current.split('/'));
        if dots >= dirs.len() {
            return None;
        }
        dirs.truncate(dirs.len() - dots);
    }
    if !tail.is_empty() {
        dirs.extend(tail.split('.'));
    }
    if dirs.is_empty() || dirs.iter().any(|p| p.is_empty()) {
        return None;
    }
    let path = dirs.join("/");
    let choices = [format!("{path}.py"), format!("{path}/__init__.py")];
    let mut candidates = choices
        .iter()
        .filter_map(|path| ctx.files.get_key_value(path.as_str()).map(|(&k, _)| k));
    let first = candidates.next()?;
    if candidates.next().is_some() || !ctx.editable(first) {
        None
    } else {
        Some(first)
    }
}

#[derive(Default)]
pub(super) struct Catalog {
    libraries: BTreeMap<String, Functions>,
    bytes: usize,
}

impl Catalog {
    /// Follow explicit re-exports only along the actual call's binding.
    /// Reject cycles, ambiguous names and unresolved wildcards.
    fn lookup(&mut self, ctx: &Context<'_>, map: &Functions, key: &str) -> Option<Declaration> {
        let mut current = map.get(key)?.clone()?;
        let mut visited = BTreeSet::new();
        for _ in 0..=4 {
            match current {
                Definition::Local(value) => return Some(value),
                Definition::Import(library, target) => {
                    if !visited.insert((library.clone(), target.clone())) {
                        return None;
                    }
                    if !self.libraries.contains_key(&library) {
                        let text = ctx.files[library.as_str()];
                        if self.bytes + text.len() > 16 << 20 || self.libraries.len() >= 256 {
                            return None;
                        }
                        self.bytes += text.len();
                        let exports = Source::snapshot(&library, text)
                            .map(|s| definitions(ctx, &library, &s))
                            .unwrap_or_default();
                        self.libraries.insert(library.clone(), exports);
                    }
                    current = self.libraries.get(&library)?.get(&target)?.clone()?;
                }
            }
        }
        None
    }
}

fn initializer<'t>(src: &Source<'_>, class: Node<'t>) -> Option<Node<'t>> {
    let members = children(class.child_by_field_name("body")?);
    let mut methods = members.into_iter().filter(|&n| {
        src.is(
            n.child_by_field_name("definition").unwrap_or(n),
            "name",
            "__init__",
        )
    });
    let method = methods.next()?;
    if methods.next().is_some() || method.kind() != "function_definition" {
        return None;
    }
    Some(method)
}

fn constructor(path: &str, src: &Source<'_>, class: Node<'_>) -> Option<Declaration> {
    let init = initializer(src, class)?;
    let mut d = declaration(path, src, init)?;
    if d.params.first()?.name != "self" {
        return None;
    }
    d.params.remove(0);
    d.name = src.get(class.child_by_field_name("name")?).to_owned();
    Some(d)
}

fn stored_option(src: &Source<'_>, owner: Node<'_>, option: &str) -> Option<String> {
    let class = enclosing(owner, "class_definition")?;
    if owner.parent()? != class.child_by_field_name("body")?
        || !parameters(src, owner)?
            .first()
            .is_some_and(|p| p.name == "self")
    {
        return None;
    }
    let init = initializer(src, class)?;
    if init == owner || !parameters(src, init)?.iter().any(|p| p.name == option) {
        return None;
    }
    let field = format!("self.{option}");
    let mut writers = nodes(class, "assignment").filter(|&n| src.is(n, "left", &field));
    let stored = writers.next()?;
    if writers.next().is_some()
        || !src.is(stored, "right", option)
        || stored.parent()?.parent()? != init.child_by_field_name("body")?
    {
        return None;
    }
    Some(field)
}

fn resolve(
    ctx: &Context<'_>,
    catalog: &mut Catalog,
    src: &Source<'_>,
    path: &str,
    caller: Node<'_>,
    callee: Node<'_>,
    map: &Functions,
) -> Option<Declaration> {
    if callee.kind() == "identifier" {
        return catalog.lookup(ctx, map, src.get(callee));
    }
    if callee.kind() != "attribute" || !src.is(callee, "object", "self") {
        return None;
    }
    let name = src.get(callee.child_by_field_name("attribute")?);
    let class = enclosing(caller, "class_definition")?;
    if caller.parent()? != class.child_by_field_name("body")?
        || parameters(src, caller)?.first()?.name != "self"
    {
        return None;
    }
    let members = children(class.child_by_field_name("body")?);
    let mut methods = members.into_iter().filter(|n| {
        src.is(
            n.child_by_field_name("definition").unwrap_or(*n),
            "name",
            name,
        )
    });
    let method = methods.next()?;
    if methods.next().is_some() || method.kind() != "function_definition" {
        return None;
    }
    let mut found = declaration(path, src, method)?;
    if found.params.first()?.name != "self" {
        return None;
    }
    found.params.remove(0);
    Some(found)
}

fn unused<'a>(
    src: &Source<'_>,
    args: Node<'_>,
    decl: &'a Declaration,
) -> Option<Vec<&'a Parameter>> {
    let mut assigned = BTreeSet::new();
    let mut keyword = false;
    for (index, arg) in children(args).into_iter().enumerate() {
        let name = match arg.kind() {
            "keyword_argument" => {
                keyword = true;
                let name = src.get(arg.child_by_field_name("name")?);
                if !decl.params.iter().any(|p| p.name == name) {
                    return None;
                }
                name
            }
            "list_splat" | "dictionary_splat" | "comment" | "generator_expression" => return None,
            _ => {
                let formal = decl.params.get(index)?;
                if keyword || formal.keyword_only {
                    return None;
                }
                formal.name.as_str()
            }
        };
        if !assigned.insert(name) {
            return None;
        }
    }
    let missing: Vec<_> = decl
        .params
        .iter()
        .filter(|p| !assigned.contains(p.name.as_str()))
        .collect();
    if missing.iter().filter(|p| p.required).count() > 1 {
        return None;
    }
    if missing.iter().any(|p| p.required) {
        return Some(missing.into_iter().filter(|p| p.required).collect());
    }
    Some(missing)
}

fn shadowed(src: &Source<'_>, scope: Node<'_>, name: &str) -> bool {
    nodes(scope, "identifier").any(|id| {
        src.get(id) == name
            && id.parent().is_some_and(|p| {
                p.child_by_field_name("left") == Some(id)
                    || matches!(
                        p.kind(),
                        "as_pattern_target"
                            | "aliased_import"
                            | "pattern_list"
                            | "list_splat_pattern"
                            | "dictionary_splat_pattern"
                    )
                    || enclosing(id, "import_statement").is_some()
                    || enclosing(id, "import_from_statement").is_some()
            })
    })
}

/// A call under a context manager can drop an explicit option that is
/// still in scope. Reuse only complete keyword bindings from its header,
/// with a simple local value that is unchanged at the call site.
fn contextual(
    src: &Source<'_>,
    call: Node<'_>,
    owner: Node<'_>,
    args: Node<'_>,
) -> Vec<(String, String)> {
    let Some(context) = enclosing(call, "with_statement") else {
        return vec![];
    };
    let Some(body) = context.child_by_field_name("body") else {
        return vec![];
    };
    let Some(header) = context.named_child(0).filter(|n| n.kind() == "with_clause") else {
        return vec![];
    };
    if enclosing(context, "function_definition") != Some(owner)
        || body.start_byte() > call.start_byte()
        || !call
            .child_by_field_name("function")
            .is_some_and(|f| f.kind() == "attribute")
        || nodes(header, "as_pattern").next().is_some()
    {
        return vec![];
    }
    let supplied = children(args);
    if !supplied.iter().all(|a| a.kind() == "keyword_argument") {
        return vec![];
    }
    let mut values = vec![];
    for keyword in nodes(header, "keyword_argument") {
        let (Some(key), Some(value)) = (
            keyword.child_by_field_name("name"),
            keyword.child_by_field_name("value"),
        ) else {
            continue;
        };
        if value.kind() != "identifier"
            || key.kind() != "identifier"
            || enclosing(keyword, "call")
                .and_then(|c| enclosing(c, "call"))
                .is_some()
        {
            continue;
        }
        let (key, value) = (src.get(key), src.get(value));
        if supplied.iter().any(|&a| src.is(a, "name", key))
            || nodes(body, "identifier").any(|n| {
                n.start_byte() < call.start_byte()
                    && src.get(n) == value
                    && n.parent()
                        .is_some_and(|p| p.child_by_field_name("left") == Some(n))
            })
        {
            continue;
        }
        let rest = &src.get(args)[1..];
        let sep = if supplied.is_empty() { "" } else { ", " };
        values.push((format!("({key}={value}{sep}{rest}"), key.to_owned()));
    }
    values
}

pub(super) fn enumerate(
    ctx: &Context<'_>,
    catalog: &mut Catalog,
    path: &str,
    src: &Source<'_>,
    observed: Option<(&[Site], &Vocabulary)>,
    out: &mut Vec<Change>,
) -> Result<()> {
    let words: BTreeSet<_> = ctx
        .ticket
        .split(|c: char| !c.is_alphanumeric() && c != '_')
        .collect();
    let active: BTreeMap<_, _> = observed
        .map(|(sites, _)| sites.iter().map(|s| (s.line, s.priority)).collect())
        .unwrap_or_default();
    let mut signatures = None;
    let mut count = 0;
    for call in nodes(src.root(), "call") {
        let line = call.start_position().row + 1;
        if observed.is_some() && !active.contains_key(&line) || !replaceable(call) {
            continue;
        }
        let Some(owner) = enclosing(call, "function_definition") else {
            continue;
        };
        let Some(name) = owner.child_by_field_name("name").map(|n| src.get(n)) else {
            continue;
        };
        if observed.is_none() && !words.contains(name) {
            continue;
        }
        if enclosing(owner, "function_definition").is_some() || enclosing(call, "lambda").is_some()
        {
            continue;
        }
        let (Some(args), Some(callee)) = (
            call.child_by_field_name("arguments"),
            call.child_by_field_name("function"),
        ) else {
            continue;
        };
        let multiline = args.end_position().row + 1 != line;
        if args.kind() != "argument_list"
            || args.start_position().row + 1 != line
            || src.get(args).len() > 384
            || src.get(callee).len() > 128
        {
            continue;
        }
        count += 1;
        if count > 1024 {
            return Err("too many possible forwarding sites".into());
        }
        if let Some((_, v)) = observed.filter(|_| !multiline) {
            for (replacement, key) in contextual(src, call, owner, args) {
                out.push(Change {
                    path: path.to_owned(),
                    line,
                    start: args.start_byte(),
                    end: args.end_byte(),
                    replacement,
                    operation: "forward_context_option",
                    priority: active[&line] + 42 + v.relevance(&key),
                    binding: None,
                });
            }
        }
        let map = signatures.get_or_insert_with(|| definitions(ctx, path, src));
        let Some(target) = resolve(ctx, catalog, src, path, owner, callee, map) else {
            continue;
        };
        let Some(inputs) = parameters(src, owner) else {
            continue;
        };
        if inputs.iter().any(|p| p.name == src.get(callee)) || shadowed(src, owner, src.get(callee))
        {
            continue;
        }
        let Some(free) = unused(src, args, &target) else {
            continue;
        };
        let actual = children(args);
        let recursive = target.path == path
            && target.line == owner.start_position().row + 1
            && name == target.name
            && free.len() == 1;
        for parameter in free {
            let opt = parameter.name.as_str();
            let argument = if inputs.iter().any(|p| p.name == opt) {
                opt.to_owned()
            } else if let Some(field) = stored_option(src, owner, opt) {
                field
            } else {
                continue;
            };
            if matches!(opt, "self" | "cls" | "_") || shadowed(src, owner, opt) || opt.len() > 80 {
                continue;
            }
            if observed.is_none()
                && (!words.contains(opt)
                    || !words.contains(target.name.as_str()) && !words.contains(src.get(callee)))
            {
                continue;
            }
            // Keep positional recursion positional only when the signature
            // proves the exact trailing slot and all earlier slots are filled.
            let positional = recursive
                && !parameter.keyword_only
                && actual.len() + 1 == target.params.len()
                && actual.iter().all(|a| a.kind() != "keyword_argument");
            let extra = if positional {
                argument.clone()
            } else {
                format!("{opt}={argument}")
            };
            let (site, replacement) = if multiline {
                // Attach to the final argument and keep all existing line
                // breaks, the closing delimiter and any trailing comma.
                let Some(&last) = actual.last() else { continue };
                if last.start_position().row != last.end_position().row
                    || observed.is_some() && !active.contains_key(&(last.start_position().row + 1))
                {
                    continue;
                }
                (last, format!("{}, {extra}", src.get(last)))
            } else {
                let content = src.get(args)[..src.get(args).len() - 1].trim_end();
                let sep = if content == "(" {
                    ""
                } else if content.ends_with(',') {
                    " "
                } else {
                    ", "
                };
                (args, format!("{content}{sep}{extra})"))
            };
            let site_line = site.start_position().row + 1;
            let priority = observed.map_or(0, |(_, v)| {
                active[&line].max(active[&site_line])
                    + if recursive { 65 } else { 0 }
                    + if opt.contains('_') && v.mentions(&opt.replace('_', "")) {
                        48
                    } else {
                        0
                    }
                    + if parameter.required { 95 } else { 38 }
                    + 3 * v.relevance(opt)
                    + if words.contains(opt) && words.contains(name) {
                        90
                    } else {
                        0
                    }
            });
            out.push(Change {
                path: path.to_owned(),
                line: site_line,
                start: site.start_byte(),
                end: site.end_byte(),
                replacement,
                operation: if positional {
                    "forward_positional"
                } else {
                    "forward_keyword"
                },
                priority,
                binding: Some(Box::new(Binding::Call {
                    caller: name.to_owned(),
                    callee: target.name.clone(),
                    parameter: opt.to_owned(),
                    argument,
                    declaration: target.path.clone(),
                    line: target.line,
                })),
            });
            if observed.is_none() && out.len() > 1 {
                return Ok(());
            }
        }
    }
    Ok(())
}

pub(super) fn requested(ctx: &Context<'_>, paths: &[&str]) -> Result<Vec<Change>> {
    let mut found = vec![];
    let mut catalog = Catalog::default();
    let words: BTreeSet<_> = ctx
        .ticket
        .split(|c: char| !c.is_alphanumeric() && c != '_')
        .collect();
    let mut attempts = 0;
    for &path in paths {
        let text = ctx.files[path];
        if !text.lines().any(|l| {
            l.trim_start()
                .strip_prefix("def ")
                .and_then(|s| s.split('(').next())
                .is_some_and(|name| words.contains(name.trim()))
        }) {
            continue;
        }
        attempts += 1;
        if attempts > 64 {
            return Err("identify the wrapper file".into());
        }
        let src = Source::snapshot(path, text)?;
        enumerate(ctx, &mut catalog, path, &src, None, &mut found)?;
        if found.len() >= 2 {
            break;
        }
    }
    Ok(found)
}
