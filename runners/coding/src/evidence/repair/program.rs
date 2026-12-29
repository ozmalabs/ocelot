//! Bridge measured repairs and reconstructed structural programs.
use super::*;
use crate::repair::Extremum;

impl Evidence {
    pub(crate) fn extreme_candidate(
        &mut self,
        goal: NodeID,
        parent: &Reading,
        p: &Extremum,
    ) -> Result<()> {
        let [baseline] = self.related(goal, "measured_by")[..] else {
            return Err("missing observation of the return".into());
        };
        let [src] = p.request.sources.as_slice() else {
            return Err("expected a single measured traversal".into());
        };
        if self.repair_attr(baseline, "trial")? != parent.token
            || self.repair_attr(baseline, "sha256")? != parent.snapshot_sha256
            || !self.related(goal, "considers").is_empty()
            || !crate::assessment::digest_ok(self.repair_attr(goal, "records_sha256")?)
        {
            return Err("invalid baseline for a measured traversal".into());
        }
        let r = &p.pattern;
        let mut passed = 0;
        let mut failed = 0;
        let mut frames = 0;
        for trace in &parent.traces {
            if trace.path == src.path && trace.lines.contains(&r.line) {
                if parent.failed.contains(&trace.check) {
                    if !trace.lines.contains(&r.returned) {
                        return Err("the traversal did not reach its return".into());
                    }
                    failed += 1;
                    frames += usize::from(trace.frames.contains(&r.line));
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
                ("path", &src.path),
                ("line", &r.line.to_string()),
                ("failing_checks", &failed.to_string()),
                ("passing_checks", &passed.to_string()),
                ("failure_frames", &frames.to_string()),
            ],
        );
        self.link(baseline, "reaches", site)?;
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
        let [contract] = self.related(chosen, "reports_extremum")[..] else {
            return Err("missing program contract".into());
        };
        let [step] = self.related(self.request, "requires")[..] else {
            return Err("missing traversal obligation".into());
        };
        for rel in ["reads", "rechecks"] {
            let [file] = self.related(step, rel)[..] else {
                return Err("missing traversal revision".into());
            };
            let [site] = self.related(file, "observed")[..] else {
                return Err("missing traversal proof".into());
            };
            for key in ["record", "factory", "measure", "seed", "value", "position"] {
                let attr = self.symbols.intern(key);
                let original = self.graph.node(contract).attrs.get(&attr);
                let actual = self.graph.node(site).attrs.get(&attr);
                if !matches!((original, actual), (Some(Value::Str(a)), Some(Value::Str(b))) if a == b)
                {
                    return Err(format!("unexpected {key} for the measured traversal"));
                }
            }
            self.link(contract, "checked_against", site)?;
        }
        Ok(())
    }
}
