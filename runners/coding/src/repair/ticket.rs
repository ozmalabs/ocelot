//! Ticket-only changes are previews. They need a concrete requested effect
//! and one live binding in the supplied corpus. Never execute ticket text.
mod parts;
use super::{
    contracts, release, suggestions, Action, Binding, Change, Context, Evidence, NodeID, Result,
    Revision,
};
use crate::source::{enclosing, identifier, Source};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

/// A named function at the start of a title can distinguish repeated
/// lines. Incidental calls later in the report cannot select an owner.
pub(super) fn subject(ticket: &str) -> Option<(Option<&str>, &str)> {
    let heading = ticket.trim_start().lines().next()?.trim_start_matches('`');
    let (first, rest) = heading
        .strip_prefix("In ")
        .or_else(|| heading.strip_prefix("Fix "))
        .unwrap_or(heading)
        .trim_start_matches('`')
        .split_once("()")?;
    if rest.trim_matches(['`', ' ', '.']).is_empty()
        && !heading.starts_with("In ")
        && !heading.starts_with("Fix ")
    {
        return None;
    }
    let (class, function) = match first.rsplit_once('.') {
        Some((owner, name)) => (Some(identifier(owner).ok()?), name),
        None => (None, first),
    };
    Some((class, identifier(function).ok()?))
}

pub(super) fn within(src: &Source<'_>, n: Node<'_>, (owner, name): (Option<&str>, &str)) -> bool {
    enclosing(n, "function_definition").is_some_and(|f| {
        src.is(f, "name", name)
            && owner.is_none_or(|class| {
                enclosing(f, "class_definition").is_some_and(|c| src.is(c, "name", class))
            })
    })
}

/// A title can describe a caller even when the bug is in the callee.
/// Only an imperative scope is binding across every operation. A detail
/// appended to a saved request may also supply that scope.
pub(super) fn directive(ticket: &str) -> Result<Option<(Option<&str>, &str)>> {
    let mut scopes = ticket
        .lines()
        .map(str::trim_start)
        .filter(|line| line.starts_with("In ") || line.starts_with("Fix "))
        .filter_map(subject)
        .collect::<BTreeSet<_>>();
    if scopes.len() > 1 {
        return Err("specify one function for this repair".into());
    }
    Ok(scopes.pop_first())
}

fn restrict_owner(ctx: &Context<'_>, changes: &mut Vec<Change>) -> Result<()> {
    let Some(scope) = directive(ctx.ticket)? else {
        return Ok(());
    };
    let paths = changes
        .iter()
        .map(|c| c.path.as_str())
        .collect::<BTreeSet<_>>();
    let mut keep = vec![false; changes.len()];
    // Keep at most one syntax tree alive and preserve the ranked order.
    for path in paths {
        let src = Source::snapshot(path, ctx.files[path])?;
        for (i, change) in changes.iter().enumerate().filter(|(_, c)| c.path == path) {
            keep[i] = !related_methods(change)
                && src
                    .root()
                    .descendant_for_byte_range(change.start, change.start + 1)
                    .is_some_and(|n| within(&src, n, scope));
        }
    }
    let mut flags = keep.into_iter();
    changes.retain(|_| flags.next() == Some(true));
    if changes.is_empty() {
        return Err("no supported edit in the requested function".into());
    }
    Ok(())
}

fn related_methods(change: &Change) -> bool {
    matches!(change.binding.as_deref(), Some(Binding::Invariant { related_methods, .. }) if !related_methods.is_empty())
}

#[derive(Debug, Eq, PartialEq, Ord, PartialOrd)]
struct Pair<'a> {
    old: &'a str,
    new: &'a str,
    whole_line: bool,
}

