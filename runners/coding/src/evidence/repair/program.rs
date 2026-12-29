//! Bridge measured repairs and reconstructed structural programs.
use super::*;
use crate::repair::{Batch, Decision, Extremum, Schedule};

impl Evidence {
    fn program_baseline(&mut self, goal: NodeID, parent: &Reading) -> Result<NodeID> {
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
        Ok(baseline)
    }

    fn measured_site(
        &mut self,
        goal: NodeID,
        parent: &Reading,
        path: &str,
        line: usize,
        returned: Option<usize>,
    ) -> Result<NodeID> {
        let baseline = self.program_baseline(goal, parent)?;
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

    /// A rejected import provides evidence of a missing public name.
    /// The proposed insertion point is a structural anchor. No statement
    /// coverage or stack frame at that location is claimed.
    pub(crate) fn schedule_candidate(
        &mut self,
        goal: NodeID,
        parent: &Reading,
        p: &Schedule,
    ) -> Result<()> {
        let baseline = self.program_baseline(goal, parent)?;
        let mut observed = BTreeMap::new();
        for check in self.related(baseline, "reproduces") {
            observed.insert(self.repair_attr(check, "name")?.to_owned(), check);
        }
        let position = p.rules.position.to_string();
        let site = self.node(
            "CodeMissingImportSite",
            &[
                ("path", &p.path),
                ("line", &position),
                ("before", &p.inputs.owner),
                ("failing_checks", &parent.failed.len().to_string()),
                ("passing_checks", "0"),
                ("failure_frames", "0"),
            ],
        );
        self.link(baseline, "missing_imports", site)?;
        for proof in &p.imports {
            let item = self.node(
                "CodeSelectorImport",
                &[
                    ("example", &proof.example),
                    ("line", &proof.line.to_string()),
                    ("name", &proof.name),
                    ("call", &proof.call.to_string()),
                ],
            );
            self.link(site, "imported_in", item)?;
            for name in &proof.checks {
                let check = observed
                    .remove(name)
                    .ok_or("missing or duplicate observed import failure")?;
                self.link(item, "reported_by", check)?;
            }
        }
        if !observed.is_empty() {
            return Err("missing scheduling evidence for one or more failures".into());
        }
        let contract = self.node(
            if p.request.is_some() {
                "CodeSchedulingExample"
            } else {
                "CodeSchedulingQuestion"
            },
            &[
                ("owner", &p.inputs.owner),
                ("ready", &p.inputs.ready),
                ("rank", &p.inputs.rank),
                ("inputs", &p.inputs.inputs()),
                ("fields", &p.fields.join(" ")),
                (
                    "handling",
                    &p.policy.as_ref().map(|x| x.handling()).unwrap_or_default(),
                ),
                ("capacity", &p.rules.capacity.to_string()),
                ("width", &p.rules.width.to_string()),
                (
                    "ordering",
                    &p.policy.as_ref().map(|x| x.order()).unwrap_or_default(),
                ),
                (
                    "eligibility",
                    &p.policy
                        .as_ref()
                        .map(|x| x.eligibility())
                        .unwrap_or_default(),
                ),
            ],
        );
        self.link(contract, "imports_at", site)?;
        let Some(request) = p.request.as_ref() else {
            return self.link(self.request, "asks_scheduling_rule", contract);
        };
        let candidate = self.node(
            "CodeRepairCandidate",
            &[
                ("index", "0"),
                ("priority", "1"),
                ("operation", "schedule_rows"),
                ("path", &p.path),
                ("line", &position),
                ("replacement", &request.instructions),
            ],
        );
        self.link(goal, "considers", candidate)?;
        self.link(candidate, "at_site", site)?;
        self.link(candidate, "derives_schedule", contract)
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
            self.related(chosen, "derives_schedule").as_slice(),
        ) {
            ([e], [], [], []) => (
                *e,
                "observed",
                &["record", "factory", "measure", "seed", "value", "position"],
            ),
            ([], [d], [], []) => (*d, "decides_by", &["reader", "field"]),
            ([], [], [], [s]) => (
                *s,
                "orders_selection",
                &[
                    "owner",
                    "ready",
                    "rank",
                    "inputs",
                    "capacity",
                    "width",
                    "ordering",
                    "eligibility",
                ],
            ),
            ([], [], [b], []) => (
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
