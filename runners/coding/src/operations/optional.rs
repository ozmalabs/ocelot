//! Keep optional test dependencies out of collection. Work only on direct
//! importorskip bindings and simple attribute aliases whose users are visible.
use super::{methods, python};
use crate::{evidence::Evidence, source::*};
use std::collections::BTreeMap;
use tree_sitter::Node;

pub(super) fn quoted(s: &Source<'_>, node: Node<'_>, value: &str) -> bool {
    node.kind() == "string"
        && ["'", "\""]
            .iter()
            .any(|q| s.get(node) == format!("{q}{value}{q}"))
}

fn inside(n: Node<'_>, parent: Node<'_>) -> bool {
    n.start_byte() >= parent.start_byte() && n.end_byte() <= parent.end_byte()
}

fn entry(body: Node<'_>) -> Result<Node<'_>> {
    let mut statements = children(body).into_iter().filter(|n| n.kind() != "comment");
    let first = statements.next().ok_or("empty function")?;
    if first.kind() == "expression_statement"
        && first
            .named_child(0)
            .is_some_and(|n| n.kind() == "string" && nodes(n, "interpolation").next().is_none())
    {
        statements
            .next()
            .ok_or_else(|| "no statement after docstring".into())
    } else {
        Ok(first)
    }
}

pub(super) fn defer(
    s: &Source<'_>,
    g: &mut Evidence,
    module: &str,
    name: &str,
    member: Option<&str>,
) -> Result<Vec<Edit>> {
    methods::reference(module)?;
    identifier(name)?;
    if let Some(alias) = member {
        identifier(alias)?;
    }
    if name == "pytest" || member == Some(name) || member == Some("pytest") {
        return Err("need distinct optional dependency names".into());
    }
    let selected = |n: Node<'_>| s.get(n) == name || member == Some(s.get(n));
    let mut imports = Vec::new();
    let mut aliases = Vec::new();
    for assign in nodes(s.root(), "assignment") {
        let lhs = field(assign, "left")?;
        if !selected(lhs) {
            continue;
        }
        let stmt = methods::statement(assign)?;
        let rhs = field(assign, "right")?;
        if s.get(lhs) == name {
            if rhs.kind() != "call" || !s.is(rhs, "function", "pytest.importorskip") {
                return Err(format!("conflicting assignment to {name}"));
            }
            let arguments = children(field(rhs, "arguments")?);
            if !matches!(arguments.as_slice(),[only] if quoted(s,*only,module)) {
                return Err(format!("expected an optional import of {module}"));
            }
            imports.push(stmt);
        } else if s.get(rhs) == format!("{name}.{}", s.get(lhs)) {
            aliases.push(stmt);
        } else {
            return Err("unexpected optional member binding".into());
        }
        if children(assign).len() != 2 || s.get(stmt).contains('\n') {
            return Err("expected a simple one-line binding".into());
        }
    }
    // Every use must be attributable to a top-level function body. Refuse
    // shadowing, default arguments, unrelated module reads and class bodies.
    let mut users = BTreeMap::new();
    let mut member_users = std::collections::BTreeSet::new();
    for id in nodes(s.root(), "identifier").filter(|id| selected(*id)) {
        if imports.iter().chain(&aliases).any(|stmt| inside(id, *stmt)) {
            continue;
        }
        let parent = id.parent().ok_or("missing identifier parent")?;
        if parent.child_by_field_name("attribute") == Some(id)
            || (parent.kind() == "keyword_argument"
                && parent.child_by_field_name("name") == Some(id))
        {
            continue;
        }
        if parent.child_by_field_name("object") != Some(id)
            && parent.child_by_field_name("function") != Some(id)
        {
            return Err(format!(
                "expected a direct call or attribute use of {}",
                s.get(id)
            ));
        }
        let user = std::iter::successors(id.parent(), |p| p.parent())
            .filter(|p| p.kind() == "function_definition")
            .last()
            .ok_or("optional dependency used outside a function")?;
        let body = field(user, "body")?;
        let plain = user.parent().is_some_and(|n| {
            n == s.root() || n.kind() == "decorated_definition" && n.parent() == Some(s.root())
        });
        if !plain || !inside(id, body) || enclosing(id, "class_definition").is_some() {
            return Err("expected a top-level function body to consume the dependency".into());
        }
        if member == Some(s.get(id)) {
            member_users.insert(body.start_byte());
        }
        users.insert(user.start_byte(), body);
    }
    for body in users.values() {
        let user = body.parent().ok_or("missing consuming function")?;
        if nodes(user, "identifier").any(|node| {
            s.get(node) == "pytest"
                && !node
                    .parent()
                    .is_some_and(|p| p.child_by_field_name("object") == Some(node))
        }) {
            return Err("pytest could be shadowed in a consumer".into());
        }
    }
    if users.is_empty() {
        return Err("optional dependency has no consuming function".into());
    }
    g.exact(
        "optional dependency consumers",
        users.values().copied(),
        users.len(),
    )?;
    let global = imports.iter().any(|item| item.parent() == Some(s.root()));
    let count = if global { 1 } else { users.len() };
    g.exact("optional import", imports.iter().copied(), count)?;
    if member.is_some() {
        if member_users.is_empty() {
            return Err("the optional member is unused".into());
        }
        let copies = if global { 1 } else { member_users.len() };
        g.exact("optional member", aliases.iter().copied(), copies)?;
    }
    let mut edits = vec![];
    if !global {
        for body in users.values() {
            let first = entry(*body)?;
            if !imports.contains(&first)
                || member_users.contains(&body.start_byte())
                    && !first
                        .next_named_sibling()
                        .is_some_and(|n| aliases.contains(&n))
            {
                return Err("optional bindings must lead every consuming function".into());
            }
        }
        return Ok(edits);
    }
    if aliases
        .first()
        .is_some_and(|n| n.parent() != Some(s.root()) || n.start_byte() < imports[0].end_byte())
    {
        return Err("expected a module binding after the optional import".into());
    }
    for stmt in imports.iter().chain(&aliases) {
        edits.push(Edit {
            range: s.line(*stmt)?,
            value: String::new(),
        });
    }
    for body in users.values() {
        let first = entry(*body)?;
        let indent = s.indent(first)?;
        let mut text = String::new();
        let needed = aliases
            .iter()
            .filter(|_| member_users.contains(&body.start_byte()));
        for stmt in imports.iter().chain(needed) {
            text.push_str(s.get(*stmt));
            text.push('\n');
            text.push_str(indent);
        }
        edits.push(Edit::insert(first.start_byte(), text));
    }
    Ok(edits)
}

// Open a disclosure only if the target is hidden. Never toggle an already
// accessible control out of view on a wider screen.
pub(super) fn expand(
    s: &Source<'_>,
    g: &mut Evidence,
    button: &str,
    selector: &str,
    owner: &str,
    verify: Option<[&str; 3]>,
) -> Result<Vec<Edit>> {
    let function = python::function(s, g, owner)?;
    let calls = nodes(field(function, "body")?, "call").filter(|call| {
        enclosing(*call, "function_definition") == Some(function)
            && call.child_by_field_name("function").is_some_and(|access| {
                access.kind() == "attribute"
                    && s.is(access, "attribute", "locator")
                    && access
                        .child_by_field_name("object")
                        .is_some_and(|o| o.kind() == "identifier")
            })
            && call.child_by_field_name("arguments").is_some_and(
                |args| matches!(children(args).as_slice(), [one] if quoted(s,*one,selector)),
            )
            && call.parent().is_some_and(|attr| {
                attr.kind() == "attribute"
                    && s.is(attr, "attribute", "click")
                    && attr.parent().is_some_and(|outer| {
                        outer.kind() == "call" && s.is(outer, "arguments", "()")
                    })
            })
    });
    let locator = g.one("first click on the selected control", calls.take(1))?;
    let stmt = methods::statement(
        locator
            .parent()
            .and_then(|p| p.parent())
            .ok_or("missing click")?,
    )?;
    s.check_reachable(stmt)?;
    let indent = s.indent(stmt)?;
    let label = serde_json::to_string(button).map_err(|_| "invalid button label")?;
    let receiver = s.get(field(field(locator, "function")?, "object")?);
    let toggle = format!("{receiver}.get_by_role(\"button\", name={label}, exact=True)");
    let guard = format!(
        "if not {}.is_visible():\n{indent}    {toggle}.click()",
        s.get(locator)
    );
    let prior_guard = stmt
        .prev_named_sibling()
        .filter(|prev| s.get(*prev) == guard);
    if let Some([attribute, before, after]) = verify {
        if before == after || attribute.is_empty() {
            return Err("expected two distinct attribute states".into());
        }
        g.one(
            "synchronous Playwright expect import",
            nodes(s.root(), "import_from_statement").filter(|n| {
                n.parent() == Some(s.root())
                    && s.is(*n, "module_name", "playwright.sync_api")
                    && children(*n).iter().any(|part| s.get(*part) == "expect")
            }),
        )?;
        let assertion = |value: &str| {
            format!(
                "expect({toggle}).to_have_attribute({}, {})",
                serde_json::json!(attribute),
                serde_json::json!(value)
            )
        };
        let sequence = [
            assertion(before),
            format!("{toggle}.click()"),
            assertion(after),
        ];
        let previous = std::iter::successors(stmt.prev_named_sibling(), |p| p.prev_named_sibling());
        if previous
            .take(3)
            .map(|n| s.get(n))
            .eq(sequence.iter().rev().map(String::as_str))
        {
            return Ok(vec![]);
        }
        let text = sequence.join(&format!("\n{indent}"));
        return Ok(vec![match prior_guard {
            Some(previous) => Edit::replace(previous, text),
            None => Edit::insert(stmt.start_byte(), format!("{text}\n{indent}")),
        }]);
    }
    if prior_guard.is_some() {
        return Ok(vec![]);
    }
    Ok(vec![Edit::insert(
        stmt.start_byte(),
        format!("{guard}\n{indent}"),
    )])
}
