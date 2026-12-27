//! Project a second value over an existing Python dictionary comprehension.
//! A consumer can use the order of an existing key traversal in a call.
use super::{
    blocks::python_label,
    python::function,
    regression::public,
    tail::{assignment, declares, supported},
};
use crate::{evidence::Evidence, sha, source::*};
use tree_sitter::Node;

struct Map<'n> {
    statement: Node<'n>,
    key: Node<'n>,
    value: Node<'n>,
    row: Node<'n>,
    iteration: Node<'n>,
}

fn simple_read(s: &Source<'_>, n: Node<'_>, base: Option<&str>) -> bool {
    let object = match n.kind() {
        "attribute" => n.child_by_field_name("object"),
        "subscript"
            if n.named_child_count() == 2
                && n.child_by_field_name("subscript").is_some_and(|key| {
                    key.kind() == "string" && nodes(key, "interpolation").next().is_none()
                }) =>
        {
            n.child_by_field_name("value")
        }
        "identifier" => return base.is_none(),
        _ => return false,
    };
    object.is_some_and(|id| id.kind() == "identifier" && base.is_none_or(|name| s.get(id) == name))
}

fn parts<'n>(s: &Source<'_>, map: Node<'n>) -> Result<(Node<'n>, Node<'n>, Node<'n>)> {
    let parts = children(map);
    let [pair, iteration] = parts.as_slice() else {
        return Err("use one unfiltered dictionary comprehension".into());
    };
    let row = field(*iteration, "left")?;
    if map.kind() != "dictionary_comprehension"
        || pair.kind() != "pair"
        || iteration.kind() != "for_in_clause"
        || !s.get(*iteration).starts_with("for ")
        || row.kind() != "identifier"
        || !simple_read(s, field(*iteration, "right")?, None)
    {
        return Err("use one simple traversal over an existing collection".into());
    }
    Ok((*pair, row, *iteration))
}

fn local<'n>(s: &Source<'_>, g: &mut Evidence, f: Node<'n>, name: &str) -> Result<Node<'n>> {
    public(name)?;
    let id = g.one(
        &format!("local {name}"),
        nodes(f, "identifier").filter(|&id| s.get(id) == name && declares(id)),
    )?;
    let stmt = enclosing(id, "expression_statement").ok_or("expected a local assignment")?;
    if assignment(stmt).is_none_or(|(target, _)| target != id)
        || enclosing(stmt, "function_definition") != Some(f)
    {
        return Err(format!("expected one direct assignment to {name}"));
    }
    s.check_reachable(stmt)?;
    Ok(stmt)
}

fn index<'n>(s: &Source<'_>, g: &mut Evidence, f: Node<'n>, name: &str) -> Result<Map<'n>> {
    let statement = local(s, g, f, name)?;
    let (_, source) = assignment(statement).ok_or("missing map")?;
    let (pair, row, iteration) = parts(s, source)?;
    let key = field(pair, "key")?;
    if statement.parent() != Some(field(f, "body")?)
        || !simple_read(s, key, Some(s.get(row)))
        || s.get(row) == name
    {
        return Err("index directly by a field of the iteration variable".into());
    }
    Ok(Map {
        statement,
        key,
        value: field(pair, "value")?,
        row,
        iteration,
    })
}

fn unary<'n>(s: &'n Source<'_>, g: &mut Evidence, owner: Node<'_>, name: &str) -> Result<Node<'n>> {
    let f = function(s, g, public(name)?)?;
    let params = children(field(f, "parameters")?);
    if f.parent() != Some(s.root())
        || f == owner
        || !s.get(f).starts_with("def ")
        || !matches!(params.as_slice(), [p] if matches!(p.kind(), "identifier" | "typed_parameter"))
        || nodes(owner, "identifier").any(|id| s.get(id) == name && declares(id))
        || nodes(s.root(), "identifier").any(|id| {
            s.get(id) == name
                && declares(id)
                && id.parent() != Some(f)
                && enclosing(id, "function_definition").is_none()
        })
    {
        return Err(format!("expected an unshadowed unary function {name}"));
    }
    Ok(f)
}

fn same_domain(s: &Source<'_>, a: &Map<'_>, b: &Map<'_>) -> Result<()> {
    if a.statement.next_named_sibling() != Some(b.statement)
        || s.get(a.iteration) != s.get(b.iteration)
        || s.get(a.key) != s.get(b.key)
    {
        return Err("use adjacent indexes over the same keys and collection".into());
    }
    Ok(())
}

/// Both maps must retain their original domains. Permit lookup and
/// comparison, never a write through a subscript or an escaping alias.
fn reads_only(s: &Source<'_>, f: Node<'_>, name: &str, anchor: Node<'_>) -> bool {
    nodes(f, "identifier")
        .filter(|&id| s.get(id) == name && !python_label(id))
        .all(|id| {
            if id.start_byte() == anchor.start_byte() {
                return true;
            }
            if id.start_byte() < anchor.end_byte() {
                return false;
            }
            id.parent().is_some_and(|read| match read.kind() {
                "comparison_operator" => true,
                "subscript" if read.child_by_field_name("value") == Some(id) => {
                    let mut child = read;
                    while let Some(parent) = child.parent() {
                        if matches!(
                            parent.kind(),
                            "assignment"
                                | "augmented_assignment"
                                | "for_statement"
                                | "for_in_clause"
                        ) && parent.child_by_field_name("left") == Some(child)
                        {
                            return false;
                        }
                        if parent == f {
                            break;
                        }
                        child = parent;
                    }
                    true
                }
                _ => false,
            })
        })
}

