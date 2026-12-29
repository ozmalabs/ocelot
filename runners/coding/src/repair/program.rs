//! Reuse a structural edit as a measured repair. Hypotheses have their
//! own temporary graphs. Reconstruct the winner and attach its obligations
//! to the live graph only when the observations permit release.
use super::*;
use crate::Request;

pub(super) struct Candidate {
    request: Request,
    patch: String,
    pub revisions: Vec<Revision>,
    pub digest: String,
}

impl Candidate {
    pub fn bind(ctx: &Context<'_>, request: Request) -> Result<Self> {
        if request.sources.iter().any(|s| {
            !ctx.editable(&s.path) || ctx.files.get(s.path.as_str()) != Some(&s.text.as_str())
        }) {
            return Err("the repair would leave the editable source inventory".into());
        }
        let (patch, revisions) = crate::plan(&request, &mut Evidence::new(&request.instructions))?;
        let digest = match revisions.as_slice() {
            [one] if one.updated.is_some() && one.before != one.after => one.after.clone(),
            _ => routes::identity(&revisions)?,
        };
        Ok(Self {
            request,
            patch,
            revisions,
            digest,
        })
    }

    pub fn compare(&self, parent: &Reading, reading: &Reading) -> Result<assessment::Assessment> {
        let outcome = |reading: &Reading, before: bool| Observation {
            suite_sha256: reading.suite_sha256.clone(),
            passed: reading.passed.clone(),
            failed: reading.failed.clone(),
            sources: self
                .revisions
                .iter()
                .map(|r| {
                    (
                        r.path.clone(),
                        if before {
                            r.before.clone()
                        } else {
                            r.after.clone()
                        },
                    )
                })
                .collect(),
        };
        assessment::compare(Trial {
            patch_sha256: sha(&self.patch),
            revisions: self
                .revisions
                .iter()
                .map(|r| File {
                    path: r.path.clone(),
                    before: r.before.clone(),
                    after: r.after.clone(),
                })
                .collect(),
            parent: outcome(parent, true),
            candidate: outcome(reading, false),
        })
    }

    pub fn release(
        &self,
        ctx: &Context<'_>,
        graph: &mut Evidence,
        node: NodeID,
    ) -> Result<(String, Vec<Revision>)> {
        let (patch, revisions) = crate::stage(&self.request, graph)?;
        if revisions != self.revisions || patch != self.patch {
            return Err("the checked program changed on final reconstruction".into());
        }
        graph.check_repair_program(node, &self.request.instructions)?;
        let program = graph.program()?;
        if program.len() != revisions.len() {
            return Err("every revised module must have one verified obligation".into());
        }
        for (step, _, instruction) in program {
            if instruction != self.request.instructions {
                return Err("the reconstructed repair has a different instruction".into());
            }
            graph.repair_binding(step, node, &self.digest)?;
        }
        graph.release(ctx.ticket, &patch, &revisions)?;
        Ok((patch, revisions))
    }
}

impl<F: FnMut(&Probe<'_>) -> Result<Reading>> Experiment<'_, F> {
    pub(super) fn run_program(
        &mut self,
        graph: &mut Evidence,
        goal: NodeID,
        parent: &Reading,
        request: Request,
    ) -> Result<(String, Revision)> {
        let current = Candidate::bind(self.ctx, request)?;
        let [revision] = current.revisions.as_slice() else {
            return Err("expected a single source for this repair".into());
        };
        loop {
            let (owner, phase) = match graph.next_repair(goal)? {
                Action::Release(node, _) => {
                    let (patch, mut released) = current.release(self.ctx, graph, node)?;
                    return Ok((patch, released.pop().ok_or("missing program revision")?));
                }
                Action::Try(n, _) => (n, "candidate"),
                Action::Confirm(n, _) => (n, "confirmation"),
                Action::Contrast(..) => return Err("ambiguous measured program".into()),
            };
            let reading = self.measure(phase, Some(revision))?;
            let result = reading
                .invalid
                .is_none()
                .then(|| current.compare(parent, &reading))
                .transpose()?;
            graph.repair_observation(owner, phase, &reading, result.as_ref())?;
        }
    }
}
