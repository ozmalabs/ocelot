//! A validator can use a canonical token for its decision and still
//! search for the same prefix in the original spelling. Preserve the
//! original suffix when expanding the prefix, including any later copies.
use super::*;

pub(super) fn requested(token: &str, ticket: &str) -> bool {
    let Some(head) = ticket
        .lines()
        .map(str::trim)
        .find(|v| !v.is_empty() && !v.starts_with("Merge pull request #"))
    else {
        return false;
    };
    let lower = head.to_ascii_lowercase();
    let words: Vec<_> = lower
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|w| !w.is_empty())
        .collect();
    if words.iter().any(|&w| {
        matches!(
            w,
            "never"
                | "not"
                | "avoid"
                | "reject"
                | "disable"
                | "except"
                | "without"
                | "don"
                | "only"
                | "ignore"
                | "instead"
                | "stop"
                | "unless"
        )
    }) || !words.iter().any(|&w| {
        matches!(
            w,
            "handle" | "support" | "accept" | "allow" | "recognize" | "match" | "permit"
        )
    }) {
        return false;
    }
    words.windows(2).any(|v| v == ["uppercase", token])
        || words.windows(3).any(|v| {
            v == ["case", "insensitive", token]
                || v == ["mixed", "case", token]
                || v == [token, "case", "insensitive"]
        })
}

fn literal<'s>(s: &Source<'s>, v: Node<'_>) -> Option<&'s str> {
    let text = s.get(v);
    let q = text.chars().next()?;
    let value = text.strip_prefix(q)?.strip_suffix(q)?;
    (v.kind() == "string"
        && matches!(q, '\'' | '"')
        && (1..=64).contains(&value.len())
        && value
            .bytes()
            .all(|b| b.is_ascii_graphic() && !b"\\\"'".contains(&b)))
    .then_some(value)
}

fn receiver<'n>(s: &Source<'_>, call: Node<'n>, method: &str) -> Option<Node<'n>> {
    let attr = call.child_by_field_name("function")?;
    (call.kind() == "call" && attr.kind() == "attribute" && s.is(attr, "attribute", method))
        .then(|| attr.child_by_field_name("object"))?
}

/// Verify a single reaching lowercased token. A conditional assignment
/// must be guarded by the separator check and have a null default.
fn origin(s: &Source<'_>, stmt: Node<'_>, name: &str, input: &str, suffix: &str) -> Option<usize> {
    let f = enclosing(stmt, "function_definition")?;
    let body = f.child_by_field_name("body")?;
    if !plain_scope(s, f)
        || stmt.parent()? != body
        || !stable(s, body, input)
        || argument(s, f, name).is_some()
    {
        return None;
    }
    argument(s, f, input)?;
    let defs: Vec<_> = nodes(body, "identifier")
        .filter(|&id| s.get(id) == name && python_declaration(id))
        .collect();
    let write = *defs.last()?;
    let assignment = write.parent()?.parent()?;
    let (target, canonical) = plain_assignment(assignment)?;
    if target != write || assignment.end_byte() >= stmt.start_byte() {
        return None;
    }
    let item = receiver(s, canonical, "lower")?;
    if !children(canonical.child_by_field_name("arguments")?).is_empty()
        || item.kind() != "subscript"
        || !s.is(item, "subscript", "0")
        || item.named_child_count() != 2
    {
        return None;
    }
    let split = item.child_by_field_name("value")?;
    let sep = literal(s, one_arg(split)?)?;
    if !suffix.starts_with(sep) || s.get(receiver(s, split, "split")?) != input {
        return None;
    }
    match defs.as_slice() {
        [_] if assignment.parent()? == body => (),
        [init, _] => {
            let first = init.parent()?.parent()?;
            let (init_name, default) = plain_assignment(first)?;
            let guard = assignment.parent()?.parent()?;
            let test = guard.child_by_field_name("condition")?;
            if first.parent()? != body
                || init_name != *init
                || default.kind() != "none"
                || first.end_byte() >= guard.start_byte()
                || guard.kind() != "if_statement"
                || guard.parent()? != body
                || suite(guard.child_by_field_name("consequence")?).first() != Some(&assignment)
                || test.kind() != "comparison_operator"
                || test.child_count() != 3
                || literal(s, test.child(0)?)? != sep
                || s.get(test.child(1)?) != "in"
                || s.get(test.child(2)?) != input
            {
                return None;
            }
        }
        _ => return None,
    }
    Some(line(assignment))
}

pub(super) fn derive(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let cond = stmt.child_by_field_name("condition")?;
    if cond.kind() != "boolean_operator" || !s.is(cond, "operator", "and") {
        return None;
    }
    let cmp = cond.child_by_field_name("left")?;
    let starts = cond.child_by_field_name("right")?;
    let raw = receiver(s, starts, "startswith")?;
    if cmp.kind() != "comparison_operator"
        || cmp.child_count() != 3
        || cmp.child(0)?.kind() != "identifier"
        || s.get(cmp.child(1)?) != "=="
        || raw.kind() != "identifier"
    {
        return None;
    }
    let token = literal(s, cmp.child(2)?)?;
    let prefix = literal(s, one_arg(starts)?)?;
    let suffix = prefix.strip_prefix(token)?;
    if !token
        .bytes()
        .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit())
        || !token.bytes().any(|b| b.is_ascii_lowercase())
        || !suffix.bytes().all(|b| b.is_ascii_punctuation())
    {
        return None;
    }
    let input = s.get(raw);
    let canonical = origin(s, stmt, s.get(cmp.child(0)?), input, suffix)?;
    let alt = stmt.child_by_field_name("alternative")?;
    if alt.kind() != "else_clause" {
        return None;
    }
    let success = unique(suite(stmt.child_by_field_name("consequence")?).into_iter())?;
    let fallback = unique(suite(alt.child_by_field_name("body")?).into_iter())?;
    simple(s, success)?;
    simple(s, fallback)?;
    let (name, check) = plain_assignment(success)?;
    let (out, other) = plain_assignment(fallback)?;
    let function = check.child_by_field_name("function")?;
    if s.get(name) != s.get(out)
        || !matches!(function.kind(), "attribute" | "identifier")
        || !s.is(other, "function", s.get(function))
        || s.get(one_arg(other)?) != input
    {
        return None;
    }
    let expand = one_arg(check)?;
    let [original, replacement, count] = children(expand.child_by_field_name("arguments")?)[..]
    else {
        return None;
    };
    if s.get(receiver(s, expand, "replace")?) != input
        || literal(s, original)? != prefix
        || s.get(count) != "1"
        || !literal(s, replacement)?.starts_with(token)
    {
        return None;
    }
    let inserted = format!("{} + {input}[{}:]", s.get(replacement), prefix.len());
    Some(Rewrite {
        rule: "expand_normalized_prefix",
        line: line(stmt),
        value: token.to_owned(),
        supports: vec![
            ("canonical token", canonical),
            ("first replacement", line(success)),
            ("original input", line(fallback)),
        ],
        edits: vec![
            Edit::replace(raw, format!("{input}.lower()")),
            Edit::replace(expand, inserted),
        ],
    })
}
