//! Install a bounded, single-owner history of completed asynchronous
//! changes. Public data comes from the selected examples. Control flow
//! and mutation sites come from the existing state class.
mod contract;
mod host;
mod store;

use super::{
    coordinated::might_define,
    file_limit::{dotted, statements},
    regression::public,
    tail,
};
use crate::{check_path, evidence::Evidence, sha, source::*, words, Contents, Request, Snapshot};
use contract::Contract;
use substrate_rs::graph::NodeID;

pub(crate) struct Goal {
    class: String,
    field: String,
    actor: String,
    limit: usize,
    width: usize,
    policy: Policy,
    pub(super) output: String,
    examples: String,
}

#[derive(Default, serde::Serialize)]
struct Policy {
    printable: bool,
    retain_on_repeat: bool,
    serialize: bool,
}

impl Policy {
    fn parse<'s>(lines: impl Iterator<Item = &'s str>) -> Result<Self> {
        let mut policy = Self::default();
        for line in lines {
            let choice = match line.trim().trim_end_matches('.') {
                "Require printable owners and items" => &mut policy.printable,
                "Keep the owner on repeat selections" => &mut policy.retain_on_repeat,
                "Serialize through completion" => &mut policy.serialize,
                _ => return Err("unrecognized history policy".into()),
            };
            if std::mem::replace(choice, true) {
                return Err("repeated history policy".into());
            }
        }
        Ok(policy)
    }
}

pub(crate) struct Plan {
    goal: Goal,
    contract: Contract,
    host: String,
    header: String,
    creating: bool,
}

fn bound(word: &str) -> Result<usize> {
    word.parse()
        .ok()
        .filter(|v| (1..=4096).contains(v))
        .ok_or_else(|| "use history bounds between 1 and 4096".into())
}

fn stem(path: &str) -> Result<&str> {
    check_path(path)?;
    public(
        path.rsplit('/')
            .next()
            .and_then(|v| v.strip_suffix(".py"))
            .ok_or("name a Python module")?,
    )
}

fn directory(path: &str) -> &str {
    path.rsplit_once('/').map_or("", |(base, _)| base)
}

pub(crate) fn parse(input: &str) -> Result<Option<Goal>> {
    if !input
        .split_whitespace()
        .next()
        .is_some_and(|s| s.eq_ignore_ascii_case("remember"))
    {
        return Ok(None);
    }
    let mut lines = input.trim().lines();
    let tokens = words(lines.next().ok_or("missing history goal")?)?;
    let policy = Policy::parse(lines)?;
    let args: Vec<_> = tokens.iter().map(String::as_str).collect();
    let ["remember", limit, "completed", "changes", "to", target, "per", actor, "up", "to", width, "characters", "in", path, "using", examples] =
        args.as_slice()
    else {
        return Err("expected Remember N completed changes to Class.field per owner up to M characters in module.py using test.py".into());
    };
    let (class, field) = dotted(target)?;
    let module = stem(path)?;
    let tests = stem(examples)?;
    if module == tests
        || module.starts_with("test_")
        || !(tests.starts_with("test_") || tests.ends_with("_test"))
        || [
            "time",
            "collections",
            "typing",
            "builtins",
            "sys",
            "asyncio",
        ]
        .contains(&module)
        || [class.as_str(), &field, "self", "str", "None"].contains(actor)
    {
        return Err(
            "use separate names for the class, state, owner, local module and test file".into(),
        );
    }
    Ok(Some(Goal {
        class,
        field,
        actor: public(actor)?.into(),
        limit: bound(limit)?,
        width: bound(width)?,
        policy,
        output: (*path).into(),
        examples: (*examples).into(),
    }))
}

