//! Reconstruct a route from rejected entry points in the parent. This
//! search guesses no new error messages. The ordinary coordinated binder
//! subsequently checks the complete lifetime, imports and call structure.
use super::super::{coordinated::might_define, file_limit::checked_workspace};
use super::*;

pub(crate) struct Entry {
    pub name: String,
    pub path: String,
    pub line: usize,
    pub end: usize,
}

pub(crate) struct Diagnosis {
    pub request: Request,
    pub entries: Vec<Entry>,
}

struct Workspace<'a> {
    file: &'a Snapshot,
    owner: String,
    method: String,
    receiver: String,
}

fn workspace<'a>(sources: &'a [Snapshot], option: &str) -> Result<Workspace<'a>> {
    let mut found = None;
    let mut searched = 0;
    for file in sources.iter().filter(|f| {
        f.path.ends_with(".py") && f.text.contains(option) && f.text.contains("@contextmanager")
    }) {
        searched += 1;
        if searched > 128 {
            return Err("narrow the modules that might own this keyword".into());
        }
        let s = Source::parse(&file.path, &file.text)?;
        for f in nodes(s.root(), "function_definition") {
            if !s.get(field(f, "parameters")?).contains(option)
                || signature::optional(&s, f, option, "None").is_err()
            {
                continue;
            }
            let Some(class) =
                enclosing(f, "class_definition").filter(|n| n.parent() == Some(s.root()))
            else {
                continue;
            };
            let owner = s.get(field(class, "name")?);
            let method = s.get(field(f, "name")?);
            let Ok((actual, _, receiver)) = checked_workspace(&s, owner, method, option) else {
                continue;
            };
            if actual != f || found.is_some() {
                return Err(format!(
                    "multiple workspaces may own {option}. Specify the route"
                ));
            }
            found = Some(Workspace {
                file,
                owner: public(owner)?.into(),
                method: public(method)?.into(),
                receiver,
            });
        }
    }
    found.ok_or_else(|| format!("no checked workspace has an optional {option} argument"))
}

fn callers(
    sources: &[Snapshot],
    names: &BTreeSet<String>,
    option: &str,
) -> Result<(String, Vec<Entry>)> {
    let mut entries = BTreeMap::new();
    let mut receivers = BTreeSet::new();
    let mut searched = 0;
    for file in sources.iter().filter(|f| {
        f.path.ends_with(".py") && names.iter().any(|name| might_define(&f.text, "def", name))
    }) {
        searched += 1;
        if searched > 512 {
            return Err("narrow the files that might contain rejected callers".into());
        }
        let s = Source::parse(&file.path, &file.text)?;
        for f in nodes(s.root(), "function_definition") {
            let name = s.get(field(f, "name")?);
            if !names.contains(name) {
                continue;
            }
            let params = tail::parameters(&s, f)?;
            if f.parent() != Some(s.root())
                || params.contains(&option)
                || entries.contains_key(name)
            {
                return Err(format!("expected one top-level {name} missing {option}"));
            }
            receivers.insert(public(params.first().ok_or("missing receiver")?)?.to_owned());
            entries.insert(name.to_owned(), entry(file, name, f));
        }
    }
    if entries.len() != names.len() || receivers.len() != 1 {
        return Err("expected the same receiver on all rejected callers".into());
    }
    Ok((
        receivers.pop_first().unwrap(),
        entries.into_values().collect(),
    ))
}

fn entry(file: &Snapshot, name: &str, f: Node<'_>) -> Entry {
    Entry {
        name: name.to_owned(),
        path: file.path.clone(),
        line: f.start_position().row + 1,
        end: f.end_position().row + 1,
    }
}

// Follow the actual member initialized by the context manager's owner
// and the single raw file truncated in its writer's constructor.
fn export_target(
    sources: &[Snapshot],
    w: &Workspace<'_>,
    option: &str,
    name: &str,
) -> Result<(String, Entry)> {
    let (owner, method) = dotted(name)?;
    if owner != w.owner {
        return Err("the rejected method belongs to another class".into());
    }
    let s = Source::parse(&w.file.path, &w.file.text)?;
    let class = nodes(s.root(), "class_definition")
        .find(|&n| s.is(n, "name", &owner))
        .ok_or("missing workspace class")?;
    let f = nodes(class, "function_definition")
        .find(|&n| s.is(n, "name", &method))
        .ok_or("missing rejected method")?;
    if f.parent() != class.child_by_field_name("body") || tail::parameters(&s, f)?.contains(&option)
    {
        return Err("expected a direct method missing the rejected keyword".into());
    }
    let mut writers = BTreeSet::new();
    for assign in nodes(class, "assignment").filter(|&n| s.is(n, "left", &w.receiver)) {
        let rhs = field(assign, "right")?;
        if rhs.kind() == "call" {
            writers.insert(public(s.get(field(rhs, "function")?))?);
        }
    }
    if writers.len() != 1 {
        return Err("expected one constructor for the workspace writer".into());
    }
    let writer = writers.pop_first().unwrap();
    let mut targets = vec![];
    for file in sources.iter().filter(|f| {
        f.path.ends_with(".py")
            && Path::new(&f.path).parent() == Path::new(&w.file.path).parent()
            && might_define(&f.text, "class", writer)
    }) {
        let dest = Source::parse(&file.path, &file.text)?;
        for class in nodes(dest.root(), "class_definition").filter(|&n| dest.is(n, "name", writer))
        {
            for init in
                nodes(class, "function_definition").filter(|&n| dest.is(n, "name", "__init__"))
            {
                for call in nodes(init, "call") {
                    let func = field(call, "function")?;
                    if dest.is(func, "attribute", "truncate") {
                        let obj = field(func, "object")?;
                        if dest.is(obj, "object", "self") {
                            let attr = public(dest.get(field(obj, "attribute")?))?;
                            targets.push(format!("{writer}.{attr}"));
                        }
                    }
                }
            }
        }
    }
    if targets.len() != 1 {
        return Err("expected a single file initialized by the writer".into());
    }
    Ok((
        format!("through {method} to {}", targets[0]),
        entry(w.file, name, f),
    ))
}

pub(crate) fn infer_route(
    sources: &[Snapshot],
    option: &str,
    names: &BTreeSet<String>,
    policy: Option<&str>,
) -> Result<Diagnosis> {
    if !(1..=12).contains(&names.len()) {
        return Err("expected one to twelve distinct rejected callers".into());
    }
    let w = workspace(sources, option)?;
    let (path, entries) = if names.iter().any(|n| n.contains('.')) {
        if names.len() != 1 {
            return Err("a writer policy must concern a single export method".into());
        }
        let (path, entry) = export_target(sources, &w, option, names.first().unwrap())?;
        let policy=policy.ok_or_else(||format!("{} can forward {option} {path}. Supply the excluded flag and both error messages as Policy `{{\"exclude\":[\"flag\",\"message\"],\"require\":\"message\"}}`",w.owner))?;
        (format!("{path} using `{policy}`"), vec![entry])
    } else {
        if policy.is_some() {
            return Err("export policy supplied for ordinary callers".into());
        }
        let (receiver, entries) = callers(sources, names, option)?;
        let names = names.iter().cloned().collect::<Vec<_>>().join(" ");
        (format!("via {receiver} to {names}"), entries)
    };
    let instruction = format!("Route {option} from {}.{} {path}", w.owner, w.method);
    let goal = parse(&instruction)?.ok_or("could not bind the inferred route")?;
    let request = goal.request(&instruction, sources)?;
    Ok(Diagnosis { request, entries })
}
