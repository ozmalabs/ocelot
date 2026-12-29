//! Decide which part of a mapping a consumer needs. Declarations,
//! writers and uses come from the source graph, never the traceback text.
use super::*;

/// In the alternate branch the caller builds a dictionary. Both branches
/// then iterate over the keys and index the same collection. A numeric
/// mean over the collection itself sums keys, which may be nonnumeric.
pub(super) fn average(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let (_, expr) = plain_assignment(stmt)?;
    if expr.kind() != "binary_operator" || !s.is(expr, "operator", "/") {
        return None;
    }
    let sum = expr.child_by_field_name("left")?;
    let count = expr.child_by_field_name("right")?;
    if !s.is(sum, "function", "sum") || !s.is(count, "function", "len") {
        return None;
    }
    let data = one_arg(sum)?;
    let name = s.get(data);
    if data.kind() != "identifier" || s.get(one_arg(count)?) != name {
        return None;
    }
    let branch = stmt.parent()?.parent()?;
    let condition = branch.child_by_field_name("condition")?;
    let alternate = branch.child_by_field_name("alternative")?;
    let owner = enclosing(branch, "function_definition")?;
    if branch.kind() != "if_statement"
        || alternate.kind() != "else_clause"
        || condition.kind() != "comparison_operator"
        || condition.child_count() != 3
        || s.get(condition.child(0)?) != name
        || s.get(condition.child(1)?) != "is not"
        || condition.child(2)?.kind() != "none"
        || !plain_scope(s, owner)
        || !edits::builtin_at(s, "sum", sum)
        || !edits::builtin_at(s, "len", count)
    {
        return None;
    }
    argument(s, owner, name)?;
    let binding = unique(
        nodes(owner.child_by_field_name("body")?, "identifier")
            .filter(|&id| s.get(id) == name && python_declaration(id)),
    )?;
    let assign = binding.parent()?;
    if assign.kind() != "assignment"
        || assign.parent()?.parent()? != alternate.child_by_field_name("body")?
        || !matches!(
            assign.child_by_field_name("right")?.kind(),
            "dictionary" | "dictionary_comprehension"
        )
    {
        return None;
    }
    let traversal = nodes(owner, "for_statement")
        .find(|n| n.start_byte() > branch.end_byte() && s.is(*n, "right", name))?;
    let key = traversal.child_by_field_name("left")?;
    if key.kind() != "identifier" {
        return None;
    }
    let usage = nodes(traversal, "subscript")
        .find(|n| s.is(*n, "value", name) && s.is(*n, "subscript", s.get(key)))?;
    Some(Rewrite {
        supports: vec![
            ("mapping on the other branch", line(assign)),
            ("iteration over keys", line(traversal)),
            ("value lookup", line(usage)),
        ],
        rule: "sum_mapping_values",
        value: name.into(),
        line: line(sum),
        edits: vec![Edit::replace(data, format!("{name}.values()"))],
    })
}

