use super::{sha, Action, Evidence, NodeID, Reading, Result};
use crate::repair::PairSource;

impl Evidence {
    pub(super) fn same_expression(&mut self, left: NodeID, right: NodeID) -> Result<bool> {
        for key in ["start_byte", "end_byte"] {
            let mut offset = |id| {
                self.repair_attr(id, key)?
                    .parse::<usize>()
                    .map_err(|_| "invalid repair span".to_string())
            };
            if offset(left)? != offset(right)? {
                return Ok(false);
            }
        }
        Ok(true)
    }

    pub(super) fn contrast(&mut self, a: NodeID, b: NodeID) -> Result<Action> {
        let mut index = |id| {
            self.repair_attr(id, "index")?
                .parse::<usize>()
                .map_err(|_| "invalid candidate".to_string())
        };
        Ok(Action::Contrast((a, index(a)?), (b, index(b)?)))
    }

    pub(crate) fn reproduced(&mut self, candidate: NodeID, r: &Reading) -> Result<()> {
        let [first] = self.related(candidate, "measured_by")[..] else {
            return Err("expected an earlier public pass".into());
        };
        if self.repair_attr(first, "status")? != "improved"
            || self.repair_attr(first, "sha256")? != r.snapshot_sha256
            || self.repair_attr(first, "suite_sha256")? != r.suite_sha256
        {
            return Err("changed competing repair".into());
        }
        let receipt = self.node(
            "CodeRepairReproduction",
            &[
                ("trial", &r.token),
                ("sha256", &r.snapshot_sha256),
                ("suite_sha256", &r.suite_sha256),
                ("passed", &r.passed.len().to_string()),
            ],
        );
        self.link(candidate, "reproduced_by", receipt)?;
        self.link(receipt, "repeats", first)
    }

    pub(crate) fn prediction(
        &mut self,
        candidate: NodeID,
        phase: &str,
        r: &Reading,
        digest: &str,
        count: usize,
    ) -> Result<()> {
        let [prior] = self.related(candidate, "reproduced_by")[..] else {
            return Err("a comparison requires a repeated public pass".into());
        };
        if self.repair_attr(prior, "sha256")? != r.snapshot_sha256
            || self.repair_attr(prior, "suite_sha256")? != r.suite_sha256
        {
            return Err("unexpected comparison revision or suite".into());
        }
        let receipt = self.node(
            "CodeBehaviorPrediction",
            &[
                ("trial", &r.token),
                ("phase", phase),
                ("sha256", &r.snapshot_sha256),
                ("suite_sha256", &r.suite_sha256),
                ("values_sha256", digest),
                ("inputs", &count.to_string()),
            ],
        );
        self.link(candidate, "predicts", receipt)
    }

    pub(crate) fn distinguish(
        &mut self,
        a: NodeID,
        b: NodeID,
        function: &str,
        args: &str,
        source: Option<&PairSource>,
    ) -> Result<()> {
        let mut prior = None;
        for id in [a, b] {
            let results = self.related(id, "predicts");
            if results.len() != 2 {
                return Err("unconfirmed difference".into());
            }
            let mut repeat = None;
            for r in results {
                if self.repair_attr(r, "phase")? == "repeat_contrast"
                    && self.repair_attr(r, "inputs")? == "1"
                {
                    repeat = Some(self.repair_attr(r, "values_sha256")?.to_owned());
                }
            }
            if repeat.is_none() || repeat == prior {
                return Err("no repeated distinction".into());
            }
            prior = repeat;
        }
        let question = self.node(
            "CodeBehaviorQuestion",
            &[
                ("function", function),
                ("args", args),
                ("args_sha256", &sha(args)),
            ],
        );
        self.link(self.request, "asks_about", question)?;
        if let Some(source) = source {
            let fields = serde_json::to_string(&source.fields).map_err(|e| e.to_string())?;
            let pattern = self.node(
                "CodeQuestionPattern",
                &[
                    ("template", &source.template.to_string()),
                    ("base", &source.base.to_string()),
                    ("argument", &source.argument.to_string()),
                    ("fields", &fields),
                ],
            );
            self.link(question, "derived_from", pattern)?;
        }
        self.link(question, "distinguishes", a)?;
        self.link(question, "distinguishes", b)
    }
}
