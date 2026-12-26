//! Infer a projection from a structural mismatch. The diagnostic is data
//! only. No key, value or expression from it goes into the revision.
use crate::source::{children, nodes, Source};
use std::collections::BTreeMap;
use tree_sitter::Node;

fn mapping<'a>(src: &Source<'a>, node: Node<'_>) -> Option<BTreeMap<&'a str, &'a str>> {
    if node.kind() != "dictionary" || node.named_child_count() > 64 {
        return None;
    }
    let mut out = BTreeMap::new();
    for pair in children(node) {
        let key = pair.child_by_field_name("key")?;
        let value = pair.child_by_field_name("value")?;
        let literal = |s: Node<'_>| match s.kind() {
            "string" => {
                src.get(s).starts_with(['\'', '"']) && nodes(s, "interpolation").next().is_none()
            }
            "integer" | "float" | "true" | "false" | "none" => true,
            _ => false,
        };
        if key.kind() != "string"
            || !literal(key)
            || !literal(value)
            || out.insert(src.get(key), src.get(value)).is_some()
        {
            return None;
        }
    }
    Some(out)
}

fn only_absences(diagnostic: &str) -> Option<bool> {
    let comparison = diagnostic
        .lines()
        .next()?
        .strip_prefix("AssertionError: ")?;
    if !comparison.starts_with('{') || !comparison.ends_with('}') || comparison.len() > 2048 {
        return None;
    }
    let src = Source::parse("diagnostic.py", comparison).ok()?;
    let root = src.root();
    let expr = root.named_child(0)?.named_child(0)?;
    if root.named_child_count() != 1
        || expr.kind() != "comparison_operator"
        || expr.child_count() != 3
        || src.get(expr.child(1)?) != "!="
    {
        return None;
    }
    let left = mapping(&src, expr.child(0)?)?;
    let right = mapping(&src, expr.child(2)?)?;
    let (mut full, short) = if left.len() > right.len() {
        (left, right)
    } else {
        (right, left)
    };
    if short.len() == full.len() {
        return Some(false);
    }
    full.retain(|_, v| *v != "None");
    Some(short == full)
}

pub(super) fn observed(diagnostics: &BTreeMap<String, String>) -> bool {
    !diagnostics.is_empty() && diagnostics.values().all(|s| only_absences(s) == Some(true))
}

/// Only wrap an entire value from a known dictionary constructor or a
/// match's named groups. Calling the producer a second time is unnecessary.
pub(super) fn producer(src: &Source<'_>, n: Node<'_>) -> bool {
    if !n.parent().is_some_and(|p| {
        p.kind() == "return_statement"
            || p.kind() == "assignment" && p.child_by_field_name("right") == Some(n)
    }) {
        return false;
    }
    let Some(f) = n.child_by_field_name("function") else {
        return false;
    };
    match f.kind() {
        "identifier" => src.get(f) == "dict" && super::edits::builtin(src, "dict"),
        "attribute" => src.is(f, "attribute", "groupdict") && src.is(n, "arguments", "()"),
        _ => false,
    }
}

pub(super) fn filter(expression: &str) -> String {
    format!("{{key: value for key, value in {expression}.items() if value is not None}}")
}

#[cfg(test)]
mod tests {
    use super::only_absences;

    #[test]
    fn the_only_difference_must_be_absent_entries() {
        for (a, b) in [
            ("{'x': 1, 'y': None}", "{'x': 1}"),
            ("{}", "{'a': None, 'z': None}"),
            (
                "{'a': '!=', 'b': False}",
                "{'a': '!=', 'b': False, 'c': None}",
            ),
        ] {
            assert_eq!(
                only_absences(&format!("AssertionError: {a} != {b}\n- more")),
                Some(true)
            );
        }
        for wrong in [
            "{'x': 0} != {}",
            "{'a': None, 'a': None} != {}",
            "{'x': ''} != {}",
            "{'x': 'None'} != {}",
            "{'x': None, 'y': 1} != {'y': 2}",
            "{'x': None, 'y': None} != {'x': None}",
            "{'x': None, 'y': func()} != {'y': func()}",
            "{'x': None} != {}; {}",
            "{'x': None} == {}",
        ] {
            assert_ne!(
                only_absences(&format!("AssertionError: {wrong}")),
                Some(true)
            );
        }
    }
}