fn wording(line: &str) -> Option<Pair<'_>> {
    let delimiter = if line.contains("``") { "``" } else { "`" };
    let pieces = line.split(delimiter).collect::<Vec<_>>();
    let [intro, a, between, b, rest] = pieces.as_slice() else {
        return None;
    };
    let intro = intro.trim().to_ascii_lowercase();
    let between = between.trim().to_ascii_lowercase();
    if !rest.trim_matches([' ', '.', ':', '!']).is_empty()
        || intro.split_whitespace().any(|w| {
            matches!(
                w,
                "not" | "never" | "don't" | "avoid" | "shouldn't" | "without"
            )
        })
    {
        return None;
    }
    let verb = intro.split_whitespace().next_back().unwrap_or_default();
    let (old, new) = match (verb, between.as_str()) {
        ("replace" | "replacing", "with" | "by")
        | ("change" | "changing" | "from", "to")
        | (_, "should be" | "should become" | "needs to be" | "should read" | "->" | "→") => {
            (*a, *b)
        }
        ("use" | "using" | "return", "instead of" | "rather than") => (*b, *a),
        _ => return None,
    };
    Some(Pair {
        old,
        new,
        whole_line: false,
    })
}

fn pairs(ticket: &str) -> Result<BTreeSet<Pair<'_>>> {
    let mut found = BTreeSet::new();
    // Some authoring systems put each code span on its own line. Keep
    // order and require an explicit directional separator between them.
    let spans = ticket
        .lines()
        .map(|line| line.trim().trim_matches('`'))
        .filter(|line| {
            !line.is_empty() && !matches!(*line, "{{{" | "}}}" | "{{{#!python" | "python")
        })
        .collect::<Vec<_>>();
    for window in spans.windows(3) {
        let [old, separator, new] = window else {
            continue;
        };
        let direction = separator.trim_end_matches(':').to_ascii_lowercase();
        let direction = ["which ", "this ", "it "]
            .into_iter()
            .find_map(|prefix| direction.strip_prefix(prefix))
            .unwrap_or(&direction);
        if matches!(
            direction,
            "should be"
                | "should read"
                | "should instead read"
                | "should instead be"
                | "should become"
                | "should be replaced by"
                | "should be changed to"
                | "->"
                | "→"
        ) && old.contains(['(', '[', '=', '.', ' '])
            && new.contains(['(', '[', '=', '.', ' '])
        {
            found.insert(Pair {
                old,
                new,
                whole_line: true,
            });
        }
    }
    let mut minus: Option<&str> = None;
    let mut unmatched = false;
    let mut hunks = 0;
    for raw in ticket.lines() {
        let line = raw.trim();
        if line.starts_with("--- ") || line.starts_with("+++ ") {
            continue;
        }
        if line.starts_with("@@ ") {
            hunks += 1;
        }
        if let Some(old) = line.strip_prefix('-') {
            unmatched |= minus.replace(old).is_some();
        } else if let Some(new) = line.strip_prefix('+') {
            let Some(old) = minus.take() else {
                return Err("unpaired addition in requested diff".into());
            };
            if old.len() - old.trim_start().len() != new.len() - new.trim_start().len() {
                return Err("a one-line repair must preserve indentation".into());
            }
            found.insert(Pair {
                old: old.trim(),
                new: new.trim(),
                whole_line: true,
            });
        } else {
            unmatched |= minus.take().is_some();
            if let Some(pair) = wording(line) {
                found.insert(pair);
            }
        }
    }
    if hunks > 1
        || found.len() > 1
        || (hunks != 0 || found.iter().any(|p| p.whole_line))
            && (unmatched || minus.is_some() || !found.iter().any(|p| p.whole_line))
    {
        return Err("a repair needs one complete, consistent change".into());
    }
    // A possible workaround in a bug report is not a request to obey
    // that patch. In particular do not change exception handling to make
    // a failure disappear. Require independent evidence of a fix.
    if found.iter().any(|p| p.whole_line)
        && !ticket.contains("--- a/")
        && ticket.lines().any(|s| {
            let s = s.to_ascii_lowercase();
            [
                "possible workaround",
                "possible solution",
                "might be a solution",
                "proposed workaround",
                "one option would be",
                "maybe this would",
            ]
            .iter()
            .any(|cue| s.contains(cue))
        })
    {
        found.clear();
    }
    Ok(found)
}

