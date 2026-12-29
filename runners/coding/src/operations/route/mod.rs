//! Follow an existing optional, checked file-size argument. Either add
//! callers of a context manager or follow a separate export into the
//! initialization of a writer. Split discovery from per-file verification.
mod caller;
mod export;
mod infer;
pub(crate) use infer::{infer_route, Diagnosis};
mod signature;
mod validation;
mod writer;

use super::{
    file_limit::{dotted, member_import, statements},
    regression::public,
    tail,
    transition::text,
};
use crate::{evidence::Evidence, source::*, words, Contents, Request, Snapshot};
use serde::Deserialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    path::Path,
};
use substrate_rs::graph::NodeID;
use tree_sitter::Node;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Rules {
    exclude: (String, String),
    require: String,
}

enum Pathway {
    Via {
        receiver: String,
        callers: Vec<String>,
    },
    Through {
        method: String,
        writer: String,
        file: String,
        rules: Rules,
    },
}

pub(crate) struct Goal {
    owner: String,
    source: String,
    option: String,
    pathway: Pathway,
}

struct Scope {
    host: String,
    files: BTreeMap<String, Vec<String>>,
}

pub(crate) struct Plan {
    goal: Goal,
    scope: Scope,
    installed: bool,
    export: Option<String>,
}

pub(crate) fn parse(input: &str) -> Result<Option<Goal>> {
    if !input
        .split_whitespace()
        .next()
        .is_some_and(|v| v.eq_ignore_ascii_case("route"))
    {
        return Ok(None);
    }
    if input.trim().lines().count() != 1 {
        return Err("give one complete option route".into());
    }
    let tokens = words(input)?;
    let names: Vec<_> = tokens.iter().map(String::as_str).collect();
    let ["route", option, "from", entry, rest @ ..] = names.as_slice() else {
        return Err("expected Route option from Class.method via receiver to callers or through method to Writer.file using a policy".into());
    };
    let (owner, source) = dotted(entry)?;
    let option = public(option)?.to_owned();
    let mut reserved = BTreeSet::from([
        "self",
        "type",
        "int",
        "ValueError",
        "BaseException",
        "closing",
        "contextmanager",
    ]);
    for n in [&owner, &source, &option] {
        if !reserved.insert(n.as_str()) {
            return Err("select distinct, unshadowed names for the option route".into());
        }
    }
    let pathway = match rest {
        ["via", receiver, "to", callers @ ..] if (1..=12).contains(&callers.len()) => {
            for n in std::iter::once(receiver).chain(callers) {
                if !reserved.insert(public(n)?) {
                    return Err("repeated name on option route".into());
                }
            }
            Pathway::Via {
                receiver: (*receiver).into(),
                callers: callers.iter().map(|&n| n.into()).collect(),
            }
        }
        ["through", method, "to", target, "using", policy] if policy.len() <= 1024 => {
            let (writer, file) = dotted(target)?;
            let rules: Rules =
                serde_json::from_str(policy).map_err(|e| format!("invalid export policy: {e}"))?;
            text(&rules.exclude.1)?;
            text(&rules.require)?;
            for n in [*method, &writer, &file, &rules.exclude.0] {
                if !reserved.insert(public(n)?) {
                    return Err("conflicting name on export route".into());
                }
            }
            Pathway::Through {
                method: (*method).into(),
                writer,
                file,
                rules,
            }
        }
        _ => {
            return Err("give one to twelve callers or an export method, file and policy".into());
        }
    };
    Ok(Some(Goal {
        owner,
        source,
        option,
        pathway,
    }))
}

fn module(path: &str) -> Result<String> {
    let stem = Path::new(path)
        .file_stem()
        .and_then(|n| n.to_str())
        .ok_or("missing Python module")?;
    Ok(format!(".{}", identifier(stem)?))
}