impl Goal {
    fn host<'a>(&self, sources: impl Iterator<Item = &'a Snapshot>) -> Result<&'a str> {
        let mut found = None;
        let mut examples = false;
        let mut remaining = 512usize;
        let package = self
            .output
            .strip_suffix(".py")
            .ok_or("expected a module")?
            .to_owned()
            + "/";
        for file in sources {
            let path = file.path.as_str();
            if path == self.examples {
                examples = true;
                continue;
            }
            if path.starts_with(&package) || path.starts_with(&format!("{}/", self.output)) {
                return Err("a package or folder already occupies the history output".into());
            }
            if !path.ends_with(".py") || !might_define(&file.text, "class", &self.class) {
                continue;
            }
            remaining = remaining
                .checked_sub(1)
                .ok_or("narrow the history class selection")?;
            let src = Source::parse(path, &file.text)?;
            for class in nodes(src.root(), "class_definition") {
                if src.is(class, "name", &self.class) && found.replace(path).is_some() {
                    return Err("ambiguous history state class".into());
                }
            }
        }
        let host = found.ok_or("missing history state class")?;
        if !examples || host == self.output || directory(host) != directory(&self.output) {
            return Err(
                "supply the selected examples and place the history beside the state module".into(),
            );
        }
        Ok(host)
    }

    pub(super) fn request(&self, input: &str, sources: &[Snapshot]) -> Result<Request> {
        let host = self.host(sources.iter())?;
        Ok(Request {
            instructions: input.into(),
            sources: sources
                .iter()
                .filter(|s| s.path == host || s.path == self.examples || s.path == self.output)
                .cloned()
                .collect(),
        })
    }

    pub(super) fn bind(
        self,
        graph: &mut Evidence,
        files: &Contents<'_>,
        instruction: &str,
    ) -> Result<Plan> {
        let host = self.host(files.values().map(|(s, _, _)| *s))?;
        let id = |path: &str| {
            files
                .iter()
                .find(|(_, (s, _, _))| s.path == path)
                .map(|(&id, _)| NodeID(id))
                .ok_or("missing history input")
        };
        let test = id(&self.examples)?;
        let state = id(host)?;
        // Preserve an identical leading licence notice from the two inputs.
        let header = files[&test.0]
            .1
            .lines()
            .next()
            .filter(|s| {
                s.starts_with("# SPDX-License-Identifier: ") && s.is_ascii() && s.len() <= 200
            })
            .filter(|s| files[&state.0].1.lines().next() == Some(*s))
            .map(|s| format!("{s}\n"))
            .unwrap_or_default();
        let contract = Contract::infer(
            &self,
            host,
            &Source::snapshot(&self.examples, &files[&test.0].1)?,
            graph,
        )?;
        let creating = graph.history(
            [test, state, id(&self.output)?],
            instruction,
            &[
                ("class", &self.class),
                ("field", &self.field),
                ("owner", &self.actor),
                ("limit", &self.limit.to_string()),
                ("width", &self.width.to_string()),
                ("printable", &self.policy.printable.to_string()),
                (
                    "retain_on_repeat",
                    &self.policy.retain_on_repeat.to_string(),
                ),
                ("serialize", &self.policy.serialize.to_string()),
                ("module", &self.output),
                ("examples", &self.examples),
                ("host", host),
                ("member", &contract.member),
                ("reader", &contract.reader),
                ("writer", &contract.writer),
                ("visibility", &contract.visible),
            ],
        )?;
        Ok(Plan {
            goal: self,
            host: host.into(),
            header,
            contract,
            creating,
        })
    }
}

impl Plan {
    pub(super) fn edits(
        &self,
        src: &Source<'_>,
        path: &str,
        graph: &mut Evidence,
    ) -> Result<Vec<Edit>> {
        let rule = &self.goal;
        let installed = !self.creating || graph.rechecking();
        let edits = if path == rule.examples {
            let example = Contract::infer(rule, &self.host, src, graph)?;
            if example != self.contract {
                return Err("history examples changed during composition".into());
            }
            graph.operands(&sha(src.text), None)?;
            Vec::new()
        } else if path == self.host {
            host::bind(rule, &self.contract, src, graph, installed)?
        } else if path == rule.output {
            store::bind(rule, &self.contract, &self.header, src, graph, installed)?
        } else {
            return Err("misdirected history obligation".into());
        };
        graph.history_contract(&sha(&serde_json::to_string(&(
            &self.contract,
            &rule.actor,
            rule.limit,
            rule.width,
            &rule.policy,
        ))
        .map_err(|e| e.to_string())?))?;
        Ok(edits)
    }
}