/// Squashed change descriptions often include a history of updates to
/// separately supplied tests. Interpret a bare history entry only if the
/// actual failing test exercised the unique corresponding module. Never
/// grant permission to touch the tests or broaden the repair scope.
pub(super) fn referenced_tests(
    ctx: &Context<'_>,
    reading: &super::Reading,
    graph: &mut Evidence,
) -> Result<BTreeMap<String, String>> {
    let mut result = BTreeMap::new();
    let mut lines = ctx.ticket.lines();
    if !lines.next().is_some_and(|title| {
        title
            .trim_end()
            .strip_suffix(')')
            .and_then(|t| t.rsplit_once(" (#"))
            .is_some_and(|(text, n)| {
                !text.is_empty() && !n.is_empty() && n.bytes().all(|b| b.is_ascii_digit())
            })
    }) {
        return Ok(result);
    }
    for name in lines.filter_map(|s| s.trim().strip_prefix("* Update ")) {
        let (folder, file) = name.rsplit_once('/').unwrap_or(("", name));
        let Some(module) = file
            .strip_prefix("test_")
            .and_then(|s| s.strip_suffix(".py"))
        else {
            continue;
        };
        if identifier(module).is_err()
            || crate::check_path(name).is_err()
            || ctx.files.contains_key(name)
            || !matches!(folder, "" | "tests") && !folder.ends_with("/tests")
        {
            continue;
        }
        let prefix = folder.strip_suffix("tests").unwrap_or("");
        let path = format!("{prefix}{module}.py");
        let suffix = format!("/{path}");
        let mut paths = ctx
            .files
            .keys()
            .copied()
            .filter(|p| *p == path || p.ends_with(&suffix));
        let Some(target) = paths.next() else { continue };
        if paths.next().is_some()
            || !ctx.editable(target)
            || !reading.traces.iter().any(|t| {
                t.path == target
                    && !t.lines.is_empty()
                    && reading.failed.contains(&t.check)
                    && t.check
                        .split_once("::")
                        .is_some_and(|(test, _)| test == file)
            })
        {
            continue;
        }
        if result.insert(name.to_owned(), target.to_owned()).is_none() {
            graph.record(
                "references_test",
                "CodeTestReference",
                &[("test", name), ("path", target)],
            )?;
        }
    }
    Ok(result)
}

pub(super) fn paths<'a>(ctx: &'a Context<'_>) -> Result<Vec<&'a str>> {
    let mut named = BTreeSet::new();
    let mut headers = BTreeSet::new();
    for line in ctx.ticket.lines().map(str::trim) {
        if let Some(target) = line
            .strip_prefix("* Update ")
            .and_then(|n| ctx.referenced_tests.get(n))
        {
            named.insert(target.as_str());
            continue;
        }
        if let Some(file) = line
            .strip_prefix("--- a/")
            .or_else(|| line.strip_prefix("+++ b/"))
        {
            headers.insert(file);
        } else if !line.starts_with("diff --git ") {
            // A filename in the background narrative, a traceback or a
            // link is not an instruction to change that file. A scope
            // directive takes precedence even if the file is absent.
            let mut words = line
                .split(|c: char| !c.is_ascii_alphanumeric() && !"_./-".contains(c))
                .filter(|w| !w.is_empty());
            let mut prefix = String::new();
            for (index, word) in words.by_ref().enumerate() {
                let name = word.trim_end_matches('.');
                let directive = index == 0
                    || matches!(
                        prefix.as_str(),
                        "in" | "update" | "edit" | "change" | "fix" | "modify" | "file" | "path"
                    );
                if directive && name.ends_with(".py") && !name.starts_with('/') {
                    named.insert(name.strip_prefix("./").unwrap_or(name));
                }
                prefix = word.to_ascii_lowercase();
            }
        }
    }
    // For unified diffs the header names the file exactly. A basename in
    // prose may be used only when unique. Tracebacks may name outside code.
    if !headers.is_empty() {
        if headers.len() != 1
            || headers
                .iter()
                .any(|p| !ctx.files.contains_key(p) || !ctx.editable(p))
        {
            return Err("the diff must identify one available source".into());
        }
        return Ok(headers.into_iter().collect());
    }
    let mut matches = BTreeSet::new();
    for name in named {
        if let Some((&path, _)) = ctx.files.get_key_value(name) {
            if !ctx.editable(path) {
                return Err("named source is outside the editable set".into());
            }
            matches.insert(path);
        } else {
            let suffix = format!("/{name}");
            let mut choices = ctx.files.keys().copied().filter(|p| p.ends_with(&suffix));
            let choice = choices
                .next()
                .ok_or("the ticket names an unavailable source")?;
            if choices.next().is_some() || !ctx.editable(choice) {
                return Err("provide one complete path to an editable source".into());
            }
            matches.insert(choice);
        }
    }
    if matches.len() > 1 {
        return Err("the ticket does not identify a single available source".into());
    }
    if matches.is_empty() {
        return Ok(ctx
            .files
            .keys()
            .copied()
            .filter(|p| ctx.editable(p))
            .collect());
    }
    Ok(matches.into_iter().collect())
}

