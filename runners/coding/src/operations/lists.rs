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
        let mut present = 0;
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
            present += usize::from(entry == path);
        }
        match present {
            0 => edits.push(Edit::insert(
                first.start_byte(),
                format!("- '{path}'\n{}", src.indent(*first)?),
            )),
            1 => {}
            _ => return Err(format!("{event} already has duplicate entries")),
        }
    }
    Ok(edits)
}
