use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

fn literal(s: &str) -> Option<&str> {
    let quote = s.chars().next()?;
    if !matches!(quote, '\'' | '"') || s.contains('\\') {
        return None;
    }
    s.strip_prefix(quote)?.strip_suffix(quote)
}

// An event handler may live on a named object or on the element returned by
// a lookup. Text elsewhere on the page never identifies the subject.
pub(super) fn handler(src: &Source<'_>, n: Node<'_>, name: &str) -> bool {
    let Ok(left) = field(n, "left") else {
        return false;
    };
    let Ok(obj) = field(left, "object") else {
        return false;
    };
    if obj.kind() == "identifier" {
        return src.get(obj) == name;
    }
    let Ok(args) = field(obj, "arguments") else {
        return false;
    };
    matches!(children(args).as_slice(),[arg] if literal(src.get(*arg))==Some(name))
}

pub(super) fn mention(
    src: &Source<'_>,
    graph: &mut Evidence,
    owner: &str,
    call: &str,
    previous: &str,
    item: &str,
) -> Result<Vec<Edit>> {
    identifier(call)?;
    if item.contains([',', '"', '\'', '\\', '\n']) || item.trim() != item || previous == item {
        return Err("expected one distinct, unquoted list item".into());
    }
    let scope = graph.one(
        &format!("function or handler {owner}"),
        nodes(src.root(), "function_declaration")
            .filter(|n| src.is(*n, "name", owner))
            .chain(nodes(src.root(), "assignment_expression").filter(|n| handler(src, *n, owner))),
    )?;
    let target = graph.one(
        &format!("call to {call} in {owner}"),
        nodes(scope, "call_expression").filter(|n| src.is(*n, "function", call)),
    )?;
    let args = children(field(target, "arguments")?);
    let [arg] = args.as_slice() else {
        return Err("expected one prompt argument".into());
    };
    let text = literal(src.get(*arg)).ok_or("expected a plain string literal")?;
    let marker = format!("{previous}, ");
    let sites: Vec<_> = text
        .match_indices(&marker)
        .filter(|(offset, _)| *offset == 0 || text[..*offset].ends_with(' '))
        .collect();
    let [(start, _)] = sites.as_slice() else {
        return Err(format!("expected one list entry {previous:?}"));
    };
    let at = start + marker.len();
    let addition = format!("{item}, ");
    if text[at..].starts_with(&addition) {
        return Ok(vec![]);
    }
    if text.contains(item) {
        return Err("the requested item is already mentioned elsewhere".into());
    }
    Ok(vec![Edit::insert(arg.start_byte() + 1 + at, addition)])
}

fn mapping_value<'a>(
    src: &Source<'_>,
    graph: &mut Evidence,
    parent: Node<'a>,
    key: &str,
) -> Result<Node<'a>> {
    let mapping = graph.one(
        &format!("mapping containing {key}"),
        children(parent)
            .into_iter()
            .filter(|n| n.kind() == "block_mapping"),
    )?;
    let pair = graph.one(
        &format!("mapping key {key}"),
        children(mapping).into_iter().filter(|n| {
            n.child_by_field_name("key").is_some_and(|k| {
                let s = src.get(k);
                literal(s).unwrap_or(s) == key
            })
        }),
    )?;
    field(pair, "value")
}

pub(super) fn watch(
    src: &Source<'_>,
    graph: &mut Evidence,
    path: &str,
    events: &[&str],
) -> Result<Vec<Edit>> {
    crate::check_path(path)?;
    update_paths(src, graph, &[path], None, events)
}

/// Patterns are data in a trigger list only. Never expand them into inputs,
/// filenames, or test commands. Accept one star inside a filename, with a
/// fixed directory, prefix and suffix. Refuse negation and recursive scope.
fn check_pattern(pattern: &str) -> Result<()> {
    if pattern.contains('+') {
        return Err("expected literal path components or one filename wildcard".into());
    }
    if let Some((prefix, suffix)) = pattern.split_once('*') {
        if prefix.is_empty() || prefix.ends_with('/') || suffix.is_empty() || suffix.contains('/') {
            return Err("bound the wildcard to part of a filename".into());
        }
        crate::check_path(&format!("{prefix}x{suffix}"))
    } else {
        crate::check_path(pattern)
    }
}

