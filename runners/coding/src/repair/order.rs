//! Give failing checks a chance to run before an earlier check warms a
//! shared cache. Never splice evidence from two different executions.
use super::*;

pub(super) fn validate(reading: &Reading, probe: &Probe<'_>) -> Result<()> {
    match (probe.first, reading.execution_order.as_deref()) {
        (None, None) => Ok(()),
        (Some(_), None) if reading.invalid.is_some() => Ok(()),
        (Some(first), Some(order)) if reading.invalid.is_none() => {
            let ids: BTreeSet<_> = reading.passed.iter().chain(&reading.failed).collect();
            if first.is_empty()
                || !order.starts_with(first)
                || ids.len() != order.len()
                || order.iter().collect::<BTreeSet<_>>() != ids
            {
                return Err(
                    "the observed order must start with the failures and include every check once"
                        .into(),
                );
            }
            Ok(())
        }
        _ => Err("missing or unexpected test execution order".into()),
    }
}

fn reached(reading: &Reading) -> BTreeSet<(&str, usize)> {
    let failed: BTreeSet<_> = reading.failed.iter().collect();
    reading
        .traces
        .iter()
        .filter(|trace| failed.contains(&trace.check))
        .flat_map(|trace| trace.lines.iter().map(|&line| (trace.path.as_str(), line)))
        .collect()
}

/// Preserve complete text and object aliasing except for relocated default
/// representations in pytest's explanation. The assertion itself, numbers
/// in data, quoted strings and application messages remain literal.
fn representations(text: &str) -> Vec<(&str, usize)> {
    let mut sections = Vec::new();
    let mut ids = BTreeMap::new();
    let mut start = 0;
    if text.starts_with("AssertionError: assert ") {
        for (at, pattern) in text.match_indices(" at 0x") {
            let Some((_, line)) = text[..at].rsplit_once('\n') else {
                continue;
            };
            let Some(lead) = line
                .trim_start()
                .strip_prefix("+  ")
                .and_then(|detail| detail.trim_start().strip_prefix("where "))
            else {
                continue;
            };
            let Some((prefix, repr)) = lead.rsplit_once('<') else {
                continue;
            };
            let Some(name) = repr
                .strip_suffix(" object")
                .or_else(|| repr.strip_prefix("function "))
            else {
                continue;
            };
            if prefix.contains(['"', '\''])
                || !name
                    .split('.')
                    .all(|v| crate::source::identifier(v).is_ok())
            {
                continue;
            }
            let offset = at + pattern.len();
            let Some((address, _)) = text[offset..].split_once('>') else {
                continue;
            };
            if !(10..=16).contains(&address.len())
                || !address
                    .bytes()
                    .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
            {
                continue;
            }
            let next = ids.len() + 1;
            sections.push((&text[start..offset], *ids.entry(address).or_insert(next)));
            start = offset + address.len();
        }
    }
    sections.push((&text[start..], 0));
    sections
}

fn compared_messages(first: &Reading, later: &Reading) -> Option<usize> {
    if first.diagnostics.len() != later.diagnostics.len() {
        return None;
    }
    let mut relocated = 0;
    for (id, text) in &first.diagnostics {
        let current = later.diagnostics.get(id)?;
        if current != text {
            if representations(text) != representations(current) {
                return None;
            }
            relocated += 1;
        }
    }
    Some(relocated)
}

fn frames(reading: &Reading) -> BTreeMap<(&str, &str), &[usize]> {
    reading
        .traces
        .iter()
        .filter(|t| !t.frames.is_empty())
        .map(|t| ((t.check.as_str(), t.path.as_str()), t.frames.as_slice()))
        .collect()
}

impl<F: FnMut(&Probe<'_>) -> Result<Reading>> Experiment<'_, F> {
    pub(super) fn observe_order(
        &mut self,
        graph: &mut Evidence,
        goal: NodeID,
        parent: &Reading,
    ) -> Result<Reading> {
        trace::validate(self.ctx, parent)?;
        self.first = parent.failed.clone();
        let observed = self.measure("failures_first", None)?;
        if let Some(problem) = &observed.invalid {
            graph.order_sample(goal, &observed, "invalid", 0, 0)?;
            return Err(format!(
                "could not repeat the full suite with failures first: {problem}"
            ));
        }
        trace::validate(self.ctx, &observed)?;
        // The same named outcomes alone could mask an unrelated exception.
        let relocated = compared_messages(parent, &observed);
        if assessment::outcomes(&parent.named("", ""))?
            != assessment::outcomes(&observed.named("", ""))?
            || relocated.is_none()
            || frames(parent) != frames(&observed)
        {
            graph.order_sample(goal, &observed, "changed", 0, 0)?;
            return Err("outcomes or diagnostics changed when failures ran first. Check test isolation before editing".into());
        }
        let additional = reached(&observed).difference(&reached(parent)).count();
        graph.order_sample(
            goal,
            &observed,
            "repeated",
            additional,
            relocated.unwrap_or_default(),
        )?;
        Ok(observed)
    }
}

#[cfg(test)]
mod tests {
    use super::representations;

    #[test]
    fn relocate_only_default_reprs_in_explanations_and_keep_aliases() {
        let nested = "AssertionError: assert 2 == 1\n +  where 2 = <function size at 0x7faf223eda90>()\n +    where <function size at 0x7faf223eda90> = ds.size";
        assert_eq!(
            representations(nested),
            representations(&nested.replace("7faf", "7fba"))
        );
        assert_ne!(
            representations(nested),
            representations(&nested.replacen("7faf", "7fba", 1))
        );
        let value = "AssertionError: assert 4 == 7\n +  where 4 = <function count at 0x7f37907eda90>(<ds.Bag object at 0x7faf223eda90>, <ds.Bag object at 0x7faf223eda90>)";
        let moved = value
            .replace("0x7f37907eda90", "0x7780223eda90")
            .replace("0x7faf223eda90", "0x7faf223ed180");
        assert_eq!(representations(value), representations(&moved));
        for different in [
            moved.replacen("0x7faf223ed180", "0x7fa37a3eda91", 1),
            moved.replace("ds.Bag", "ds.Box"),
            moved.replace("4 =", "5 ="),
        ] {
            assert_ne!(representations(value), representations(&different));
        }
        for literal in [
            "ValueError: <Thing object at 0x7faf223eda90>",
            "AssertionError: assert <Object object at 0x7faf223eda90> is None",
            "AssertionError: assert not x\n +  where x = '<Thing object at 0x7faf223eda90>'",
            "AssertionError: assert x\n +  where x = 0x7faf223eda90",
        ] {
            assert_ne!(
                representations(literal),
                representations(&literal.replace("7faf", "7fba"))
            );
        }
    }
}
