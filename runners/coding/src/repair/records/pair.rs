//! Two assertions against the same unmodified parameter give the order
//! of the missing fields. The observed collection stays inside the test.
use super::{children, identifier, nodes, Node, Source};
use crate::operations::python_declaration;
use std::collections::BTreeSet;

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Pair {
    pub example: String,
    pub attributes: usize,
    pub reduction: usize,
    pub receiver: String,
    pub count: String,
    pub total: String,
    pub factory: String,
    pub module: String,
}

fn one<T>(mut items: impl Iterator<Item = T>) -> Option<T> {
    let first = items.next()?;
    items.next().is_none().then_some(first)
}

fn direct<'a>(s: &Source<'_>, node: Node<'a>, name: &str) -> Option<Node<'a>> {
    (node.kind() == "call" && s.is(node, "function", name))
        .then(|| node.child_by_field_name("arguments"))?
}

fn simple<'s>(s: &Source<'s>, n: Node<'_>) -> Option<&'s str> {
    (n.kind() == "identifier").then(|| identifier(s.get(n)).ok())?
}

fn single_binding<'a>(s: &Source<'_>, scope: Node<'a>, id: &str) -> Option<Node<'a>> {
    one(nodes(scope, "identifier").filter(|n| s.get(*n) == id && python_declaration(*n)))
}

fn assignment<'a>(s: &Source<'_>, body: Node<'a>, id: &str, before: usize) -> Option<Node<'a>> {
    let left = single_binding(s, body, id)?;
    let assign = left.parent()?;
    let statement = assign.parent()?;
    (assign.kind() == "assignment"
        && assign.child_by_field_name("left") == Some(left)
        && statement.kind() == "expression_statement"
        && statement.parent() == Some(body)
        && assign.end_byte() <= before)
        .then(|| assign.child_by_field_name("right"))?
}

fn collection<'s>(s: &Source<'s>, length: Node<'_>, total: Node<'_>) -> Option<&'s str> {
    let len = direct(s, length, "len")?;
    let item = simple(s, one(children(len).into_iter())?)?;
    let sum = direct(s, total, "sum")?;
    if sum.kind() == "argument_list" {
        return (simple(s, one(children(sum).into_iter())?)? == item).then_some(item);
    }
    let [value, clause] = children(sum)[..] else {
        return None;
    };
    let name = simple(s, value)?;
    if sum.kind() != "generator_expression"
        || clause.kind() != "for_in_clause"
        || !s.is(clause, "right", item)
        || name == "_"
    {
        return None;
    }
    let pattern = clause.child_by_field_name("left")?;
    let parts = if pattern.kind() == "pattern_list" {
        children(pattern)
    } else {
        vec![pattern]
    };
    (parts.iter().all(|n| simple(s, *n).is_some())
        && parts.iter().filter(|n| s.get(**n) == name).count() == 1)
        .then_some(item)
}

fn assertion<'a>(s: &Source<'_>, stmt: Node<'a>) -> Option<[Node<'a>; 3]> {
    if stmt.kind() != "expression_statement" {
        return None;
    }
    let args = direct(s, stmt.named_child(0)?, "self.assertEqual")?;
    let [fields, expected] = children(args)[..] else {
        return None;
    };
    if fields.kind() != "tuple" || expected.kind() != "identifier" {
        return None;
    }
    let [first, second] = children(fields)[..] else {
        return None;
    };
    Some([first, second, expected])
}

/// Require a direct assertion in a failing test or one of its helpers.
/// An unused method in another test class cannot specify a repair.
pub(super) fn read(
    s: &Source<'_>,
    file: &str,
    class: &str,
    failed: &BTreeSet<&str>,
    missing: &str,
) -> Option<Pair> {
    let owner = one(nodes(s.root(), "class_definition").filter(|c| s.is(*c, "name", class)))?;
    if owner.parent() != Some(s.root())
        || !s.is(owner, "superclasses", "(unittest.TestCase)")
        || nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "identifier")
            .any(|id| matches!(s.get(id), "len" | "sum") && python_declaration(id))
    {
        return None;
    }
    let methods: Vec<_> = children(owner.child_by_field_name("body")?)
        .into_iter()
        .filter(|m| m.kind() == "function_definition")
        .collect();
    let names: BTreeSet<_> = methods
        .iter()
        .filter_map(|m| m.child_by_field_name("name").map(|n| s.get(n)))
        .collect();
    if names.len() != methods.len() || !failed.is_subset(&names) || names.contains("assertEqual") {
        return None;
    }
    let (method, [a, b, arg]) = one(methods
        .iter()
        .flat_map(|m| {
            m.child_by_field_name("body")
                .into_iter()
                .flat_map(children)
                .filter_map(|stmt| assertion(s, stmt))
                .map(|args| (*m, args))
        })
        .filter(|(_, [first, _, _])| s.is(*first, "attribute", missing)))?;
    let body = method.child_by_field_name("body")?;
    let helper = simple(s, method.child_by_field_name("name")?)?;
    let call = format!("self.{helper}");
    if !methods.iter().any(|m| {
        m.child_by_field_name("name")
            .is_some_and(|n| failed.contains(s.get(n)))
            && (*m == method
                || nodes(*m, "call")
                    .any(|n| s.is(n, "function", &call) && s.check_reachable(n).is_ok()))
    }) {
        return None;
    }
    let receiver = simple(s, a.child_by_field_name("object")?)?;
    let count = simple(s, a.child_by_field_name("attribute")?)?;
    let total = simple(s, b.child_by_field_name("attribute")?)?;
    let expected = simple(s, arg)?;
    let params = method.child_by_field_name("parameters")?;
    if !s.is(b, "object", receiver)
        || expected == "self"
        || !params.named_child(0).is_some_and(|p| s.get(p) == "self")
        || single_binding(s, method, expected)?.parent() != Some(params)
        || nodes(body, "identifier").any(|n| s.get(n) == "self" && python_declaration(n))
    {
        return None;
    }
    let [length, sum, _] = one(children(body)
        .into_iter()
        .filter_map(|stmt| assertion(s, stmt))
        .filter(|[_, _, other]| *other != arg && s.get(*other) == expected))?;
    s.check_reachable(a).ok()?;
    s.check_reachable(length).ok()?;
    let measured = collection(s, length, sum)?;
    if [receiver, expected, "self"].contains(&measured) {
        return None;
    }
    assignment(s, body, measured, length.start_byte())?;
    let init = assignment(s, body, receiver, a.start_byte())?;
    let factory = simple(s, init.child_by_field_name("function")?)?;
    let member = single_binding(s, s.root(), factory)?.parent()?;
    let import = member.parent()?;
    if init.kind() != "call"
        || s.get(member) != factory
        || import.kind() != "import_from_statement"
        || import.parent() != Some(s.root())
        || import.end_byte() > owner.start_byte()
    {
        return None;
    }
    let module = s.get(import.child_by_field_name("module_name")?);
    if !module.split('.').all(|name| identifier(name).is_ok()) {
        return None;
    }
    Some(Pair {
        example: file.into(),
        attributes: a.start_position().row + 1,
        reduction: length.start_position().row + 1,
        receiver: receiver.into(),
        count: count.into(),
        total: total.into(),
        factory: factory.into(),
        module: module.into(),
    })
}