fn matches(ctx: &Context<'_>, pair: &Pair<'_>, paths: &[&str]) -> Result<Vec<Change>> {
    if pair.new.is_empty()
        || pair.old.is_empty()
        || pair.old == pair.new
        || pair.old.len().max(pair.new.len()) > 1024
        || pair.old.trim() != pair.old
        || pair.new.trim() != pair.new
        || pair.new.contains([';', '#', '\\'])
    {
        return Err("supply a single nonempty expression replacement".into());
    }
    let mut candidates = Vec::new();
    let mut remaining = 64usize;
    for &path in paths {
        let text = ctx.files[path];
        if !text.contains(pair.old) {
            continue;
        }
        let mut offset = 0;
        for (row, raw) in text.split_inclusive('\n').enumerate() {
            if !pair.whole_line || raw.trim() == pair.old {
                for (col, _) in raw.match_indices(pair.old) {
                    let start = offset + col;
                    let end = start + pair.old.len();
                    let ident = |c: char| c.is_alphanumeric() || c == '_';
                    if text[..start].ends_with(ident) && pair.old.starts_with(ident)
                        || text[end..].starts_with(ident) && pair.old.ends_with(ident)
                    {
                        continue;
                    }
                    remaining = remaining.checked_sub(1).ok_or("too many candidate sites")?;
                    let edit = Change {
                        binding: None,
                        path: path.to_owned(),
                        line: row + 1,
                        start,
                        end,
                        replacement: pair.new.to_owned(),
                        operation: "ticket_replacement",
                        priority: 0,
                    };
                    if ctx.materialize(&edit).is_ok() {
                        candidates.push(edit);
                    }
                }
            }
            offset += raw.len();
        }
    }
    if let Some(scope) = subject(ctx.ticket) {
        let mut selected = Vec::new();
        for edit in candidates {
            let src = Source::snapshot(&edit.path, ctx.files[edit.path.as_str()])?;
            if src
                .root()
                .descendant_for_byte_range(edit.start, edit.start + 1)
                .is_some_and(|n| within(&src, n, scope))
            {
                selected.push(edit);
            }
        }
        return Ok(selected);
    }
    Ok(candidates)
}

pub(super) fn preview(
    ctx: &Context<'_>,
    graph: &mut Evidence,
    goal: NodeID,
) -> Result<(String, Revision)> {
    let pairs = pairs(ctx.ticket)?;
    let paths = paths(ctx)?;
    let examples = contracts::Examples::bind(ctx, graph, &paths)?;
    let mut changes = if let Some(pair) = pairs.first() {
        matches(ctx, pair, &paths)?
    } else if let Some(contract) = &examples {
        vec![contract.fit(ctx, graph)?]
    } else if let Some(change) = super::patterns::requested(ctx, None)? {
        vec![change]
    } else if let Some(change) = super::api::requested(ctx, &paths)? {
        vec![change]
    } else if let Some(change) = super::semantics::requested(ctx, &paths)? {
        vec![change]
    } else if let Some(change) = super::member::bind(ctx, &paths)? {
        vec![change]
    } else {
        let inferred = super::signals::direct(ctx, &paths)?;
        if inferred.is_empty() {
            suggestions::bind(ctx, &paths)?
        } else {
            inferred
        }
    };
    restrict_owner(ctx, &mut changes)?;
    parts::constrain(ctx, &paths, &mut changes, graph)?;
    if let Some(contract) = examples {
        contract.constrain(ctx, &mut changes)?;
    }
    if changes.is_empty() {
        return Err(
            "provide a single live Python edit, distinguishing integer examples, or a trusted failing test".into(),
        );
    }
    graph.repair_candidates(goal, &changes, None, None)?;
    let Action::Release(id, index) = graph.next_repair(goal)? else {
        return Err("the repair still needs an observation".into());
    };
    release(ctx, graph, id, &changes[index])
}

