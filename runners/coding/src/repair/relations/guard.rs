//! A snapshot already holds a guard, but the code that replaces a map,
//! creates a missing entry and writes it may be racing with itself.
//! Require a closed set of writes to the same dictionary. Cover the
//! entire lookup and creation, including the call to the nested writer.
use super::*;
use crate::operations::python_declaration;

pub(super) fn requested(ticket: &str) -> bool {
    let lower = ticket.to_ascii_lowercase();
    let terms = lower
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '\'')
        .filter(|w| !w.is_empty())
        .collect::<Vec<_>>();
    matches!(
        terms.first(),
        Some(&("serialize" | "serialise" | "synchronize" | "synchronise" | "lock"))
    ) && terms
        .iter()
        .any(|w| matches!(*w, "create" | "creation" | "insertion"))
        && terms
            .iter()
            .any(|w| matches!(*w, "writes" | "mutations" | "updates"))
        && !terms.iter().any(|w| {
            matches!(
                *w,
                "not"
                    | "don't"
                    | "no"
                    | "or"
                    | "instead"
                    | "never"
                    | "except"
                    | "only"
                    | "without"
                    | "avoid"
                    | "disable"
            )
        })
}

fn owner<'n>(s: &'n Source<'_>, cls: Node<'n>, n: Node<'n>) -> Option<(&'n str, Node<'n>)> {
    let f = enclosing(n, "function_definition")?;
    let name = s.get(f.child_by_field_name("name")?);
    (method(s, cls, name) == Some(f)).then_some((name, f))
}

fn wrap(s: &Source<'_>, func: Node<'_>, lock: &str) -> Option<Edit> {
    let body = func.child_by_field_name("body")?;
    let statements = code(body);
    let first = *statements.first()?;
    let end = statements.last()?.end_byte();
    let indent = s.indent(first).ok()?;
    let step = indent.strip_prefix(s.indent(func).ok()?)?;
    let nl = if s.text.contains("\r\n") {
        "\r\n"
    } else {
        "\n"
    };
    if step.is_empty()
        || !indent.bytes().all(|c| c == b' ')
        || step.len() > 8
        || end - first.start_byte() > 8192
        || [
            "yield",
            "await",
            "with_statement",
            "global_statement",
            "nonlocal_statement",
            "function_definition",
            "class_definition",
            "line_continuation",
        ]
        .iter()
        .any(|kind| nodes(body, kind).next().is_some())
        || nodes(body, "string")
            .any(|n| n.start_byte() >= first.start_byte() && s.get(n).contains('\n'))
        || nodes(body, "identifier").any(|id| s.get(id) == "self" && python_declaration(id))
    {
        return None;
    }
    let range = first.start_byte()..end;
    let mut value = format!("with {lock}:{nl}{indent}");
    for (i, line) in s.text[range.clone()].split(nl).enumerate() {
        if i > 0 {
            value.push_str(nl);
        }
        if !line.trim().is_empty() {
            if i > 0 && !line.starts_with(indent) {
                return None;
            }
            value.push_str(step);
        }
        value.push_str(line);
    }
    Some(Edit { range, value })
}

fn snapshot<'n>(s: &'n Source<'_>, cls: Node<'n>) -> Option<(Node<'n>, Node<'n>)> {
    unique(nodes(cls, "call").filter_map(|call| {
        let fun = call.child_by_field_name("function")?;
        let map = fun.child_by_field_name("object")?;
        let with = enclosing(call, "with_statement")?;
        let clause = with.named_child(0)?;
        let lock = clause.named_child(0)?.child_by_field_name("value")?;
        if !s.is(fun, "attribute", "copy")
            || !s.is(call, "arguments", "()")
            || !s.is(map, "object", "self")
            || clause.named_child_count() != 1
            || !s.is(lock, "object", "self")
            || code(with.child_by_field_name("body")?).len() != 1
        {
            return None;
        }
        Some((lock, map))
    }))
}

