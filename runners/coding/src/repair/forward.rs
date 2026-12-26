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
pub(crate) struct Binding {
    pub caller: String,
    pub callee: String,
    pub parameter: String,
    pub declaration: String,
    pub line: usize,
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

type Functions = BTreeMap<String, Option<Declaration>>;
fn insert(map: &mut Functions, key: &str, value: Option<Declaration>) {
    map.entry(key.to_owned())
        .and_modify(|entry| *entry = None)
        .or_insert(value);
}

fn definitions(path: &str, src: &Source<'_>) -> Functions {
    let mut map = Functions::new();
    for node in children(src.root()) {
        match node.kind() {
            "function_definition" | "class_definition" | "decorated_definition" => {
                let f = node.child_by_field_name("definition").unwrap_or(node);
                if let Some(name) = f.child_by_field_name("name") {
                    let value = if node.kind() == "function_definition" {
                        declaration(path, src, f)
                    } else {
                        None
                    };
                    insert(&mut map, src.get(name), value);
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
    fn imports(&mut self, ctx: &Context<'_>, path: &str, src: &Source<'_>, map: &mut Functions) {
        for import in children(src.root())
            .into_iter()
            .filter(|n| n.kind() == "import_from_statement")
        {
            let Some(module) = import.child_by_field_name("module_name") else {
                continue;
            };
            let target = import_path(ctx, path, src.get(module));
            if let Some(library) = target.filter(|&s| !self.libraries.contains_key(s)) {
                let text = ctx.files[library];
                if self.bytes + text.len() <= 8 << 20 && self.libraries.len() < 128 {
                    self.bytes += text.len();
                    let exports = Source::snapshot(library, text)
                        .map(|s| definitions(library, &s))
                        .unwrap_or_default();
                    self.libraries.insert(library.to_owned(), exports);
                }
            }
            for n in children(import).into_iter().filter(|&n| n != module) {
                let name = src.get(n.child_by_field_name("name").unwrap_or(n));
                let key = src.get(n.child_by_field_name("alias").unwrap_or(n));
                let decl = target
                    .and_then(|p| self.libraries.get(p))
                    .and_then(|m| m.get(name))
                    .cloned()
                    .flatten();
                insert(map, key, decl);
            }
        }
    }
}

fn resolve(
    src: &Source<'_>,
    path: &str,
    caller: Node<'_>,
    callee: Node<'_>,
    map: &Functions,
) -> Option<Declaration> {
    if callee.kind() == "identifier" {
        return map.get(src.get(callee)).cloned().flatten();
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
        if args.kind() != "argument_list"
            || args.end_position().row + 1 != line
            || src.get(args).len() > 384
            || src.get(callee).len() > 128
        {
            continue;
        }
        count += 1;
        if count > 1024 {
            return Err("too many possible forwarding sites".into());
        }
        let map = signatures.get_or_insert_with(|| {
            let mut map = definitions(path, src);
            catalog.imports(ctx, path, src, &mut map);
            map
        });
        let Some(target) = resolve(src, path, owner, callee, map) else {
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
        for parameter in free {
            let opt = parameter.name.as_str();
            if !inputs.iter().any(|p| p.name == opt)
                || matches!(opt, "self" | "cls" | "_")
                || shadowed(src, owner, opt)
                || opt.len() > 80
            {
                continue;
            }
            if observed.is_none()
                && (!words.contains(opt)
                    || !words.contains(target.name.as_str()) && !words.contains(src.get(callee)))
            {
                continue;
            }
            let content = src.get(args)[..src.get(args).len() - 1].trim_end();
            let sep = if content == "(" {
                ""
            } else if content.ends_with(',') {
                " "
            } else {
                ", "
            };
            let replacement = format!("{content}{sep}{opt}={opt})");
            let priority = observed.map_or(0, |(_, v)| {
                active[&line] + if parameter.required { 95 } else { 38 } + 3 * v.relevance(opt)
            });
            out.push(Change {
                path: path.to_owned(),
                line,
                start: args.start_byte(),
                end: args.end_byte(),
                replacement,
                operation: "forward_keyword",
                priority,
                binding: Some(Box::new(Binding {
                    caller: name.to_owned(),
                    callee: target.name.clone(),
                    parameter: opt.to_owned(),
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
