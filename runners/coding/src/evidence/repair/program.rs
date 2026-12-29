//! Bridge measured repairs and reconstructed structural programs.
use super::*;
use crate::repair::{Batch, Decision, Extremum};

impl Evidence {
    fn measured_site(
        &mut self,
        goal: NodeID,
        parent: &Reading,
        path: &str,
        line: usize,
        returned: Option<usize>,
    ) -> Result<NodeID> {
        let [baseline] = self.related(goal, "measured_by")[..] else {
            return Err("missing observation of the program".into());
        };
        if self.repair_attr(baseline, "trial")? != parent.token
            || self.repair_attr(baseline, "sha256")? != parent.snapshot_sha256
            || !self.related(goal, "considers").is_empty()
            || !crate::assessment::digest_ok(self.repair_attr(goal, "records_sha256")?)
        {
            return Err("invalid baseline for an inferred program".into());
        }
        let mut passed = 0;
        let mut failed = 0;
        let mut frames = 0;
        for trace in &parent.traces {
            if trace.path == path && trace.lines.contains(&line) {
                if parent.failed.contains(&trace.check) {
                    if returned.is_some_and(|v| !trace.lines.contains(&v)) {
                        return Err("the traversal did not reach its return".into());
                    }
                    failed += 1;
                    frames += usize::from(trace.frames.contains(&line));
                } else {
                    passed += 1;
                }
            }
        }
        if failed == 0 || failed != parent.failed.len() {
            return Err("missing evidence of the measurement".into());
        }
        let site = self.node(
            "CodeRepairSite",
            &[
                ("path", path),
                ("line", &line.to_string()),
                ("failing_checks", &failed.to_string()),
                ("passing_checks", &passed.to_string()),
                ("failure_frames", &frames.to_string()),
            ],
        );
        self.link(baseline, "reaches", site)?;
        Ok(site)
    }

    pub(crate) fn batch_candidate(
        &mut self,
        goal: NodeID,
        parent: &Reading,
        p: &Batch,
    ) -> Result<()> {
        let r = &p.plan;
        let site = self.measured_site(goal, parent, &p.path, r.constructed, None)?;
        let contract = self.node(
            if p.request.is_some() {
                "CodeBatchExample"
            } else {
                "CodeBatchQuestion"
            },
            &[
                ("example", &p.example),
                ("line", &p.line.to_string()),
                ("owner", &p.owner),
                ("method", &p.method),
                ("planner", &r.planner),
                ("preview", &r.preview),
                ("selector", &r.selector),
                ("collection", &r.collection),
                ("pins", &r.pins),
                ("gate", &r.gate),
                ("field", &r.field),
                ("states", &r.states.join(", ")),
                ("output", &r.output),
            ],
        );
        self.link(contract, "constructed_at", site)?;
        let Some(request) = p.request.as_ref() else {
            return self.link(self.request, "asks_batch_rule", contract);
        };
        let candidate = self.node(
            "CodeRepairCandidate",
            &[
                ("index", "0"),
                ("priority", "1"),
                ("operation", "prepare_method"),
                ("path", &p.path),
                ("line", &r.constructed.to_string()),
                ("replacement", &request.instructions),
            ],
        );
        self.link(goal, "considers", candidate)?;
        self.link(candidate, "at_site", site)?;
        self.link(candidate, "derives_preparation", contract)
    }

