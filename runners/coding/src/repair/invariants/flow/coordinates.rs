//! A table enumerates public labels and maps them back to dense
//! positions. The outer traversal already translates a position before
//! calling the owner. Restore that translation for both endpoints.
use super::*;

pub(super) fn requested(method: &str, ticket: &str) -> bool {
    let Some(subject) = ticket.lines().next() else {
        return false;
    };
    let words: Vec<_> = subject
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .filter(|v| !v.is_empty())
        .collect();
    words.contains(&method)
        && words
            .iter()
            .any(|v| matches!(*v, "labels" | "names" | "keys"))
        && !words.iter().any(|w| {
            matches!(
                w.to_ascii_lowercase().as_str(),
                "not" | "avoid" | "without" | "never" | "stop" | "remove" | "don" | "disable"
            )
        })
}

fn item<'s>(s: &Source<'s>, n: Node<'_>) -> Option<&'s str> {
    (n.kind() == "identifier").then(|| s.get(n))
}

fn loop_for<'n>(s: &Source<'_>, owner: Node<'n>, symbol: &str) -> Option<Node<'n>> {
    let clause = unique(
        children(owner)
            .into_iter()
            .filter(|n| n.kind() == "for_in_clause"),
    )?;
    if !s.is(clause, "left", symbol) {
        return None;
    }
    clause.child_by_field_name("right")
}

fn assigned<'n>(s: &Source<'_>, body: Node<'n>, name: &str, before: Node<'_>) -> Option<Node<'n>> {
    let value = unique(
        nodes(body, "identifier").filter(|&id| s.get(id) == name && python_declaration(id)),
    )?;
    let assign = value.parent()?;
    if assign.kind() != "assignment"
        || assign.parent()?.parent() != Some(body)
        || assign.end_byte() > before.start_byte()
        || assign.child_by_field_name("left") != Some(value)
    {
        return None;
    }
    // The recovered maps must remain read-only between creation and use.
    if nodes(body, "identifier").any(|id| {
        s.get(id) == name
            && assign.end_byte() <= id.start_byte()
            && id.start_byte() < before.start_byte()
            && id.parent().is_none_or(|p| {
                p.kind() != "subscript"
                    || p.parent().is_some_and(|op| {
                        op.child_by_field_name("left") == Some(p)
                            && matches!(op.kind(), "assignment" | "augmented_assignment")
                    })
            })
    }) {
        return None;
    }
    assign.child_by_field_name("right")
}

fn projection<'s>(s: &Source<'s>, read: Node<'_>, index: &str) -> Option<&'s str> {
    if read.kind() != "subscript"
        || read.named_child_count() != 2
        || !s.is(read, "subscript", index)
    {
        return None;
    }
    item(s, read.child_by_field_name("value")?)
}

fn enumeration<'a>(s: &Source<'_>, table: Node<'a>) -> Option<Node<'a>> {
    let [pair, clause] = children(table)[..] else {
        return None;
    };
    let [key, val] = children(pair)[..] else {
        return None;
    };
    let from = clause.child_by_field_name("right")?;
    if table.kind() != "dictionary_comprehension"
        || pair.kind() != "pair"
        || clause.kind() != "for_in_clause"
        || !s.is(from, "function", "enumerate")
        || !edits::builtin_at(s, "enumerate", from)
    {
        return None;
    }
    let vars = children(clause.child_by_field_name("left")?);
    let [i, v] = vars[..] else {
        return None;
    };
    if item(s, i)? != item(s, key)? || item(s, v)? != item(s, val)? || s.get(i) == s.get(v) {
        return None;
    }
    one_arg(from)
}

fn inversion(s: &Source<'_>, reverse: Node<'_>, labels: &str, indices: &str) -> Option<()> {
    let [pair, clause] = children(reverse)[..] else {
        return None;
    };
    let [read, id] = children(pair)[..] else {
        return None;
    };
    let var = item(s, id)?;
    (reverse.kind() == "dictionary_comprehension"
        && pair.kind() == "pair"
        && clause.kind() == "for_in_clause"
        && s.is(clause, "left", var)
        && s.is(clause, "right", indices)
        && projection(s, read, var)? == labels)
        .then_some(())
}

