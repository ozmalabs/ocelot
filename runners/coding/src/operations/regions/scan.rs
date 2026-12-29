//! Read the coordinates back from the existing union of dirty tile
//! bounds. Each axis must be a clipped, forward, fixed-step traversal.
use super::*;

pub(super) struct Plan<'a> {
    pub fields: Node<'a>,
    pub init: Node<'a>,
    pub implementation: Node<'a>,
    pub seed: Node<'a>,
    pub update: Node<'a>,
    pub backing: String,
    pub rows: Node<'a>,
    pub cells: Node<'a>,
    pub dirty: Node<'a>,
    pub test: String,
    pub bounds: String,
    pub initial: String,
    pub x: Axis,
    pub y: Axis,
}

pub(super) struct Axis {
    pub lo: String,
    pub hi: String,
    pub stop: String,
    step: String,
    pub extent: String,
}

fn simple<'s>(s: &Source<'s>, n: Node<'_>) -> Result<&'s str> {
    if n.kind() != "identifier" {
        return Err("expected a local tile coordinate".into());
    }
    identifier(s.get(n))
}

fn direct<'a>(block: Node<'a>, kind: &'static str) -> impl Iterator<Item = Node<'a>> {
    nodes(block, kind).filter(move |&n| enclosing(n, "block") == Some(block))
}

fn method<'s>(s: &Source<'s>, n: Node<'_>, op: &str) -> Result<(&'s str, &'s str)> {
    let f = field(n, "function")?;
    let [arg] = children(field(n, "arguments")?)[..] else {
        return Err("expected a single boundary".into());
    };
    if !s.is(f, "field", op) {
        return Err(format!("expected a {op} boundary"));
    }
    Ok((s.get(field(f, "value")?), simple(s, arg)?))
}

fn axis(s: &Source<'_>, g: &mut Evidence, cycle: Node<'_>, low: &str, high: &str) -> Result<Axis> {
    let index = simple(s, field(cycle, "pattern")?)?;
    let (range, step) = method(s, field(cycle, "value")?, "step_by")?;
    let block = field(cycle, "body")?;
    let clip = g.one(
        "clipped tile endpoints",
        direct(block, "let_declaration")
            .filter(|&n| s.is(n, "pattern", &format!("({low}, {high})"))),
    )?;
    let [start, end] = children(field(clip, "value")?)[..] else {
        return Err("expected two clipped endpoints".into());
    };
    let (first, origin) = method(s, start, "max")?;
    let (edge, stop) = method(s, end, "min")?;
    let limit = g.one(
        "tile edge at frame boundary",
        direct(block, "let_declaration").filter(|&n| s.is(n, "pattern", edge)),
    )?;
    let (next, extent) = method(s, field(limit, "value")?, "min")?;
    if first != index
        || next != format!("({index} + {step})")
        || [low, high]
            .iter()
            .any(|name| matches!(*name, "left" | "right"))
        || range != format!("({origin} / {step} * {step}..{stop})")
        || limit.end_byte() > clip.start_byte()
    {
        return Err("the step, edge and clipped span must describe the same tile".into());
    }
    Ok(Axis {
        lo: low.into(),
        hi: high.into(),
        stop: stop.into(),
        step: step.into(),
        extent: extent.into(),
    })
}

fn boundary<'s>(s: &Source<'s>, write: Node<'_>, op: &str) -> Result<(&'s str, &'s str)> {
    let bound = simple(s, field(write, "left")?)?;
    let (read, coordinate) = method(s, field(write, "right")?, op)?;
    if bound != read {
        return Err("a bound is updated from a different variable".into());
    }
    Ok((bound, coordinate))
}

fn changed<'s>(
    s: &Source<'s>,
    g: &mut Evidence,
    cells: Node<'_>,
    dirty: Node<'_>,
    y: &Axis,
) -> Result<&'s str> {
    let flag = simple(s, field(dirty, "condition")?)?;
    let block = field(cells, "body")?;
    let init = g.one(
        "per-tile change flag",
        direct(block, "let_declaration").filter(|&n| s.is(n, "pattern", flag)),
    )?;
    let set = g.one(
        "retained pixels changed",
        nodes(block, "assignment_expression").filter(|&n| s.is(n, "left", flag)),
    )?;
    let scan = enclosing(set, "for_expression").ok_or("missing pixel traversal")?;
    if !s.is(init, "value", "false")
        || !s.is(set, "right", "true")
        || matches!(flag, "left" | "right")
        || init.end_byte() > scan.start_byte()
        || !s.is(scan, "value", &format!("{}..{}", y.lo, y.hi))
        || enclosing(scan, "block") != Some(block)
        || scan.end_byte() > dirty.start_byte()
        || dirty.child_by_field_name("alternative").is_some()
        || nodes(block, "continue_expression").next().is_some()
        || nodes(block, "break_expression").next().is_some()
        || nodes(block, "return_expression").next().is_some()
    {
        return Err("expected one complete scan followed by a dirty-tile update".into());
    }
    Ok(flag)
}

fn result_field<'a>(
    s: &Source<'_>,
    g: &mut Evidence,
    record: Node<'a>,
    value: &str,
) -> Result<Node<'a>> {
    g.one(
        "returned tile rectangle",
        children(field(record, "body")?)
            .into_iter()
            .filter(|&n| s.is(n, "value", value)),
    )
}

