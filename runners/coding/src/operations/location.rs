//! Resolve the named enclosing declaration independently of editability.
//! A file with a conflicting definition must still participate in a tie.
use super::{conjunction, language, lists, optional};
use crate::{evidence::Evidence, source::*, Snapshot};
use std::collections::BTreeMap;
use substrate_rs::graph::NodeID;

pub(crate) struct Catalog<'a>(Vec<(&'a str, NodeID, Source<'a>)>);

impl<'a> Catalog<'a> {
    pub fn parse(files: &'a BTreeMap<u32, (&'a Snapshot, String, bool)>) -> Result<Self> {
        let mut entries = vec![];
        for (&id, (file, text, _)) in files {
            entries.push((
                file.path.as_str(),
                NodeID(id),
                Source::parse(&file.path, text)?,
            ));
        }
        entries.sort_by_key(|e| e.0);
        Ok(Self(entries))
    }

    pub fn locate(
        &self,
        graph: &mut Evidence,
        line: &str,
        verifying: bool,
    ) -> Result<(NodeID, NodeID)> {
        let tokens = crate::words(line)?;
        let args = tokens.iter().map(String::as_str).collect::<Vec<_>>();
        let mut candidates = vec![];
        for (path, id, src) in &self.0 {
            if language(&args).is_none_or(|lang| lang == src.language) && declares(src, &args)? {
                candidates.push((*path, *id));
            }
        }
        graph.locate(line, &candidates, verifying)
    }
}

fn declares(s: &Source<'_>, args: &[&str]) -> Result<bool> {
    let function = |owner: &str| {
        let kind = match s.language {
            Language::Python => "function_definition",
            Language::JavaScript => "function_declaration",
            Language::Rust => "function_item",
            Language::Yaml => return false,
        };
        nodes(s.root(), kind).any(|n| s.is(n, "name", owner))
    };
    Ok(match args {
        ["keep" | "share", .., "in", class] => {
            nodes(s.root(), "class_definition").any(|n| s.is(n,"name",class))
        }
        ["include", .., "for", owner] => {
            function(owner) || nodes(s.root(), "assignment_expression").any(|n| lists::handler(s,n,owner))
        }
        ["defer", "optional", module, "as", name, ..] => {
            nodes(s.root(),"assignment").any(|n| {
                s.is(n,"left",name) && n.child_by_field_name("right").is_some_and(|rhs| {
                    rhs.kind()=="call" && s.is(rhs,"function","pytest.importorskip")
                        && rhs.child_by_field_name("arguments").is_some_and(|a|
                            matches!(children(a).as_slice(),[arg] if optional::quoted(s,*arg,module)))
                })
            })
        }
        ["require", "explicit", "true", "for", _, "in", names @ ..]
        | ["let", _, "handle", _, "in", names @ ..]
        | ["let", _, "handle", _, "after", _, "in", names @ ..] => {
            conjunction(names)?.into_iter().all(function)
        }
        ["require", "one", _, "per", _, "in", owner, ..]
        | ["show", _, "on", _, "in", owner, ..]
        | ["expand", _, "before", "first", "click", "on", _, "in", owner, ..]
        | ["on", "HTTP", _, "in", owner, ..]
        | ["fit", "return", "of", owner, ..]
        | ["extend", owner, ..]
        | ["apply", _, "in", owner, ..]
        | ["announce" | "expose" | "extract" | "derive" | "forward", .., "in", owner] => function(owner),
        // A trigger alone doesn't identify one workflow among several.
        ["watch", ..] => true,
        _ => return Err("no named source context. Specify an operation or In <path>".into()),
    })
}
