//! Re-export only named items from an existing direct module. A full
//! discovery search and a scoped replay must agree on the provider,
//! library and any sibling whose glob could also supply a name.
mod conditions;
mod forward;
mod group;
mod items;

use crate::{check_path, evidence::Evidence, sha, source::*, Contents, Request, Snapshot};
use conditions::Guard;
use std::collections::{BTreeMap, BTreeSet};
use substrate_rs::graph::NodeID;

pub(crate) struct Goal {
    names: BTreeSet<String>,
    module: Option<String>,
    library: Option<String>,
}

pub(crate) fn parse(input: &str) -> Result<Option<Goal>> {
    let Some(verb) = input.split_whitespace().next() else {
        return Ok(None);
    };
    if !verb.eq_ignore_ascii_case("re-export") && !verb.eq_ignore_ascii_case("reexport") {
        return Ok(None);
    }
    let input = input.trim();
    let error = "expected Re-export Name, Other with optional from module and in path/to/lib.rs";
    if input.lines().count() != 1 {
        return Err(error.into());
    }
    let rest = input[verb.len()..].trim().trim_end_matches('.');
    let (rest, library) = if let Some((items, path)) = rest.rsplit_once(" in ") {
        check_path(path)?;
        if !is_library(path) {
            return Err(error.into());
        }
        (items, Some(path.into()))
    } else {
        (rest, None)
    };
    let (items, module) = if let Some((items, name)) = rest.rsplit_once(" from ") {
        (items, Some(items::plain(name)?.to_string()))
    } else {
        (rest, None)
    };
    let mut names = BTreeSet::new();
    for word in items
        .replace(", and ", ",")
        .replace(" and ", ",")
        .split(',')
    {
        let name = items::plain(word.trim())?;
        if names.len() == 8 || !names.insert(name.to_string()) {
            return Err("name 1–8 distinct public items".into());
        }
    }
    Ok(Some(Goal {
        names,
        module,
        library,
    }))
}

fn is_library(path: &str) -> bool {
    path == "lib.rs" || path.ends_with("/lib.rs")
}

type Files<'a> = BTreeMap<&'a str, &'a str>;

fn child<'a>(files: &Files<'a>, parent: &str, module: &str) -> Result<&'a str> {
    let base = if is_library(parent) || parent == "mod.rs" || parent.ends_with("/mod.rs") {
        parent[..parent.rfind('/').map_or(0, |i| i + 1)].to_string()
    } else {
        format!(
            "{}/",
            parent.strip_suffix(".rs").ok_or("expected a Rust source")?
        )
    };
    let mut found = None;
    for key in [
        format!("{base}{module}.rs"),
        format!("{base}{module}/mod.rs"),
    ] {
        if let Some((&path, _)) = files.get_key_value(key.as_str()) {
            if found.replace(path).is_some() {
                return Err(format!("two files supply module {module}"));
            }
        }
    }
    found.ok_or_else(|| format!("supply the source for module {module} under {parent}"))
}

pub(crate) struct Plan {
    library: String,
    provider: String,
    module: String,
    names: BTreeSet<String>,
    scope: Guard,
    origins: forward::Origins,
    globs: BTreeMap<String, String>,
}

impl Plan {
    fn sources(&self) -> impl Iterator<Item = &str> {
        self.origins
            .files()
            .chain(std::iter::once(self.provider.as_str()))
            .chain(self.globs.keys().map(String::as_str))
            .chain(std::iter::once(self.library.as_str()))
    }
}

