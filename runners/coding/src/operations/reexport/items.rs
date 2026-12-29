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
    names
        .iter()
        .all(|name| items.iter().any(|&n| direct(n) && same(s, n, name)))
}

pub(super) fn declares_module(s: &Source<'_>, name: &str) -> bool {
    children(s.root())
        .into_iter()
        .any(|n| n.kind() == "mod_item" && same(s, n, name))
}

// Attributes precede the declaration in the Rust grammar, with optional
// intervening doc comments. A path, macro or configuration can change
// what name the client sees on a different build.
pub(super) fn plain_item(s: &Source<'_>, item: Node<'_>) -> Result<()> {
    let mut prior = item.prev_named_sibling();
    while let Some(attr) = prior {
        prior = attr.prev_named_sibling();
        match attr.kind() {
            "line_comment" | "block_comment" => continue,
            "attribute_item" => {
                let attr = s.get(attr).split_whitespace().collect::<String>();
                let key = attr.trim_start_matches("#[").split(['(', ']', '=']).next();
                if !matches!(
                    key,
                    Some(
                        "derive"
                            | "repr"
                            | "allow"
                            | "warn"
                            | "deny"
                            | "forbid"
                            | "must_use"
                            | "inline"
                            | "deprecated"
                            | "non_exhaustive"
                            | "serde"
                            | "doc"
                            | "cold"
                    )
                ) || attr.contains("doc(hidden")
                    || attr.contains("rustfmt::skip")
                {
                    return Err(
                        "cannot establish an unconditional item under this attribute".into(),
                    );
                }
            }
            _ => break,
        }
    }
    Ok(())
}

pub(super) fn explicit(s: &Source<'_>) -> Result<()> {
    for n in children(s.root()) {
        if matches!(n.kind(), "macro_invocation" | "foreign_mod_item")
            || n.kind() == "expression_statement" && nodes(n, "macro_invocation").next().is_some()
            || n.kind() == "inner_attribute_item"
                && nodes(n, "identifier").any(|v| matches!(s.get(v), "cfg" | "cfg_attr" | "path"))
        {
            return Err("a generated or conditional module can change the bindings".into());
        }
    }
    Ok(())
}

pub(super) fn module(s: &Source<'_>, module: &str) -> Result<()> {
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
    plain_item(s, n)
}

pub(super) fn conflict(s: &Source<'_>, n: Node<'_>, name: &str) -> bool {
    same(s, n, name)
        || matches!(n.kind(), "use_declaration" | "extern_crate_declaration")
            && nodes(n, "identifier").any(|id| s.get(id).trim_start_matches("r#") == name)
}

pub(super) fn public(
    s: &Source<'_>,
    names: &BTreeSet<String>,
    path: &str,
    g: &mut Evidence,
) -> Result<()> {
    explicit(s)?;
    for name in names {
        let n = g.one(
            &format!("declaration of {name} in {path}"),
            children(s.root())
                .into_iter()
                .filter(|&n| conflict(s, n, name)),
        )?;
        if !direct(n) || !s.is(n, "name", name) || !visible(s, n) {
            return Err(format!("expected a public declaration of {name} in {path}. Its visibility will not be changed"));
        }
        plain_item(s, n)?;
        g.public_item(path, name, n.kind(), n.start_position().row + 1)?;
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