pub(super) fn watch_patterns(
    src: &Source<'_>,
    graph: &mut Evidence,
    args: &[&str],
) -> Result<Vec<Edit>> {
    let split = args
        .iter()
        .position(|w| *w == "after")
        .ok_or("name a preceding path")?;
    let patterns = super::conjunction(&args[..split])?;
    let [anchor, "on", triggers @ ..] = &args[split + 1..] else {
        return Err("expected a preceding path and trigger events".into());
    };
    crate::check_path(anchor)?;
    if anchor.contains('+') || patterns.contains(anchor) || patterns.len() > 64 {
        return Err("supply a literal anchor and at most 64 distinct patterns".into());
    }
    for pattern in &patterns {
        check_pattern(pattern)?;
    }
    let events = super::conjunction(triggers)?;
    update_paths(src, graph, &patterns, Some(anchor), &events)
}

fn update_paths(
    src: &Source<'_>,
    graph: &mut Evidence,
    requested: &[&str],
    after: Option<&str>,
    events: &[&str],
) -> Result<Vec<Edit>> {
    let doc = graph.one("workflow document", nodes(src.root(), "document"))?;
    let root = graph.one(
        "workflow body",
        children(doc)
            .into_iter()
            .filter(|n| n.kind() == "block_node"),
    )?;
    let triggers = mapping_value(src, graph, root, "on")?;
    let mut edits = vec![];
    for event in events {
        identifier(event)?;
        let trigger = mapping_value(src, graph, triggers, event)?;
        if after.is_some()
            && children(trigger)
                .into_iter()
                .filter(|m| m.kind() == "block_mapping")
                .flat_map(children)
                .any(|pair| key(src, pair) == Some("paths-ignore"))
        {
            return Err(format!("conflicting paths-ignore filter on {event}"));
        }
        let paths = mapping_value(src, graph, trigger, "paths")?;
        let seq = graph.one(
            "paths sequence",
            children(paths)
                .into_iter()
                .filter(|n| n.kind() == "block_sequence"),
        )?;
        let items = children(seq)
            .into_iter()
            .filter(|n| n.kind() == "block_sequence_item")
            .collect::<Vec<_>>();
        let first = items.first().ok_or("need a block list of workflow paths")?;
        let mut values = Vec::new();
        for item in &items {
            let row = children(*item);
            let [value] = row.as_slice() else {
                return Err("expected a plain workflow path".into());
            };
            let raw = src.get(*value);
            let entry = literal(raw).unwrap_or(raw);
            if entry.starts_with('!') || raw.contains(['\\', '\n']) {
                return Err("check ordering of negated or escaped workflow paths".into());
            }
            if after.is_some() {
                let scalar = matches!(children(*value).as_slice(),
                    [v] if matches!(v.kind(), "double_quote_scalar" | "single_quote_scalar") ||
                        v.kind() == "plain_scalar" && v.named_child(0).is_some_and(|n| n.kind() == "string_scalar"));
                if !scalar || entry.is_empty() || src.get(*item).contains('\n') {
                    return Err("expected one scalar string per workflow path".into());
                }
            }
            values.push(entry);
        }
        let present = values
            .iter()
            .filter(|entry| requested.contains(entry))
            .count();
        if let Some(anchor) = after {
            let peer = graph.one(
                &format!("path {anchor} on {event}"),
                items
                    .iter()
                    .zip(&values)
                    .filter(|(_, v)| **v == anchor)
                    .map(|(n, _)| *n),
            )?;
            let start = values
                .iter()
                .position(|v| *v == anchor)
                .ok_or("missing anchor")?
                + 1;
            if present == 0 {
                src.line(peer)?;
                let indent = src.indent(peer)?;
                let quote = if src.get(children(peer)[0]).starts_with('"') {
                    '"'
                } else {
                    '\''
                };
                let lines = requested
                    .iter()
                    .map(|p| format!("\n{indent}- {quote}{p}{quote}"))
                    .collect::<String>();
                edits.push(Edit::insert(peer.end_byte(), lines));
            } else if present != requested.len() || !values[start..].starts_with(requested) {
                return Err(format!(
                    "incomplete, duplicated or misplaced trigger group on {event}"
                ));
            }
            graph.observe(
                "CodeWorkflowPatternGroup",
                &[
                    ("event", event),
                    ("after", anchor),
                    ("patterns", &requested.len().to_string()),
                    ("state", if present == 0 { "absent" } else { "present" }),
                ],
            )?;
        } else {
            let path = requested[0];
            match present {
                0 => edits.push(Edit::insert(
                    first.start_byte(),
                    format!("- '{path}'\n{}", src.indent(*first)?),
                )),
                1 => {}
                _ => return Err(format!("{event} already has duplicate entries")),
            }
        }
    }
    Ok(edits)
}

