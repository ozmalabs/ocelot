//! Bind an optional absolute byte limit to the lifetime of a managed
//! writer. Plan the caller and resource together. A partial installation
//! or a file use with unknown effects withholds both revisions.
mod effects;
mod lifetime;
mod placements;

use super::{regression::public, tail, transition::text};
use crate::{evidence::Evidence, source::*, words, Contents, Request, Snapshot};
use lifetime::Route;
use placements::Placements;
use serde::Deserialize;
use std::collections::BTreeSet;
use substrate_rs::graph::NodeID;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Policy {
    bits: u8,
    invalid: String,
    unavailable: String,
    exceeded: String,
    #[serde(default)]
    deny: Vec<(String, String)>,
    /// Explicitly named readers may take the file descriptor as input
    /// in position one. The caller vouches for the read-only contract.
    #[serde(default)]
    readers: Vec<String>,
}

pub(crate) struct Limit {
    wrapper: String,
    method: String,
    writer: String,
    file: String,
    parameter: String,
    state: String,
    guard: String,
    policy: Policy,
}

pub(crate) struct Plan {
    limit: Limit,
    caller: String,
    delegate: String,
    route: Route,
}

fn dotted(s: &str) -> Result<(String, String)> {
    let (owner, member) = s.split_once('.').ok_or("expected Class.member")?;
    Ok((public(owner)?.into(), public(member)?.into()))
}

pub(crate) fn parse(input: &str) -> Result<Option<Limit>> {
    if !input
        .split_whitespace()
        .next()
        .is_some_and(|w| w.eq_ignore_ascii_case("cap"))
    {
        return Ok(None);
    }
    if input.trim().lines().count() != 1 {
        return Err("give the complete cross-file limit as one instruction".into());
    }
    let tokens = words(input.trim())?;
    let args: Vec<_> = tokens.iter().map(String::as_str).collect();
    let ["cap", target, "with", option, "during", entry, "using", raw] = args.as_slice() else {
        return Err(
            "expected Cap Writer.file with option during Owner.method using a policy".into(),
        );
    };
    let (wrapper, method) = dotted(entry)?;
    let (writer, file) = dotted(target)?;
    let parameter = public(option)?.to_owned();
    if raw.len() > 4096
        || wrapper == writer
        || parameter == format!("check_{file}_end")
        || [
            "self",
            "os",
            "int",
            "type",
            "memoryview",
            "len",
            "max",
            "ValueError",
            "BaseException",
            "fcntl",
        ]
        .contains(&parameter.as_str())
    {
        return Err(
            "use distinct class names, an unshadowed option and a policy up to 4 KiB".into(),
        );
    }
    let policy: Policy =
        serde_json::from_str(raw).map_err(|e| format!("invalid file limit policy: {e}"))?;
    if !(1..=64).contains(&policy.bits) || policy.deny.len() > 8 || policy.readers.len() > 8 {
        return Err("supply 1–64 bits and up to eight denials and readers each".into());
    }
    for message in [&policy.invalid, &policy.unavailable, &policy.exceeded] {
        text(message)?;
    }
    let mut seen = BTreeSet::new();
    for (name, reason) in &policy.deny {
        text(reason)?;
        if !seen.insert(public(name)?) {
            return Err("repeated prohibited method".into());
        }
    }
    for name in &policy.readers {
        if !seen.insert(identifier(name)?) {
            return Err("conflicting or repeated reader".into());
        }
    }
    let guard = format!("_check_{file}_end");
    Ok(Some(Limit {
        wrapper,
        method,
        writer,
        file,
        state: format!("_{parameter}"),
        guard,
        parameter,
        policy,
    }))
}

impl Limit {
    fn paths<'a>(&self, sources: impl Iterator<Item = &'a Snapshot>) -> Result<(&'a str, &'a str)> {
        let mut caller = None;
        let mut delegate = None;
        let mut remaining = 512usize;
        for file in sources {
            if !file.path.ends_with(".py")
                || !file.text.match_indices("class").any(|(pos, word)| {
                    let tail = file.text[pos + word.len()..]
                        .trim_start_matches(|c: char| c.is_whitespace() || c == '\\');
                    [&self.wrapper, &self.writer].into_iter().any(|name| {
                        tail.strip_prefix(name.as_str()).is_some_and(|rest| {
                            !rest.starts_with(|c: char| c.is_alphanumeric() || c == '_')
                        })
                    })
                })
            {
                continue;
            }
            remaining = remaining
                .checked_sub(1)
                .ok_or("narrow the possible file limit declarations")?;
            let src = Source::parse(&file.path, &file.text)?;
            for c in nodes(src.root(), "class_definition") {
                let slot = match src.get(field(c, "name")?) {
                    name if name == self.wrapper => &mut caller,
                    name if name == self.writer => &mut delegate,
                    _ => continue,
                };
                let name = field(c, "name")?;
                if slot.replace(file.path.as_str()).is_some()
                    || c.parent() != Some(src.root())
                    || nodes(src.root(), "identifier")
                        .any(|id| id != name && src.get(id) == src.get(name) && tail::declares(id))
                {
                    return Err(
                        "expected one top-level declaration of each file limit class".into(),
                    );
                }
            }
        }
        match (caller, delegate) {
            (Some(a), Some(b)) if a != b => Ok((a, b)),
            _ => Err("supply the workspace and the imported writer in two Python modules".into()),
        }
    }

    pub(crate) fn request(&self, input: &str, sources: &[Snapshot]) -> Result<Request> {
        let (a, b) = self.paths(sources.iter())?;
        Ok(Request {
            instructions: input.to_owned(),
            sources: sources
                .iter()
                .filter(|s| s.path == a || s.path == b)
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
        let (caller, delegate) = self.paths(files.values().map(|(s, _, _)| *s))?;
        let fetch = |name: &str| {
            files
                .iter()
                .find(|(_, (f, _, _))| f.path == name)
                .ok_or("missing source")
        };
        let (&a, (_, left, _)) = fetch(caller)?;
        let (&b, (_, right, _)) = fetch(delegate)?;
        let host = Source::snapshot(caller, left)?;
        let target = Source::snapshot(delegate, right)?;
        let route = lifetime::bind(&self, &host, caller, delegate)?;
        let has =
            |s: &Source<'_>| nodes(s.root(), "identifier").any(|n| s.get(n) == self.parameter);
        if has(&host) != has(&target) {
            return Err("the option is already present on only one side of the call".into());
        }
        graph.file_limit(
            NodeID(a),
            NodeID(b),
            instruction,
            &self.parameter,
            &route.acquire,
            &route.release,
        )?;
        Ok(Plan {
            limit: self,
            caller: caller.into(),
            delegate: delegate.into(),
            route,
        })
    }
}

impl Plan {
    pub(crate) fn edits(
        &self,
        src: &Source<'_>,
        path: &str,
        graph: &mut Evidence,
    ) -> Result<Vec<Edit>> {
        let mut steps = Placements::new(src, graph);
        if path == self.caller {
            let current = lifetime::bind(&self.limit, src, path, &self.delegate)?;
            if current != self.route {
                return Err("the workspace lifetime changed".into());
            }
            lifetime::caller(&mut steps, &self.limit, &self.route)?;
        } else if path == self.delegate {
            let class = tail::owner(src, steps.graph, &self.limit.writer)?;
            let covered = lifetime::writer(&mut steps, &self.limit, &self.route, class)?;
            effects::account(&mut steps, &self.limit, class, &covered)?;
        } else {
            return Err("misdirected file limit obligation".into());
        }
        steps.finish(&self.limit)
    }
}
