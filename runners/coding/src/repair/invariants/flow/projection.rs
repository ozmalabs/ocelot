//! Infer the shape of an input from both paths of a branch. A sequence
//! consumed element by element elsewhere should not become one extra
//! layer in an early exit or a fold over several inputs.
use super::*;

pub(super) fn flatten(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let (joined, call) = plain_assignment(stmt)?;
    let func = call.child_by_field_name("function")?;
    let input = one_arg(call)?;
    if func.kind() != "identifier"
        || input.kind() != "identifier"
        || stmt.named_child(0)?.child_count() != 3
        || s.get(joined) == s.get(input)
    {
        return None;
    }
    let suite_node = stmt.parent()?;
    let fallback = suite_node.parent()?;
    let single = fallback.prev_named_sibling()?;
    if fallback.kind() != "else_clause"
        || suite(suite_node) != [stmt]
        || single.kind() != "elif_clause"
        || !s.is(single, "condition", &format!("len({}) == 1", s.get(input)))
    {
        return None;
    }
    let (other, one) = plain_assignment(unique(
        suite(single.child_by_field_name("consequence")?).into_iter(),
    )?)?;
    let choice = fallback.parent()?;
    let consumer = choice.next_named_sibling()?;
    let f = enclosing(choice, "function_definition")?;
    let incoming = argument(s, f, s.get(input))?;
    if s.get(joined) != s.get(other)
        || one.kind() != "subscript"
        || !s.is(one, "value", s.get(input))
        || !s.is(one, "subscript", "0")
        || incoming.parent()?.kind() != "list_splat_pattern"
        || consumer.kind() != "for_statement"
        || !s.is(consumer, "right", s.get(joined))
        || !stable(s, f.child_by_field_name("body")?, s.get(input))
        || !plain_scope(s, f)
        || !edits::builtin_at(s, "len", single)
        || !imported(s, func, "itertools", "chain")
    {
        return None;
    }
    Some(Rewrite {
        rule: "flatten_one_level",
        value: s.get(input).into(),
        line: line(stmt),
        supports: vec![
            ("variadic input", line(incoming)),
            ("one sequence", line(one)),
            ("iterate result", line(consumer)),
        ],
        edits: vec![Edit::replace(
            func,
            format!("{}.from_iterable", s.get(func)),
        )],
    })
}

pub(super) fn unwrapped(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let expr = stmt.named_child(0)?;
    let wrapped = expr.named_child(0)?;
    if expr.child_count() != 2 || wrapped.kind() != "list" {
        return None;
    }
    let [input] = children(wrapped)[..] else {
        return None;
    };
    let block = stmt.parent()?;
    let [first, exit] = suite(block)[..] else {
        return None;
    };
    let guard = block.parent()?;
    let test = guard.child_by_field_name("condition")?;
    let f = enclosing(stmt, "function_definition")?;
    let body = f.child_by_field_name("body")?;
    if input.kind() != "identifier"
        || first != stmt
        || exit.kind() != "return_statement"
        || exit.named_child_count() != 0
        || test.kind() != "comparison_operator"
        || test.child_count() != 3
        || s.get(test.child(1)?) != "=="
        || s.get(test.child(2)?) != "0"
        || guard.child_by_field_name("consequence") != Some(block)
        || test.child(0)?.kind() != "identifier"
        || s.get(test.child(0)?) == s.get(input)
        || f.end_byte() - f.start_byte() > 16384
        || !s.get(f).starts_with("def ")
        || [
            "global_statement",
            "nonlocal_statement",
            "delete_statement",
            "named_expression",
            "match_statement",
        ]
        .iter()
        .any(|k| nodes(body, k).next().is_some())
    {
        return None;
    }
    argument(s, f, s.get(test.child(0)?))?;
    let source = argument(s, f, s.get(input))?;
    let later = unique(nodes(body, "for_statement").filter(|&v| {
        v.start_byte() > exit.end_byte()
            && v.parent() == Some(body)
            && s.is(v, "right", s.get(input))
    }))?;
    let item = later.child_by_field_name("left")?;
    let append = unique(nodes(later, "call").filter(|&n| {
        n.child_by_field_name("function")
            .is_some_and(|a| a.kind() == "attribute" && s.is(a, "attribute", "append"))
            && one_arg(n).is_some_and(|v| s.get(v) == s.get(item))
    }))?;
    let group = append
        .child_by_field_name("function")?
        .child_by_field_name("object")?;
    let output =
        unique(nodes(later, "yield").filter(|y| {
            y.is_named() && y.named_child(0).is_some_and(|v| s.get(v) == s.get(group))
        }))?;
    let init = unique(suite(body).into_iter().filter(|&n| {
        n.end_byte() < later.start_byte()
            && plain_assignment(n)
                .is_some_and(|(a, b)| s.get(a) == s.get(group) && s.get(b) == "[]")
    }))?;
    if group.kind() != "identifier"
        || item.kind() != "identifier"
        || nodes(body, "function_definition").any(|inner| {
            nodes(inner, "identifier")
                .any(|v| [input, group, item].iter().any(|&k| s.get(k) == s.get(v)))
        })
        || enclosing(append, "function_definition") != Some(f)
        || enclosing(output, "function_definition") != Some(f)
        || !stable(s, body, s.get(input))
        || !edits::builtin_at(s, "list", stmt)
    {
        return None;
    }
    Some(Rewrite {
        rule: "materialize_unsplit_input",
        value: s.get(input).into(),
        line: line(stmt),
        supports: vec![
            ("sequence parameter", line(source)),
            ("zero bound", line(guard)),
            ("empty group", line(init)),
            ("collect individual items", line(append)),
            ("yield a group", line(output)),
        ],
        edits: vec![Edit::replace(wrapped, format!("list({})", s.get(input)))],
    })
}

