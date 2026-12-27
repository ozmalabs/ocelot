//! Add one neighbour to a Python sequence, suite or addition. Match the
//! existing operand, never the rest of an unrelated statement or computation.
use super::{
    examples::{self, Pattern},
    methods, optional, python,
};
use crate::{evidence::Evidence, source::*};
use std::collections::BTreeSet;
use tree_sitter::Node;

fn sequence(node: Node<'_>) -> bool {
    matches!(node.kind(), "list" | "tuple")
}

fn plain<'s>(s: &Source<'s>, n: Node<'_>) -> Option<&'s str> {
    let raw = s.get(n);
    let value = raw.get(1..raw.len().checked_sub(1)?)?;
    (n.kind() == "string" && !value.contains(['\\', '\'', '"']) && optional::quoted(s, n, value))
        .then_some(value)
}

fn scoped(n: Node<'_>, owner: Node<'_>) -> bool {
    examples::local(n, owner)
        && !std::iter::successors(n.parent(), |p| p.parent())
            .take_while(|p| *p != owner)
            .any(|p| {
                matches!(
                    p.kind(),
                    "interpolation"
                        | "generator_expression"
                        | "list_comprehension"
                        | "set_comprehension"
                        | "dictionary_comprehension"
                )
            })
}

pub(super) fn item(
    s: &Source<'_>,
    g: &mut Evidence,
    owner: &str,
    anchor: &str,
    value: &str,
) -> Result<Vec<Edit>> {
    identifier(anchor)?;
    identifier(value)?;
    if anchor == value {
        return Err("name a different item to insert".into());
    }
    let f = python::function(s, g, owner)?;
    let at = g.one(
        "string item in a tuple or list",
        nodes(field(f, "body")?, "string").filter(|&n| {
            optional::quoted(s, n, anchor) && n.parent().is_some_and(sequence) && scoped(n, f)
        }),
    )?;
    s.check_reachable(at)?;
    let list = at.parent().ok_or("expected an enclosing sequence")?;
    let items = children(list);
    if items.iter().any(|&n| plain(s, n).is_none()) {
        return Err("use a sequence of plain strings without comments or unpacking".into());
    }
    // A parallel argument (for instance, a second set of field names)
    // cannot already claim the value we are about to insert.
    if let Some(args) = list.parent().filter(|p| p.kind() == "argument_list") {
        if children(args)
            .into_iter()
            .filter(|&a| a != list && sequence(a))
            .any(|a| children(a).iter().any(|&n| optional::quoted(s, n, value)))
        {
            return Err("item already belongs to another argument".into());
        }
    }
    let found = items
        .iter()
        .copied()
        .filter(|&n| optional::quoted(s, n, value))
        .collect::<Vec<_>>();
    if !found.is_empty() {
        if found.len() == 1 && at.next_named_sibling() == Some(found[0]) {
            return Ok(vec![]);
        }
        return Err("item already occurs elsewhere in the sequence".into());
    }
    let quote = &s.get(at)[..1];
    let multiline = list.start_position().row != list.end_position().row;
    let gap = if multiline {
        format!("\n{}", s.indent(at)?)
    } else {
        " ".into()
    };
    let end = at.end_byte();
    // The comma of a one-element tuple separates its two elements now.
    let singleton = list.kind() == "tuple" && items.len() == 1 && !multiline;
    let stop = if singleton {
        at.next_sibling()
            .filter(|n| n.kind() == ",")
            .ok_or("expected tuple separator")?
            .end_byte()
    } else {
        end
    };
    Ok(vec![Edit {
        range: end..stop,
        value: format!(",{gap}{quote}{value}{quote}"),
    }])
}

fn plus(s: &Source<'_>, n: Node<'_>) -> bool {
    n.kind() == "binary_operator" && s.is(n, "operator", "+")
}

struct Position<'a> {
    peers: Vec<Node<'a>>,
    next: Option<Node<'a>>,
    gap: String,
}

fn suite<'a>(s: &Source<'_>, at: Node<'a>) -> Result<Position<'a>> {
    let statement = methods::statement(at)?;
    s.line(statement)?;
    let block = statement
        .parent()
        .filter(|b| b.kind() == "block")
        .ok_or("expected a function suite")?;
    let call = |n: Node<'a>| {
        n.named_child(0).filter(|c| {
            n.kind() == "expression_statement" && n.named_child_count() == 1 && c.kind() == "call"
        })
    };
    Ok(Position {
        peers: children(block).into_iter().filter_map(call).collect(),
        next: statement.next_named_sibling().and_then(call),
        gap: format!("\n{}", s.indent(statement)?),
    })
}

