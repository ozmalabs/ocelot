use super::*;
use tree_sitter::Node;

pub(super) fn plain(name: &str) -> Result<&str> {
    identifier(name)?;
    if name == "_"
        || name.len() > 128
        || matches!(
            name,
            "self" | "Self" | "crate" | "super" | "as" | "mod" | "pub" | "use"
        )
    {
        return Err("name a plain Rust identifier".into());
    }
    Ok(name)
}

fn direct(n: Node<'_>) -> bool {
    matches!(
        n.kind(),
        "struct_item"
            | "enum_item"
            | "trait_item"
            | "function_item"
            | "type_item"
            | "const_item"
            | "static_item"
            | "union_item"
    )
}

pub(super) fn visible(s: &Source<'_>, n: Node<'_>) -> bool {
    n.named_child(0)
        .is_some_and(|v| v.kind() == "visibility_modifier" && s.get(v) == "pub")
}

fn same(s: &Source<'_>, n: Node<'_>, name: &str) -> bool {
    n.child_by_field_name("name")
        .is_some_and(|id| s.get(id).trim_start_matches("r#") == name)
}

pub(super) fn declares(s: &Source<'_>, names: &BTreeSet<String>) -> bool {
    let items = children(s.root());
    names.iter().all(|name| {
        items
            .iter()
            .any(|&n| direct(n) && same(s, n, name) || forward::offers(s, n, name))
    })
}

pub(super) fn declares_module(s: &Source<'_>, name: &str) -> bool {
    children(s.root())
        .into_iter()
        .any(|n| n.kind() == "mod_item" && same(s, n, name))
}

// Attribute and comment nodes are siblings of the corresponding item.
// Reject attributes that can replace the item or change module resolution.
fn attribute(s: &Source<'_>, node: Node<'_>, conditions: &mut Vec<Guard>) -> Result<()> {
    let attr = node.named_child(0).ok_or("missing attribute")?;
    if attr.kind() != "attribute" {
        return Err("expected a plain Rust attribute".into());
    }
    let key = s.get(attr.named_child(0).ok_or("missing attribute name")?);
    match key {
        "cfg" if conditions.len() < 8 => conditions.push(Guard::parse(s, attr)?),
        "derive" | "repr" | "allow" | "warn" | "deny" | "forbid" | "must_use" | "inline"
        | "deprecated" | "non_exhaustive" | "serde" | "cold" | "no_std" => (),
        "doc" if !nodes(attr, "identifier").any(|id| s.get(id) == "hidden") => (),
        _ => return Err("cannot establish a public name under this attribute".into()),
    }
    Ok(())
}

pub(super) fn guard(s: &Source<'_>, item: Node<'_>) -> Result<Guard> {
    let (guard, path) = attributes(s, item)?;
    if path.is_some() {
        return Err("unexpected module path".into());
    }
    Ok(guard)
}

fn attributes(s: &Source<'_>, item: Node<'_>) -> Result<(Guard, Option<String>)> {
    let mut prior = item.prev_named_sibling();
    let mut conditions = vec![];
    let mut path = None;
    while let Some(attr) = prior {
        prior = attr.prev_named_sibling();
        match attr.kind() {
            "line_comment" | "block_comment" => continue,
            "attribute_item" => {
                let inner = attr.named_child(0).ok_or("missing module attribute")?;
                if inner.kind() == "attribute"
                    && inner.named_child(0).is_some_and(|n| s.get(n) == "path")
                {
                    let literal = field(inner, "value")?;
                    let value = s
                        .get(literal)
                        .strip_prefix('"')
                        .and_then(|v| v.strip_suffix('"'))
                        .ok_or("expected a plain module filename")?;
                    plain(value.strip_suffix(".rs").ok_or("expected a Rust source")?)?;
                    if literal.kind() != "string_literal"
                        || path.replace(value.to_owned()).is_some()
                    {
                        return Err("expected one plain module filename".into());
                    }
                } else {
                    attribute(s, attr, &mut conditions)?;
                }
            }
            _ => break,
        }
    }
    Ok((Guard::conjunction(conditions), path))
}