/// The constructors on both sides of an update store the same keyword.
/// A dynamic source key is a distinct value from that local output field.
pub(super) fn stored_field(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let (target, compute) = plain_assignment(stmt)?;
    if compute.kind() != "call"
        || !matches!(
            s.get(compute.child_by_field_name("function")?),
            "min" | "max"
        )
    {
        return None;
    }
    let [new, read] = children(compute.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    if new.kind() != "identifier" || read.kind() != "subscript" {
        return None;
    }
    let slot = read.child_by_field_name("subscript")?;
    let field = s.get(slot);
    let owner = enclosing(stmt, "function_definition")?;
    // Only the dynamic key and the two writers participate. Closures
    // elsewhere in the function need not be flattened or rewritten.
    if slot.kind() != "identifier"
        || owner.end_byte() - owner.start_byte() > 16384
        || !edits::builtin_at(s, s.get(compute.child_by_field_name("function")?), compute)
        || [
            "global_statement",
            "nonlocal_statement",
            "named_expression",
            "delete_statement",
        ]
        .iter()
        .any(|k| nodes(owner, k).next().is_some())
        || s.get(target) == field
        || s.get(new) == field
        || !stable(s, owner.child_by_field_name("body")?, field)
    {
        return None;
    }
    argument(s, owner, field)?;
    let alternative = stmt.parent()?.parent()?;
    let branch = alternative.parent()?;
    if alternative.kind() != "else_clause"
        || branch.kind() != "if_statement"
        || !matches!(
            branch.parent()?.parent()?.kind(),
            "for_statement" | "while_statement"
        )
    {
        return None;
    }
    let [first] = suite(branch.child_by_field_name("consequence")?)[..] else {
        return None;
    };
    let [before, second] = suite(stmt.parent()?)[..] else {
        return None;
    };
    if before != stmt {
        return None;
    }
    let first = first.named_child(0)?;
    let second = second.named_child(0)?;
    let writer = first.child_by_field_name("function")?;
    if first.kind() != "call"
        || second.kind() != "call"
        || writer.kind() != "attribute"
        || !s.is(second, "function", s.get(writer))
    {
        return None;
    }
    let receiver = writer.child_by_field_name("object")?;
    let method = s.get(writer.child_by_field_name("attribute")?);
    let test = branch.child_by_field_name("condition")?;
    if test.kind() != "not_operator" || receiver.kind() != "identifier" {
        return None;
    }
    let test = test.child_by_field_name("argument")?;
    let probe = test.child_by_field_name("function")?;
    let suffix = method
        .strip_prefix("add_")
        .or_else(|| method.strip_prefix("set_"))?;
    if !s.is(probe, "object", s.get(receiver))
        || !s.is(probe, "attribute", &format!("has_{suffix}"))
    {
        return None;
    }
    let keys = children(test.child_by_field_name("arguments")?);
    if !(1..=3).contains(&keys.len()) || keys.iter().any(|k| k.kind() != "identifier") {
        return None;
    }
    for (call, value) in [(first, new), (second, target)] {
        let args = children(call.child_by_field_name("arguments")?);
        let (pair, rest) = args.split_last()?;
        if pair.kind() != "keyword_argument"
            || !s.is(*pair, "name", field)
            || !s.is(*pair, "value", s.get(value))
            || !rest
                .iter()
                .map(|key| s.get(*key))
                .eq(keys.iter().map(|key| s.get(*key)))
        {
            return None;
        }
    }
    let mut cursor = read.child_by_field_name("value")?;
    for k in keys.iter().rev() {
        if cursor.kind() != "subscript" || !s.is(cursor, "subscript", s.get(*k)) {
            return None;
        }
        cursor = cursor.child_by_field_name("value")?;
    }
    if s.get(cursor) != s.get(receiver) {
        return None;
    }
    Some(Rewrite {
        supports: vec![
            ("initial writer", line(first)),
            ("tested keys", line(test)),
            ("update writer", line(second)),
        ],
        rule: "read_stored_keyword",
        value: field.into(),
        line: line(read),
        edits: vec![Edit::replace(slot, format!("\"{field}\""))],
    })
}

/// An explicit exclusion between optional arguments must distinguish
/// false-valued arguments from the absence marker used in the same guard.
pub(super) fn optional_group(s: &Source<'_>, branch: Node<'_>) -> Option<Rewrite> {
    let check = branch.child_by_field_name("condition")?;
    if check.kind() != "boolean_operator" || !s.is(check, "operator", "and") {
        return None;
    }
    let first = check.child_by_field_name("left")?;
    let rest = check.child_by_field_name("right")?;
    if first.kind() != "comparison_operator"
        || first.child_count() != 3
        || first.child(0)?.kind() != "identifier"
        || s.get(first.child(1)?) != "is not"
        || first.child(2)?.kind() != "none"
        || rest.kind() != "call"
        || !s.is(rest, "function", "any")
    {
        return None;
    }
    let group = one_arg(rest)?;
    let members = children(group);
    if !matches!(group.kind(), "list" | "tuple")
        || !(2..=8).contains(&members.len())
        || members.iter().any(|m| m.kind() != "identifier")
        || !edits::builtin_at(s, "any", branch)
    {
        return None;
    }
    let owner = enclosing(branch, "function_definition")?;
    if !plain_scope(s, owner)
        || !matches!(suite(branch.child_by_field_name("consequence")?).as_slice(),
        [fail] if fail.kind()=="raise_statement" && fail.named_child(0).is_some_and(|exc|s.is(exc,"function","ValueError")))
    {
        return None;
    }
    let mut unique = std::collections::BTreeSet::new();
    let mut supports = vec![("explicit presence", line(first))];
    for id in std::iter::once(first.child(0)?).chain(members.iter().copied()) {
        let name = s.get(id);
        if !unique.insert(name) || !stable(s, owner.child_by_field_name("body")?, name) {
            return None;
        }
        let param = argument(s, owner, name)?.parent()?;
        if !matches!(
            param.kind(),
            "default_parameter" | "typed_default_parameter"
        ) || !s.is(param, "value", "None")
        {
            return None;
        }
        supports.push(("absent by default", line(param)));
    }
    let checks = members
        .iter()
        .map(|id| format!("{} is not None", s.get(*id)))
        .collect::<Vec<_>>()
        .join(", ");
    Some(Rewrite {
        rule: "check_optional_group",
        line: line(first),
        supports,
        value: s.get(first.child(0)?).into(),
        edits: vec![Edit::replace(group, format!("({checks})"))],
    })
}
