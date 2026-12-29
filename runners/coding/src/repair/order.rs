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
            graph.order_sample(goal, &observed, "invalid", 0)?;
            return Err(format!(
                "could not repeat the full suite with failures first: {problem}"
            ));
        }
        trace::validate(self.ctx, &observed)?;
        // The same named outcomes alone could mask an unrelated exception.
        // Keep diagnostic comparison exact, even on unstable representations.
        if assessment::outcomes(&parent.named("", ""))?
            != assessment::outcomes(&observed.named("", ""))?
            || parent.diagnostics != observed.diagnostics
        {
            graph.order_sample(goal, &observed, "changed", 0)?;
            return Err("outcomes or diagnostics changed when failures ran first. Check test isolation before editing".into());
        }
        let additional = reached(&observed).difference(&reached(parent)).count();
        graph.order_sample(goal, &observed, "repeated", additional)?;
        Ok(observed)
    }
}