pub(super) fn add(
    s: &Source<'_>,
    g: &mut Evidence,
    name: &str,
    original: &str,
    projector: &str,
    owner: &str,
) -> Result<Vec<Edit>> {
    let f = function(s, g, owner)?;
    supported(s, f)?;
    let source = index(s, g, f, original)?;
    let projection = unary(s, g, f, projector)?;
    public(name)?;
    let row = s.get(source.row);
    if [original, row, projector].contains(&name)
        || projector == row
        || !simple_read(s, source.value, Some(row))
    {
        return Err("use a fresh index and an existing field projection".into());
    }
    let key = s.get(source.key);
    let iteration = s.get(source.iteration);
    let output = format!("{name} = {{{key}: {projector}({row}) {iteration}}}");
    g.operands(
        &sha(&format!(
            "{}\n{output}\n{}",
            s.get(source.statement),
            s.get(projection)
        )),
        None,
    )?;
    g.observe(
        "CodeParallelIndex",
        &[
            ("index", name),
            ("original", original),
            ("key", key),
            ("projector", projector),
            ("iteration", iteration),
        ],
    )?;
    if nodes(f, "identifier").any(|id| s.get(id) == name && !python_label(id)) {
        let added = index(s, g, f, name)?;
        same_domain(s, &source, &added)?;
        if s.get(added.statement) != output {
            return Err("index name already in use".into());
        }
        return Ok(vec![]);
    }
    s.line(source.statement)?;
    let indent = s.indent(source.statement)?;
    Ok(vec![Edit::insert(
        source.statement.end_byte(),
        format!("\n{indent}{output}"),
    )])
}

/// Reuse the ordering of {x: original[x] for x in ...} in the record.
pub(super) fn pair(
    s: &Source<'_>,
    g: &mut Evidence,
    record: &str,
    name: &str,
    original: &str,
    owner: &str,
) -> Result<Vec<Edit>> {
    let f = function(s, g, owner)?;
    supported(s, f)?;
    let source = index(s, g, f, original)?;
    let added = index(s, g, f, name)?;
    same_domain(s, &source, &added)?;
    if !reads_only(s, f, original, source.statement) || !reads_only(s, f, name, added.statement) {
        return Err("the indexes must be read-only within this function".into());
    }
    let stmt = local(s, g, f, record)?;
    let (_, value) = assignment(stmt).ok_or("missing record")?;
    if value.kind() != "dictionary" || stmt.start_byte() < added.statement.end_byte() {
        return Err("build the record after both indexes".into());
    }
    let selection = g.one(
        "existing key traversal",
        children(value)
            .into_iter()
            .filter_map(|item| item.child_by_field_name("value"))
            .filter(|&n| {
                n.kind() == "dictionary_comprehension"
                    && nodes(n, "subscript").any(|read| s.is(read, "value", original))
            }),
    )?;
    let (pair, id, iteration) = parts(s, selection)?;
    let x = s.get(id);
    if [record, name, original].contains(&x)
        || !s.is(pair, "key", x)
        || !s.is(pair, "value", &format!("{original}[{x}]"))
    {
        return Err("expected the loop key and its corresponding index entry".into());
    }
    let consumer = stmt
        .next_named_sibling()
        .ok_or("expected a record consumer")?;
    s.check_reachable(consumer)?;
    let operand = g.one(
        "single argument consuming the record",
        nodes(consumer, "call")
            .filter(|&call| enclosing(call, "function_definition") == Some(f))
            .filter_map(|call| call.child_by_field_name("arguments"))
            .filter(|args| args.named_child_count() == 1)
            .filter_map(|args| args.named_child(0))
            .filter(|&arg| {
                s.get(arg) == record
                    || (arg.kind() == "list"
                        && arg.named_child(0).is_some_and(|head| s.get(head) == record))
            }),
    )?;
    let call = enclosing(operand, "call").ok_or("missing call")?;
    let callee = public(s.get(field(call, "function")?))?;
    let declaration = unary(s, g, f, callee)?;
    let order = s.get(iteration);
    let replacement = format!("[{record}, [{name}[{x}] {order}]]");
    g.operands(
        &sha(&format!(
            "{}\n{}\n{}\n{}\n{replacement}",
            s.get(source.statement),
            s.get(added.statement),
            s.get(stmt),
            s.get(declaration)
        )),
        None,
    )?;
    g.observe(
        "CodeOrderedLookup",
        &[
            ("record", record),
            ("index", name),
            ("original", original),
            ("callee", callee),
            ("iteration", order),
        ],
    )?;
    if s.get(operand) == replacement {
        return Ok(vec![]);
    }
    if s.get(operand) != record {
        return Err("the call already combines this record with another value".into());
    }
    Ok(vec![Edit::replace(operand, replacement)])
}
