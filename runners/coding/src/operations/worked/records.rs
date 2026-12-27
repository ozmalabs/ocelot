//! An explicit identity check can connect two different spellings of
//! an integer field. Require both type checks in the same disjunction.
use super::Line;
use crate::{
    evidence::Evidence,
    operations::tail::{assignment, declares},
    source::{enclosing, identifier, nodes, ungroup, Result, Source},
};
use tree_sitter::Node;

#[derive(Clone, Copy, PartialEq)]
struct Read<'a> {
    receiver: &'a str,
    key: &'a str,
}

fn argument<'a>(call: Node<'a>) -> Option<Node<'a>> {
    let args = call.child_by_field_name("arguments")?;
    (call.kind() == "call" && args.named_child_count() == 1).then(|| args.named_child(0))?
}

fn read<'s>(s: &Source<'s>, call: Node<'_>) -> Option<Read<'s>> {
    let method = call.child_by_field_name("function")?;
    let receiver = method.child_by_field_name("object")?;
    let key = argument(call)?;
    if receiver.kind() != "identifier"
        || !s.is(method, "attribute", "get")
        || key.kind() != "string"
    {
        return None;
    }
    let literal = s.get(key);
    let quote = literal.chars().next().filter(|q| matches!(q, '\'' | '"'))?;
    Some(Read {
        receiver: s.get(receiver),
        key: identifier(literal.strip_prefix(quote)?.strip_suffix(quote)?).ok()?,
    })
}

// Resolve the comparison operand only to an earlier, unique, same-block
// assignment. Permit a plain read or its conventional dict type guard.
fn saved<'s>(s: &Source<'s>, branch: Node<'_>, alias: &str) -> Option<Read<'s>> {
    let function = enclosing(branch, "function_definition")?;
    let mut definitions =
        nodes(function, "identifier").filter(|id| s.get(*id) == alias && declares(*id));
    let def = definitions.next()?.parent()?.parent()?;
    if definitions.next().is_some()
        || def.parent() != branch.parent()
        || def.end_byte() > branch.start_byte()
    {
        return None;
    }
    let (name, rhs) = assignment(def)?;
    if s.get(name) != alias {
        return None;
    }
    let value = ungroup(rhs);
    let source = if value.kind() == "conditional_expression" {
        let source = read(s, value.named_child(0)?)?;
        (value.named_child_count() == 3
            && s.get(value.named_child(1)?) == format!("isinstance({}, dict)", source.receiver)
            && s.get(value.named_child(2)?) == "None")
            .then_some(source)?
    } else {
        read(s, value)?
    };
    if nodes(function, "identifier").any(|id| {
        id.start_byte() >= def.end_byte()
            && id.start_byte() < branch.start_byte()
            && s.get(id) == source.receiver
            && declares(id)
    }) {
        return None;
    }
    Some(source)
}

struct Predicate<'a> {
    left: Node<'a>,
    right: Node<'a>,
    op: &'a str,
}

fn terms<'a>(s: &'a Source<'a>, branch: Node<'a>) -> Option<Vec<Predicate<'a>>> {
    let mut todo = vec![branch.child_by_field_name("condition")?];
    let mut result = Vec::new();
    let mut budget = 1024_usize;
    while let Some(current) = todo.pop() {
        budget = budget.checked_sub(1)?;
        let n = ungroup(current);
        if n.kind() == "boolean_operator" && s.is(n, "operator", "or") {
            todo.extend([
                n.child_by_field_name("left")?,
                n.child_by_field_name("right")?,
            ]);
        } else if n.kind() == "comparison_operator" && n.named_child_count() == 2 {
            let left = n.named_child(0)?;
            let right = n.named_child(1)?;
            result.push(Predicate {
                left,
                right,
                op: s.text[left.end_byte()..right.start_byte()].trim(),
            });
        }
    }
    Some(result)
}

fn typed(s: &Source<'_>, checks: &[Predicate<'_>], target: Read<'_>) -> bool {
    checks.iter().any(|p| {
        p.op == "is not"
            && s.get(p.right) == "int"
            && s.is(p.left, "function", "type")
            && argument(p.left).and_then(|n| read(s, n)) == Some(target)
    })
}

