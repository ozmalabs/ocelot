use super::{sha, BTreeSet, Evidence, NodeID, Reading, Result};

impl Evidence {
    fn baseline_checks(&mut self, goal: NodeID) -> Result<Vec<NodeID>> {
        let [baseline] = self.related(goal, "measured_by")[..] else {
            return Err("expected a single parent observation".into());
        };
        let mut checks = self.related(baseline, "reproduces");
        checks.extend(self.related(baseline, "passes"));
        Ok(checks)
    }

    pub(crate) fn screen_plan(&mut self, goal: NodeID, selected: &BTreeSet<&String>) -> Result<()> {
        let plan = self.node(
            "CodeRepairScreen",
            &[("initial", &selected.len().to_string())],
        );
        self.link(goal, "screens_with", plan)?;
        for id in self.baseline_checks(goal)? {
            let name = self.repair_attr(id, "name")?.to_owned();
            if selected.contains(&name) {
                self.link(plan, "requires_check", id)?;
            }
        }
        Ok(())
    }

    pub(crate) fn screen_receipt(
        &mut self,
        candidate: NodeID,
        selected: &[String],
        r: &Reading,
    ) -> Result<bool> {
        let [goal] = self.related(self.request, "diagnoses")[..] else {
            return Err("expected a repair goal".into());
        };
        let [plan] = self.related(goal, "screens_with")[..] else {
            return Err("expected a screening plan".into());
        };
        let mut names = self
            .related(plan, "requires_check")
            .into_iter()
            .map(|id| self.repair_attr(id, "name").map(str::to_owned))
            .collect::<Result<Vec<_>>>()?;
        names.sort();
        if names != selected {
            return Err("the requested screen lost a required method".into());
        }
        let outcomes = serde_json::to_string(&(&r.passed, &r.failed)).map_err(|e| e.to_string())?;
        let methods = serde_json::to_string(selected).map_err(|e| e.to_string())?;
        let status = if r.invalid.is_some() {
            "invalid"
        } else if !r.failed.is_empty() {
            "failed"
        } else {
            "needs_full_check"
        };
        let receipt = self.node(
            "CodeScreenObservation",
            &[
                ("trial", &r.token),
                ("phase", "screen"),
                ("status", status),
                ("sha256", &r.snapshot_sha256),
                ("suite_sha256", &r.suite_sha256),
                ("methods_sha256", &sha(&methods)),
                ("outcome_sha256", &sha(&outcomes)),
                ("failed", &r.failed.len().to_string()),
                ("passed", &r.passed.len().to_string()),
            ],
        );
        self.link(candidate, "screened_by", receipt)?;
        if status != "needs_full_check" {
            self.link(candidate, "rejected_by", receipt)?;
            return Ok(false);
        }
        Ok(true)
    }

    pub(crate) fn promote_checks(
        &mut self,
        goal: NodeID,
        candidate: NodeID,
        failed: &[String],
    ) -> Result<()> {
        let [plan] = self.related(goal, "screens_with")[..] else {
            return Err("expected a screening plan".into());
        };
        let [receipt] = self.related(candidate, "measured_by")[..] else {
            return Err("a counterexample needs its full observation".into());
        };
        let mut pending: BTreeSet<_> = failed.iter().map(String::as_str).collect();
        for id in self.baseline_checks(goal)? {
            if pending.remove(self.repair_attr(id, "name")?) {
                self.link(receipt, "promotes", id)?;
                self.link(plan, "requires_check", id)?;
            }
        }
        if !pending.is_empty() {
            return Err("a counterexample was absent from the parent inventory".into());
        }
        Ok(())
    }
}