impl Goal {
    fn locate(&self, files: &Files<'_>) -> Result<Plan> {
        let mut found = None;
        let mut remaining = 512usize;
        // The text checks can only rule files out. No rank, comment,
        // nested declaration or occurrence inside a macro can select one.
        for (&library, &text) in files
            .iter()
            .filter(|(p, _)| is_library(p) && self.library.as_ref().is_none_or(|l| l == **p))
        {
            let base = library.strip_suffix("lib.rs").unwrap();
            for (&path, &source) in files
                .range(base..)
                .take_while(|(&path, _)| path.starts_with(base))
            {
                let file = &path[base.len()..];
                let Some(module) = file
                    .strip_suffix("/mod.rs")
                    .or_else(|| file.strip_suffix(".rs"))
                else {
                    continue;
                };
                if path == library
                    || module.contains('/')
                    || self.module.as_deref().is_some_and(|m| m != module)
                    || !text.contains(module)
                    || !self.names.iter().all(|n| source.contains(n))
                {
                    continue;
                }
                remaining = remaining
                    .checked_sub(1)
                    .ok_or("narrow the search with in path/to/lib.rs")?;
                let provider = Source::snapshot(path, source)?;
                if !items::declares(&provider, &self.names) {
                    continue;
                }
                let root = Source::snapshot(library, text)?;
                if !items::declares_module(&root, module) {
                    continue;
                }
                if found.replace((library, module)).is_some() {
                    return Err(
                        "more than one binding. Specify from module and in path/to/lib.rs".into(),
                    );
                }
            }
        }
        let (library, module) =
            found.ok_or("supply a lib.rs and one direct child providing all requested items")?;
        let provider = child(files, library, module)?;
        let root = Source::snapshot(library, files[library])?;
        let group = group::inspect(&root, module, &self.names)?;
        let mut globs = BTreeMap::new();
        for sibling in group.globs {
            let path = child(files, library, &sibling)?;
            globs.insert(path.to_string(), sibling);
        }
        let origins = forward::Origins::resolve(files, provider, &self.names, &group.scope)?;
        if globs.len() + origins.files().count() > 14
            || origins.files().any(|p| globs.contains_key(p))
        {
            return Err("expected distinct supporting modules within the file limit".into());
        }
        Ok(Plan {
            library: library.into(),
            provider: provider.into(),
            module: module.into(),
            names: self.names.clone(),
            scope: group.scope,
            origins,
            globs,
        })
    }

    pub(crate) fn request(&self, input: &str, sources: &[Snapshot]) -> Result<Request> {
        let files = sources
            .iter()
            .map(|s| (s.path.as_str(), s.text.as_str()))
            .collect();
        let plan = self.locate(&files)?;
        let needed = plan.sources().collect::<BTreeSet<_>>();
        let sources = sources
            .iter()
            .filter(|s| needed.contains(s.path.as_str()))
            .cloned()
            .collect();
        Ok(Request {
            instructions: input.into(),
            sources,
        })
    }

    pub(crate) fn bind(
        self,
        graph: &mut Evidence,
        files: &Contents<'_>,
        instruction: &str,
    ) -> Result<Plan> {
        let inputs = files
            .values()
            .map(|(s, t, _)| (s.path.as_str(), t.as_str()))
            .collect();
        let plan = self.locate(&inputs)?;
        for path in plan.sources() {
            let id = files
                .iter()
                .find(|(_, (s, _, _))| s.path == path)
                .ok_or("missing checked module")?
                .0;
            let check = if plan.origins.files().any(|p| p == path) {
                "Locate the original declaration behind a public import"
            } else if path == plan.provider {
                "Locate the requested public declarations"
            } else if plan.globs.contains_key(path) {
                "Check the other glob import for conflicting names"
            } else {
                instruction
            };
            graph.obligation(NodeID(*id), check)?;
        }
        Ok(plan)
    }
}

impl Plan {
    pub(crate) fn edits(&self, s: &Source<'_>, path: &str, g: &mut Evidence) -> Result<Vec<Edit>> {
        if self.origins.files().any(|p| p == path) {
            self.origins.check_leaf(s, path, &self.scope, g)?;
        } else if path == self.provider {
            self.origins.check_provider(s, path, &self.scope, g)?;
        } else if let Some(module) = self.globs.get(path) {
            items::exclude(s, &self.names)?;
            g.observe("CodeCheckedGlob", &[("module", module), ("path", path)])?;
        } else if path == self.library {
            let group = group::inspect(s, &self.module, &self.names)?;
            if group.scope != self.scope {
                return Err("the build configuration changed".into());
            }
            if group.globs != self.globs.values().cloned().collect() {
                return Err("the glob imports changed".into());
            }
            for name in &self.names {
                g.reexport(
                    &self.provider,
                    &self.module,
                    name,
                    group.line,
                    group.contains(name),
                )?;
            }
            return group.update(s, &self.names, g);
        } else {
            return Err("unexpected request outside the public interface".into());
        }
        g.operands(&sha(s.text), None)?;
        Ok(vec![])
    }
}
