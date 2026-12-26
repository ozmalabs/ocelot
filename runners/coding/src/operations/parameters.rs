//! Extend the named declaration while keeping existing positional inputs
//! in place. Call sites and uses in the body are separate obligations.
use crate::{evidence::Evidence, source::*};

fn check_default(name: &str, text: &str) -> Result<()> {
    let example = format!("def sample(*, {name}={text}):\n    pass");
    let src = Source::parse("parameter.py", &example)?;
    let reason = "provide a single constant default (boolean, None, number or plain string)";
    let item = nodes(src.root(), "default_parameter")
        .next()
        .ok_or(reason)?;
    let default = field(item, "value")?;
    if !src.is(item, "name", name)
        || src.get(default) != text
        || !matches!(
            default.kind(),
            "true" | "false" | "none" | "integer" | "float" | "string"
        )
        || default.kind() == "string" && !text.starts_with(['\'', '"'])
    {
        return Err(reason.into());
    }
    Ok(())
}

pub(super) fn add(
    s: &Source<'_>,
    g: &mut Evidence,
    function: &str,
    name: &str,
    default: Option<&str>,
) -> Result<Vec<Edit>> {
    identifier(name)?;
    identifier(function)?;
    let kind = if let Some(value) = default {
        check_default(name, value)?;
        "function_definition"
    } else {
        if matches!(name, "arguments" | "eval" | "await" | "yield") {
            return Err("use a non-reserved parameter name".into());
        }
        "function_declaration"
    };
    let owner = g.one(
        &format!("function {function}"),
        nodes(s.root(), kind).filter(|n| s.is(*n, "name", function)),
    )?;
    s.check_reachable(owner)?;
    let params = field(owner, "parameters")?;
    let args = children(params);
    let mut keyword = false;
    let mut present = false;
    for (i, &p) in args.iter().enumerate() {
        match p.kind() {
            "keyword_separator" | "list_splat_pattern" => keyword = true,
            "comment" | "dictionary_splat_pattern" | "rest_pattern" => {
                return Err(
                    "use a parameter list without comments, **kwargs or a rest parameter".into(),
                );
            }
            _ => {}
        }
        if !nodes(p, "identifier").any(|v| s.get(v) == name) {
            continue;
        }
        let matches = if let Some(value) = default {
            keyword
                && p.kind() == "default_parameter"
                && s.is(p, "name", name)
                && s.is(p, "value", value)
        } else {
            i + 1 == args.len() && p.kind() == "identifier" && s.get(p) == name
        };
        if present || !matches {
            return Err(format!("existing parameter list conflicts with {name}"));
        }
        present = true;
    }
    g.observe(
        "FunctionParameter",
        &[
            ("name", name),
            ("owner", function),
            ("default", default.unwrap_or("")),
        ],
    )?;
    g.publish(function, name, name)?;
    if present {
        return Ok(vec![]);
    }
    if function == name
        || nodes(field(owner, "body")?, "identifier").any(|n| {
            s.get(n) == name
                && !n.parent().is_some_and(|p| {
                    p.kind() == "attribute" && p.child_by_field_name("attribute") == Some(n)
                        || p.kind() == "keyword_argument"
                            && p.child_by_field_name("name") == Some(n)
                })
        })
    {
        return Err(format!(
            "new parameter {name} could shadow an existing binding"
        ));
    }

    let value = if let Some(text) = default {
        format!("{}{name}={text}", if keyword { "" } else { "*, " })
    } else {
        name.to_owned()
    };
    let Some(last) = args.last() else {
        return Ok(vec![Edit::insert(params.start_byte() + 1, value)]);
    };
    // Insert before a possible trailing comma. Preserve a multiline
    // parameter list even when the last row has more than one entry.
    let separator = if last.start_position().row != params.start_position().row {
        let row = s.text[..last.start_byte()].rsplit('\n').next().unwrap();
        format!(",\n{}", &row[..row.len() - row.trim_start().len()])
    } else {
        ", ".to_owned()
    };
    Ok(vec![Edit::insert(
        last.end_byte(),
        format!("{separator}{value}"),
    )])
}
