//! Derive key membership from a mapping's own containment protocol.
//! Refresh selects the same key that the write must update.
use super::*;
use crate::repair::guards::roles::{lookup, refresh};

pub(super) fn requested(rule: &str, ticket: &str) -> bool {
    let heading = ticket
        .lines()
        .next()
        .unwrap_or_default()
        .to_ascii_lowercase();
    let words: Vec<_> = heading
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|w| !w.is_empty())
        .collect();
    if words.iter().any(|&w| {
        matches!(
            w,
            "not"
                | "never"
                | "avoid"
                | "except"
                | "stop"
                | "disable"
                | "ignore"
                | "don"
                | "unchanged"
                | "preserve"
                | "without"
        )
    }) {
        return false;
    }
    let mentions = |items: &[&str]| items.iter().any(|s| words.contains(s));
    match rule {
        "read_nullable_entry" => {
            mentions(&["none", "null"])
                && mentions(&["stored", "present", "existing"])
                && mentions(&["missing", "absent", "default", "read", "get"])
        }
        "update_existing_entry" => {
            mentions(&["update", "overwrite", "replace", "refresh"])
                && mentions(&["existing", "exists", "present", "already"])
                && mentions(&["key", "keys", "value", "values", "entry", "entries"])
        }
        "test_stored_key" => {
            mentions(&["fix", "handle", "accept", "support", "recognize"])
                && mentions(&["falsy", "falsey", "false", "empty", "zero", "none", "null"])
                && mentions(&["key", "keys", "value", "values", "entry", "entries"])
        }
        _ => false,
    }
}

