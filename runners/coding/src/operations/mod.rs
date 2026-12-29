mod batch;
pub(crate) use batch::{find_batch, BatchPlan};
mod blocks;
mod bounded;
mod call_text;
mod choice;
pub(crate) use blocks::binds as binds_name;
pub(crate) use blocks::python_label;
pub(crate) mod coordinated;
mod counters;
mod decision;
pub(crate) use decision::{decision_reader, DecisionReader};
pub(crate) use fields::key as dictionary_key;
mod examples;
mod extreme;
pub(crate) use extreme::{recurrences, Recurrence};
mod fields;
mod file_limit;
mod fit;
mod route;
pub(crate) use fit::{check_return, plan as fit_from_examples};
mod guards;
mod history;
mod html;
mod indexes;
mod insert;
mod javascript;
mod lifetime;
mod lists;
mod location;
pub(crate) use blocks::requested_identifiers;
pub(crate) use location::{declares, Catalog, Extracted};
mod methods;
mod optional;
mod parameters;
mod projection;
mod python;
mod reexport;
mod refactor;
mod regions;
mod regression;
pub(crate) use regression::public as public_name;
pub(crate) use regression::supporting_api;
mod report;
mod requirements;
mod rust;
pub(crate) mod schedule;
mod summary;
pub(crate) use summary::infer as infer_summary;
mod tail;
pub(crate) use tail::declares as python_declaration;
mod transition;
mod view;
mod worked;
use crate::{
    evidence::Evidence,
    source::{Edit, Language, Result, Source},
};

pub(crate) fn language(args: &[&str]) -> Option<Language> {
    match args {
        ["decide", _, "in", _, "from", _, "using", _] => return Some(Language::Python),
        ["bound", _, "as", _, "in", _, "using", _] => return Some(Language::Python),
        ["set", _, "on", _, "in", _, "to", _] | ["revise", "comment", "above", ..] => {
            return Some(Language::Python)
        }
        ["track", ..] | ["report", _, "of", "optional", ..] => return Some(Language::Python),
        ["repair", "HTTP", ..] => return Some(Language::JavaScript),
        ["report", "click", ..]
        | ["bind", _, "on", _, "to", "the", "first", "pointer", ..]
        | ["end", _, "outside", ..]
        | ["restore", "preview", "fields", ..] => return Some(Language::JavaScript),
        ["label", "button", ..] | ["change", "text", ..] => return Some(Language::Html),
        ["add", "keyword" | "regression" | "transition", ..] | ["insert", ..] => {
            return Some(Language::Python)
        }
        ["add", "parameter", ..] => return Some(Language::JavaScript),
        ["in", "workflow", "named", _] => return Some(Language::Yaml),
        _ => {}
    }
    Some(match args.first().copied() {
        Some("prepare" | "schedule") => Language::Python,
        Some("on" | "include" | "announce" | "forward") => Language::JavaScript,
        Some(
            "defer" | "expand" | "fit" | "expose" | "require" | "let" | "extend" | "share" | "show"
            | "keep" | "extract" | "close" | "split" | "import" | "index" | "pair" | "choose"
            | "summarize",
        ) => Language::Python,
        Some("watch" | "run") => Language::Yaml,
        Some("limit") => Language::Requirements,
        Some("derive" | "collect") => Language::Rust,
        _ => return None,
    })
}

fn match_count(value: &str) -> Result<usize> {
    value
        .parse()
        .ok()
        .filter(|n| (1..=64).contains(n))
        .ok_or_else(|| "expected a match count from 1 to 64".into())
}

pub(crate) fn parameter<'a>(args: &[&'a str]) -> Option<(&'a str, &'a str, Option<&'a str>)> {
    match args {
        ["add", "keyword", name, "default", value, "to", function] => {
            Some((function, name, Some(value)))
        }
        ["add", "parameter", name, "to", function] => Some((function, name, None)),
        _ => None,
    }
}

