//! Measure an instance counter at a named kind of update. Reporting the
//! resulting field through an optional owner is a separate obligation.
use super::{examples, methods::statement};
use crate::{evidence::Evidence, sha, source::*};
use tree_sitter::Node;

fn member(name: &str) -> Result<&str> {
    if name.starts_with("__") || name == "self" {
        return Err("expected an ordinary instance member".into());
    }
    identifier(name)
}

fn class<'a>(s: &'a Source<'_>, g: &mut Evidence, name: &str) -> Result<Node<'a>> {
    identifier(name)?;
    let class = g.one(
        &format!("class {name}"),
        nodes(s.root(), "class_definition").filter(|n| s.is(*n, "name", name)),
    )?;
    if class.parent() != Some(s.root()) || class.child_by_field_name("superclasses").is_some() {
        return Err("expected a plain top-level class without bases".into());
    }
    for n in nodes(class, "identifier") {
        if matches!(
            s.get(n),
            "__slots__"
                | "__getattribute__"
                | "__getattr__"
                | "__setattr__"
                | "__delattr__"
                | "__dict__"
                | "setattr"
                | "delattr"
        ) {
            return Err("dynamic or restricted instance attributes".into());
        }
    }
    Ok(class)
}

fn method<'a>(s: &Source<'_>, class: Node<'a>, at: Node<'a>) -> Result<Node<'a>> {
    let f = examples::enclosing(at).ok_or("missing method")?;
    if f.kind() != "function_definition" || f.parent() != Some(field(class, "body")?) {
        return Err("expected a direct undecorated instance method".into());
    }
    let params = field(f, "parameters")?;
    let receiver = params.named_child(0).ok_or("missing instance parameter")?;
    if receiver.kind() != "identifier" || s.get(receiver) != "self" {
        return Err("expected self as the first argument".into());
    }
    for n in nodes(f, "identifier").filter(|n| *n != receiver && s.get(*n) == "self") {
        let parent = n.parent().ok_or("missing receiver context")?;
        // Rebinding, destructuring and aliasing a receiver all break this
        // local proof. Restrict edits to methods using it as an object.
        if parent.kind() != "attribute" || parent.child_by_field_name("object") != Some(n) {
            return Err("unsupported reference or shadowing of self".into());
        }
    }
    Ok(f)
}

fn is_target(mut n: Node<'_>) -> bool {
    while let Some(parent) = n.parent() {
        match parent.kind() {
            "assignment" | "augmented_assignment" | "for_statement" | "for_in_clause" => {
                return parent.child_by_field_name("left") == Some(n);
            }
            "delete_statement" | "as_pattern_target" => return true,
            "pattern_list"
            | "tuple_pattern"
            | "list_pattern"
            | "list_splat_pattern"
            | "parenthesized_expression"
            | "expression_list" => n = parent,
            _ => return false,
        }
    }
    false
}

/// Without whole-program type information, another receiver writing the
/// field could be an alias. A new member must also be free of outside writes.
fn check_other_receivers(s: &Source<'_>, class: Node<'_>, name: &str, new: bool) -> Result<()> {
    for attr in nodes(if new { s.root() } else { class }, "attribute") {
        if s.is(attr, "attribute", name)
            && is_target(attr)
            && (!s.is(attr, "object", "self") || enclosing(attr, "class_definition") != Some(class))
        {
            return Err(format!(
                "competing write to {name} through another receiver"
            ));
        }
    }
    Ok(())
}

/// Enumerate direct writes, refusing other target forms rather than
/// mistaking a destructured assignment or deletion for a read.
fn writes<'a>(s: &Source<'_>, class: Node<'a>, name: &str) -> Result<Vec<Node<'a>>> {
    check_other_receivers(s, class, name, false)?;
    if nodes(class, "function_definition")
        .any(|n| examples::local(n, class) && s.is(n, "name", name))
    {
        return Err(format!("method or property conflicts with self.{name}"));
    }
    let mut writes = Vec::new();
    let mut checked = std::collections::HashSet::new();
    for attr in nodes(class, "attribute")
        .filter(|&n| s.is(n, "attribute", name) && s.is(n, "object", "self"))
    {
        let parent = attr.parent().ok_or("missing attribute context")?;
        match parent.kind() {
            "assignment" | "augmented_assignment"
                if parent.child_by_field_name("left") == Some(attr) =>
            {
                if writes.len() >= 128 {
                    return Err("narrow the set of writes to 128 or fewer".into());
                }
                if checked.insert(examples::enclosing(attr)) {
                    method(s, class, attr)?;
                }
                let stmt = statement(parent)?;
                s.line(stmt)?;
                s.check_reachable(stmt)?;
                writes.push(parent);
            }
            _ if is_target(attr) || parent.kind() == "subscript" => {
                return Err(format!("unsupported target or indirect use of self.{name}"));
            }
            _ => (),
        }
    }
    Ok(writes)
}