/// The accepted interval follows from the complement of the two explicit
/// rejection tests. Only a wrong relation symbol in an existing explanation
/// can change. Neither diagnostics nor ticket text are used as a template.
pub(super) fn message(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let call = stmt.named_child(0)?;
    if call.kind() != "call" || !s.is(call, "function", "ValueError") {
        return None;
    }
    let literal = one_arg(call)?;
    let guard = stmt.parent()?.parent()?;
    let expr = guard.child_by_field_name("condition")?;
    if literal.kind() != "string"
        || stmt.named_child_count() != 1
        || expr.kind() != "boolean_operator"
        || !s.is(expr, "operator", "or")
        || stmt.parent() != guard.child_by_field_name("consequence")
    {
        return None;
    }
    let a = expr.child_by_field_name("left")?;
    let b = expr.child_by_field_name("right")?;
    if a.kind() != "comparison_operator"
        || b.kind() != "comparison_operator"
        || a.child_count() != 3
        || b.child_count() != 3
    {
        return None;
    }
    let key = a.child(0)?;
    let min = a.child(2)?;
    let max = b.child(2)?;
    if min.kind() != "integer"
        || max.kind() != "integer"
        || key.kind() != "identifier"
        || s.get(b.child(0)?) != s.get(key)
        || s.get(min).parse::<u64>().ok()? >= s.get(max).parse::<u64>().ok()?
        || nodes(literal, "interpolation").next().is_some()
    {
        return None;
    }
    let left = match s.get(a.child(1)?) {
        "<" => "<=",
        "<=" => "<",
        _ => return None,
    };
    let right = match s.get(b.child(1)?) {
        ">" => "<=",
        ">=" => "<",
        _ => return None,
    };
    let description = s.get(literal);
    if !description.starts_with(['\'', '"']) || description.contains(['\\', '\n', '\r']) {
        return None;
    }
    let label = s.get(key);
    let format_range =
        |lo: &str, hi: &str| format!("{} {lo} {label} {hi} {}", s.get(min), s.get(max));
    let correct = format_range(left, right);
    for old_left in ["<", "<="] {
        for old_right in ["<", "<="] {
            if (left == old_left) == (right == old_right) {
                continue;
            }
            let wrong = format_range(old_left, old_right);
            let Some((prefix, tail)) = description.split_once(&wrong) else {
                continue;
            };
            let adjacent = |c: char| c.is_alphanumeric() || matches!(c, '.' | '_' | '-' | '+');
            if prefix.ends_with(adjacent)
                || tail.starts_with(adjacent)
                || tail.contains(&wrong)
                || !stable(s, s.root(), "ValueError")
                || nodes(s.root(), "wildcard_import").next().is_some()
            {
                return None;
            }
            return Some(Rewrite {
                rule: "describe_accepted_interval",
                value: wrong,
                line: line(stmt),
                supports: vec![
                    ("lower rejection bound", line(a)),
                    ("upper rejection bound", line(b)),
                ],
                edits: vec![Edit::replace(literal, format!("{prefix}{correct}{tail}"))],
            });
        }
    }
    None
}

