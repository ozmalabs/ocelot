//! Recover a request from the recurrence in a factory. No expressions
//! come from a test. Only the two public property names are new.
use super::{plain, statements, tail};
use crate::{evidence::Evidence, source::*, Request, Snapshot};

pub(crate) struct Inferred {
    pub instruction: String,
    pub record: String,
    pub returned: usize,
    pub edit: Edit,
}

pub(crate) fn infer(
    path: &str,
    s: &Source<'_>,
    factory: &str,
    count: &str,
    total: &str,
) -> Result<Inferred> {
    let mut g = Evidence::new("infer record properties");
    let f = g.one(
        "factory imported by the example",
        nodes(s.root(), "function_definition").filter(|n| s.is(*n, "name", factory)),
    )?;
    if f.byte_range().len() > 64 * 1024 {
        return Err("use a small factory for a record summary".into());
    }
    let ret = g.one("record return", nodes(f, "return_statement"))?;
    let call = ret.named_child(0).ok_or("expected a constructor")?;
    let name = field(call, "function")?;
    let record = g.one(
        "returned record",
        nodes(s.root(), "class_definition").filter(|n| s.is(*n, "name", s.get(name))),
    )?;
    let body = field(f, "body")?;
    let consume = g.one(
        "inner loop over a named collection",
        nodes(f, "for_statement").filter(|n| {
            n.child_by_field_name("right").is_some_and(|r| plain(s, r))
                && n.parent().and_then(|b| b.parent()).is_some_and(|outer| {
                    outer.kind() == "for_statement"
                        && outer.parent() == Some(body)
                        && outer.child_by_field_name("body") == n.parent()
                })
        }),
    )?;
    let block = consume.parent().ok_or("missing outer loop")?;
    let set = field(consume, "right")?;
    let item = field(consume, "left")?;
    let (value, measurement) = statements(field(consume, "body")?)
        .first()
        .and_then(|n| tail::assignment(*n))
        .ok_or("expected one measure at the start of the inner loop")?;
    let (seed, parameter) = statements(block)
        .last()
        .filter(|n| n.start_byte() >= consume.end_byte())
        .and_then(|n| tail::assignment(*n))
        .ok_or("expected the final step to advance the unit")?;
    let mentions = |id| nodes(measurement, "identifier").any(|n| s.get(n) == s.get(id));
    if !plain(s, parameter) || !mentions(parameter) || !mentions(item) {
        return Err("the measure must use both the item and the advancing unit".into());
    }
    // Do not substitute an enumerating implementation for an unsupported
    // range update. The interval operation must itself verify its shape.
    let compact = nodes(block, "attribute")
        .any(|a| s.is(a, "object", s.get(set)) && s.is(a, "attribute", "update"));
    let kind = if compact { "intervals of " } else { "" };
    for id in [
        s.get(value),
        s.get(set),
        s.get(parameter),
        s.get(seed),
        count,
        total,
        factory,
    ] {
        identifier(id)?;
    }
    let instruction = format!(
        "Summarize {kind}{} over {} at {} from {} as {count} and {total} in {factory}.",
        s.get(value),
        s.get(set),
        s.get(parameter),
        s.get(seed)
    );

    // Use exactly the typed planner, including its second read and
    // operand checks. Accept only a single insertion at the class end.
    let request = Request {
        instructions: instruction.clone(),
        sources: vec![Snapshot {
            path: path.into(),
            text: s.text.into(),
        }],
    };
    let (_, revisions) = crate::plan(&request, &mut Evidence::new(&instruction))?;
    let [revision] = revisions.as_slice() else {
        return Err("expected one new record summary".into());
    };
    let offset = record.end_byte();
    let addition = revision
        .updated
        .as_deref()
        .and_then(|text| text.strip_prefix(&s.text[..offset]))
        .and_then(|text| text.strip_suffix(&s.text[offset..]))
        .filter(|text| !text.is_empty())
        .ok_or("the summary must only add methods to the returned record")?;
    Ok(Inferred {
        instruction,
        record: s.get(name).into(),
        returned: ret.start_position().row + 1,
        edit: Edit::insert(offset, addition),
    })
}
