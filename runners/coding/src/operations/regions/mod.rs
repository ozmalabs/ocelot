//! Expose the rectangles already traversed by a row-major tile update.
//! Use the original clipping, seed and dirty predicate. Only collect
//! horizontal runs and combine vertically adjacent runs of equal width.
mod emit;
mod pixels;
mod scan;

use crate::{evidence::Evidence, source::*};
use std::collections::BTreeSet;
use tree_sitter::Node;

#[derive(Clone, Copy)]
pub(super) struct Mode {
    pixels: bool,
    clear: bool,
}

impl Mode {
    pub(super) fn parse(unit: &str, policy: &[&str]) -> Result<Self> {
        let pixels = match unit {
            "tiles" => false,
            "pixels" => true,
            _ => return Err("choose changed tiles or changed pixels".into()),
        };
        let clear = match policy {
            [] => false,
            ["and", "clear", "on", "error"] => true,
            _ => return Err("use and clear on error to clear previously exposed regions".into()),
        };
        Ok(Self { pixels, clear })
    }
}

pub(super) fn declares(s: &Source<'_>, owner: &str) -> bool {
    owner.split_once('.').is_some_and(|(name, method)| {
        children(s.root()).into_iter().any(|n| {
            n.kind() == "impl_item"
                && s.is(n, "type", name)
                && nodes(n, "function_item").any(|f| s.is(f, "name", method))
        })
    })
}

struct Names {
    output: String,
    limit: String,
    count: String,
    append: String,
    full: String,
    start: String,
    extent: String,
}

impl Names {
    fn new(name: &str) -> Result<Self> {
        identifier(name)?;
        if name.len() > 24
            || !name.as_bytes()[0].is_ascii_lowercase()
            || name.chars().any(|ch| ch.is_ascii_uppercase())
        {
            return Err("expected a short lowercase Rust accessor name".into());
        }
        Ok(Self {
            output: name.into(),
            limit: format!("MAX_{}", name.to_ascii_uppercase()),
            count: format!("{name}_len"),
            append: format!("push_{name}_run"),
            full: format!("{name}_overflow"),
            start: format!("{name}_start"),
            extent: format!("{name}_extent"),
        })
    }

    fn fresh(&self, s: &Source<'_>, class: &str) -> Result<()> {
        let reserved: BTreeSet<_> = [
            &self.output,
            &self.limit,
            &self.count,
            &self.append,
            &self.full,
            &self.start,
            &self.extent,
        ]
        .into_iter()
        .map(String::as_str)
        .collect();
        for item in children(s.root()) {
            let owns_names = (item.kind() == "struct_item" && s.is(item, "name", class))
                || (item.kind() == "impl_item" && s.is(item, "type", class));
            if owns_names
                && ["identifier", "field_identifier"]
                    .iter()
                    .any(|kind| nodes(item, kind).any(|v| reserved.contains(s.get(v))))
            {
                return Err("existing region state or a conflicting identifier".into());
            }
            if s.is(item, "name", &self.limit)
                || item.kind() == "use_declaration"
                    && (s.get(item).contains(&self.limit) || s.get(item).contains('*'))
            {
                return Err("the region capacity name may already be in use".into());
            }
        }
        Ok(())
    }
}

pub(super) fn add(
    s: &Source<'_>,
    g: &mut Evidence,
    owner: &str,
    output: &str,
    limit: &str,
    mode: Mode,
) -> Result<Vec<Edit>> {
    let (class, method) = owner
        .split_once('.')
        .ok_or("name the Rust type and update method")?;
    identifier(class)?;
    identifier(method)?;
    let names = Names::new(output)?;
    let capacity = limit
        .parse::<usize>()
        .ok()
        .filter(|n| (1..=256).contains(n) && n.to_string() == limit)
        .ok_or("choose a region capacity from 1 to 256")?;
    let bound = scan::bind(s, g, class, method)?;
    let parts = emit::fragments(s, &bound, &names, capacity, mode, g)?;
    let present = parts.iter().filter(|p| p.existing(s).is_some()).count();
    g.observe(
        "CodeTileRegions",
        &[
            ("type", class),
            ("method", method),
            ("accessor", output),
            ("capacity", limit),
            ("changed", &bound.test),
            ("bounds", &bound.bounds),
            ("seed", &bound.initial),
            ("unit", if mode.pixels { "pixels" } else { "tiles" }),
            ("on_error", if mode.clear { "clear" } else { "retain" }),
            ("overflow", "one bounding rectangle"),
            ("pieces", &parts.len().to_string()),
        ],
    )?;
    if present == 0 {
        names.fresh(s, class)?;
        return Ok(parts
            .into_iter()
            .map(|p| Edit::insert(p.offset, p.code))
            .collect());
    }
    // Remove each exact fragment in memory, rebind the original loop
    // independently and reconstruct every byte. Never fill in fragments
    // of a partially applied or different policy.
    if present != parts.len() {
        return Err("incomplete or conflicting region collection".into());
    }
    let plain = s.rewrite(
        parts
            .iter()
            .map(|p| {
                Ok(Edit {
                    range: p.existing(s).ok_or("missing region fragment")?,
                    value: String::new(),
                })
            })
            .collect::<Result<Vec<_>>>()?,
    )?;
    let base = Source::snapshot("before.rs", &plain)?;
    names.fresh(&base, class)?;
    let mut replay = Evidence::new("check tile loop");
    let original = scan::bind(&base, &mut replay, class, method)?;
    let edits = emit::fragments(&base, &original, &names, capacity, mode, &mut replay)?
        .into_iter()
        .map(|p| Edit::insert(p.offset, p.code))
        .collect();
    if base.rewrite(edits)? != s.text {
        return Err("region edits changed their source bindings".into());
    }
    Ok(vec![])
}