pub(super) fn bind<'a>(
    s: &'a Source<'_>,
    g: &mut Evidence,
    owner: &str,
    method: &str,
) -> Result<Plan<'a>> {
    let struct_item = g.one(
        "retained frame type",
        children(s.root())
            .into_iter()
            .filter(|&n| n.kind() == "struct_item" && s.is(n, "name", owner)),
    )?;
    let fields = field(struct_item, "body")?;
    let implementation = g.one(
        "inherent tile implementation",
        children(s.root()).into_iter().filter(|&n| {
            n.kind() == "impl_item"
                && s.is(n, "type", owner)
                && n.child_by_field_name("trait").is_none()
        }),
    )?;
    let members = field(implementation, "body")?;
    let update = g.one(
        "tile update",
        children(members)
            .into_iter()
            .filter(|&n| n.kind() == "function_item" && s.is(n, "name", method)),
    )?;
    let block = field(update, "body")?;
    let constructor = g.one(
        "retained frame initializer",
        nodes(members, "struct_expression")
            .filter(|&n| s.is(n, "name", "Self") || s.is(n, "name", owner)),
    )?;
    let init = field(constructor, "body")?;
    if enclosing(constructor, "function_item") == Some(update)
        || nodes(s.root(), "struct_expression").any(|n| s.is(n, "name", owner) && n != constructor)
        || !s
            .get(field(update, "parameters")?)
            .trim_start_matches('(')
            .trim_start()
            .starts_with("&mut self,")
        || ["base_field_initializer", "type_parameters"]
            .iter()
            .any(|kind| nodes(implementation, kind).next().is_some())
    {
        return Err("expected one frame initializer and a mutable update".into());
    }

    let rows = g.one("tile row traversal", direct(block, "for_expression"))?;
    let cells = g.one(
        "tile column traversal",
        direct(field(rows, "body")?, "for_expression"),
    )?;
    let dirty = g.one(
        "update the union of changed tiles",
        direct(field(cells, "body")?, "if_expression").filter(|&n| {
            n.child_by_field_name("condition")
                .is_some_and(|v| v.kind() == "identifier")
        }),
    )?;
    let changed_block = field(dirty, "consequence")?;
    let writes = g.exact(
        "four clipped tile bounds",
        direct(changed_block, "assignment_expression"),
        4,
    )?;
    let (left, x0) = boundary(s, writes[0], "min")?;
    let (top, y0) = boundary(s, writes[1], "min")?;
    let (right, x1) = boundary(s, writes[2], "max")?;
    let (bottom, y1) = boundary(s, writes[3], "max")?;
    let x = axis(s, g, cells, x0, x1)?;
    let y = axis(s, g, rows, y0, y1)?;
    let test = changed(s, g, cells, dirty, &y)?.to_owned();
    if x.step != y.step
        || x.extent == y.extent
        || x.stop == y.stop
        || [x0, y0, x1, y1, left, top, right, bottom]
            .into_iter()
            .collect::<BTreeSet<_>>()
            .len()
            != 8
        || [
            "continue_expression",
            "break_expression",
            "return_expression",
            "try_expression",
        ]
        .iter()
        .any(|kind| nodes(rows, kind).next().is_some())
    {
        return Err("overlapping or incomplete coordinate roles".into());
    }
    let initial = format!("(0, 0, {}, {})", x.extent, y.extent);
    let bounds = format!("({left}, {top}, {right} - {left}, {bottom} - {top})");
    let records = g.exact(
        "seed and incremental damage records",
        nodes(block, "struct_expression"),
        2,
    )?;
    let first = result_field(s, g, records[0], &initial)?;
    let last = result_field(s, g, records[1], &bounds)?;
    let seed = enclosing(first, "return_expression")
        .and_then(|v| v.parent())
        .ok_or("expected a full first frame")?;
    let seed_check = enclosing(seed, "if_expression").ok_or("missing seed guard")?;
    let condition = s.get(field(seed_check, "condition")?);
    let backing = condition
        .strip_prefix("self.")
        .and_then(|v| v.strip_suffix(".is_empty()"))
        .ok_or("expected a retained pixel buffer")?;
    identifier(backing)?;
    g.one(
        "retained buffer field",
        children(fields)
            .into_iter()
            .filter(|&n| s.is(n, "name", backing)),
    )?;
    if seed.end_byte() > rows.start_byte()
        || last.start_byte() <= rows.end_byte()
        || enclosing(seed_check, "block") != Some(block)
        || s.get(field(records[0], "name")?) != s.get(field(records[1], "name")?)
        || s.get(field(first, "field")?) != s.get(field(last, "field")?)
        || !nodes(seed_check, "call_expression")
            .any(|n| s.is(n, "function", &format!("self.{backing}.extend_from_slice")))
        || !nodes(cells, "field_expression").any(|v| s.get(v) == format!("self.{backing}"))
    {
        return Err("expected a full seed and clipped bounds from the same retained buffer".into());
    }
    Ok(Plan {
        fields,
        init,
        implementation,
        seed,
        update: block,
        backing: backing.into(),
        rows,
        cells,
        dirty,
        test,
        bounds,
        initial,
        x,
        y,
    })
}
