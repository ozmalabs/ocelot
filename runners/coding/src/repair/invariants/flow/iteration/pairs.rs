//! Prove where a loop's (key, value) pairs come from. A mapping must
//! pass its own keys through. A sequence must be numbered in input order.
use super::*;

pub(super) fn instance(s: &Source<'_>, branch: Node<'_>, input: &str, class: &str) -> Option<()> {
    let guard = branch.child_by_field_name("condition")?;
    let [obj, kind] = arguments(guard)?[..] else {
        return None;
    };
    (s.is(guard, "function", "isinstance")
        && edits::builtin_at(s, "isinstance", guard)
        && s.get(obj) == input
        && kind.kind() == "identifier"
        && imported(s, kind, "collections.abc", class))
    .then_some(())
}

fn only_return(block: Node<'_>) -> Option<Node<'_>> {
    let [v] = suite(block)[..] else { return None };
    (v.kind() == "return_statement").then_some(v)
}

fn sequence<'a>(s: &Source<'_>, branch: Node<'a>, input: &str) -> Option<Node<'a>> {
    let mut clauses = children(branch)
        .into_iter()
        .filter(|n| matches!(n.kind(), "elif_clause" | "else_clause"));
    if let Some(alt) = clauses.next() {
        if alt.kind() == "else_clause" {
            return only_return(alt.child_by_field_name("body")?);
        }
        for test in std::iter::once(alt).chain(clauses) {
            let arm = only_return(test.child_by_field_name("consequence")?)?;
            if instance(s, test, input, "Iterable").is_some() {
                return Some(arm);
            }
            // A compatibility branch for an object that supplies its own
            // items may precede the sequence branch.
            let guard = test.child_by_field_name("condition")?;
            let [obj, kind] = arguments(guard)?[..] else {
                return None;
            };
            if !s.is(guard, "function", "hasattr")
                || !edits::builtin_at(s, "hasattr", guard)
                || s.get(obj) != input
                || !matches!(
                    s.get(kind),
                    r#""items""# | "'items'" | r#""iteritems""# | "'iteritems'"
                )
            {
                return None;
            }
            let attr = s.get(kind).trim_matches(['\'', '"']);
            let mut value = arm.named_child(0)?;
            if s.is(value, "function", "iter") && edits::builtin_at(s, "iter", value) {
                value = one_arg(value)?;
            }
            if s.get(value) != format!("{input}.{attr}()") {
                return None;
            }
        }
        return None;
    }
    branch
        .next_named_sibling()
        .filter(|n| n.kind() == "return_statement")
}

pub(super) fn mapping<'a>(s: &Source<'_>, f: Node<'a>) -> Option<(String, Node<'a>, usize)> {
    let names = params(s, f)?;
    let [input] = names.as_slice() else {
        return None;
    };
    let statements = body(f)?;
    let branch = *statements.first()?;
    if branch.kind() != "if_statement"
        || !stable(s, f.child_by_field_name("body")?, input)
        || nodes(f, "yield").next().is_some()
    {
        return None;
    }
    instance(s, branch, input, "Mapping")?;
    let mapping = only_return(branch.child_by_field_name("consequence")?)?;
    if s.get(mapping.named_child(0)?) != format!("{input}.items()") {
        return None;
    }
    Some((input.clone(), branch, line(mapping)))
}

pub(super) fn source(s: &Source<'_>, f: Node<'_>) -> Option<Facts> {
    let (input, branch, mapping) = mapping(s, f)?;
    let counted = sequence(s, branch, &input)?;
    let call = counted.named_child(0)?;
    if !s.is(call, "function", "enumerate")
        || !edits::builtin_at(s, "enumerate", call)
        || s.get(one_arg(call)?) != input
    {
        return None;
    }
    Some(vec![
        ("original mapping keys", mapping),
        ("sequence positions", line(counted)),
    ])
}
