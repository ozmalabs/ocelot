//! Keep diagnostic observations separate from edits and their confirmations.
use super::{sha, Evidence, NodeID, Reading, Result};
use crate::{
    assessment,
    repair::conditions::{Proof, Watch},
};

impl Evidence {
    pub(super) fn distinguish_conditions(
        &mut self,
        a: NodeID,
        b: NodeID,
    ) -> Result<Option<String>> {
        let [left] = self.related(a, "refines_condition")[..] else {
            return Ok(None);
        };
        let [right] = self.related(b, "refines_condition")[..] else {
            return Ok(None);
        };
        let [trial] = self.related(left, "distinguishes")[..] else {
            return Ok(None);
        };
        if self.related(right, "distinguishes") != [trial] {
            return Ok(None);
        }
        let first = self.repair_attr(left, "predicate")?.to_owned();
        let second = self.repair_attr(right, "predicate")?.to_owned();
        let path = self.repair_attr(trial, "path")?.to_owned();
        let line = self.repair_attr(trial, "line")?.to_owned();
        let outcome = self.repair_attr(trial, "original")?.to_owned();
        let question = self.node(
            "CodeConditionQuestion",
            &[
                ("path", &path),
                ("line", &line),
                ("original", &outcome),
                ("first", &first),
                ("second", &second),
            ],
        );
        self.link(question, "compares_predicate", left)?;
        self.link(question, "compares_predicate", right)?;
        self.link(self.request, "asks_condition", question)?;
        Ok(Some(format!("Two conditions pass. Keep the existing checks and add a test at {path}:{line} where the original condition is {outcome} and `{first}` and `{second}` disagree.")))
    }

    pub(crate) fn condition_sample(
        &mut self,
        goal: NodeID,
        sites: &[Watch],
        sample: &Reading,
    ) -> Result<()> {
        let visits: Vec<_> = sample
            .traces
            .iter()
            .filter(|t| !t.visits.is_empty())
            .map(|t| (&t.check, &t.path, &t.visits))
            .collect();
        let input = serde_json::to_string(&(sites, &visits)).map_err(|e| e.to_string())?;
        let receipt = self.node(
            "CodeConditionSample",
            &[
                ("trial", &sample.token),
                ("suite_sha256", &sample.suite_sha256),
                ("parent_sha256", &sample.snapshot_sha256),
                ("evidence_sha256", &sha(&input)),
                ("sites", &sites.len().to_string()),
                (
                    "visits",
                    &visits
                        .iter()
                        .map(|(_, _, v)| v.len())
                        .sum::<usize>()
                        .to_string(),
                ),
            ],
        );
        self.link(goal, "condition_trial", receipt)?;
        self.link(goal, "observed_conditions", receipt)
    }

    pub(crate) fn condition_contrast(
        &mut self,
        goal: NodeID,
        site: &Watch,
        original: bool,
        parent: &Reading,
        trial: &Reading,
    ) -> Result<bool> {
        let [sample] = self.related(goal, "observed_conditions")[..] else {
            return Err("missing parent condition evidence".into());
        };
        if self.repair_attr(sample, "parent_sha256")? != parent.snapshot_sha256
            || self.repair_attr(sample, "suite_sha256")? != trial.suite_sha256
        {
            return Err("condition evidence changed".into());
        }
        let (fixed, lost) = if trial.invalid.is_some() {
            (0, 0)
        } else {
            let before = parent.named("", "");
            let after = trial.named("", "");
            let previous = assessment::outcomes(&before)?;
            let current = assessment::outcomes(&after)?;
            if !previous.keys().eq(current.keys()) {
                return Err("condition trial changed the public checks".into());
            }
            (
                parent.failed.iter().filter(|s| current[s.as_str()]).count(),
                parent
                    .passed
                    .iter()
                    .filter(|s| !current[s.as_str()])
                    .count(),
            )
        };
        let status = if trial.invalid.is_some() {
            "invalid"
        } else if fixed == parent.failed.len() {
            "supported"
        } else {
            "incomplete"
        };
        let observations =
            serde_json::to_string(&(&trial.passed, &trial.failed)).map_err(|e| e.to_string())?;
        let receipt = self.node(
            "CodeConditionTrial",
            &[
                ("trial", &trial.token),
                ("suite_sha256", &trial.suite_sha256),
                ("revision_sha256", &trial.snapshot_sha256),
                ("outcome_sha256", &sha(&observations)),
                ("path", &site.path),
                ("line", &site.line.to_string()),
                ("original", &original.to_string()),
                ("fixed", &fixed.to_string()),
                ("regressed", &lost.to_string()),
                ("status", status),
            ],
        );
        self.link(goal, "condition_trial", receipt)?;
        self.link(receipt, "compared_with", sample)?;
        Ok(status == "supported")
    }

    pub(super) fn bind_condition(
        &mut self,
        goal: NodeID,
        alternative: NodeID,
        proof: &Proof,
        path: &str,
        line: usize,
    ) -> Result<()> {
        for n in self.related(goal, "condition_trial") {
            if self.repair_attr(n, "trial")? != proof.trial {
                continue;
            }
            if self.repair_attr(n, "path")? != path
                || self.repair_attr(n, "line")? != line.to_string()
                || self.repair_attr(n, "status")? != "supported"
                || self.repair_attr(n, "original")? != proof.original.to_string()
            {
                break;
            }
            let term = self.node("CodeConditionPredicate", &[("predicate", &proof.predicate)]);
            self.link(term, "distinguishes", n)?;
            return self.link(alternative, "refines_condition", term);
        }
        Err("branch refinement lacks a supporting test".into())
    }
}
