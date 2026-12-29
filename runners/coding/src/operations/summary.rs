//! Project a loop's selection and per-item value onto the immutable
//! record returned by its factory. The factory and field layout stay
//! unchanged. Recompute on access so a detached copy needs no cache.
mod infer;
pub(crate) use infer::infer;
mod inputs;
mod interval;

use super::{python, tail};
use crate::{evidence::Evidence, sha, source::*};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

type Fields = BTreeMap<String, String>;

fn statements(block: Node<'_>) -> Vec<Node<'_>> {
    children(block)
        .into_iter()
        .filter(|n| !n.is_extra())
        .collect()
}

fn plain(s: &Source<'_>, n: Node<'_>) -> bool {
    n.kind() == "identifier" && identifier(s.get(n)).is_ok()
}

fn dataclass_import(s: &Source<'_>, name: &str, before: usize) -> bool {
    let mut defs =
        nodes(s.root(), "identifier").filter(|n| s.get(*n) == name && tail::declares(*n));
    let Some(id) = defs.next() else { return false };
    defs.next().is_none()
        && id.start_byte() < before
        && id.parent().is_some_and(|p| p.kind() == "dotted_name")
        && enclosing(id, "import_from_statement").is_some_and(|stmt| {
            stmt.parent() == Some(s.root()) && s.is(stmt, "module_name", "dataclasses")
        })
}

pub(super) fn frozen<'a>(
    s: &'a Source<'_>,
    graph: &mut Evidence,
    name: &str,
) -> Result<(Node<'a>, Node<'a>)> {
    let record = graph.one(
        "returned frozen dataclass",
        nodes(s.root(), "class_definition").filter(|n| s.is(*n, "name", name)),
    )?;
    let wrapper = record.parent().ok_or("expected a frozen record")?;
    if wrapper.kind() != "decorated_definition"
        || !dataclass_import(s, "dataclass", wrapper.start_byte())
        || wrapper.parent() != Some(s.root())
        || wrapper.named_child_count() != 2
        || record.child_by_field_name("superclasses").is_some()
        || wrapper
            .named_child(0)
            .is_none_or(|n| s.get(n).replace(' ', "") != "@dataclass(frozen=True)")
        || nodes(s.root(), "identifier")
            .any(|n| s.get(n) == name && tail::declares(n) && n.parent() != Some(record))
    {
        return Err("expected a unique top-level @dataclass(frozen=True) without bases".into());
    }
    Ok((record, wrapper))
}

fn result_record<'a>(
    s: &'a Source<'_>,
    graph: &mut Evidence,
    factory: Node<'_>,
) -> Result<(Node<'a>, Fields)> {
    let ret = graph.one("direct record return", nodes(factory, "return_statement"))?;
    s.check_reachable(ret)?;
    if ret.parent() != Some(field(factory, "body")?) || ret.named_child_count() != 1 {
        return Err("expected a single top-level record return".into());
    }
    let call = ret.named_child(0).ok_or("expected a constructor")?;
    let target = field(call, "function")?;
    if call.kind() != "call" || !plain(s, target) {
        return Err("expected a direct constructor call".into());
    }
    let name = s.get(target);
    let (record, wrapper) = frozen(s, graph, name)?;
    let args = statements(field(call, "arguments")?);
    let mut fields = Fields::new();
    let mut names = BTreeSet::new();
    let mut index = 0;
    for stmt in statements(field(record, "body")?) {
        if stmt.kind() == "decorated_definition" || stmt.kind() == "function_definition" {
            continue;
        }
        let assignment = stmt
            .named_child(0)
            .filter(|n| {
                stmt.kind() == "expression_statement"
                    && n.kind() == "assignment"
                    && n.child_by_field_name("type").is_some()
            })
            .ok_or("expected annotated record fields")?;
        let left = field(assignment, "left")?;
        let key = s.get(left);
        let annotation = s.get(field(assignment, "type")?);
        if !plain(s, left)
            || key.starts_with("__")
            || !names.insert(key)
            || ["ClassVar", "InitVar", "KW_ONLY"]
                .iter()
                .any(|v| annotation.contains(v))
        {
            return Err(format!("unsupported field {key} in the returned record"));
        }
        if let Some(default) = assignment.child_by_field_name("right") {
            if default.kind() == "call"
                && dataclass_import(s, "field", wrapper.start_byte())
                && s.is(default, "function", "field")
                && children(field(default, "arguments")?).iter().any(|n| {
                    n.kind() == "keyword_argument"
                        && s.is(*n, "name", "init")
                        && s.is(*n, "value", "False")
                })
            {
                continue;
            }
            return Err("expected simple positional fields without defaults".into());
        }
        let arg = *args
            .get(index)
            .ok_or("missing positional constructor argument")?;
        if plain(s, arg) {
            if fields.insert(s.get(arg).into(), key.into()).is_some() {
                return Err(format!("ambiguous stored value {}", s.get(arg)));
            }
        } else if !matches!(
            arg.kind(),
            "attribute" | "integer" | "string" | "none" | "true" | "false"
        ) {
            return Err("expected direct positional record arguments".into());
        }
        index += 1;
    }
    if index != args.len() || fields.is_empty() {
        return Err("constructor does not match the stored fields".into());
    }
    Ok((record, fields))
}

