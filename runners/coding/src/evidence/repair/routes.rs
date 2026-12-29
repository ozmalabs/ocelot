//! Each rejected entry belongs to the exact check that reported it.
//! Additional entries require a new reading on a strictly better subset.
use super::*;
use crate::operations::coordinated::Diagnosis;
use crate::repair::routes::Rejections;

impl Evidence {
    pub(crate) fn rejected_option(
        &mut self,
        goal: NodeID,
        previous: Option<NodeID>,
        reading: &Reading,
        rejected: &Rejections,
    ) -> Result<NodeID> {
        let [receipt] = self.related(previous.unwrap_or(goal), "measured_by")[..] else {
            return Err("the rejected option needs one measured source".into());
        };
        if self.repair_attr(receipt, "sha256")? != reading.snapshot_sha256
            || self.repair_attr(receipt, "trial")? != reading.token
            || self.repair_attr(receipt, "suite_sha256")? != reading.suite_sha256
        {
            return Err("keyword rejection differs from the observed source or suite".into());
        }
        if let Some(prior) = previous {
            if !self.advances(goal, prior)? {
                return Err("expected a strictly smaller set of route failures".into());
            }
        }
        let failures = self.related(
            receipt,
            if previous.is_some() {
                "still_fails"
            } else {
                "reproduces"
            },
        );
        let proof = self.node("CodeRejectedOption", &[("option", &rejected.option)]);
        self.link(receipt, "rejects_option", proof)?;
        for (name, checks) in &rejected.checks {
            let entry = self.node("CodeRejectedCaller", &[("name", name)]);
            self.link(proof, "rejected_at", entry)?;
            for id in &failures {
                if checks
                    .iter()
                    .any(|v| self.repair_attr(*id, "name").is_ok_and(|n| n == v))
                {
                    self.link(entry, "reported_by", *id)?;
                }
            }
            if checks.is_empty() || self.related(entry, "reported_by").len() != checks.len() {
                return Err("keyword evidence must name measured failures".into());
            }
        }
        Ok(proof)
    }

    pub(crate) fn route_candidate(
        &mut self,
        goal: NodeID,
        previous: Option<NodeID>,
        proof: NodeID,
        d: &Diagnosis,
    ) -> Result<()> {
        let index = self.related(goal, "considers").len();
        let mut sites = Vec::new();
        for caller in self.related(proof, "rejected_at") {
            let name = self.repair_attr(caller, "name")?.to_owned();
            let entry = d
                .entries
                .iter()
                .find(|e| e.name == name)
                .ok_or("missing declaration of rejected caller")?;
            let count = self.related(caller, "reported_by").len();
            let site = self.node(
                "CodeRejectedDeclaration",
                &[
                    ("path", &entry.path),
                    ("line", &entry.line.to_string()),
                    ("failing_checks", &count.to_string()),
                ],
            );
            self.link(caller, "declared_at", site)?;
            sites.push((site, entry));
        }
        let (_, location) = sites.first().ok_or("missing call evidence")?;
        let alternative = self.node(
            "CodeRepairCandidate",
            &[
                ("index", &index.to_string()),
                ("priority", "1"),
                ("operation", "route_keyword"),
                ("path", &location.path),
                ("line", &location.line.to_string()),
                ("replacement", &d.request.instructions),
            ],
        );
        self.link(goal, "considers", alternative)?;
        self.link(alternative, "checks_route", proof)?;
        for (site, _) in sites {
            self.link(alternative, "at_site", site)?;
        }
        if let Some(prior) = previous {
            self.link(alternative, "extends_repair", prior)?;
        }
        Ok(())
    }

    /// The reconstructed route must implement every measured entry,
    /// including the ones behind rejected partial attempts. It may not
    /// extend some other caller just because the tests would still pass.
    pub(crate) fn bind_rejections(&mut self, mut chosen: NodeID) -> Result<()> {
        let [route] = self.related(self.request, "routes_option")[..] else {
            return Err("expected a single reconstructed option route".into());
        };
        let option = self.repair_attr(route, "option")?.to_owned();
        let mut remaining = BTreeMap::new();
        for entry in self.related(route, "starts_at") {
            let name = self.repair_attr(entry, "function")?.to_owned();
            if remaining.insert(name, entry).is_some() {
                return Err("repeated public entry".into());
            }
        }
        loop {
            let [proof] = self.related(chosen, "checks_route")[..] else {
                return Err("missing keyword diagnosis".into());
            };
            if self.repair_attr(proof, "option")? != option {
                return Err("the observed keyword changed".into());
            }
            let rejected = self.related(proof, "rejected_at");
            if rejected.is_empty() {
                return Err("a route has no rejected calls".into());
            }
            for caller in rejected {
                let entry = remaining
                    .remove(self.repair_attr(caller, "name")?)
                    .ok_or("missing or repeated route entry")?;
                if self.related(caller, "reported_by").is_empty()
                    || self.related(caller, "declared_at").len() != 1
                {
                    return Err("the call lacks a named check or declaration".into());
                }
                self.link(entry, "answers_rejection", caller)?;
            }
            match self.related(chosen, "extends_repair").as_slice() {
                [] => break,
                [prior] => chosen = *prior,
                _ => return Err("ambiguous route history".into()),
            }
        }
        if !remaining.is_empty() {
            return Err("the proposed route introduces unobserved callers".into());
        }
        Ok(())
    }
}