    pub(crate) fn decision_candidate(
        &mut self,
        goal: NodeID,
        parent: &Reading,
        p: &Decision,
    ) -> Result<()> {
        let r = &p.reader;
        let site = self.measured_site(goal, parent, &p.path, r.constructed, None)?;
        let contract = self.node(
            if p.request.is_some() {
                "CodeDecisionExample"
            } else {
                "CodeDecisionQuestion"
            },
            &[
                ("example", &p.example),
                ("line", &p.line.to_string()),
                ("owner", &p.owner),
                ("method", &p.method),
                ("input", &r.input),
                ("output", &r.output),
                ("reader", &r.method),
                ("field", &r.status),
                ("watch", &r.watch),
                ("states", &r.states),
                ("fields", &r.fields),
            ],
        );
        self.link(contract, "constructed_at", site)?;
        let Some(request) = p.request.as_ref() else {
            return self.link(self.request, "asks_decision_rule", contract);
        };
        let candidate = self.node(
            "CodeRepairCandidate",
            &[
                ("index", "0"),
                ("priority", "1"),
                ("operation", "decide_method"),
                ("path", &p.path),
                ("line", &r.constructed.to_string()),
                ("replacement", &request.instructions),
            ],
        );
        self.link(goal, "considers", candidate)?;
        self.link(candidate, "at_site", site)?;
        self.link(candidate, "derives_decision", contract)
    }

    pub(crate) fn extreme_candidate(
        &mut self,
        goal: NodeID,
        parent: &Reading,
        p: &Extremum,
    ) -> Result<()> {
        let [src] = p.request.sources.as_slice() else {
            return Err("expected a single measured traversal".into());
        };
        let r = &p.pattern;
        let site = self.measured_site(goal, parent, &src.path, r.line, Some(r.returned))?;
        let example = self.node(
            "CodeExtremumExample",
            &[
                ("example", &p.example),
                ("line", &p.assertion.to_string()),
                ("record", &p.record),
                ("value", &p.value),
                ("position", &p.position),
                ("limit", &r.limit),
                ("measure", &r.measured),
                ("seed", &r.seed),
                ("factory", &r.factory),
                ("returned", &r.returned.to_string()),
            ],
        );
        let candidate = self.node(
            "CodeRepairCandidate",
            &[
                ("index", "0"),
                ("priority", "1"),
                ("operation", "track_extremum"),
                ("path", &src.path),
                ("line", &r.line.to_string()),
                ("replacement", &p.request.instructions),
            ],
        );
        self.link(goal, "considers", candidate)?;
        self.link(candidate, "at_site", site)?;
        self.link(candidate, "reports_extremum", example)?;
        self.link(example, "measured_at", site)
    }

    pub(crate) fn check_repair_program(&mut self, chosen: NodeID, instruction: &str) -> Result<()> {
        if self.repair_attr(chosen, "replacement")? != instruction {
            return Err("reconstructed a different measured instruction".into());
        }
        if !self.related(chosen, "checks_route").is_empty() {
            return self.bind_rejections(chosen);
        }
        let (contract, relation, keys): (_, _, &[&str]) = match (
            self.related(chosen, "reports_extremum").as_slice(),
            self.related(chosen, "derives_decision").as_slice(),
            self.related(chosen, "derives_preparation").as_slice(),
        ) {
            ([e], [], []) => (
                *e,
                "observed",
                &["record", "factory", "measure", "seed", "value", "position"],
            ),
            ([], [d], []) => (*d, "decides_by", &["reader", "field"]),
            ([], [], [b]) => (
                *b,
                "assembles",
                &[
                    "planner",
                    "method",
                    "output",
                    "preview",
                    "selector",
                    "collection",
                    "pins",
                    "gate",
                    "field",
                ],
            ),
            _ => return Err("missing program contract".into()),
        };
        let [step] = self.related(self.request, "requires")[..] else {
            return Err("missing program obligation".into());
        };
        for rel in ["reads", "rechecks"] {
            let [file] = self.related(step, rel)[..] else {
                return Err("missing program revision".into());
            };
            let [site] = self.related(file, relation)[..] else {
                return Err("missing program proof".into());
            };
            for &key in keys {
                let attr = self.symbols.intern(key);
                let original = self.graph.node(contract).attrs.get(&attr);
                let actual = self.graph.node(site).attrs.get(&attr);
                if !matches!((original, actual), (Some(Value::Str(a)), Some(Value::Str(b))) if a == b)
                {
                    return Err(format!("unexpected {key} for the inferred program"));
                }
            }
            self.link(contract, "checked_against", site)?;
        }
        Ok(())
    }
}
