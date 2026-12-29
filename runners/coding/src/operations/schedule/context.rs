//! Reuse only simple, unshadowed conventions already present in the module.
use super::*;

const BUILTINS: &[&str] = &[
    "ValueError",
    "type",
    "len",
    "str",
    "tuple",
    "list",
    "set",
    "dict",
    "int",
    "all",
    "any",
    "sorted",
    "enumerate",
];

pub(super) fn reserved(name: &str) -> bool {
    BUILTINS.contains(&name)
        || matches!(
            name,
            "re" | "key"
                | "pin"
                | "parents"
                | "node"
                | "remaining"
                | "following"
                | "frontier"
                | "dependent"
                | "visited"
                | "name"
                | "allowed"
                | "row"
                | "order"
                | "ranked"
                | "priority"
                | "chosen"
                | "result"
                | "value"
                | "index"
                | "score"
                | "identity"
                | "seen"
                | "deadline"
        )
}

fn number(raw: &str, maximum: usize) -> Option<usize> {
    let n = raw.parse::<usize>().ok()?;
    (n > 0 && n <= maximum && n.to_string() == raw).then_some(n)
}

fn bound(s: &Source<'_>, function: Node<'_>, limit: &str) -> Option<(usize, usize)> {
    let params = children(function.child_by_field_name("parameters")?);
    let parameter = params.iter().find(|p| {
        matches!(p.kind(), "default_parameter" | "typed_default_parameter")
            && s.is(**p, "name", limit)
    })?;
    let maximum = number(s.get(parameter.child_by_field_name("value")?), 128)?;
    let expected = format!("type({limit}) is not int or not 1 <= {limit} <= {maximum}");
    for stmt in children(function.child_by_field_name("body")?) {
        if stmt.kind() != "if_statement" || !s.is(stmt, "condition", &expected) {
            continue;
        }
        s.check_reachable(stmt).ok()?;
        let consequence = stmt.child_by_field_name("consequence")?;
        if matches!(children(consequence).as_slice(),[fail]
            if fail.kind()=="raise_statement" && fail.named_child(0).is_some_and(|call|s.is(call,"function","ValueError")))
        {
            return Some((maximum, stmt.start_position().row + 1));
        }
    }
    None
}

fn width(s: &Source<'_>, call: Node<'_>, pins: &str) -> Option<(usize, usize)> {
    if !s.is(call, "function", "re.fullmatch") {
        return None;
    }
    s.check_reachable(call).ok()?;
    let [pattern, value] = children(call.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    let stem = pins.strip_suffix('s').unwrap_or(pins);
    if value.kind() != "identifier" || !s.get(value).split('_').any(|part| part == stem) {
        return None;
    }
    let raw = s.get(pattern);
    let shape = raw
        .strip_prefix('\'')
        .and_then(|v| v.strip_suffix('\''))
        .or_else(|| raw.strip_prefix('"').and_then(|v| v.strip_suffix('"')))?;
    let digits = shape.strip_prefix("[0-9a-f]{")?.strip_suffix('}')?;
    Some((number(digits, 128)?, call.start_position().row + 1))
}

fn unique(mut values: impl Iterator<Item = (usize, usize)>, role: &str) -> Result<(usize, usize)> {
    let first = values
        .next()
        .ok_or_else(|| format!("missing a local {role} convention"))?;
    if values.any(|(value, _)| value != first.0) {
        return Err(format!("inconsistent {role} conventions"));
    }
    Ok(first)
}

pub(super) fn bind(s: &Source<'_>, input: &Interface) -> Result<Rules> {
    let top = children(s.root());
    let mut owners = top
        .iter()
        .copied()
        .filter(|n| n.kind() == "class_definition" && s.is(*n, "name", &input.owner));
    let anchor = owners
        .next()
        .filter(|_| owners.next().is_none())
        .ok_or("expected one plain top-level class anchor")?;
    s.check_reachable(anchor)?;
    if !s.indent(anchor)?.is_empty()
        || anchor.prev_named_sibling().is_some_and(|n| {
            n.kind() == "comment" && n.end_position().row + 1 == anchor.start_position().row
        })
    {
        return Err("insertion would split a class annotation".into());
    }
    let mut imports = top.iter().filter(|n| {
        n.kind() == "import_statement"
            && s.get(**n) == "import re"
            && n.end_byte() < anchor.start_byte()
    });
    let regex = imports
        .next()
        .filter(|_| imports.next().is_none())
        .ok_or("expected a plain re import before the class")?;
    // Treat passing the module around or writing through an attribute
    // as ambiguous. Only an immediate call through the import is needed.
    for id in nodes(s.root(), "identifier")
        .filter(|id| s.get(*id) == "re" && enclosing(*id, "import_statement") != Some(*regex))
    {
        let direct = id.parent().is_some_and(|attr| {
            attr.kind() == "attribute"
                && attr.child_by_field_name("object") == Some(id)
                && attr.parent().is_some_and(|call| {
                    call.kind() == "call" && call.child_by_field_name("function") == Some(attr)
                })
        });
        if !direct {
            return Err("expected only direct calls through the validation import".into());
        }
    }
    if nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "identifier").any(|id| {
            let name = s.get(id);
            (BUILTINS.contains(&name) || matches!(name, "re" | "__all__"))
                && (tail::declares(id) || enclosing(id, "delete_statement").is_some())
                && enclosing(id, "import_statement") != Some(*regex)
        })
    {
        return Err(
            "the selector requires unshadowed validation functions and ordinary module exports"
                .into(),
        );
    }
    let helper = input.helper();
    let functions = top.iter().copied().filter(|n| {
        n.kind() == "function_definition"
            && n.start_byte() < anchor.start_byte()
            && ![&helper, &input.ready, &input.rank]
                .iter()
                .any(|name| s.is(*n, "name", name))
    });
    let (capacity, capacity_line) = unique(
        functions.clone().filter_map(|f| bound(s, f, &input.slots)),
        "bounded capacity",
    )?;
    let (width, width_line) = unique(
        functions
            .flat_map(|n| nodes(n, "call"))
            .filter_map(|n| width(s, n, &input.heads)),
        "lowercase revision",
    )?;
    Ok(Rules {
        capacity,
        width,
        position: anchor.start_position().row + 1,
        capacity_line,
        width_line,
    })
}