/// A test may distinguish sites, but passing it does not grant permission
/// to substitute a different effect. Compare bytes against independently
/// generated syntax edits, never execute an expression from a ticket.
pub(super) fn constrain(
    ctx: &Context<'_>,
    changes: &mut Vec<Change>,
    graph: &mut Evidence,
) -> Result<()> {
    let requested = pairs(ctx.ticket)?;
    let paths = paths(ctx)?;
    let examples = contracts::Examples::bind(ctx, graph, &paths)?;
    let scoped = matches!(changes.as_slice(), [change] if matches!(
        change.binding.as_deref(), Some(super::Binding::WholeMatch { .. } | super::Binding::MeasuredRows(_) | super::Binding::Api(_)
            | super::Binding::Summary(_) | super::Binding::Hook(_) | super::Binding::Relation(_) | super::Binding::Assertion(_))
    ));
    let edits = if scoped {
        if !requested.is_empty() || examples.is_some() {
            return Err("a scoped repair needs a single request".into());
        }
        changes.clone()
    } else if let Some(pair) = requested.first() {
        matches(ctx, pair, &paths)?
    } else if let Some(contract) = examples.as_ref().filter(|c| c.can_fit()) {
        // Synthesis only emits checked arithmetic over live parameters.
        // The graph still requires failing execution and two public passes.
        let change = contract.fit(ctx, graph)?;
        changes.clear();
        changes.push(change.clone());
        vec![change]
    } else if let Some(change) = super::semantics::requested(ctx, &paths)? {
        changes.clear();
        changes.push(change.clone());
        vec![change]
    } else if let Some(change) = super::member::bind(ctx, &paths)? {
        // Both operands are independently verified source bindings.
        // repair_candidates still requires a failing trace at this site.
        changes.clear();
        changes.push(change.clone());
        vec![change]
    } else {
        // A reproducer can reach unrelated files. Explicit file scope
        // and directional requests still constrain those alternatives.
        changes.retain(|c| paths.binary_search(&c.path.as_str()).is_ok());
        super::intent::bind(ctx, &paths)?
    };
    restrict_owner(ctx, changes)?;
    parts::constrain(ctx, &paths, changes, graph)?;
    if let Some(contract) = examples {
        contract.constrain(ctx, changes)?;
    }
    if edits.is_empty() && requested.is_empty() {
        // Every named method and option has a checked role in this
        // request. A change confined to the factory cannot implement it,
        // even if replacing the key by the callback passes a public test.
        let complete = |c: &Change| {
            c.operation == "include_operation_options" && related_methods(c)
                || c.operation == "check_collection_interface"
        };
        if changes.iter().any(complete) {
            changes.retain(complete);
        }
        return Ok(());
    }
    let [goal] = edits.as_slice() else {
        return Err("specify one live site for the requested replacement".into());
    };
    let (patch, _) = ctx.materialize(goal)?;
    graph.record(
        "requires_effect",
        "CodeRepairConstraint",
        &[
            ("path", &goal.path),
            ("line", &goal.line.to_string()),
            ("patch_sha256", &crate::sha(&patch)),
        ],
    )?;
    changes.retain(|c| {
        if c.path != goal.path || c.line != goal.line {
            return false;
        }
        // A single expression description cannot authorize edits in
        // other consumers. Compare the actual multi-site diff.
        if related_methods(c)
            || matches!(
                c.binding.as_deref(),
                Some(
                    Binding::Access(_)
                        | Binding::Invariant {
                            import_edit: Some(_),
                            ..
                        }
                )
            )
        {
            return ctx
                .materialize(c)
                .is_ok_and(|(proposed, _)| proposed == patch);
        }
        let text = ctx.files[goal.path.as_str()];
        let start = goal.start.min(c.start);
        let end = goal.end.max(c.end);
        let value = |e: &Change| {
            format!(
                "{}{}{}",
                &text[start..e.start],
                e.replacement,
                &text[e.end..end]
            )
        };
        value(goal) == value(c)
    });
    if changes.is_empty() {
        return Err(
            "the specified replacement is not a supported edit of a failing execution".into(),
        );
    }
    Ok(())
}
