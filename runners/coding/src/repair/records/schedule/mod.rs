//! A function that is missing at import time has no production traceback
//! line. Join each observed failure to a direct import and a call in that
//! particular trusted test. The reviewer supplies the scheduling policy.
mod calls;

use super::{Context, Reading, Result, Source};
use crate::{
    operations::{
        public_name as public,
        schedule::{Interface, Policy, Rules},
    },
    repair::{ticket, Checks},
    source::{children, enclosing, field, nodes},
    Request, Snapshot,
};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

pub(crate) struct Import {
    pub example: String,
    pub name: String,
    pub line: usize,
    pub call: usize,
    pub checks: Vec<String>,
}

pub(crate) struct Schedule {
    pub path: String,
    pub inputs: Interface,
    pub rules: Rules,
    pub imports: Vec<Import>,
    pub fields: Vec<String>,
    pub policy: Option<Policy>,
    pub request: Option<Request>,
}

impl Schedule {
    pub fn question(&self) -> String {
        format!("{} and {} are missing in {}. Use {} lowercase hex digits per revision and 1 to {} places. Validate dependencies and exact verifications before choosing sorted ready names or one eligible row per group after global ranking. Which fields and order should {} use? Examples show {}. Answer Rank by FIELD LABELS default LABEL then GROUP KEY KEY for KIND VALUE STATE VALUE when READY unless BLOCKED. To break ties by a calendar date, insert earliest DATE missing last then before GROUP. Default to skipping invalid rows, allowing duplicates and returning a tuple of copies. To change these choices append reject invalid and duplicate rows or return originals as list or both in that order.",
            self.inputs.ready,self.inputs.rank,self.path,self.rules.width,self.rules.capacity,self.inputs.rank,self.fields.join(", "))
    }
}

fn question(subject: &str) -> bool {
    let lower = subject.to_ascii_lowercase();
    let words = lower
        .split(|c: char| !c.is_ascii_alphanumeric())
        .collect::<BTreeSet<_>>();
    ["rank", "schedule", "prioritize"]
        .iter()
        .any(|k| words.contains(k))
        && [
            "dependency",
            "dependencies",
            "prerequisites",
            "prerequisite",
        ]
        .iter()
        .any(|k| words.contains(k))
        && ![
            "never",
            "don",
            "not",
            "ignore",
            "skip",
            "avoid",
            "disable",
            "execute",
            "run",
            "launch",
            "authorize",
            "delete",
            "remove",
        ]
        .iter()
        .any(|k| words.contains(k))
}

fn missing(text: &str) -> Option<(&str, &str)> {
    let (name, rest) = text
        .strip_prefix("ImportError: cannot import name '")?
        .split_once("' from '")?;
    let (module, path) = rest.split_once("' (/src/")?;
    public(name).ok()?;
    if !module.split('.').all(|n| public(n).is_ok())
        || path != format!("{}.py)", module.replace('.', "/"))
    {
        return None;
    }
    Some((module, name))
}

pub(in crate::repair) fn diagnose(
    ctx: &Context<'_>,
    checks: &Checks,
    parent: &Reading,
) -> Result<Option<Schedule>> {
    let mut lines = ctx.ticket.lines().map(str::trim).filter(|s| !s.is_empty());
    if !lines.next().is_some_and(question)
        || !parent.diagnostics.values().any(|s| missing(s).is_some())
    {
        return Ok(None);
    }
    if parent.passed.is_empty() {
        return Err("include passing controls for the scheduling module".into());
    }
    let tests = checks
        .records
        .as_ref()
        .ok_or("supply the trusted scheduling tests")?;
    let mut wanted = BTreeMap::<(&str, &str, &str), Vec<String>>::new();
    let mut modules = BTreeSet::new();
    for check in &parent.failed {
        let (module, name) = parent
            .diagnostics
            .get(check)
            .and_then(|v| missing(v))
            .ok_or("only direct import failures may identify a scheduler")?;
        modules.insert(module);
        let (example, function) = check
            .split_once("::")
            .ok_or("expected a pytest import failure")?;
        let function = public(function.split('[').next().unwrap_or_default())?;
        wanted
            .entry((example, function, name))
            .or_default()
            .push(check.clone());
    }
    if modules.len() != 1 {
        return Err("the missing functions must belong to a single module".into());
    }
    let module = modules.pop_first().unwrap();
    let relative = format!("{}.py", module.replace('.', "/"));
    let path = checks
        .python_root
        .as_ref()
        .map_or_else(|| relative.clone(), |root| format!("{root}/{relative}"));
    if !ctx.editable(&path) || !ticket::paths(ctx)?.contains(&path.as_str()) {
        return Err("the imported module is outside the editable scope".into());
    }
    let src = Source::snapshot(&path, ctx.files[path.as_str()])?;
    let mut owners = children(src.root())
        .into_iter()
        .filter(|n| n.kind() == "class_definition");
    let anchor = owners
        .next()
        .filter(|_| owners.next().is_none())
        .ok_or("expected one top-level class for the selector insertion")?;
    let owner = public(src.get(field(anchor, "name")?))?;
    let mut observed = calls::Observed::default();
    let mut imports = vec![];
    for file in tests {
        if !wanted.keys().any(|(example, _, _)| *example == file.path) {
            continue;
        }
        let s = Source::snapshot(&file.path, &file.text)?;
        for (&(example, function, name), ids) in wanted
            .iter()
            .filter(|((example, _, _), _)| *example == file.path)
        {
            let mut functions = children(s.root())
                .into_iter()
                .filter(|n| n.kind() == "function_definition" || n.kind() == "decorated_definition")
                .filter_map(|n| {
                    if n.kind() == "function_definition" {
                        Some(n)
                    } else {
                        n.child_by_field_name("definition")
                            .filter(|v| v.kind() == "function_definition")
                    }
                })
                .filter(|n| s.is(*n, "name", function));
            let test = functions
                .next()
                .filter(|_| functions.next().is_none())
                .ok_or("expected one failing top-level test")?;
            let import = children(field(test, "body")?)
                .into_iter()
                .find(|n| n.kind() != "comment")
                .filter(|n| {
                    n.kind() == "import_from_statement"
                        && s.get(*n) == format!("from {module} import {name}")
                })
                .ok_or("the missing selector must be imported directly by its failing test")?;
            let call = observed.collect(&s, test, import, name)?;
            imports.push(Import {
                example: example.into(),
                name: name.into(),
                line: import.start_position().row + 1,
                call,
                checks: ids.clone(),
            });
        }
    }
    if imports.len() != wanted.len() {
        return Err("missing scheduling test module".into());
    }
    let policy = lines.next().map(Policy::parse).transpose()?;
    if lines.next().is_some() {
        return Err("expected one ranking policy".into());
    }
    let (inputs, fields) = observed.resolve(owner, policy.as_ref())?;
    if imports
        .iter()
        .any(|imp| imp.name != inputs.rank && imp.name != inputs.ready)
        || nodes(src.root(), "identifier")
            .any(|n| [inputs.ready.as_str(), inputs.rank.as_str()].contains(&src.get(n)))
    {
        return Err("expected precisely the two unbound scheduling imports".into());
    }
    let rules = inputs.rules(&src)?;
    let request = policy.as_ref().map(|p| Request {
        instructions: inputs.instruction(p),
        sources: vec![Snapshot {
            path: path.clone(),
            text: ctx.files[path.as_str()].into(),
        }],
    });
    Ok(Some(Schedule {
        path,
        inputs,
        rules,
        imports,
        fields,
        policy,
        request,
    }))
}
