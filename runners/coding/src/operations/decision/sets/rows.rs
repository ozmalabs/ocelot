//! Connect comparisons to their item source. A similarly named field on
//! another collection, even in the same function, cannot serve as evidence.
use super::*;

fn indexed(s: &Source<'_>, stmt: Node<'_>, index: &str, row: &str) -> bool {
    if let Some((local, query)) = stmt.prev_named_sibling().and_then(tail::assignment) {
        if s.get(local) == row && s.is(query, "function", &format!("{index}.get")) {
            return true;
        }
    }
    enclosing(stmt, "for_statement").is_some_and(|n| {
        n.child_by_field_name("body") == stmt.parent()
            && s.is(n, "left", row)
            && s.is(n, "right", &format!("{index}.values()"))
            && !nodes(n, "identifier")
                .any(|id| s.get(id) == row && id.parent() != Some(n) && tail::declares(id))
    })
}

pub(super) fn guarded(
    s: &Source<'_>,
    f: Node<'_>,
    index: &str,
    (kind, category): (&str, &str),
    (version, generation): (&str, &str),
) -> Result<()> {
    let mut names =
        nodes(field(f, "body")?, "identifier").filter(|&n| s.get(n) == index && tail::declares(n));
    let definition = names
        .next()
        .filter(|_| names.next().is_none())
        .ok_or("expected one item index")?;
    for stmt in nodes(f, "if_statement") {
        if stmt.start_byte() < definition.end_byte()
            || enclosing(stmt, "function_definition") != Some(f)
            || stmt.child_by_field_name("alternative").is_some()
            || !matches!(statements(field(stmt, "consequence")?).as_slice(), [n] if n.kind() == "raise_statement")
        {
            continue;
        }
        let mut checks = vec![];
        split(s, field(stmt, "condition")?, &mut checks)?;
        let (mut found, mut current) = (None, None);
        for check in checks {
            let [left, right] = children(check)[..] else {
                continue;
            };
            if check.kind() != "comparison_operator"
                || s.text[left.end_byte()..right.start_byte()].trim() != "!="
            {
                continue;
            }
            if sub(s, left) == Some(kind) && literal(s, right).ok() == Some(category) {
                found = Some(s.get(field(left, "value")?));
            }
            if sub(s, left) == Some(version) && s.get(right) == generation {
                current = Some(s.get(field(left, "value")?));
            }
        }
        if found == current && found.is_some_and(|id| indexed(s, stmt, index, id)) {
            return s.check_reachable(stmt);
        }
    }
    Err("expected category and version checks on the same indexed item".into())
}

/// Two supported precedents for a completion test. The example either
/// filters the rows directly or compares a field of an indexed row.
pub(super) fn checked(
    s: &Source<'_>,
    rows: Node<'_>,
    key: &str,
    state: &str,
    done: &str,
) -> Result<bool> {
    let Some(clause) = rows
        .parent()
        .filter(|n| n.kind() == "for_in_clause" && n.child_by_field_name("right") == Some(rows))
    else {
        return Ok(false);
    };
    let row = field(clause, "left")?;
    let Some(result) = clause.parent() else {
        return Ok(false);
    };
    let index = if result.kind() == "dictionary_comprehension" {
        let [pair, _] = children(result)[..] else {
            return Ok(false);
        };
        let id = field(pair, "key")?;
        if !s.is(pair, "value", s.get(row))
            || !s.is(id, "value", s.get(row))
            || sub(s, id) != Some(key)
        {
            return Ok(false);
        }
        let Some((name, value)) = result
            .parent()
            .and_then(|p| p.parent())
            .and_then(tail::assignment)
        else {
            return Ok(false);
        };
        if result != value {
            return Ok(false);
        }
        Some(s.get(name))
    } else {
        None
    };
    let scope = if index.is_some() {
        let Some(f) = enclosing(rows, "function_definition") else {
            return Ok(false);
        };
        if result
            .parent()
            .and_then(|a| a.parent())
            .and_then(|stmt| stmt.parent())
            != f.child_by_field_name("body")
            || nodes(field(f, "body")?, "identifier")
                .filter(|&id| Some(s.get(id)) == index && tail::declares(id))
                .count()
                != 1
        {
            return Ok(false);
        }
        f
    } else {
        result
    };
    for cmp in nodes(scope, "comparison_operator") {
        let [left, right] = children(cmp)[..] else {
            continue;
        };
        if sub(s, left) != Some(state)
            || literal(s, right).ok() != Some(done)
            || s.text[left.end_byte()..right.start_byte()].trim() != "=="
        {
            continue;
        }
        let item = field(left, "value")?;
        let matches = match index {
            Some(name) => {
                cmp.start_byte() > result.end_byte()
                    && item.kind() == "subscript"
                    && s.is(item, "value", name)
                    && enclosing(cmp, "function_definition") == Some(scope)
            }
            None => s.get(item) == s.get(row) && cmp.start_byte() > clause.end_byte(),
        };
        if matches {
            s.check_reachable(cmp)?;
            return Ok(true);
        }
    }
    Ok(false)
}
