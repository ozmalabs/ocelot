//! Learn possible combinations from incomplete trials. An edit must fix
//! exactly the failing checks that reached it and preserve a control at
//! that line. Combinations still compete and run as ordinary candidates.
use super::*;

const MAX_PARTS: usize = 4;
const MAX_GROUPS: usize = 16;

struct Part {
    id: NodeID,
    index: usize,
    fixed: u32,
}

/// Pick the first missing check, not the next edit in filename order.
/// Every disjoint cover has exactly one choice for that check.
fn cover(
    parts: &[Part],
    left: u32,
    path: &mut Vec<usize>,
    groups: &mut Vec<Vec<usize>>,
) -> Result<()> {
    if left == 0 {
        groups.push(path.clone());
        if groups.len() > MAX_GROUPS {
            return Err("too many competing combinations. Add a distinguishing check".into());
        }
    } else if path.len() < MAX_PARTS {
        let first = 1u32 << left.trailing_zeros();
        for (i, part) in parts.iter().enumerate() {
            if part.fixed & first != 0 && part.fixed & !left == 0 {
                path.push(i);
                cover(parts, left ^ part.fixed, path, groups)?;
                path.pop();
            }
        }
    }
    Ok(())
}

impl Evidence {
    fn part_mask(&mut self, node: NodeID, failed: &[NodeID]) -> Result<u32> {
        let [trial] = self.related(node, "measured_by")[..] else {
            return Err("expected one measurement per component".into());
        };
        let fixes = self.related(trial, "fixes");
        let mut mask = 0;
        for check in fixes {
            let bit = failed
                .iter()
                .position(|n| *n == check)
                .ok_or("unrecognised fixed check")?;
            mask |= 1u32 << bit;
        }
        Ok(mask)
    }

    pub(crate) fn combine_repairs(
        &mut self,
        goal: NodeID,
        candidate: NodeID,
        parent: &Reading,
        changes: &mut Vec<Change>,
    ) -> Result<()> {
        if !(2..=32).contains(&parent.failed.len()) {
            return Ok(());
        }
        let [trial] = self.related(candidate, "measured_by")[..] else {
            return Ok(());
        };
        let [site] = self.related(candidate, "at_site")[..] else {
            return Ok(());
        };
        let index: usize = self
            .repair_attr(candidate, "index")?
            .parse()
            .map_err(|_| "invalid repair index")?;
        let change = changes.get(index).ok_or("missing repair component")?;
        if change.binding.is_some()
            || matches!(
                change.operation,
                "omit_missing_entries" | "parameter_default"
            )
            || self.repair_attr(trial, "status")? != "incomplete"
            || self.repair_attr(site, "passing_checks")? == "0"
        {
            return Ok(());
        }
        let fixed = self.related(trial, "fixes");
        if fixed.is_empty() {
            return Ok(());
        }
        let mut names = BTreeSet::new();
        for id in fixed {
            names.insert(self.repair_attr(id, "name")?.to_owned());
        }
        let reached: BTreeSet<_> = parent
            .traces
            .iter()
            .filter(|t| {
                t.path == change.path
                    && t.lines.contains(&change.line)
                    && parent.failed.contains(&t.check)
            })
            .map(|t| t.check.clone())
            .collect();
        if reached != names {
            return Ok(());
        }
        let [original] = self.related(goal, "measured_by")[..] else {
            return Err("missing baseline for combination".into());
        };
        let failed = self.related(original, "reproduces");
        if failed.len() != parent.failed.len() {
            return Err("incomplete baseline check set".into());
        }
        let mut parts = vec![];
        for id in self.related(goal, "independent_part") {
            if self.repair_attr(id, "path")? != change.path {
                continue;
            }
            let index = self
                .repair_attr(id, "index")?
                .parse()
                .map_err(|_| "invalid earlier component index")?;
            parts.push(Part {
                id,
                index,
                fixed: self.part_mask(id, &failed)?,
            });
        }
        if parts.len() >= 32 {
            return Err("too many partial repairs. Narrow the exercise".into());
        }
        self.link(goal, "independent_part", candidate)?;
        let full = u32::MAX >> (32 - failed.len());
        let mut groups = vec![];
        cover(
            &parts,
            full ^ self.part_mask(candidate, &failed)?,
            &mut vec![parts.len()],
            &mut groups,
        )?;
        if groups.len() + self.related(goal, "assembled").len() > MAX_GROUPS {
            return Err("narrow the competing repair groups with a check".into());
        }
        parts.push(Part {
            id: candidate,
            index,
            fixed: self.part_mask(candidate, &failed)?,
        });
        let mut next = vec![];
        for group in groups {
            let mut components = vec![];
            for i in group {
                let p = &parts[i];
                let item = changes.get(p.index).ok_or("missing repair component")?;
                components.push((p.id, item.clone()));
            }
            components.sort_by_key(|(_, item)| item.start);
            let mut change = components[0].1.clone();
            change.priority = components
                .iter()
                .map(|(_, item)| item.priority)
                .min()
                .ok_or("empty repair group")?;
            change.operation = "combine_repairs";
            change.end = components.last().ok_or("missing repair item")?.1.end;
            change.replacement.clear();
            change.binding = Some(Box::new(Binding::Combined(components)));
            next.push(change);
        }
        if !next.is_empty() {
            self.repair_candidates(goal, &next, Some(parent), None)?;
            changes.extend(next);
        }
        Ok(())
    }

    pub(super) fn joint_sites(
        &mut self,
        goal: NodeID,
        candidate: NodeID,
        parts: &[(NodeID, Change)],
        parent: &Reading,
    ) -> Result<()> {
        let mut passes = BTreeSet::new();
        let mut frames = BTreeSet::new();
        let mut hits = BTreeSet::new();
        for (node, change) in parts {
            self.link(candidate, "combines", *node)?;
            for trace in parent.traces.iter().filter(|t| t.path == change.path) {
                let failed = parent.failed.contains(&trace.check);
                if failed && trace.frames.contains(&change.line) {
                    frames.insert(&trace.check);
                }
                if trace.lines.contains(&change.line) {
                    if failed {
                        hits.insert(&trace.check);
                    } else {
                        passes.insert(&trace.check);
                    }
                }
            }
        }
        if hits.len() != parent.failed.len() || passes.is_empty() {
            return Err("incomplete joint coverage".into());
        }
        let region = self.node(
            "CodeRepairRegion",
            &[
                ("failing_checks", &hits.len().to_string()),
                ("passing_checks", &passes.len().to_string()),
                ("failure_frames", &frames.len().to_string()),
            ],
        );
        self.link(candidate, "at_site", region)?;
        self.link(goal, "assembled", candidate)
    }
}
