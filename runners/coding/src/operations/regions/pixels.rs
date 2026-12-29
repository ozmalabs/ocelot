//! Derive a per-tile box from the existing compare-and-copy, without
//! changing pixel retention, the damage union, or the caller's counters.
use super::{emit::Fragment, *};

struct Comparison<'a> {
    scan: Node<'a>,
    copy: Node<'a>,
    row: String,
    new: String,
    old: String,
}

fn local<'s>(s: &Source<'s>, n: Node<'_>) -> Result<&'s str> {
    let pattern = field(n, "pattern")?;
    if pattern.kind() != "identifier" {
        return Err("expected a single pixel row binding".into());
    }
    identifier(s.get(pattern))
}

fn compare<'a>(s: &Source<'_>, p: &scan::Plan<'a>, g: &mut Evidence) -> Result<Comparison<'a>> {
    let set = g.one(
        "set the tile change flag",
        nodes(p.cells, "assignment_expression").filter(|&n| s.is(n, "left", &p.test)),
    )?;
    let dirty = enclosing(set, "if_expression").ok_or("missing slice comparison")?;
    let body = field(dirty, "consequence")?;
    let scan = enclosing(set, "for_expression").ok_or("missing row loop")?;
    let block = field(scan, "body")?;
    let row = local(s, scan)?;
    let locals: Vec<_> = children(block)
        .into_iter()
        .filter(|v| v.kind() == "let_declaration")
        .collect();
    let declaration = *locals.first().ok_or("missing row span")?;
    let span = local(s, declaration)?;
    let width = &p.x.extent;
    let expected = format!("{row} * {width} + {}..{row} * {width} + {}", p.x.lo, p.x.hi);
    if !s.is(declaration, "value", &expected)
        || children(block).len() != locals.len() + 1
        || enclosing(dirty, "block") != Some(block)
        || dirty.child_by_field_name("alternative").is_some()
        || enclosing(set, "block") != Some(body)
        || locals.iter().any(|n| n.end_byte() > dirty.start_byte())
    {
        return Err("expected a comparison over the exact clipped row".into());
    }
    let seed = enclosing(p.seed, "if_expression").ok_or("missing seed branch")?;
    let backing = &p.backing;
    let fill = g.one(
        "seed the retained buffer",
        nodes(seed, "call_expression")
            .filter(|&n| s.is(n, "function", &format!("self.{backing}.extend_from_slice"))),
    )?;
    let [frame] = children(field(fill, "arguments")?)[..] else {
        return Err("expected one initial pixel buffer".into());
    };
    let pixels = identifier(s.get(frame))?;
    let method = enclosing(scan, "function_item").ok_or("missing frame method")?;
    let argument = g.one(
        "incoming pixel slice",
        children(field(method, "parameters")?)
            .into_iter()
            .filter(|&n| s.is(n, "pattern", pixels)),
    )?;
    if !matches!(
        s.get(field(argument, "type")?),
        "&[u8]" | "&[u16]" | "&[u32]" | "&[u64]"
    ) || nodes(p.update, "let_declaration").any(|n| s.is(n, "pattern", pixels))
    {
        return Err("expected a slice of integer pixels from the caller".into());
    }
    let source = format!("{pixels}[{span}.clone()]");
    let target = format!("self.{backing}[{span}.clone()]");
    let (new, old, transfer) = match locals.as_slice() {
        [_] => {
            let transfer = format!("{target}.copy_from_slice(&{pixels}[{span}]);");
            (source, target, transfer)
        }
        [_, a, b]
            if s.is(*a, "value", &format!("&{source}"))
                && s.is(*b, "value", &format!("&mut self.{backing}[{span}]")) =>
        {
            let (from, to) = (local(s, *a)?, local(s, *b)?);
            (
                from.to_string(),
                to.to_string(),
                format!("{to}.copy_from_slice({from});"),
            )
        }
        _ => return Err("use the same span for the compared source and retained slices".into()),
    };
    let copy = g.one(
        "copy the changed slice",
        children(body).into_iter().filter(|&n| s.get(n) == transfer),
    )?;
    s.check_reachable(copy)?;
    if !(s.is(dirty, "condition", &format!("{new} != {old}"))
        || s.is(dirty, "condition", &format!("{old} != {new}")))
        || copy.end_byte() > set.start_byte()
        || !copy
            .next_named_sibling()
            .is_some_and(|n| Some(n) == set.parent() && n.next_named_sibling().is_none())
    {
        return Err("expected a direct unequal-slice copy before setting the flag".into());
    }
    g.observe(
        "CodeComparedRow",
        &[
            ("row", row),
            ("span", span),
            ("incoming", &new),
            ("retained", &old),
            ("width", width),
            ("copy_line", &(copy.start_position().row + 1).to_string()),
        ],
    )?;
    Ok(Comparison {
        scan,
        copy,
        row: row.into(),
        new,
        old,
    })
}