impl Goal {
    fn scope<'a>(&self, files: impl Iterator<Item = &'a Snapshot>) -> Result<Scope> {
        let mut wanted = vec![(&self.owner, "class_definition")];
        match &self.pathway {
            Pathway::Via { callers, .. } => {
                wanted.extend(callers.iter().map(|name| (name, "function_definition")))
            }
            Pathway::Through { writer, .. } => wanted.push((writer, "class_definition")),
        }
        let mut found = BTreeMap::new();
        let mut budget = 512usize;
        for file in files {
            if !file.path.ends_with(".py")
                || !wanted.iter().any(|(n, kind)| {
                    super::coordinated::might_define(
                        &file.text,
                        if *kind == "class_definition" {
                            "class"
                        } else {
                            "def"
                        },
                        n,
                    )
                })
            {
                continue;
            }
            budget = budget
                .checked_sub(1)
                .ok_or("narrow the files containing possible declarations")?;
            let s = Source::parse(&file.path, &file.text)?;
            for &(name, kind) in &wanted {
                for node in nodes(s.root(), kind).filter(|&n| s.is(n, "name", name)) {
                    if node.parent() != Some(s.root())
                        || found.insert(name, file.path.as_str()).is_some()
                    {
                        return Err(format!("expected one top-level declaration of {name}"));
                    }
                }
            }
        }
        let host = *found
            .get(&self.owner)
            .ok_or_else(|| format!("missing class {}", self.owner))?;
        let mut files = BTreeMap::<String, Vec<String>>::new();
        for &(n, _) in &wanted[1..] {
            let path = *found
                .get(n)
                .ok_or_else(|| format!("missing declaration {n}"))?;
            if path == host || Path::new(path).parent() != Path::new(host).parent() {
                return Err("supply distinct sibling Python modules".into());
            }
            files.entry(path.to_owned()).or_default().push(n.clone());
        }
        Ok(Scope {
            host: host.to_owned(),
            files,
        })
    }

    pub(crate) fn request(&self, input: &str, sources: &[Snapshot]) -> Result<Request> {
        let scope = self.scope(sources.iter())?;
        Ok(Request {
            instructions: input.into(),
            sources: sources
                .iter()
                .filter(|f| scope.host == f.path || scope.files.contains_key(&f.path))
                .cloned()
                .collect(),
        })
    }

    pub(crate) fn bind(
        self,
        graph: &mut Evidence,
        files: &Contents<'_>,
        instruction: &str,
    ) -> Result<Plan> {
        let scope = self.scope(files.values().map(|(f, _, _)| *f))?;
        let fetch = |path: &str| {
            files
                .iter()
                .find(|(_, (f, _, _))| f.path == path)
                .ok_or("missing route file")
        };
        let mut steps = Vec::new();
        for name in std::iter::once(&scope.host).chain(scope.files.keys()) {
            let (&id, _) = fetch(name)?;
            steps.push(graph.obligation(NodeID(id), instruction)?);
        }
        let (_, (_, host, _)) = fetch(&scope.host)?;
        let s = Source::snapshot(&scope.host, host)?;
        let (starts, destination, installed, export) = match &self.pathway {
            Pathway::Via { callers, .. } => {
                let shared = self.helper();
                let present =
                    nodes(s.root(), "function_definition").any(|n| s.is(n, "name", &shared));
                (callers.clone(), self.entry(), present, None)
            }
            Pathway::Through { writer, method, .. } => {
                let path = scope.files.keys().next().ok_or("missing writer")?;
                let (name, present) = export::identify(&s, &self, method, &module(path)?)?;
                (
                    vec![format!("{}.{method}", self.owner)],
                    format!("{writer}.__init__"),
                    present,
                    Some(name),
                )
            }
        };
        graph.option_route(&self.option, &starts, &destination, &steps)?;
        Ok(Plan {
            goal: self,
            scope,
            installed,
            export,
        })
    }

    fn entry(&self) -> String {
        format!("{}.{}", self.owner, self.source)
    }
    fn helper(&self) -> String {
        format!("_validate_{}", self.option)
    }
}

struct Steps<'s, 'g> {
    s: &'s Source<'s>,
    graph: &'g mut Evidence,
    goal: &'g Goal,
    edits: Vec<Edit>,
    installed: bool,
}

impl Plan {
    pub(crate) fn edits(
        &self,
        s: &Source<'_>,
        path: &str,
        graph: &mut Evidence,
    ) -> Result<Vec<Edit>> {
        let installed = self.installed || graph.rechecking();
        let mut steps = Steps {
            s,
            goal: &self.goal,
            graph,
            edits: vec![],
            installed,
        };
        if nodes(s.root(), "wildcard_import").next().is_some()
            || nodes(s.root(), "identifier").any(|id| {
                matches!(s.get(id), "type" | "int" | "ValueError" | "BaseException")
                    && tail::declares(id)
            })
        {
            return Err("expected unshadowed validation primitives".into());
        }
        if self.scope.host == path {
            let class = tail::owner(s, steps.graph, &self.goal.owner)?;
            let guard = validation::source(&mut steps, class)?;
            if let Some(name) = self.export.as_deref() {
                let delegate = self.scope.files.keys().next().ok_or("missing writer")?;
                export::host(&mut steps, class, guard, name, &module(delegate)?)?;
            }
        } else {
            let names = self
                .scope
                .files
                .get(path)
                .ok_or("misdirected option route")?;
            match &self.goal.pathway {
                Pathway::Via { receiver, .. } => {
                    caller::route(&mut steps, &module(&self.scope.host)?, receiver, names)?
                }
                Pathway::Through { writer, file, .. } => writer::route(
                    &mut steps,
                    writer,
                    file,
                    self.export.as_deref().ok_or("missing export")?,
                )?,
            }
        }
        if steps.edits.is_empty() != installed {
            return Err("partial option installation".into());
        }
        Ok(steps.edits)
    }
}