struct Pair<'a> {
    flat: Read<'a>,
    peer: Read<'a>,
    alias: &'a str,
    literal: Node<'a>,
}

fn counterpart<'a>(s: &'a Source<'a>, end: usize) -> Option<Pair<'a>> {
    let number = s
        .root()
        .named_descendant_for_byte_range(end.checked_sub(1)?, end)?;
    if number.kind() != "integer" || number.end_byte() != end {
        return None;
    }
    let branch = enclosing(number, "if_statement")?;
    let function = enclosing(branch, "function_definition")?;
    if nodes(function, "identifier")
        .any(|id| matches!(s.get(id), "type" | "int" | "dict" | "isinstance") && declares(id))
        || nodes(branch.child_by_field_name("condition")?, "named_expression")
            .next()
            .is_some()
    {
        return None;
    }
    let checks = terms(s, branch)?;
    let flat = read(
        s,
        checks
            .iter()
            .find(|p| p.op == "!=" && p.right == number)?
            .left,
    )?;
    if !typed(s, &checks, flat)
        || checks
            .iter()
            .filter(|c| c.op == "!=" && read(s, c.left) == Some(flat))
            .count()
            != 1
    {
        return None;
    }
    let mut links = checks.iter().filter_map(|p| {
        if p.op != "!=" || p.right.kind() != "identifier" {
            return None;
        }
        let id = read(s, p.left)?;
        if id.receiver == flat.receiver || !(id.key == "id" || id.key.ends_with("_id")) {
            return None;
        }
        let alias = s.get(p.right);
        let original = saved(s, branch, alias)?;
        let prefix = original.key.strip_suffix(id.key)?;
        if original.receiver != flat.receiver || !prefix.ends_with('_') || prefix.len() < 2 {
            return None;
        }
        let peer = Read {
            receiver: id.receiver,
            key: flat.key.strip_prefix(prefix)?,
        };
        if peer.key == id.key || !typed(s, &checks, peer) {
            return None;
        }
        let mut guards = checks
            .iter()
            .filter(|c| c.op == "!=" && read(s, c.left) == Some(peer));
        let literal = guards.next()?.right;
        (guards.next().is_none() && literal.kind() == "integer").then_some(Pair {
            flat,
            peer,
            alias,
            literal,
        })
    });
    let pair = links.next()?;
    links.next().is_none().then_some(pair)
}

pub(super) fn related(
    s: &Source<'_>,
    g: &mut Evidence,
    rows: &[Line<'_>],
    index: usize,
    before: &Line<'_>,
    after: &Line<'_>,
) -> Result<Option<(usize, String)>> {
    let (Some(old), Some(new)) = (before.tokens.last(), after.tokens.last()) else {
        return Ok(None);
    };
    if old.role.kind != "integer"
        || new.role != old.role
        || old.text == new.text
        || before.code[..old.column] != after.code[..new.column]
        || ![old.text, new.text]
            .iter()
            .all(|t| t.bytes().all(|c| c.is_ascii_digit()))
    {
        return Ok(None);
    }
    let Some(pair) = counterpart(s, rows[index].span().end) else {
        return Ok(None);
    };
    let literal = pair.literal;
    let i = literal.start_position().row;
    let other = &rows[i];
    if i == index
        || other.blocked
        || other.span().end != literal.end_byte()
        || ![old.text, new.text].contains(&s.get(literal))
    {
        return Err("the linked integer comparison has a different value or scope".into());
    }
    g.observe(
        "CodeFieldCorrespondence",
        &[
            ("source", pair.flat.receiver),
            ("field", pair.flat.key),
            ("alias", pair.alias),
            ("peer", pair.peer.receiver),
            ("target", pair.peer.key),
            ("line", &(i + 1).to_string()),
        ],
    )?;
    Ok(Some((
        i,
        format!(
            "{}{}",
            &s.text[other.offset..literal.start_byte()],
            new.text
        ),
    )))
}