fn statements(f: Node<'_>) -> Option<Vec<Node<'_>>> {
    let mut body = suite(f.child_by_field_name("body")?);
    if body.first().is_some_and(|v| {
        v.kind() == "expression_statement" && v.named_child(0).is_some_and(|s| s.kind() == "string")
    }) {
        body.remove(0);
    }
    Some(body)
}

fn parameter<'s>(s: &Source<'s>, f: Node<'_>, position: usize) -> Option<&'s str> {
    let item = *children(f.child_by_field_name("parameters")?).get(position)?;
    let id = match item.kind() {
        "identifier" => item,
        "typed_parameter" => item.named_child(0)?,
        _ => return None,
    };
    let name = s.get(id);
    (argument(s, f, name)? == id && stable(s, f.child_by_field_name("body")?, name)).then_some(name)
}

/// A shared receiver alone does not establish mapping semantics. Look for
/// a real OrderedDict and direct membership on that particular field.
fn storage(s: &Source<'_>, methods: Node<'_>, store: &str) -> Option<Vec<(&'static str, usize)>> {
    let class = methods.parent()?;
    if class.kind() != "class_definition"
        || class.parent()? != s.root()
        || s.get(class).len() > 65536
    {
        return None;
    }
    let init = state::method(s, methods, "__init__")?;
    let declaration = unique(nodes(methods, "assignment").filter(|&n| s.is(n, "left", store)))?;
    let rhs = declaration.child_by_field_name("right")?;
    if declaration.parent()?.parent()? != init.child_by_field_name("body")?
        || rhs.kind() != "call"
        || !children(rhs.child_by_field_name("arguments")?).is_empty()
        || !imported(
            s,
            rhs.child_by_field_name("function")?,
            "collections",
            "OrderedDict",
        )
        || nodes(methods, "augmented_assignment").any(|n| s.is(n, "left", store))
        || nodes(methods, "delete_statement")
            .any(|n| n.named_child(0).is_some_and(|v| s.get(v) == store))
    {
        return None;
    }
    let contains = state::method(s, methods, "__contains__")?;
    let key = parameter(s, contains, 1)?;
    let [ret] = statements(contains)?[..] else {
        return None;
    };
    let cmp = ret.named_child(0)?;
    if ret.kind() != "return_statement"
        || cmp.kind() != "comparison_operator"
        || cmp.child_count() != 3
        || s.get(cmp.child(0)?) != key
        || s.get(cmp.child(1)?) != "in"
        || s.get(cmp.child(2)?) != store
    {
        return None;
    }
    Some(vec![
        ("ordered mapping", line(declaration)),
        ("key membership", line(ret)),
    ])
}

fn writer(s: &Source<'_>, methods: Node<'_>, f: Node<'_>) -> Option<usize> {
    let setter = state::method(s, methods, "__setitem__")?;
    if f == setter {
        return Some(line(f));
    }
    let [stmt] = statements(setter)?[..] else {
        return None;
    };
    let call = stmt.named_child(0)?;
    let [key, value] = children(call.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    if stmt.kind() != "expression_statement"
        || call.kind() != "call"
        || state::member(s, call.child_by_field_name("function")?)?
            != s.get(f.child_by_field_name("name")?)
        || s.get(key) != parameter(s, setter, 1)?
        || s.get(value) != parameter(s, setter, 2)?
    {
        return None;
    }
    Some(line(stmt))
}

pub(super) fn write(s: &Source<'_>, branch: Node<'_>) -> Option<Rewrite> {
    let cond = branch.child_by_field_name("condition")?;
    let (map, k) = lookup(s, cond)?;
    state::member(s, map)?;
    let store = s.get(map);
    let f = enclosing(branch, "function_definition")?;
    let methods = f.parent()?;
    if !plain_scope(s, f)
        || statements(f)? != [branch]
        || state::method(s, methods, s.get(f.child_by_field_name("name")?))? != f
        || children(f.child_by_field_name("parameters")?).len() != 3
        || children(branch).len() != 3
    {
        return None;
    }
    let key = parameter(s, f, 1)?;
    let payload = parameter(s, f, 2)?;
    if s.get(k) != key || key == payload {
        return None;
    }
    let mut supports = storage(s, methods, store)?;
    supports.push(("key and value arguments", writer(s, methods, f)?));
    let yes = suite(branch.child_by_field_name("consequence")?);
    let alt = branch.child_by_field_name("alternative")?;
    let no = suite(alt.child_by_field_name("body")?);
    let add = *no.first()?;
    simple(s, add)?;
    let assignment = add.named_child(0)?;
    let sub = assignment.child_by_field_name("left")?;
    if alt.kind() != "else_clause"
        || add.kind() != "expression_statement"
        || assignment.kind() != "assignment"
        || assignment.child_count() != 3
        || sub.kind() != "subscript"
        || !s.is(sub, "value", store)
        || !s.is(sub, "subscript", key)
        || !s.is(assignment, "right", payload)
    {
        return None;
    }
    let touch = *yes.last()?;
    simple(s, touch)?;
    if touch.kind() != "expression_statement" || !refresh(s, touch.named_child(0)?, store, key) {
        return None;
    }
    supports.extend([
        ("write on insertion", line(add)),
        ("refresh on update", line(touch)),
    ]);
    let mut edits = vec![Edit::replace(cond, format!("{key} in {store}"))];
    let rule = match yes.as_slice() {
        [write, _] if s.get(*write) == s.get(add) => {
            supports.push(("write on update", line(*write)));
            "test_stored_key"
        }
        [_] => {
            let replacement = format!(
                "{}{}{}{}",
                s.get(add),
                newline(s),
                s.indent(touch).ok()?,
                s.get(touch)
            );
            edits.push(Edit::replace(touch, replacement));
            "update_existing_entry"
        }
        _ => return None,
    };
    Some(Rewrite {
        rule,
        value: store.to_owned(),
        line: line(branch),
        supports,
        edits,
    })
}

/// Read and subscript share a single absence policy. The lookup must
/// default to None, and the reader must return its caller's fallback
/// unchanged. Never rewrite an unrelated test on the same value.
fn absence<'n>(s: &Source<'_>, branch: Node<'n>, name: &str, negated: bool) -> Option<Node<'n>> {
    let test = branch.child_by_field_name("condition")?;
    (branch.kind() == "if_statement"
        && branch.child_by_field_name("alternative").is_none()
        && test.kind() == "comparison_operator"
        && test.child_count() == 3
        && s.get(test.child(0)?) == name
        && s.get(test.child(1)?) == if negated { "is not" } else { "is" }
        && test.child(2)?.kind() == "none")
        .then_some(test)
}

fn returned(s: &Source<'_>, stmt: Node<'_>, name: &str) -> bool {
    stmt.kind() == "return_statement"
        && stmt.named_child_count() == 1
        && stmt.named_child(0).is_some_and(|n| s.get(n) == name)
}

pub(super) fn read(s: &Source<'_>, branch: Node<'_>) -> Option<Rewrite> {
    let get_item = enclosing(branch, "function_definition")?;
    if !s.is(get_item, "name", "__getitem__") {
        return None;
    }
    let methods = get_item.parent()?;
    if state::method(s, methods, "__getitem__")? != get_item
        || !plain_scope(s, get_item)
        || children(get_item.child_by_field_name("parameters")?).len() != 2
    {
        return None;
    }
    let key = parameter(s, get_item, 1)?;
    let [access, fail, send] = statements(get_item)?[..] else {
        return None;
    };
    let (holding, delegate) = plain_assignment(access)?;
    if fail != branch
        || !s.is(delegate, "function", "self.get")
        || s.get(one_arg(delegate)?) != key
        || !returned(s, send, s.get(holding))
    {
        return None;
    }
    let test = absence(s, fail, s.get(holding), false)?;
    let [error] = suite(fail.child_by_field_name("consequence")?)[..] else {
        return None;
    };
    let exception = error.named_child(0)?;
    if error.kind() != "raise_statement"
        || !s.is(exception, "function", "KeyError")
        || s.get(one_arg(exception)?) != key
        || !edits::builtin_at(s, "KeyError", error)
    {
        return None;
    }

    let get = state::method(s, methods, "get")?;
    if !plain_scope(s, get) {
        return None;
    }
    let param = parameter(s, get, 1)?;
    let [_, _, fallback] = children(get.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    let default = fallback.child_by_field_name("name")?;
    if !matches!(
        fallback.kind(),
        "default_parameter" | "typed_default_parameter"
    ) || !s.is(fallback, "value", "None")
        || !stable(s, get.child_by_field_name("body")?, s.get(default))
    {
        return None;
    }
    let [load, found, miss] = statements(get)?[..] else {
        return None;
    };
    let (item, call) = plain_assignment(load)?;
    let (map, slot) = lookup(s, call)?;
    state::member(s, map)?;
    let store = s.get(map);
    if s.get(slot) != param || !returned(s, miss, s.get(default)) {
        return None;
    }
    let check = absence(s, found, s.get(item), true)?;
    let [touch, hit] = suite(found.child_by_field_name("consequence")?)[..] else {
        return None;
    };
    if touch.kind() != "expression_statement"
        || !refresh(s, touch.named_child(0)?, store, param)
        || !returned(s, hit, s.get(item))
    {
        return None;
    }
    let mut supports = storage(s, methods, store)?;
    supports.extend([
        ("delegated read", line(access)),
        ("mapping lookup", line(load)),
        ("value check", line(found)),
        ("fallback", line(miss)),
        ("missing key", line(error)),
        ("refresh on read", line(touch)),
    ]);
    Some(Rewrite {
        rule: "read_nullable_entry",
        value: store.to_owned(),
        line: line(branch),
        supports,
        edits: vec![
            Edit::replace(test, format!("{key} not in {store}")),
            Edit::replace(check, format!("{param} in {store}")),
        ],
    })
}
