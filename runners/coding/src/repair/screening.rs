//! Reuse counterexamples during a search. A screen can refute a change.
//! Only a complete observation can advance it to confirmation.
use super::{Checks, Evidence, NodeID, Reading, Result};
use std::collections::BTreeSet;

pub(super) struct Screen {
    selected: Vec<String>,
    total: usize,
}

impl Screen {
    pub(super) fn from_parent(
        checks: &Checks,
        parent: &Reading,
        graph: &mut Evidence,
        goal: NodeID,
    ) -> Result<Self> {
        let inventory: BTreeSet<_> = parent.failed.iter().chain(&parent.passed).collect();
        let mut names = BTreeSet::new();
        for name in &checks.screen {
            if !inventory.contains(name) || !names.insert(name) {
                return Err("screen must select distinct methods from the parent check".into());
            }
        }
        if !names.is_empty() {
            names.extend(&parent.failed);
            graph.screen_plan(goal, &names)?;
        }
        Ok(Self {
            selected: names.into_iter().cloned().collect(),
            total: inventory.len(),
        })
    }

    pub(super) fn active(&self) -> bool {
        !self.selected.is_empty() && self.selected.len() < self.total
    }

    pub(super) fn methods(&self) -> &[String] {
        &self.selected
    }

    pub(super) fn observe(
        &self,
        graph: &mut Evidence,
        candidate: NodeID,
        r: &Reading,
    ) -> Result<bool> {
        if r.invalid.is_none() {
            let mut names = r.passed.iter().chain(&r.failed).collect::<Vec<_>>();
            names.sort();
            if !names.into_iter().eq(self.selected.iter()) {
                return Err("the screen did not measure the requested methods".into());
            }
        }
        graph.screen_receipt(candidate, &self.selected, r)
    }

    pub(super) fn refine(
        &mut self,
        graph: &mut Evidence,
        goal: NodeID,
        candidate: NodeID,
        full: &Reading,
    ) -> Result<()> {
        if full
            .failed
            .iter()
            .any(|id| self.selected.binary_search(id).is_ok())
        {
            // A changed answer can mean suite-order dependence or instability.
            // Reject the experiment instead of drawing a new search constraint.
            return Err("a screened check changed on the full run. Check for order dependence or instability".into());
        }
        if !full.failed.is_empty() {
            graph.promote_checks(goal, candidate, &full.failed)?;
            self.selected.extend_from_slice(&full.failed);
            self.selected.sort();
        }
        Ok(())
    }
}