/// A test argument must remain a single literal word when appended to a
/// command. Restrict it to ordinary, repository-relative pytest modules.
fn test_path(path: &str) -> Result<()> {
    crate::check_path(path)?;
    let name = path.rsplit('/').next().unwrap_or_default();
    if path.starts_with('-')
        || !name.ends_with(".py")
        || !(name.starts_with("test_") || name.ends_with("_test.py"))
    {
        return Err(format!("expected a pytest module path, got {path}"));
    }
    Ok(())
}

fn key<'a>(src: &Source<'a>, pair: Node<'_>) -> Option<&'a str> {
    let raw = src.get(pair.child_by_field_name("key")?);
    Some(literal(raw).unwrap_or(raw))
}

/// Match only the document's own name. An unrelated job or step can have
/// the same name, and a second declaration must count even when its
/// triggers would prevent a successful edit.
pub(super) fn workflow_named(src: &Source<'_>, title: &str) -> Result<bool> {
    let mut documents = nodes(src.root(), "document");
    let Some(document) = documents.next() else {
        return Ok(false);
    };
    if documents.next().is_some() {
        return Err("narrow the search to single-document workflow files".into());
    }
    let mut names = children(document)
        .into_iter()
        .filter(|n| matches!(n.kind(), "block_node" | "flow_node"))
        .flat_map(children)
        .filter(|n| matches!(n.kind(), "block_mapping" | "flow_mapping"))
        .flat_map(children)
        .filter(|&pair| key(src, pair) == Some("name"));
    let Some(pair) = names.next() else {
        return Ok(false);
    };
    if names.next().is_some() {
        return Err("duplicate top-level workflow name".into());
    }
    let value = field(pair, "value")?;
    let raw = src.get(value);
    if value.kind() != "flow_node"
        || raw.contains(['\n', '\r', '\\'])
        || raw.starts_with(['*', '&', '!', '[', '{'])
        || raw.contains("''")
    {
        return Err("expected a literal workflow name".into());
    }
    Ok(literal(raw).unwrap_or(raw) == title)
}

fn step_script<'a>(src: &Source<'_>, pair: Node<'a>) -> Option<Node<'a>> {
    if key(src, pair) != Some("run") {
        return None;
    }
    let steps = enclosing(pair, "block_mapping_pair")?;
    let job = enclosing(steps, "block_mapping_pair")?;
    let jobs = enclosing(job, "block_mapping_pair")?;
    if key(src, steps) != Some("steps")
        || key(src, jobs) != Some("jobs")
        || enclosing(jobs, "block_mapping_pair").is_some()
        || enclosing(pair, "block_sequence_item").is_none()
    {
        return None;
    }
    pair.child_by_field_name("value")
}

pub(super) fn test_steps<'a>(src: &'a Source<'_>, peer: &'a str) -> impl Iterator<Item = Node<'a>> {
    nodes(src.root(), "block_mapping_pair")
        .filter_map(|n| step_script(src, n))
        .filter(move |script| src.get(*script).split_whitespace().any(|word| word == peer))
}