fn assign_to(s: &Source<'_>, stmt: Node<'_>, name: &str) -> bool {
    tail::assignment(stmt).is_some_and(|(id, _)| s.get(id) == name)
}

fn indent(block: &str) -> String {
    block
        .lines()
        .map(|line| {
            if line.is_empty() {
                String::new()
            } else {
                format!("        {line}")
            }
        })
        .collect::<Vec<_>>()
        .join("\n")
}

pub(super) fn add(s: &Source<'_>, g: &mut Evidence, args: &[&str]) -> Result<Vec<Edit>> {
    let (compact, args) = match args {
        ["summarize", "intervals", "of", rest @ ..] => (true, rest),
        ["summarize", rest @ ..] => (false, rest),
        _ => return Err("expected a summary request".into()),
    };
    let [value, "over", set, "at", param, "from", seed, "as", count, "and", total, "in", owner] =
        args
    else {
        return Err("specify the value, selection, varying parameter, initial input, two properties and factory".into());
    };
    let names = [*value, *set, *param, *seed, *count, *total, *owner];
    if names
        .iter()
        .any(|name| identifier(name).is_err() || name.starts_with("__") || *name == "self")
        || names.into_iter().collect::<BTreeSet<_>>().len() != names.len()
    {
        return Err("use distinct ordinary names for a loop summary".into());
    }
    let factory = python::function(s, g, owner)?;
    if factory.parent() != Some(s.root())
        || !s.get(factory).starts_with("def ")
        || s.get(factory).len() > 64 * 1024
    {
        return Err("use one small top-level Python factory".into());
    }
    tail::supported(s, factory)?;
    let (record, fields) = result_record(s, g, factory)?;
    let consume = g.one(
        "loop over selected items",
        nodes(factory, "for_statement").filter(|n| s.is(*n, "right", set)),
    )?;
    let item = field(consume, "left")?;
    let block = consume.parent().ok_or("missing selection")?;
    let outer = block
        .parent()
        .filter(|n| {
            n.kind() == "for_statement" && n.parent() == factory.child_by_field_name("body")
        })
        .ok_or("expected a selection inside a top-level loop")?;
    if !plain(s, item) || s.get(item) == *set || s.get(item) == *param || s.get(item) == *seed {
        return Err("expected a distinct selected item".into());
    }
    let body = statements(block);
    let create = g.one(
        "fresh set in the outer loop",
        body.iter().copied().filter(|n| assign_to(s, *n, set)),
    )?;
    let (_, initial) = tail::assignment(create).ok_or("missing set initialization")?;
    let selector = create
        .next_named_sibling()
        .filter(|n| matches!(n.kind(), "for_statement" | "if_statement"))
        .ok_or("expected a conditional or loop filling the fresh set")?;
    if s.get(initial) != "set()"
        || selector.end_byte() > consume.start_byte()
        || s.indent(create)? != "        "
        || s.indent(selector)? != s.indent(create)?
    {
        return Err("expected an empty set followed by a single selection".into());
    }
    let step = g.one(
        "varying loop parameter",
        body.iter().copied().filter(|n| assign_to(s, *n, param)),
    )?;
    if step.start_byte() > create.start_byte()
        || !nodes(step, "identifier").any(|n| s.get(n) == *seed)
        || nodes(outer, "identifier").any(|n| {
            s.get(n) == *param
                && tail::declares(n)
                && !(step.start_byte() <= n.start_byte() && n.end_byte() <= step.end_byte())
        })
    {
        return Err(format!(
            "expected {param} to depend on {seed} before the selection"
        ));
    }
    for node in body
        .iter()
        .filter(|n| n.start_byte() >= selector.end_byte() && n.end_byte() <= consume.start_byte())
    {
        let Some(update) = node
            .named_child(0)
            .filter(|n| n.kind() == "augmented_assignment")
        else {
            return Err("intervening calculation before consuming the selection".into());
        };
        if !plain(s, field(update, "left")?)
            || s.get(field(update, "right")?) != format!("len({set})")
        {
            return Err("intervening update before consuming the selection".into());
        }
    }
    s.check_reachable(consume)?;
    let assignment = g.one(
        "per-item measurement",
        statements(field(consume, "body")?)
            .into_iter()
            .filter(|n| assign_to(s, *n, value)),
    )?;
    if statements(field(consume, "body")?).first() != Some(&assignment) {
        return Err("measure each item before other actions in its loop".into());
    }
    let (_, expr) = tail::assignment(assignment).ok_or("missing measurement")?;
    if s.get(expr).contains('\n') {
        return Err("use a single-line measure".into());
    }
    let reads = inputs::Reads::select(s, set, selector, s.get(item), expr)?;
    let (aliases, derived) = reads.resolve(s, outer, &fields, param, seed)?;
    let mut lines = aliases.clone();
    lines.extend(derived);
    let (selection, reduction) = if compact {
        interval::Reduction {
            set,
            parameter: param,
            item: s.get(item),
            value,
        }
        .render(s, g, create, selector, expr)?
    } else {
        (
            s.text[create.start_byte()..selector.end_byte()].to_owned(),
            format!("return tuple({} for {} in {set})", s.get(expr), s.get(item)),
        )
    };
    for (i, line) in selection.lines().enumerate() {
        lines.push(
            if i == 0 || line.is_empty() {
                line
            } else {
                line.strip_prefix("        ")
                    .ok_or("unsupported indentation")?
            }
            .into(),
        );
    }
    lines.push(reduction);
    let (helper, first, second) = if compact {
        let name = format!("_{value}_totals");
        (
            name.clone(),
            format!("self.{name}()[0]"),
            format!("self.{name}()[1]"),
        )
    } else {
        let name = format!("_{value}_values");
        (
            name.clone(),
            format!("len(self.{name}())"),
            format!("sum(self.{name}())"),
        )
    };
    let generated = format!(
        "\n\n    def {helper}(self):\n{}\n\n    @property\n    def {count}(self):\n        return {first}\n\n    @property\n    def {total}(self):\n        return {second}",
        indent(&lines.join("\n")));
    let class = s.get(record);
    let original = class.strip_suffix(&generated).unwrap_or(class);
    let end = record.start_byte() + original.len();
    let members = statements(field(record, "body")?);
    if members.iter().any(|n| {
        n.start_byte() < end
            && (matches!(n.kind(), "decorated_definition" | "function_definition")
                || s.indent(*n) != Ok("    "))
    }) || nodes(record, "identifier")
        .any(|n| n.start_byte() < end && [helper.as_str(), *count, *total].contains(&s.get(n)))
    {
        return Err(
            "expected a field-only record with fresh summary names, or the exact existing methods"
                .into(),
        );
    }
    g.operands(
        &sha(&format!("{original}\0{}\0{generated}", s.get(factory))),
        None,
    )?;
    g.observe(
        "CodeLoopSummary",
        &[
            ("record", s.get(field(record, "name")?)),
            ("factory", owner),
            ("value", value),
            ("collection", set),
            ("parameter", param),
            ("seed", seed),
            ("count", count),
            ("total", total),
            ("line", &(create.start_position().row + 1).to_string()),
            ("fields", &aliases.join(", ")),
        ],
    )?;
    if original != class {
        return Ok(vec![]);
    }
    s.line(record)?;
    Ok(vec![Edit::insert(record.end_byte(), generated)])
}
