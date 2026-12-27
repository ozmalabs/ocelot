//! A finite set of points plus one unit-stride range. For a clipped
//! length per item, all but the last item of an in-bounds range have
//! full length. Keep the original expression for the other cases.
use super::{plain, statements, tail};
use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

fn clipping_limit<'s>(s: &Source<'s>, expr: Node<'_>, step: &str, item: &str) -> Result<&'s str> {
    let expected = "expected a clipped length min(width, limit - item * width)";
    if expr.kind() != "call" || !s.is(expr, "function", "min") {
        return Err(expected.into());
    }
    let args = statements(field(expr, "arguments")?);
    let [cap, remaining] = args.as_slice() else {
        return Err(expected.into());
    };
    let limit = field(*remaining, "left")?;
    let used = field(*remaining, "right")?;
    if s.get(*cap) != step
        || !plain(s, limit)
        || !s.is(*remaining, "operator", "-")
        || !s.is(used, "operator", "*")
        || !s.is(used, "left", item)
        || !s.is(used, "right", step)
    {
        return Err(expected.into());
    }
    Ok(s.get(limit))
}

fn update<'a>(
    s: &Source<'_>,
    g: &mut Evidence,
    selector: Node<'a>,
    set: &str,
) -> Result<(Node<'a>, Node<'a>)> {
    let mut updates = vec![];
    for name in nodes(selector, "identifier").filter(|n| s.get(*n) == set) {
        let attribute = name
            .parent()
            .filter(|p| p.kind() == "attribute" && p.child_by_field_name("object") == Some(name))
            .ok_or("the selection may only be used to add points or one range")?;
        let call = attribute
            .parent()
            .filter(|p| p.kind() == "call" && p.child_by_field_name("function") == Some(attribute))
            .ok_or("expected a direct update call")?;
        match s.get(field(attribute, "attribute")?) {
            "add" => {}
            "update" => updates.push(call),
            _ => return Err("unsupported use of the selected set".into()),
        }
    }
    let call = g.one("one contiguous range", updates)?;
    let args = statements(field(call, "arguments")?);
    let [range] = args.as_slice() else {
        return Err("expected one range update".into());
    };
    if !s.is(*range, "function", "range") || statements(field(*range, "arguments")?).len() != 2 {
        return Err("use a two-argument unit-stride range".into());
    }
    for cycle in nodes(selector, "for_statement") {
        let iterable = field(cycle, "right")?;
        if cycle.start_byte() <= call.start_byte() && cycle.end_byte() >= call.end_byte()
            || iterable.kind() != "tuple"
            || iterable.named_child_count() > 8
        {
            return Err(
                "expected one range assignment and a bounded set of individual points".into(),
            );
        }
    }
    Ok((call, *range))
}

pub(super) struct Reduction<'a> {
    pub set: &'a str,
    pub parameter: &'a str,
    pub item: &'a str,
    pub value: &'a str,
}

impl Reduction<'_> {
    pub fn render(
        &self,
        s: &Source<'_>,
        g: &mut Evidence,
        create: Node<'_>,
        selector: Node<'_>,
        expr: Node<'_>,
    ) -> Result<(String, String)> {
        let Self {
            set,
            parameter: width,
            item,
            value,
        } = self;
        let end = clipping_limit(s, expr, width, item)?;
        if [*item, *set, *width].contains(&end) {
            return Err("use an independent limit for the interval".into());
        }
        let (update, range) = update(s, g, selector, set)?;
        let window = format!("_{set}_range");
        let n = format!("_{value}_count");
        let total = format!("_{value}_total");
        if nodes(s.root(), "identifier")
            .any(|id| ["int", "type"].contains(&s.get(id)) && tail::declares(id))
            || nodes(
                enclosing(selector, "function_definition").ok_or("expected factory")?,
                "identifier",
            )
            .any(|id| [window.as_str(), n.as_str(), total.as_str()].contains(&s.get(id)))
        {
            return Err("an interval summary would shadow an existing name".into());
        }
        let mut selection = format!(
            "{window} = range(0)\n        {}",
            &s.text[create.start_byte()..update.start_byte()]
        );
        selection.push_str(&format!(
            "{window} = {}{}",
            s.get(range),
            &s.text[update.end_byte()..selector.end_byte()]
        ));
        let measure = s.get(expr);
        let result = format!(
            "{n} = len({window})
{total} = 0
if {n}:
    if (type({width}) is int and type({end}) is int and {width} > 0
            and ({window}.stop - 1) * {width} <= {end}):
        {total} = min({end}, {window}.stop * {width}) - {window}.start * {width}
    else:
        {total} = sum({measure} for {item} in {window})
for {item} in {set}:
    if {item} not in {window}:
        {n} += 1
        {total} += {measure}
return {n}, {total}"
        );
        g.observe(
            "CodeIntervalSummary",
            &[
                ("range", s.get(range)),
                ("width", width),
                ("limit", end),
                ("item", item),
            ],
        )?;
        Ok((selection, result))
    }
}