fn direct<'a>(s: &Source<'_>, class: Node<'a>, write: Node<'a>, name: &str) -> Result<bool> {
    let f = method(s, class, write)?;
    Ok(s.is(f, "name", name) && statement(write)?.parent() == Some(field(f, "body")?))
}

fn initialized<'a>(
    s: &Source<'_>,
    g: &mut Evidence,
    class: Node<'a>,
    key: &str,
    writes: &[Node<'a>],
) -> Result<Node<'a>> {
    let init = g.one(
        "unique constructor",
        nodes(class, "function_definition")
            .filter(|&n| s.is(n, "name", "__init__") && examples::local(n, class)),
    )?;
    let body = field(init, "body")?;
    let initial = g.one(
        &format!("unconditional initializer of self.{key}"),
        writes.iter().copied().filter(|w| {
            w.kind() == "assignment" && w.parent().and_then(|p| p.parent()) == Some(body)
        }),
    )?;
    if nodes(body, "return_statement")
        .any(|n| examples::local(n, init) && n.start_byte() < initial.start_byte())
    {
        return Err("constructor can return before initialization".into());
    }
    Ok(initial)
}

fn following(s: &Source<'_>, stmt: Node<'_>, content: &str, edits: &mut Vec<Edit>) -> Result<bool> {
    let indent = s.indent(stmt)?;
    if stmt
        .next_named_sibling()
        .is_some_and(|n| s.get(n) == content)
    {
        return Ok(true);
    }
    edits.push(Edit::insert(
        stmt.end_byte(),
        format!("\n{indent}{content}"),
    ));
    Ok(false)
}

pub(super) fn track(
    s: &Source<'_>,
    g: &mut Evidence,
    measure: &str,
    counter: &str,
    operator: &str,
    output: &str,
    owner: &str,
) -> Result<Vec<Edit>> {
    let comparison = match measure {
        "maximum" => ">",
        "minimum" => "<",
        _ => return Err("expected minimum or maximum".into()),
    };
    if !matches!(operator, "+=" | "-=") || member(counter)? == member(output)? {
        return Err("expected += or -= and distinct counter fields".into());
    }
    let class = class(s, g, owner)?;
    check_other_receivers(s, class, output, true)?;
    let sites = writes(s, class, counter)?;
    let initial = initialized(s, g, class, counter, &sites)?;
    if !s.is(initial, "right", "0") {
        return Err("the counter must start at zero".into());
    }
    let mut samples = Vec::new();
    let mut bindings = Vec::new();
    for site in sites {
        let f = examples::enclosing(site).ok_or("missing method")?;
        let name = s.get(field(f, "name")?);
        if name == "__init__" && site != initial {
            return Err("the constructor must only initialize the counter".into());
        }
        if site.kind() == "assignment" {
            if !s.is(site, "right", "0") {
                return Err("only initialization and resets to zero are supported".into());
            }
        } else {
            let op = s.get(field(site, "operator")?);
            if !matches!(op, "+=" | "-=") {
                return Err("unrecognised counter update".into());
            }
            if op == operator {
                samples.push(site);
            }
        }
        bindings.push((name, s.get(site)));
    }
    if samples.is_empty() || samples.len() > 64 {
        return Err("expected one to 64 matching counter updates".into());
    }
    g.operands(
        &sha(&serde_json::to_string(&bindings).map_err(|e| e.to_string())?),
        None,
    )?;
    let mut edits = Vec::new();
    let mut held = usize::from(following(
        s,
        statement(initial)?,
        &format!("self.{output} = 0"),
        &mut edits,
    )?);
    for site in &samples {
        let stmt = statement(*site)?;
        let indent = s.indent(stmt)?;
        let body = format!("if self.{counter} {comparison} self.{output}:\n{indent}    self.{output} = self.{counter}");
        if following(s, stmt, &body, &mut edits)? {
            held += 2;
        }
    }
    // A partial or competing implementation could reset the statistic.
    // A declaration using the same name could also be a property.
    if nodes(class, "identifier")
        .filter(|&n| s.get(n) == output)
        .count()
        != held
        || (held != 0 && !edits.is_empty())
    {
        return Err(format!("partial or conflicting statistic {output}"));
    }
    g.observe(
        "CodeCounterMeasurement",
        &[
            ("class", owner),
            ("counter", counter),
            ("statistic", output),
            ("measure", measure),
            ("operator", operator),
            ("updates", &samples.len().to_string()),
            (
                "state",
                if edits.is_empty() {
                    "present"
                } else {
                    "absent"
                },
            ),
        ],
    )?;
    Ok(edits)
}