/// Follow a sibling test from the workflow's literal path lists to its
/// existing invocation. Never accept a command, flag or script as input.
pub(super) fn alongside(
    src: &Source<'_>,
    graph: &mut Evidence,
    paths: &[&str],
    peer: &str,
    executable: Option<&str>,
) -> Result<Vec<Edit>> {
    test_path(peer)?;
    let events = ["push", "pull_request"];
    if !watch(src, graph, peer, &events)?.is_empty() {
        return Err("the example test must already trigger push and pull_request".into());
    }
    let step = graph.one("step running the example test", test_steps(src, peer))?;
    let settings = step
        .parent()
        .and_then(|n| n.parent())
        .ok_or("expected a job step")?;
    for pair in children(settings) {
        match key(src, pair) {
            Some("shell") if !matches!(src.get(field(pair, "value")?), "sh" | "bash") => {
                return Err("expected a shell step".into());
            }
            Some("working-directory" | "if" | "continue-on-error") => {
                return Err("confirm the step's directory and conditional behavior".into());
            }
            _ => {}
        }
    }
    let block = graph.one(
        "literal run block",
        children(step)
            .into_iter()
            .filter(|v| v.kind() == "block_scalar"),
    )?;
    let script = src.get(block);
    let (header, body) = script.split_once('\n').ok_or("need a literal script")?;
    if !matches!(header.trim(), "|" | "|-" | "|+") {
        return Err("folded scripts may join commands".into());
    }
    let mut parser = tree_sitter::Parser::new();
    parser
        .set_language(&tree_sitter_bash::LANGUAGE.into())
        .map_err(|e| e.to_string())?;
    let tree = parser
        .parse(body, None)
        .ok_or("cannot parse the run step")?;
    if tree.root_node().has_error() {
        return Err("cannot read the shell syntax of this step".into());
    }
    let command = graph.one(
        "standalone pytest command",
        nodes(tree.root_node(), "command").filter(|c| {
            c.parent() == Some(tree.root_node())
                && body[c.byte_range()]
                    .split_whitespace()
                    .any(|word| word == peer)
        }),
    )?;
    let text = &body[command.byte_range()];
    let tokens = text.split_whitespace().collect::<Vec<_>>();
    let ["python" | "python3", "-m", "pytest", "-q", existing @ ..] = tokens.as_slice() else {
        return Err("expected python -m pytest -q followed by test paths".into());
    };
    for path in existing {
        test_path(path)?;
    }
    if existing.iter().filter(|s| **s == peer).count() != 1 || paths.contains(&peer) {
        return Err("need one existing test and distinct additions".into());
    }
    let mut edits = vec![];
    if let Some(variable) = executable {
        identifier(variable)?;
        if !variable
            .chars()
            .all(|c| c.is_ascii_uppercase() || c == '_' || c.is_ascii_digit())
        {
            return Err("expected an uppercase executable variable".into());
        }
        let export = format!("export {variable}=");
        let assignment = graph.one(
            "executable export",
            nodes(tree.root_node(), "declaration_command").filter(|n| {
                n.parent() == Some(tree.root_node()) && body[n.byte_range()].starts_with(&export)
            }),
        )?;
        if assignment.end_byte() >= command.start_byte() {
            return Err("the executable must be supplied before the tests".into());
        }
        let check = format!("test -x \"${variable}\"");
        let prefix = &body[..command.start_byte()];
        let indent = prefix.rsplit('\n').next().unwrap_or_default();
        if !indent.trim().is_empty() {
            return Err("expected a standalone test line".into());
        }
        if !command
            .prev_named_sibling()
            .is_some_and(|n| n.kind() == "command" && body[n.byte_range()] == check)
        {
            if body.contains(&check) {
                return Err("check the existing executable test".into());
            }
            let start = block.start_byte() + header.len() + 1 + command.start_byte();
            edits.push(Edit::insert(start, format!("{check}\n{indent}")));
        }
    }
    let mut added = Vec::new();
    for path in paths {
        test_path(path)?;
        edits.extend(watch(src, graph, path, &events)?);
        let count = nodes(src.root(), "block_mapping_pair")
            .filter_map(|n| step_script(src, n))
            .flat_map(|node| src.get(node).split_whitespace())
            .filter(|word| word == path)
            .count();
        match (count, existing.contains(path)) {
            (0, false) => added.push(*path),
            (1, true) => {}
            _ => return Err(format!("check existing test invocations for {path}")),
        }
    }
    if !added.is_empty() {
        let at = block.start_byte() + header.len() + 1 + command.end_byte();
        edits.push(Edit::insert(at, format!(" {}", added.join(" "))));
    }
    Ok(edits)
}