pub(super) fn derive(s: &Source<'_>, call: Node<'_>) -> Option<Rewrite> {
    let method = call.child_by_field_name("function")?;
    if method.kind() != "attribute" {
        return None;
    }
    let receiver = item(s, method.child_by_field_name("object")?)?;
    let name = s.get(method.child_by_field_name("attribute")?);
    let [a, b] = children(call.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    let (x, y) = (item(s, a)?, item(s, b)?);
    if x == y || receiver == x || receiver == y {
        return None;
    }
    let f = enclosing(call, "function_definition")?;
    let body = f.child_by_field_name("body")?;
    if !stable(s, body, receiver) {
        return None;
    }
    argument(s, f, receiver)?;
    // Require the exact key roles in both dictionary comprehensions.
    let inner = enclosing(call, "dictionary_comprehension")?;
    let outer = enclosing(inner, "dictionary_comprehension")?;
    // Both mappings are consumed eagerly. Discarding other entries
    // after this statement cannot invalidate the earlier translation.
    if !scope_except(s, f, |n| {
        n.kind() == "delete_statement" && n.start_byte() > outer.end_byte()
    }) {
        return None;
    }
    let inner_pair = inner.child_by_field_name("body")?;
    let outer_pair = outer.child_by_field_name("body")?;
    if !s.is(inner_pair, "key", y)
        || !s.is(outer_pair, "key", x)
        || outer_pair.child_by_field_name("value") != Some(inner)
        || enclosing(call, "pair") != Some(inner_pair)
        || !matches!(outer.parent()?.kind(), "assignment" | "return_statement")
        || enclosing(outer, "block") != Some(body)
    {
        return None;
    }
    let span = loop_for(s, outer, x)?;
    if !s.is(span, "function", "range") || !edits::builtin_at(s, "range", span) {
        return None;
    }
    let size = item(s, one_arg(span)?)?;
    let translated = loop_for(s, inner, y)?;
    let [entry, each] = children(translated)[..] else {
        return None;
    };
    if !matches!(
        translated.kind(),
        "list_comprehension" | "generator_expression"
    ) || each.kind() != "for_in_clause"
    {
        return None;
    }
    let var = item(s, each.child_by_field_name("left")?)?;
    let inverse = projection(s, entry, var)?;
    let neighbors = each.child_by_field_name("right")?;
    let peer = neighbors.child_by_field_name("function")?;
    if !s.is(peer, "object", receiver) || s.is(peer, "attribute", name) {
        return None;
    }
    let labels = projection(s, one_arg(neighbors)?, x)?;
    if [x, y, var].contains(&labels) {
        return None;
    }
    let mapping = assigned(s, body, labels, outer)?;
    let reverse = assigned(s, body, inverse, outer)?;
    if mapping.end_byte() >= reverse.start_byte() {
        return None;
    }
    inversion(s, reverse, labels, s.get(span))?;
    let domain = enumeration(s, mapping)?;
    let count = assigned(s, body, size, mapping)?;
    if !s.is(count, "function", "len")
        || s.get(one_arg(count)?) != s.get(domain)
        || !edits::builtin_at(s, "len", count)
        || !s.is(domain.child_by_field_name("function")?, "object", receiver)
        || !s.is(domain, "arguments", "()")
    {
        return None;
    }
    Some(Rewrite {
        rule: "translate_index_arguments",
        line: line(call),
        value: name.into(),
        supports: vec![
            ("domain size", line(count)),
            ("index to label", line(mapping)),
            ("label to index", line(reverse)),
            ("translated peer call", line(neighbors)),
            ("position range", line(span)),
        ],
        edits: vec![
            Edit::replace(a, format!("{labels}[{x}]")),
            Edit::replace(b, format!("{labels}[{y}]")),
        ],
    })
}