/// Establish the local factory from writes to the optional reference. Reads
/// elsewhere in the class are not evidence of the referenced object's type.
fn provider<'a>(
    s: &'a Source<'_>,
    g: &mut Evidence,
    owner: Node<'a>,
    reference: &str,
) -> Result<Node<'a>> {
    let body = field(owner, "body")?;
    let mut disabled = false;
    for row in children(body) {
        if let Some(decl) = row
            .named_child(0)
            .filter(|d| d.kind() == "assignment" && s.is(*d, "left", reference))
        {
            if !s.is(decl, "right", "None") || disabled {
                return Err("conflicting optional member default".into());
            }
            disabled = true;
        }
    }
    let mut constructors = Vec::new();
    for write in writes(s, owner, reference)? {
        if write.kind() != "assignment" {
            return Err("unsupported assignment to optional owner".into());
        }
        let value = field(write, "right")?;
        if value.kind() == "none" {
            disabled |= direct(s, owner, write, "__init__")?;
        } else if value.kind() == "call" {
            constructors.push(field(value, "function")?);
        } else {
            return Err("expected a local constructor or None".into());
        }
    }
    if !disabled {
        return Err("need an explicit None default for the optional member".into());
    }
    let factory = g.one(&format!("constructor for self.{reference}"), constructors)?;
    let name = identifier(s.get(factory))?;
    let target = class(s, g, name)?;
    if target == owner {
        return Err("self-referential owner".into());
    }
    // Allow ordinary constructor references but refuse competing bindings
    // such as a method parameter, import or assignment masking the class.
    for node in nodes(s.root(), "identifier").filter(|&n| s.get(n) == name) {
        if node == field(target, "name")? {
            continue;
        }
        if !node
            .parent()
            .is_some_and(|p| p.kind() == "call" && p.child_by_field_name("function") == Some(node))
        {
            return Err(format!("ambiguous local constructor {name}"));
        }
    }
    Ok(target)
}

pub(super) fn report(
    s: &Source<'_>,
    g: &mut Evidence,
    key: &str,
    reference: &str,
    new: &str,
    peer: &str,
    owner: &str,
) -> Result<Vec<Edit>> {
    for id in [key, reference, new, peer] {
        member(id)?;
    }
    if [peer, reference].contains(&new) || reference == peer {
        return Err("the member and accessor names must be distinct".into());
    }
    let outer = class(s, g, owner)?;
    check_other_receivers(s, outer, new, true)?;
    let target = provider(s, g, outer, reference)?;
    let provider_name = s.get(field(target, "name")?);
    let initial = initialized(s, g, target, key, &writes(s, target, key)?)?;
    let beside = g.one(
        &format!("method {owner}.{peer}"),
        nodes(outer, "function_definition")
            .filter(|&n| s.is(n, "name", peer) && examples::local(n, outer)),
    )?;
    let indent = s.indent(beside)?;
    if beside.parent() != Some(field(outer, "body")?)
        || s.get(field(beside, "parameters")?) != "(self)"
        || !nodes(beside, "attribute").any(|n| {
            s.is(n, "object", "self")
                && s.is(n, "attribute", reference)
                && examples::local(n, beside)
        })
    {
        return Err("expected a sibling method using the optional field".into());
    }
    g.operands(
        &sha(&format!(
            "{provider_name}\n{}\n{}",
            s.get(initial),
            s.get(beside)
        )),
        None,
    )?;
    let body = format!("def {new}(self):\n{indent}    source = self.{reference}\n{indent}    return source.{key} if source is not None else None");
    let existing = beside
        .next_named_sibling()
        .is_some_and(|n| n.kind() == "function_definition" && s.get(n) == body);
    if nodes(outer, "identifier")
        .filter(|&n| s.get(n) == new)
        .count()
        != usize::from(existing)
    {
        return Err(format!("conflicting accessor {new}"));
    }
    g.observe(
        "CodeOptionalAccessor",
        &[
            ("class", owner),
            ("member", reference),
            ("provider", provider_name),
            ("field", key),
            ("accessor", new),
            ("state", if existing { "present" } else { "absent" }),
        ],
    )?;
    if existing {
        return Ok(vec![]);
    }
    s.line(beside)?;
    Ok(vec![Edit::insert(
        beside.end_byte(),
        format!("\n\n{indent}{body}"),
    )])
}