fn factory<'n>(s: &Source<'_>, cls: Node<'n>, map: &str, writer: &str) -> Option<Node<'n>> {
    // Resolve an indirect self[key] lookup through the corresponding reader.
    let get = method(s, cls, "__getitem__").is_some_and(|f| {
        let Some(p) = f
            .child_by_field_name("parameters")
            .and_then(|p| p.named_child(1))
        else {
            return false;
        };
        let Some(key) = (if p.kind() == "identifier" {
            Some(p)
        } else {
            p.named_child(0)
        }) else {
            return false;
        };
        unique(nodes(f, "return_statement"))
            .and_then(|n| n.named_child(0))
            .is_some_and(|read| {
                read.kind() == "subscript"
                    && s.is(read, "value", map)
                    && s.is(read, "subscript", s.get(key))
            })
    });
    unique(nodes(cls, "call").filter_map(|call| {
        let func = call.child_by_field_name("function")?;
        if !s.is(func, "object", "self") || !s.is(func, "attribute", writer) {
            return None;
        }
        let [key, create] = children(call.child_by_field_name("arguments")?)[..] else {
            return None;
        };
        if key.kind() != "identifier" || create.kind() != "call" {
            return None;
        }
        let factory = create.child_by_field_name("function")?;
        let name = s.get(factory.child_by_field_name("attribute")?);
        if !s.is(factory, "object", "self")
            || method(s, cls, name).is_none()
                && !nodes(method(s, cls, "__init__")?, "assignment")
                    .any(|n| s.is(n, "left", s.get(factory)))
        {
            return None;
        }
        if let Some(branch) = enclosing(call, "if_statement") {
            let test = branch.child_by_field_name("condition")?;
            return (test.kind() == "comparison_operator"
                && test.child_count() == 3
                && s.get(test.child(0)?) == s.get(key)
                && s.get(test.child(1)?) == "not in"
                && s.get(test.child(2)?) == map
                && branch.child_by_field_name("alternative").is_none()
                && code(branch.child_by_field_name("consequence")?).len() == 1)
                .then_some(call);
        }
        let clause = enclosing(call, "except_clause")?;
        let attempt = clause.parent()?;
        if attempt.kind() != "try_statement"
            || s.get(clause.named_child(0)?) != "KeyError"
            || code(children(clause).into_iter().find(|n| n.kind() == "block")?).len() != 1
        {
            return None;
        }
        let body = attempt.child_by_field_name("body")?;
        let read = unique(nodes(body, "subscript"))?;
        (code(body).len() == 1
            && (s.is(read, "value", map) || get && s.is(read, "value", "self"))
            && s.is(read, "subscript", s.get(key)))
        .then_some(call)
    }))
}

struct Writers<'n> {
    reset: Node<'n>,
    install: Node<'n>,
    removals: Vec<Node<'n>>,
}

fn writers<'n>(s: &Source<'_>, cls: Node<'n>, map: Node<'n>) -> Option<Writers<'n>> {
    let (mut reset, mut write) = (None, None);
    let mut removals = Vec::new();
    for site in nodes(cls, "attribute").filter(|&n| s.get(n) == s.get(map)) {
        let parent = site.parent()?;
        match parent.kind() {
            "assignment"
                if parent.child_by_field_name("left") == Some(site)
                    && s.is(parent, "right", "{}")
                    && reset.is_none() =>
            {
                reset = Some(site)
            }
            "subscript" if parent.child_by_field_name("value") == Some(site) => {
                let use_ = parent.parent()?;
                match use_.kind() {
                    "assignment"
                        if use_.child_by_field_name("left") == Some(parent) && write.is_none() =>
                    {
                        write = Some(site)
                    }
                    "delete_statement" if use_.named_child_count() == 1 => removals.push(site),
                    "return_statement" => {}
                    "assignment" if use_.child_by_field_name("right") == Some(parent) => {}
                    _ => return None,
                }
            }
            "comparison_operator"
                if parent.child_count() == 3
                    && parent.child(2) == Some(site)
                    && matches!(s.get(parent.child(1)?), "in" | "not in") => {}
            "attribute" if site == map => {}
            _ => return None,
        }
    }
    Some(Writers {
        reset: reset?,
        install: write?,
        removals,
    })
}