pub(crate) fn resolve(
    src: &Source<'_>,
    graph: &mut Evidence,
    args: &[&str],
    files: &crate::Contents<'_>,
) -> Result<Vec<Edit>> {
    if language(args).is_some_and(|lang| lang != src.language) {
        return Err("instruction incompatible with the source language".into());
    }
    if let Some((function, name, default)) = parameter(args) {
        return parameters::add(src, graph, function, name, default);
    }
    match args {
        ["collect", "up", "to", limit, name, "from", "changed", unit, policy @ .., "in", owner] => {
            regions::add(
                src,
                graph,
                owner,
                name,
                limit,
                regions::Mode::parse(unit, policy)?,
            )
        }
        ["prepare", ..] => batch::add(src, graph, args),
        ["schedule", ..] => schedule::add(src, graph, args),
        ["track", "first" | "last", "maximum" | "minimum", ..] => extreme::add(src, graph, args),
        ["decide", name, "in", class, "from", reader, "using", policy] => {
            decision::add(src, graph, class, name, reader, policy)
        }
        ["summarize", ..] => summary::add(src, graph, args),
        ["repeat", "line", number, "from", before, "to", after, rest @ ..] => {
            worked::repeat(src, graph, number, before, after, rest)
        }
        ["bound", original, "as", variant, "in", class, "using", raw] => {
            bounded::add(src, graph, class, original, variant, raw)
        }
        ["set", key, "on", callee, "in", owner, "to", text] => {
            call_text::set(src, graph, owner, callee, key, text)
        }
        ["index", name, "like", original, "using", projector, "in", owner] => {
            indexes::add(src, graph, name, original, projector, owner)
        }
        ["pair", record, "with", name, "via", original, "in", owner] => {
            indexes::pair(src, graph, record, name, original, owner)
        }
        ["choose", assigned, "by", guard, "else", fallback, "in", owner] => {
            choice::add(src, graph, assigned, guard, fallback, owner)
        }
        ["change", "text", "of", id, "from", old, "to", new] => {
            html::text(src, graph, id, old, new)
        }
        ["label", "button", id, "from", old, "to", new, "with", "help", help, message] => {
            html::label(src, graph, id, old, new, (help, message))
        }
        ["report", "click", "on", id, "via", notify, "on", "failure", "from", old, "to", new, "on", "success", success] => {
            javascript::click::report(src, graph, id, notify, old, new, success)
        }
        ["end", member, "outside", list, "on", "entry", "to", owner, note @ ..] => {
            javascript::gesture::end(src, graph, member, list, owner, note)
        }
        ["bind", state, "on", element, "to", "the", "first", "pointer", "as", slot, "and", "cancel", "on", "lost", "capture"] => {
            javascript::gesture::bind(src, graph, state, element, slot)
        }
        ["restore", "preview", "fields", "for", member, "on", element, "cancellation", "using", storage, "unless", "edited", note @ ..] => {
            javascript::gesture::restore(src, graph, member, element, storage, note)
        }
        ["add", "regression", name, "in", class, "using", scenario] => {
            regression::add(src, graph, class, name, scenario, files)
        }
        ["revise", "comment", "above", callee, "in", owner, "from", before, "to", after] => {
            call_text::comment(src, graph, owner, callee, before, after)
        }
        ["insert", "item", value, "after", anchor, "in", owner] => {
            insert::item(src, graph, owner, anchor, value)
        }
        ["insert", kind @ ("call" | "term"), value, "after", anchor, "in", owner, options @ ..] => {
            insert::expression(src, graph, owner, kind, anchor, value, options)
        }
        ["track", measure, "of", key, "after", operator, "as", output, "in", class] => {
            counters::track(src, graph, measure, key, operator, output, class)
        }
        ["report", key, "of", "optional", reference, "as", accessor, "after", peer, "in", class] => {
            counters::report(src, graph, key, reference, accessor, peer, class)
        }
        ["close", "handles", "from", acquire, "after", "use"] => {
            lifetime::close(src, graph, acquire)
        }
        ["close", kind @ ("direct" | "standalone"), "handles", "from", acquire, "after", "use"] => {
            lifetime::direct(src, graph, acquire, *kind == "standalone")
        }
        ["defer", "optional", module, "as", name] => {
            optional::defer(src, graph, module, name, None)
        }
        ["defer", "optional", module, "as", name, "with", member] => {
            optional::defer(src, graph, module, name, Some(member))
        }
        ["expand", button, "before", "first", "click", "on", selector, "in", owner] => {
            optional::expand(src, graph, button, selector, owner, None)
        }
        ["expand", button, "before", "first", "click", "on", selector, "in", owner, "verifying", attribute, "from", before, "to", after] => {
            optional::expand(
                src,
                graph,
                button,
                selector,
                owner,
                Some([attribute, before, after]),
            )
        }
        ["fit", "return", "of", owner, "from", examples, "check", checks] => {
            fit::plan(src, graph, owner, examples, checks)
        }
        ["adapt", name, options @ ..] => {
            let (selection, count) = match options {
                [] => (blocks::Selection::File, 1),
                ["to", n, "matches"] => (blocks::Selection::File, match_count(n)?),
                ["where", key, "is", value] => (blocks::Selection::Where(key, value), 1),
                _ => return Err("use Adapt with a match count or a varying identifier".into()),
            };
            let line = graph.example(name)?;
            let words = crate::words(&line)?;
            let items = words.iter().map(String::as_str).collect::<Vec<_>>();
            let ["teach", _, "block", data] = items.as_slice() else {
                return Err("Adapt requires a block demonstration".into());
            };
            blocks::apply(src, graph, name, selection, count, data)
        }
        ["apply", lesson, "in", owner] => examples::apply(src, graph, lesson, owner, 1),
        ["apply", lesson, "in", owner, "to", count, "matches"] => {
            examples::apply(src, graph, lesson, owner, match_count(count)?)
        }
        ["include", item, "after", previous, "in", call, "for", owner] => {
            lists::mention(src, graph, owner, call, previous, item)
        }
        ["limit", package, "to", platform] => requirements::limit(src, graph, package, platform),
        ["watch", "supplied", "files", "on", events @ ..] => {
            let triggers = conjunction(events)?;
            let mut edits = vec![];
            for path in graph.supplied_paths(false)? {
                edits.extend(lists::watch(src, graph, &path, &triggers)?);
            }
            Ok(edits)
        }
        ["watch", path, "on", events @ ..] => lists::watch(src, graph, path, &conjunction(events)?),
        ["watch", "patterns", args @ ..] => lists::watch_patterns(src, graph, args),
        ["run", paths @ .., "alongside", peer, "in", "CI"] => {
            run_tests(src, graph, paths, peer, None)
        }
        ["run", paths @ .., "alongside", peer, "in", "CI", "requiring", "executable", variable] => {
            run_tests(src, graph, paths, peer, Some(variable))
        }
        ["require", "one", key, "per", expected, "in", function, "for", collections @ ..] => {
            python::cardinality(
                src,
                graph,
                function,
                key,
                expected,
                &conjunction(collections)?,
            )
        }
        ["require", "explicit", "true", "for", key, "in", functions @ ..] => {
            python::success(src, graph, key, &conjunction(functions)?)
        }
        ["let", general, "handle", specific, "in", functions @ ..] => python::delegate(
            src,
            graph,
            general,
            specific,
            None,
            &conjunction(functions)?,
        ),
        ["let", general, "handle", specific, "after", exception, "in", functions @ ..] => {
            python::delegate(
                src,
                graph,
                general,
                specific,
                Some(exception),
                &conjunction(functions)?,
            )
        }
        ["repair", "HTTP", code, "in", caller, "from", data] => {
            javascript::repair::plan(src, graph, code, caller, data)
        }
        ["on", "HTTP", code, "in", caller, "announce", message, "with", "class", class, "as", name, "beside", element, "using", flag] => {
            javascript::Reaction {
                code,
                caller,
                message,
                class,
                name,
                element,
                flag,
            }
            .plan(src, graph)
        }
        ["forward", "flag", flag, "from", sender, "to", callback, "on", "HTTP", code, "in", owner] =>
        {
            let (actual, edits) =
                javascript::forward(src, graph, flag, sender, callback, code, owner)?;
            if actual != *callback {
                return Err(format!(
                    "the receiving callback is {actual}, expected {callback}"
                ));
            }
            Ok(edits)
        }
        ["announce", message, "with", "class", class, "as", name, "beside", element, "when", flag, "in", callback] => {
            javascript::Notice {
                message,
                class,
                name,
                element,
                flag,
                callback,
            }
            .plan(src, graph)
        }
        ["expose", value, "as", name, "after", previous, "in", owner] => {
            fields::expose(src, graph, value, name, previous, owner)
        }
        ["extend", command, "with", flag, "for", help, "reporting", fields @ ..] => {
            report::extend(src, graph, command, flag, help, fields)
        }
        ["import", "extracted", name, "from", module, "after", peer] => {
            refactor::import(src, graph, name, module, peer)
        }
        ["extract", "check", callee, "tagged", message, "as", helper, "in", owner] => {
            refactor::lift(src, graph, callee, message, helper, owner)
        }
        ["extract", "tail", "at", first, "as", worker, options @ .., "in", owner] => {
            tail::extract(src, graph, owner, first, worker, options)
        }
        ["add", "transition", name, "in", class, "using", spec] => {
            transition::add(src, graph, class, name, spec)
        }
        ["split", original, "as", variant, "via", worker, "switching", flag] => {
            refactor::split(src, graph, original, variant, worker, flag)
        }
        ["extract", binding, "as", "static", method, "of", argument, "in", function] => {
            methods::extract(src, graph, binding, method, argument, function)
        }
        ["keep", widget, "selection", "visible", "on", "resize", "using", handler, "in", class] => {
            view::reveal(src, graph, widget, handler, class)
        }
        ["share", "grid", "row", "of", primary, "with", variable, "using", frame, "in", class] => {
            view::share(src, graph, primary, variable, frame, class)
        }
        ["show", message, "on", subject, "in", function, options @ ..] => {
            methods::show(src, graph, message, subject, function, options)
        }
        ["derive", target, "from", constructor, "of", arg, "as", binding, "via", value, "and", "retain", evidence, "in", owner] => {
            rust::Reading {
                target,
                constructor,
                arg,
                binding,
                value,
                evidence,
                owner,
            }
            .plan(src, graph)
        }
        _ => {
            Err("unsupported instruction. Specify an operation, named context and operands".into())
        }
    }
}

fn run_tests(
    src: &Source<'_>,
    graph: &mut Evidence,
    paths: &[&str],
    peer: &str,
    executable: Option<&str>,
) -> Result<Vec<Edit>> {
    let supplied;
    let tests = if paths == ["supplied", "tests"] {
        supplied = graph.supplied_paths(true)?;
        supplied.iter().map(String::as_str).collect()
    } else {
        conjunction(paths)?
    };
    lists::alongside(src, graph, &tests, peer, executable)
}

pub(crate) fn conjunction<'a>(args: &[&'a str]) -> Result<Vec<&'a str>> {
    let mut items = vec![];
    if args.len().is_multiple_of(2) {
        return Err("expected a list separated by 'and'".into());
    }
    for (i, arg) in args.iter().enumerate() {
        if i % 2 == 0 {
            if items.contains(arg) {
                return Err(format!("duplicate selector {arg}"));
            }
            items.push(*arg);
        } else if *arg != "and" {
            return Err("separate operands with 'and'".into());
        }
    }
    Ok(items)
}
