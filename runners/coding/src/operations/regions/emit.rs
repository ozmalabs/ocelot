use super::*;
use std::ops::Range;

/// Exact insertions relative to original syntax. A later replay must
/// find the same bytes immediately adjacent to the same anchors.
pub(super) struct Fragment {
    pub offset: usize,
    pub code: String,
    before: bool,
}

impl Fragment {
    pub fn existing(&self, s: &Source<'_>) -> Option<Range<usize>> {
        let start = if self.before {
            self.offset.checked_sub(self.code.len())?
        } else {
            self.offset
        };
        let range = start..start + self.code.len();
        (s.text.get(range.clone())? == self.code).then_some(range)
    }

    pub(super) fn statement(
        s: &Source<'_>,
        node: Node<'_>,
        before: bool,
        lines: String,
    ) -> Result<Self> {
        let place = s.line(node)?;
        let pad = s.indent(node)?;
        let code = lines.lines().map(|line| format!("{pad}{line}\n")).collect();
        Ok(Self {
            offset: if before { place.start } else { place.end },
            code: line_endings(s, code),
            before,
        })
    }
}

fn line_endings(s: &Source<'_>, code: String) -> String {
    if s.text.contains("\r\n") {
        code.replace('\n', "\r\n")
    } else {
        code
    }
}

fn closing(s: &Source<'_>, block: Node<'_>, fields: bool) -> Result<(usize, String)> {
    let brace = block
        .end_byte()
        .checked_sub(1)
        .ok_or("missing closing brace")?;
    let offset = s.text[..brace]
        .rfind('\n')
        .ok_or("expected a multiline Rust block")?
        + 1;
    let prefix = &s.text[offset..brace];
    if !s.get(block).ends_with('}')
        || !prefix.bytes().all(|b| b == b' ')
        || fields && !s.text[..offset].trim_end().ends_with(',')
    {
        return Err(
            "expected one field per line, a trailing comma and a separate closing brace".into(),
        );
    }
    Ok((offset, format!("{prefix}    ")))
}

pub(super) fn fragments(
    s: &Source<'_>,
    p: &scan::Plan<'_>,
    n: &Names,
    capacity: usize,
    mode: Mode,
    graph: &mut Evidence,
) -> Result<Vec<Fragment>> {
    let Names {
        output,
        limit,
        count,
        append,
        full,
        start,
        ..
    } = n;
    let (storage, pad) = closing(s, p.fields, true)?;
    let (init, init_pad) = closing(s, p.init, true)?;
    let (api, member_pad) = closing(s, field(p.implementation, "body")?, false)?;
    if member_pad != "    " || pad != "    " {
        return Err("expected a top-level frame type".into());
    }
    let rect = "(usize, usize, usize, usize)";
    let when = if mode.clear {
        "the last update, empty after an error"
    } else {
        "the last successful update"
    };
    let methods = format!(
        r#"
    /// Clipped rectangles from {when}.
    pub fn {output}(&self) -> &[{rect}] {{
        &self.{output}[..self.{count}]
    }}

    fn {append}(&mut self, run: {rect}) -> bool {{
        let (x, y, width, height) = run;
        for (left, top, span, rows) in &mut self.{output}[..self.{count}] {{
            if *left == x && *span == width && *top + *rows == y {{
                *rows += height;
                return true;
            }}
        }}
        if self.{count} == {limit} {{
            return false;
        }}
        self.{output}[self.{count}] = run;
        self.{count} += 1;
        true
    }}
"#
    );
    let (x0, x1, end_x) = (&p.x.lo, &p.x.hi, &p.x.stop);
    let (y0, y1) = (&p.y.lo, &p.y.hi);
    let flag = &p.test;
    let collect = format!(
        r#"if !{full} {{
    if {flag} && {start}.is_none() {{
        {start} = Some({x0});
    }}
    if !{flag} || {x1} == {end_x} {{
        if let Some(left) = {start}.take() {{
            let right = if {flag} {{ {x1} }} else {{ {x0} }};
            let run = (left, {y0}, right - left, {y1} - {y0});
            {full} = !self.{append}(run);
        }}
    }}
}}"#
    );
    let initial = format!("self.{output}[0] = {};\nself.{count} = 1;", p.initial);
    let overflow = format!(
        "if {full} {{\n    self.{output}[0] = {};\n    self.{count} = 1;\n}}",
        p.bounds
    );
    let reset = format!("self.{count} = 0;");
    let init_state = format!("let mut {full} = false;");
    let mut parts = vec![
        Fragment {
            offset: storage,
            code: line_endings(
                s,
                format!("{pad}{output}: [{rect}; {limit}],\n{pad}{count}: usize,\n"),
            ),
            before: true,
        },
        Fragment {
            offset: init,
            code: line_endings(
                s,
                format!("{init_pad}{output}: [(0, 0, 0, 0); {limit}],\n{init_pad}{count}: 0,\n"),
            ),
            before: true,
        },
        Fragment {
            offset: api,
            code: line_endings(s, methods),
            before: true,
        },
        Fragment {
            offset: p.implementation.end_byte(),
            code: line_endings(s, format!("\n\nconst {limit}: usize = {capacity};")),
            before: false,
        },
        Fragment::statement(s, p.seed, true, initial)?,
        Fragment::statement(s, p.rows, false, overflow)?,
    ];
    if mode.clear {
        let first = children(p.update)
            .into_iter()
            .find(|&n| s.get(n) != reset)
            .filter(|n| n.kind() == "let_declaration")
            .ok_or("expected update to start with the local frame dimensions")?;
        parts.push(Fragment::statement(s, first, true, reset)?);
        parts.push(Fragment::statement(s, p.rows, true, init_state)?);
    } else {
        parts.push(Fragment::statement(
            s,
            p.rows,
            true,
            format!("{reset}\n{init_state}"),
        )?);
    }
    if mode.pixels {
        parts.extend(pixels::collect(s, p, n, graph)?);
    } else {
        parts.push(Fragment::statement(
            s,
            p.cells,
            true,
            format!("let mut {start} = None;"),
        )?);
        parts.push(Fragment::statement(s, p.dirty, false, collect)?);
    }
    Ok(parts)
}
