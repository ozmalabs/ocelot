//! Resolve the named enclosing declaration independently of editability.
//! A file with a conflicting definition must still participate in a tie.
use super::{conjunction, fields, language, lifetime, lists, optional, requirements};
use crate::{evidence::Evidence, source::*, Snapshot};
use std::collections::BTreeMap;
use substrate_rs::graph::NodeID;

pub(crate) struct Catalog<'a>(Vec<(&'a str, NodeID, Source<'a>)>);

/// Within one "matching file" scope a new worker has no declaration in
/// the parent. Use its introducing step as the selector on both passes.
/// Discovery remembers the path, and the editor remembers the selector.
#[derive(Default)]
pub(crate) struct Extracted<'a>(BTreeMap<String, &'a str>);

impl<'a> Extracted<'a> {
    pub fn resolve(&self, args: &[&str]) -> Option<&'a str> {
        match args {
            ["apply", _, "in", name, ..]
            | ["index" | "pair" | "choose" | "expose", .., "in", name] => {
                self.0.get(*name).copied()
            }
            _ => None,
        }
    }

    pub fn record(&mut self, args: &[&str], selector: &'a str) -> Result<()> {
        if let ["extract", "tail", "at", _, "as", name, ..] = args {
            if self.0.insert((*name).to_owned(), selector).is_some() {
                return Err(format!(
                    "multiple extractions of {name}. Specify a file scope"
                ));
            }
        }
        Ok(())
    }
}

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

pub(crate) fn declares(s: &Source<'_>, args: &[&str]) -> Result<bool> {
    let named =
        |kind: &'static str, name: &str| nodes(s.root(), kind).any(|n| s.is(n, "name", name));
    let has_method = |class: &str, method: &str| {
        nodes(s.root(), "class_definition").any(|c| {
            s.is(c, "name", class)
                && nodes(c, "function_definition")
                    .any(|m| s.is(m, "name", method) && enclosing(m, "class_definition") == Some(c))
        })
    };
    let function = |owner: &str| {
        let kind = match s.language {
            Language::Python => "function_definition",
            Language::JavaScript => "function_declaration",
            Language::Rust => "function_item",
            Language::Yaml | Language::Requirements | Language::Html => return false,
        };
        named(kind, owner)
    };
    Ok(match args {
        ["schedule",_, "and",_, "before",owner, ..]=>named("class_definition",owner),
        ["collect", "up", "to", _, _, "from", "changed", "tiles" | "pixels", .., "in", owner] => {
            super::regions::declares(s,owner)
        }
        ["prepare", _, "in", class, "from", _, "through", reader, ..]
        | ["decide", _, "in", class, "from", reader, "using", _] => has_method(class, reader),
        ["bound", original, "as", _, "in", class, "using", _] => has_method(class, original),
        ["set", _, "on", callee, "in", owner, "to", _]
        | ["revise", "comment", "above", callee, "in", owner, ..] => super::call_text::contains(s, owner, callee),
        ["change", "text", "of", id, ..] | ["label", "button", id, ..] => super::html::contains(s,id)?,
        ["report", "click", "on", id, ..] => super::javascript::click::contains(s,id),
        ["end", _, "outside", _, "on", "entry", "to", owner, ..] => function(owner),
        ["bind", _, "on", element, "to", "the", "first", "pointer", ..]
        | ["restore", "preview", "fields", "for", _, "on", element, ..] => {
            super::javascript::gesture::contains(s, element)
        }
        ["in", "workflow", "named", title] => lists::workflow_named(s, title)?,
        ["in", "file", "declaring", names @ ..] => {
            let names = conjunction(names)?;
            for name in &names {
                identifier(name)?;
            }
            names.into_iter().all(function)
        }
        ["track", "first" | "last", .., "on", class, "in", owner] => named("class_definition", class) && function(owner),
        ["track", _, "of", key, "after", _, "as", _, "in", owner]
        | ["report", _, "of", "optional", key, "as", _, "after", _, "in", owner] => {
            nodes(s.root(),"class_definition").any(|c| s.is(c,"name",owner) &&
                nodes(c,"attribute").any(|n| s.is(n,"object","self") && s.is(n,"attribute",key)))
        }
        ["close", "handles", "from", acquire, "after", "use"] => {
            lifetime::acquisitions(s, acquire).next().is_some()
        }
        ["close", kind @ ("direct" | "standalone"), "handles", "from", acquire, "after", "use"] => {
            lifetime::direct_calls(s, acquire, *kind == "standalone").next().is_some()
        }
        ["limit", package, "to", _] => requirements::find(s, package)?.next().is_some(),
        ["add", "transition", _, "in", class, "using", raw] => {
            has_method(class, &super::transition::entry(raw)?)
        }
        ["keep" | "share", .., "in", class] | ["add", "regression", _, "in", class, "using", _] => {
            named("class_definition", class)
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
        // All the existing operands matter. Do not select a different
        // "validate" or "refresh" just because the name occurs there.
        ["require", "one", _, "per", expected, "in", owner, "for", names @ ..] => {
            let collections = conjunction(names)?;
            nodes(s.root(), "function_definition").any(|n| {
                s.is(n, "name", owner) && collections.iter().copied().chain([*expected]).all(|name|
                    nodes(n, "identifier").any(|v| s.get(v) == name && enclosing(v, "function_definition") == Some(n)))
            })
        }
        ["expose", _, "as", _, "after", previous, "in", owner] => {
            nodes(s.root(), "function_definition").any(|n|
                s.is(n, "name", owner) && nodes(n, "pair").any(|pair|
                    enclosing(pair, "function_definition")==Some(n) &&
                    fields::key(s, pair).is_ok_and(|key| key == *previous)))
        }
        ["forward", "flag", _, "from", sender, "to", _, "on", "HTTP", _, "in", caller] => {
            function(sender) && function(caller)
        }
        ["announce", _, "with", "class", _, "as", _, "beside", element, "when", _, "in", callback] => {
            named("variable_declarator", element) && named("variable_declarator", callback)
        }
        ["repair", "HTTP", _, "in", owner, "from", report] => {
            function(owner) && super::javascript::repair::declares_notice(s, report)?
        }
        ["on", "HTTP", _, "in", owner, .., "beside", element, "using", _] => {
            function(owner) && named("variable_declarator", element)
        }
        ["extract", "tail", .., "in", owner] => {
            let (class, method) = owner.split_once('.').ok_or("name the method as Class.method")?;
            has_method(class, method)
        }
        ["index" | "pair" | "choose", .., "in", owner]
        | ["add", "parameter" | "keyword", .., "to", owner]
        | ["insert", _, _, "after", _, "in", owner, ..]
        | ["show", _, "on", _, "in", owner, ..]
        | ["expand", _, "before", "first", "click", "on", _, "in", owner, ..]
        | ["fit", "return", "of", owner, ..]
        | ["split", owner, ..]
        | ["extend", owner, ..]
        | ["apply", _, "in", owner, ..]
        | ["achieve", .., "in", owner]
        | ["extract" | "derive" | "summarize", .., "in", owner] => function(owner),
        ["run", .., "alongside", peer, "in", "CI"]
        | ["run", .., "alongside", peer, "in", "CI", "requiring", "executable", _] => {
            lists::test_steps(s, peer).next().is_some()
        }
        // A trigger alone doesn't identify one workflow among several.
        ["watch", ..] => true,
        _ => return Err("no named source context. Specify an operation or In <path>".into()),
    })
}