/// A three-way comparison formed by subtracting two opposite predicates
/// assumes each result is already a boolean. A user comparison may instead
/// return another kind of truth-tested value.
pub(super) fn comparison(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let expr = stmt.named_child(0)?;
    let f = enclosing(stmt, "function_definition")?;
    if expr.kind() != "binary_operator"
        || !s.is(expr, "operator", "-")
        || !plain_scope(s, f)
        || !stable(s, s.root(), "bool")
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return None;
    }
    let left = expr.child_by_field_name("left")?;
    let right = expr.child_by_field_name("right")?;
    let first = crate::source::ungroup(left);
    let last = crate::source::ungroup(right);
    let a = first.child(0)?;
    let b = first.child(2)?;
    if a.kind() != "identifier"
        || b.kind() != "identifier"
        || s.get(a) == s.get(b)
        || first.kind() != "comparison_operator"
        || last.kind() != "comparison_operator"
        || first.child_count() != 3
        || last.child_count() != 3
        || s.get(a) != s.get(last.child(0)?)
        || s.get(b) != s.get(last.child(2)?)
        || !matches!(
            (s.get(first.child(1)?), s.get(last.child(1)?)),
            (">", "<") | ("<", ">")
        )
        || nodes(expr, "comment").next().is_some()
    {
        return None;
    }
    let source = argument(s, f, s.get(a))?;
    let other = argument(s, f, s.get(b))?;
    Some(Rewrite {
        rule: "subtract_logical_results",
        value: format!("{} and {}", s.get(a), s.get(b)),
        line: line(stmt),
        supports: vec![
            ("first operand", line(source)),
            ("second operand", line(other)),
        ],
        edits: vec![
            Edit::replace(left, format!("bool({})", s.get(first))),
            Edit::replace(right, format!("bool({})", s.get(last))),
        ],
    })
}

/// Being unaffected by casing is different from being a separator.
pub(super) fn alphanumeric(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let expr = stmt.named_child(0)?;
    let [blank, test, item] = children(expr)[..] else {
        return None;
    };
    let name = s.get(item);
    let f = enclosing(stmt, "function_definition")?;
    if expr.kind() != "conditional_expression"
        || item.kind() != "identifier"
        || test.kind() != "comparison_operator"
        || !matches!(s.get(blank), "' '" | "\" \"")
        || s.get(test) != format!("{name}.upper() == {name}.lower()")
        || !plain_scope(s, f)
    {
        return None;
    }
    let saved = argument(s, f, name).or_else(|| {
        let (var, call) = plain_assignment(stmt.prev_named_sibling()?)?;
        let method = call.child_by_field_name("function")?;
        (s.is(method, "attribute", "group") && s.get(var) == name && s.get(one_arg(call)?) == "0")
            .then_some(var)
    })?;
    Some(Rewrite {
        rule: "keep_alphanumeric",
        value: name.into(),
        line: line(stmt),
        supports: vec![("input symbol", line(saved)), ("casing test", line(test))],
        edits: vec![Edit::replace(
            expr,
            format!("{name} if {name}.isalnum() else {}", s.get(blank)),
        )],
    })
}

/// The caller must explicitly request NaN for an empty mean. The shape
/// establishes that the divisor counts the very input being aggregated.
pub(super) fn empty_mean(s: &Source<'_>, stmt: Node<'_>) -> Option<Rewrite> {
    let expr = stmt.named_child(0)?;
    let f = enclosing(stmt, "function_definition")?;
    if expr.kind() != "binary_operator"
        || !s.is(expr, "operator", "/")
        || stmt.parent() != f.child_by_field_name("body")
        || !plain_scope(s, f)
        || nodes(f, "identifier").any(|v| s.get(v) == "length")
        || !edits::builtin_at(s, "len", stmt)
        || !stable(s, s.root(), "float")
    {
        return None;
    }
    let sum = expr.child_by_field_name("left")?;
    let divisor = expr.child_by_field_name("right")?;
    let arg = one_arg(divisor)?;
    let agg = sum.child_by_field_name("function")?;
    let inputs = children(sum.child_by_field_name("arguments")?);
    if arg.kind() != "identifier"
        || !s.is(divisor, "function", "len")
        || sum.kind() != "call"
        || agg.kind() != "identifier"
        || !s.get(agg).split('_').any(|term| term == "sum")
        || inputs.iter().any(|v| v.kind() != "identifier")
        || s.get(*inputs.first()?) != s.get(arg)
    {
        return None;
    }
    simple(s, stmt)?;
    let source = argument(s, f, s.get(arg))?;
    let indent = s.indent(stmt).ok()?;
    let extra = unit(s, stmt)?;
    let nl = newline(s);
    let count = s.get(divisor);
    let guard = format!("length = {count}{nl}{indent}if not length:{nl}{indent}{extra}return float(\"nan\"){nl}{indent}");
    Some(Rewrite {
        rule: "empty_mean_is_nan",
        value: s.get(arg).into(),
        line: line(stmt),
        supports: vec![
            ("input collection", line(source)),
            ("counted input", line(divisor)),
        ],
        edits: vec![
            Edit::insert(stmt.start_byte(), guard),
            Edit::replace(divisor, "length"),
        ],
    })
}