// A conditional literal compile_error! diagnostic does not introduce
// declarations. Do not assume other macros have the same property.
fn diagnostic(s: &Source<'_>, n: Node<'_>, call: Node<'_>) -> bool {
    if !s.is(call, "macro", "compile_error")
        || n.named_child(0) != Some(call)
        || !guard(s, n).is_ok_and(|g| !g.unconditional())
    {
        return false;
    }
    let Some(args) = call.named_child(1) else {
        return false;
    };
    args.kind() == "token_tree"
        && args.named_child_count() == 1
        && args
            .named_child(0)
            .is_some_and(|v| v.kind() == "string_literal")
        && !children(s.root()).into_iter().any(|item| {
            conflict(s, item, "compile_error")
                || item.kind() == "use_declaration" && nodes(item, "use_wildcard").next().is_some()
                || item.kind() == "attribute_item" && s.get(item).contains("macro_use")
        })
}

pub(super) fn explicit(s: &Source<'_>) -> Result<Guard> {
    let mut conditions = vec![];
    for n in children(s.root()) {
        if n.kind() == "inner_attribute_item" {
            attribute(s, n, &mut conditions)?;
        }
        if n.kind() == "macro_invocation"
            || n.kind() == "foreign_mod_item" && nodes(n, "macro_invocation").next().is_some()
            || n.kind() == "expression_statement"
                && nodes(n, "macro_invocation").any(|m| !diagnostic(s, n, m))
        {
            return Err("generated names can change the bindings".into());
        }
    }
    Ok(Guard::conjunction(conditions))
}

pub(super) fn module(s: &Source<'_>, module: &str) -> Result<Guard> {
    let (guard, path) = module_attributes(s, module)?;
    if path.is_some() {
        return Err("expected a direct module with its usual filename".into());
    }
    Ok(guard)
}

pub(super) fn module_attributes(s: &Source<'_>, module: &str) -> Result<(Guard, Option<String>)> {
    plain(module)?;
    let items = children(s.root())
        .into_iter()
        .filter(|&n| same(s, n, module))
        .collect::<Vec<_>>();
    let [n] = items[..] else {
        return Err(format!("expected one module {module}"));
    };
    if n.kind() != "mod_item" || n.child_by_field_name("body").is_some() || !s.is(n, "name", module)
    {
        return Err(format!("expected mod {module} in a separate file"));
    }
    attributes(s, n)
}

pub(super) fn conflict(s: &Source<'_>, n: Node<'_>, name: &str) -> bool {
    same(s, n, name)
        || n.kind() == "foreign_mod_item"
            && n.child_by_field_name("body")
                .is_none_or(|body| children(body).into_iter().any(|item| same(s, item, name)))
        || matches!(n.kind(), "use_declaration" | "extern_crate_declaration")
            && nodes(n, "identifier").any(|id| s.get(id).trim_start_matches("r#") == name)
}

pub(super) fn public(
    s: &Source<'_>,
    names: &BTreeSet<String>,
    path: &str,
    scope: &Guard,
    g: &mut Evidence,
) -> Result<()> {
    let common = explicit(s)?;
    if children(s.root()).into_iter().any(|n| {
        n.kind() == "use_declaration" && visible(s, n) && nodes(n, "use_wildcard").next().is_some()
    }) {
        return Err("a public glob in the provider can change the exported names".into());
    }
    for name in names {
        let mut alternatives = vec![];
        let mut variants = vec![];
        let mut kind = None;
        for n in children(s.root())
            .into_iter()
            .filter(|&n| conflict(s, n, name))
        {
            if !direct(n) || !s.is(n, "name", name) || !visible(s, n) {
                return Err(format!("expected a public declaration of {name} in {path}. Its visibility will not be changed"));
            }
            if kind.replace(n.kind()).is_some_and(|k| k != n.kind()) || variants.len() >= 16 {
                return Err(format!(
                    "inconsistent or excessive definitions of {name} in {path}"
                ));
            }
            let condition = Guard::conjunction([common.clone(), guard(s, n)?]);
            variants.push((n.start_position().row + 1, condition.to_string()));
            alternatives.push(condition);
        }
        scope
            .covers(&alternatives)
            .map_err(|e| format!("{path}, {name}. {e}"))?;
        g.public_item(
            path,
            name,
            kind.ok_or("missing a declaration")?,
            &scope.to_string(),
            &variants,
        )?;
    }
    Ok(())
}

// A second glob could hide a competing binding. Stop if checking it
// would require following another public glob or expanding a macro.
pub(super) fn exclude(s: &Source<'_>, names: &BTreeSet<String>) -> Result<()> {
    explicit(s)?;
    for n in children(s.root()) {
        if names.iter().any(|k| conflict(s, n, k))
            || n.kind() == "use_declaration"
                && visible(s, n)
                && nodes(n, "use_wildcard").next().is_some()
        {
            return Err("another glob may provide the requested name".into());
        }
    }
    Ok(())
}
