//! Select a single static HTML id. Change only the requested plain text or
//! add a nearby description. Do not rewrite markup, templates or scripts.
use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

fn valid_id(id: &str) -> Result<()> {
    if !(1..=128).contains(&id.len())
        || !id
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"_-.:".contains(&c))
    {
        return Err("expected a static HTML id".into());
    }
    Ok(())
}

fn escaped(text: &str) -> Result<String> {
    if text.trim() != text
        || text.is_empty()
        || text.len() > 2048
        || text.chars().any(char::is_control)
    {
        return Err("supply one line of plain text".into());
    }
    Ok(text
        .replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;"))
}

fn attribute<'s>(src: &Source<'s>, tag: Node<'_>, name: &str) -> Result<Option<&'s str>> {
    let mut attrs = children(tag).into_iter().filter(|n| {
        n.kind() == "attribute"
            && n.named_child(0)
                .is_some_and(|key| src.get(key).eq_ignore_ascii_case(name))
    });
    let Some(attr) = attrs.next() else {
        return Ok(None);
    };
    if attrs.next().is_some() {
        return Err(format!("duplicate HTML attribute {name}"));
    }
    let Some(value) = attr.named_child(1) else {
        return Err(format!("empty HTML attribute {name}"));
    };
    let raw = src.get(value);
    let text = if value.kind() == "quoted_attribute_value" {
        &raw[1..raw.len() - 1]
    } else {
        raw
    };
    if text.contains('&') && name == "id" {
        return Err("ambiguous entity in an HTML id".into());
    }
    Ok(Some(text))
}

fn matches<'a>(src: &'a Source<'_>, id: &str) -> Result<Vec<Node<'a>>> {
    valid_id(id)?;
    let mut found = vec![];
    for tag in nodes(src.root(), "start_tag").chain(nodes(src.root(), "self_closing_tag")) {
        if attribute(src, tag, "id")? == Some(id) {
            found.push(tag);
        }
    }
    Ok(found)
}

pub(super) fn contains(src: &Source<'_>, id: &str) -> Result<bool> {
    Ok(!matches(src, id)?.is_empty())
}

fn tag_name<'s>(src: &Source<'s>, tag: Node<'_>) -> Result<&'s str> {
    Ok(src.get(
        tag.named_child(0)
            .filter(|n| n.kind() == "tag_name")
            .ok_or("expected HTML tag")?,
    ))
}

fn content<'a>(src: &Source<'_>, tag: Node<'a>) -> Result<std::ops::Range<usize>> {
    let parent = tag
        .parent()
        .filter(|p| p.kind() == "element")
        .ok_or("expected a text element")?;
    let name = tag_name(src, tag)?;
    if !matches!(
        name,
        "p" | "span"
            | "small"
            | "label"
            | "button"
            | "strong"
            | "div"
            | "h1"
            | "h2"
            | "h3"
            | "h4"
            | "h5"
            | "h6"
    ) {
        return Err("expected a plain label, heading or paragraph".into());
    }
    for ancestor in
        std::iter::successors(parent.parent(), |p| p.parent()).filter(|p| p.kind() == "element")
    {
        if ancestor.named_child(0).is_some_and(|t| {
            tag_name(src, t).is_ok_and(|tag| {
                ["template", "svg", "math", "noscript", "textarea"]
                    .iter()
                    .any(|s| tag.eq_ignore_ascii_case(s))
            })
        }) {
            return Err("expected a static element in the document".into());
        }
    }
    let parts = children(parent);
    let [start, middle @ .., end] = parts.as_slice() else {
        return Err("missing closing tag".into());
    };
    if *start != tag
        || end.kind() != "end_tag"
        || tag_name(src, *end)? != name
        || middle
            .iter()
            .any(|p| !matches!(p.kind(), "text" | "entity"))
    {
        return Err("preserve nested elements, comments and implicit closing tags".into());
    }
    Ok(tag.end_byte()..end.start_byte())
}

fn replace(src: &Source<'_>, tag: Node<'_>, old: &str, new: &str) -> Result<Vec<Edit>> {
    let range = content(src, tag)?;
    let value = escaped(new)?;
    let original = escaped(old)?;
    if old == new {
        return Err("specify distinct old and new labels".into());
    }
    let prior = &src.text[range.clone()];
    if prior == value {
        return Ok(vec![]);
    }
    if prior != original && prior != old {
        return Err("the original label differs from the request".into());
    }
    Ok(vec![Edit { range, value }])
}

pub(super) fn text(
    src: &Source<'_>,
    g: &mut Evidence,
    id: &str,
    old: &str,
    new: &str,
) -> Result<Vec<Edit>> {
    let tag = g.one(&format!("element #{id}"), matches(src, id)?)?;
    replace(src, tag, old, new)
}

pub(super) fn label(
    src: &Source<'_>,
    g: &mut Evidence,
    id: &str,
    old: &str,
    new: &str,
    description: (&str, &str),
) -> Result<Vec<Edit>> {
    let (help, message) = description;
    let body = escaped(message)?;
    if id == help {
        return Err("a button cannot describe itself".into());
    }
    let tag = g.one(&format!("button #{id}"), matches(src, id)?)?;
    if tag_name(src, tag)? != "button"
        || attribute(src, tag, "aria-label")?.is_some()
        || attribute(src, tag, "aria-labelledby")?.is_some()
    {
        return Err("expected a button named by its own text".into());
    }
    let mut edits = replace(src, tag, old, new)?;
    let previous = attribute(src, tag, "aria-describedby")?;
    let existing = matches(src, help)?;
    if !existing.is_empty() {
        let other = g.one(&format!("description #{help}"), existing)?;
        if tag_name(src, other)? != "small"
            || src.text[content(src, other)?] != body
            || tag.parent().and_then(|p| p.prev_named_sibling()) != other.parent()
        {
            return Err("description id is already in use".into());
        }
    } else {
        let indent = src.indent(tag)?;
        edits.push(Edit::insert(
            tag.start_byte(),
            format!("<small id=\"{help}\">{body}</small>\n{indent}"),
        ));
    }
    match previous {
        None => edits.push(Edit::insert(
            tag.end_byte() - 1,
            format!(" aria-describedby=\"{help}\""),
        )),
        Some(used) if used == help => (),
        _ => return Err("the button has another description".into()),
    }
    g.observe(
        "CodeAccessibleDescription",
        &[("button", id), ("description", help)],
    )?;
    Ok(edits)
}