pub(super) fn collect(
    s: &Source<'_>,
    p: &scan::Plan<'_>,
    names: &Names,
    g: &mut Evidence,
) -> Result<Vec<Fragment>> {
    let Comparison {
        scan,
        copy,
        row,
        new,
        old,
    } = compare(s, p, g)?;
    let Names {
        start,
        extent,
        full,
        append,
        ..
    } = names;
    let (x0, x1) = (&p.x.lo, &p.x.hi);
    let (y0, y1) = (&p.y.lo, &p.y.hi);
    let flag = &p.test;
    if [x0, &row]
        .into_iter()
        .any(|v| matches!(v.as_str(), "first" | "last" | "pairs"))
    {
        return Err("pixel coordinates conflict with the row comparison".into());
    }
    let begin = format!("let mut {extent} = ({x1}, {y1}, {x0}, {y0});");
    let measure = format!(
        r#"if !{full} {{
    let pairs = {new}.iter().zip({old}.iter());
    let first = pairs.clone().position(|(a, b)| a != b);
    let last = pairs.clone().rposition(|(a, b)| a != b);
    if let (Some(first), Some(last)) = (first, last) {{
        {extent}.0 = {extent}.0.min({x0} + first);
        {extent}.1 = {extent}.1.min({row});
        {extent}.2 = {extent}.2.max({x0} + last + 1);
        {extent}.3 = {row} + 1;
    }}
}}"#
    );
    let capture = Fragment::statement(s, copy, true, measure)?;
    // An extra operation here could have modified either slice after
    // comparison. On replay only our own measurement may intervene.
    if let Some(prior) = copy.prev_named_sibling() {
        if prior.prev_named_sibling().is_some()
            || !capture
                .existing(s)
                .is_some_and(|range| range.contains(&prior.start_byte()))
        {
            return Err("a pixel operation intervenes before the slice copy".into());
        }
    }
    let combine = format!(
        r#"if {flag} && !{full} {{
    let (left, top, right, bottom) = {extent};
    let rect = (left, top, right - left, bottom - top);
    {start} = Some(match {start} {{
        Some((x, y, w, h)) if x + w == left && y == top && h == rect.3 => {{
            (x, y, right - x, h)
        }}
        Some(previous) => {{
            {full} = !self.{append}(previous);
            rect
        }}
        None => rect,
    }});
}}"#
    );
    let flush = format!(
        r#"if !{full} {{
    if let Some(rect) = {start} {{
        {full} = !self.{append}(rect);
    }}
}}"#
    );
    Ok(vec![
        Fragment::statement(
            s,
            p.cells,
            true,
            format!("let mut {start}: Option<(usize, usize, usize, usize)> = None;"),
        )?,
        Fragment::statement(s, scan, true, begin)?,
        capture,
        Fragment::statement(s, p.dirty, false, combine)?,
        Fragment::statement(s, p.cells, false, flush)?,
    ])
}