pub(super) fn derive<'n>(s: &'n Source<'_>, cls: Node<'n>) -> Option<Plan<'n>> {
    if cls
        .child_by_field_name("superclasses")
        .is_some_and(|b| s.get(b) != "(object)")
        || nodes(cls, "identifier").any(|id| {
            matches!(
                s.get(id),
                "__getattr__"
                    | "__getattribute__"
                    | "__setattr__"
                    | "setattr"
                    | "delattr"
                    | "__dict__"
            )
        })
    {
        return None;
    }
    let (lock, map) = snapshot(s, cls)?;
    let mutex = s.get(lock);
    let init = hierarchy::reentrant(s, cls, mutex)?;
    let constructor = method(s, cls, "__init__")?;
    let initialization = nodes(constructor, "assignment")
        .find(|n| n.start_position().row + 1 == init && s.is(*n, "left", mutex))?;
    if initialization.parent()?.parent() != constructor.child_by_field_name("body") {
        return None;
    }
    let Writers {
        reset: replace,
        install: write,
        removals,
    } = writers(s, cls, map)?;
    let (writer, install) = owner(s, cls, write)?;
    let create = factory(s, cls, s.get(map), writer)?;
    let (creator, ensure) = owner(s, cls, create)?;
    let (reset, setup) = owner(s, cls, replace)?;
    if ensure == install
        || ensure == setup
        || setup == install
        || [ensure, install].contains(&constructor)
        || setup != constructor
            && !nodes(setup, "call").any(|n| s.is(n, "function", &format!("self.{creator}")))
    {
        return None;
    }
    let mut proof = Proof {
        callback: None,
        owner: s.get(cls.child_by_field_name("name")?).into(),
        subject: s.get(map).into(),
        sites: vec![],
    };
    proof.site(
        "initializes the reentrant lock",
        "__init__",
        initialization,
        true,
    );
    proof.site(
        "already guards a snapshot",
        owner(s, cls, map)?.0,
        map,
        false,
    );
    let mut methods = vec![ensure, install];
    if setup == constructor {
        proof.site("initializes the mapping", reset, replace, true);
    } else {
        proof.site("resets the mapping", reset, replace, true);
        methods.push(setup);
    }
    proof.site("creates a missing item", creator, create, true);
    proof.site("installs an item", writer, write, true);
    for removal in removals {
        let (name, f) = owner(s, cls, removal)?;
        if f == constructor || methods.contains(&f) || methods.len() >= 8 {
            return None;
        }
        proof.site("removes an item", name, removal, true);
        methods.push(f);
    }
    let edits = methods
        .into_iter()
        .map(|f| wrap(s, f, mutex))
        .collect::<Option<Vec<_>>>()?;
    Some(Plan {
        anchor: create,
        operation: "serialize_map_writers",
        replacement: mutex.into(),
        proof,
        edits,
    })
}

pub(super) fn verify(
    before: &Source<'_>,
    after: &Source<'_>,
    change: &Change,
    proof: &Proof,
) -> Result<()> {
    let cls = hierarchy::class(after, after.root(), &proof.owner).ok_or("missing guarded class")?;
    let mut undo = vec![];
    let nl = if after.text.contains("\r\n") {
        "\r\n"
    } else {
        "\n"
    };
    for site in proof
        .sites
        .iter()
        .filter(|site| site.required && site.member != "__init__")
    {
        let f = method(after, cls, &site.member).ok_or("missing guarded method")?;
        let [block] = code(crate::source::field(f, "body")?)[..] else {
            return Err("writer contains unguarded statements".into());
        };
        let indent = after.indent(block)?;
        let step = indent
            .strip_prefix(after.indent(f)?)
            .ok_or("unexpected indentation")?;
        let statement = after
            .get(block)
            .strip_prefix(&format!("with {}:{nl}", change.replacement))
            .ok_or("unexpected guard expression")?;
        let mut lines = vec![];
        for line in statement.split(nl) {
            lines.push(if line.trim().is_empty() {
                line
            } else {
                line.strip_prefix(step).ok_or("incorrectly guarded body")?
            });
        }
        let value = lines.join(nl);
        undo.push(Edit::replace(
            block,
            value
                .strip_prefix(indent)
                .ok_or("missing original indentation")?,
        ));
    }
    if undo.len() < 2 || after.rewrite(undo)? != before.text {
        return Err("reversing lock acquisition did not recover the exact original".into());
    }
    Ok(())
}