fn sum<'a>(s: &Source<'_>, at: Node<'a>) -> Result<Position<'a>> {
    let parent = at
        .parent()
        .filter(|&p| plus(s, p))
        .ok_or("expected a term of an addition")?;
    let left = field(parent, "left")?;
    let right = field(parent, "right")?;
    let gap = &s.text[left.end_byte()..right.start_byte()];
    if gap.trim() != "+" {
        return Err("the addition contains a comment or line continuation".into());
    }
    // Python groups a + b + c as (a + b) + c. Stay inside the same
    // chain, stopping at explicit parentheses and other operators.
    let mut expr = parent;
    while let Some(p) = expr.parent().filter(|&p| plus(s, p)) {
        expr = p;
    }
    let mut peers = Vec::new();
    while plus(s, expr) {
        peers.push(field(expr, "right")?);
        expr = field(expr, "left")?;
    }
    peers.push(expr);
    peers.reverse();
    let pos = peers
        .iter()
        .position(|&p| p == at)
        .ok_or("expected a direct addend")?;
    Ok(Position {
        next: peers.get(pos + 1).copied(),
        peers,
        gap: gap.to_owned(),
    })
}

pub(super) fn expression(
    s: &Source<'_>,
    g: &mut Evidence,
    owner: &str,
    kind: &str,
    anchor: &str,
    value: &str,
    options: &[&str],
) -> Result<Vec<Edit>> {
    let variables = match options {
        [] => vec![],
        ["varying", names @ ..] => super::conjunction(names)?,
        _ => {
            return Err("use varying followed by the identifiers common to both expressions".into())
        }
    };
    let a = Source::parse("anchor.py", anchor)?;
    let b = Source::parse("addition.py", value)?;
    let input = Pattern::parse(&a, anchor, &variables)?;
    let output = Pattern::parse(&b, value, &variables)?;
    let call = kind == "call";
    for pattern in [&input, &output] {
        if !(pattern.kind() == "call"
            || !call && matches!(pattern.kind(), "subscript" | "attribute"))
        {
            return Err(
                "use standalone calls or simple terms (calls, attributes or subscripts)".into(),
            );
        }
    }
    let f = python::function(s, g, owner)?;
    let at = g.one(
        &format!("{kind} in {owner}"),
        nodes(field(f, "body")?, input.kind()).filter(|&n| {
            scoped(n, f)
                && n.parent().is_some_and(|p| {
                    if call {
                        p.kind() == "expression_statement"
                    } else {
                        plus(s, p)
                    }
                })
                && input.captures(s, n).is_some()
        }),
    )?;
    s.check_reachable(at)?;
    let mapping = input.captures(s, at).ok_or("lost insertion operands")?;
    if mapping.values().collect::<BTreeSet<_>>().len() != mapping.len() {
        return Err("distinct demonstrated operands refer to one identifier".into());
    }
    let bound = serde_json::to_string(&mapping).map_err(|e| e.to_string())?;
    g.operands(&crate::sha(&bound), None)?;
    let pos = if call { suite(s, at)? } else { sum(s, at)? };
    // Keep a declaration in a literal sequence separate from a use as a
    // lookup key. A different default or quoting of a key still conflicts.
    let keys = &strings(&b, b.root()) - &strings(&a, a.root());
    let mut complete = false;
    for peer in pos.peers {
        if output.captures(s, peer).as_ref() == Some(&mapping) {
            if pos.next != Some(peer) || peer == at {
                return Err("requested expression already appears at another position".into());
            }
            complete = true;
        } else if !keys.is_empty() && !strings(s, peer).is_disjoint(&keys) {
            return Err("a neighbouring expression already uses a requested string".into());
        }
    }
    if complete {
        Ok(vec![])
    } else {
        Ok(vec![Edit::insert(
            at.end_byte(),
            pos.gap + &output.instantiate(&mapping)?,
        )])
    }
}

fn strings<'s>(s: &Source<'s>, expr: Node<'_>) -> BTreeSet<(bool, &'s str)> {
    nodes(expr, "string")
        .filter_map(|n| Some((n.parent().is_some_and(sequence), plain(s, n)?)))
        .collect()
}
