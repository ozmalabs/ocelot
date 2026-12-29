//! Diagnose a rejected keyword, then exercise a coordinated edit of the
//! original modules. A partial repair may expose another public caller.
//! Never edit the temporary result or publish an intermediate revision.
use super::*;
use crate::operations::coordinated::{infer_route, Diagnosis};
use crate::Request;

pub(super) fn identity(revisions: &[Revision]) -> Result<String> {
    if !(2..=16).contains(&revisions.len()) || revisions.windows(2).any(|a| a[0].path >= a[1].path)
    {
        return Err("expected distinct route revisions in path order".into());
    }
    let mut files = Vec::new();
    for r in revisions {
        let updated = r.updated.as_ref().ok_or("missing route update")?;
        if r.before == r.after || sha(updated) != r.after {
            return Err("inconsistent route revision".into());
        }
        files.push(Snapshot {
            path: r.path.clone(),
            text: updated.clone(),
        });
    }
    discovery::index(&mut files).map(|(_, id)| id)
}

pub(crate) struct Rejections {
    pub option: String,
    pub checks: BTreeMap<String, Vec<String>>,
}

impl Rejections {
    fn observe(reading: &Reading) -> Result<Self> {
        let mut options = BTreeSet::new();
        let mut checks = BTreeMap::<String, Vec<String>>::new();
        for id in &reading.failed {
            let Some(error) = reading.diagnostics.get(id) else {
                continue;
            };
            if let Some((owner, key)) = api::rejected_keyword(error) {
                options.insert(key);
                checks.entry(owner.to_owned()).or_default().push(id.clone());
            } else if error.contains("unexpected keyword argument") {
                return Err("unsupported or ambiguous keyword diagnostic".into());
            }
        }
        if options.len() != 1 {
            return Err("expected one rejected keyword in the failing checks".into());
        }
        Ok(Self {
            option: options.pop_first().unwrap().into(),
            checks,
        })
    }

    // A suite identifies the missing operand. It cannot grant permission
    // to add an API when the ticket requests the opposite or another change.
    fn policy<'t>(&self, ticket: &'t str) -> Result<Option<&'t str>> {
        let mut lines = ticket.lines().map(str::trim).filter(|v| !v.is_empty());
        let subject = lines
            .next()
            .ok_or("expected a request for an option")?
            .to_ascii_lowercase();
        let tokens = |c: char| !c.is_ascii_alphanumeric();
        let terms = subject
            .split(tokens)
            .filter(|v| !v.is_empty())
            .collect::<BTreeSet<_>>();
        let matches = |words: &[&str]| words.iter().any(|w| terms.contains(w));
        if !matches(&[
            "support",
            "add",
            "allow",
            "accept",
            "apply",
            "enable",
            "enforce",
            "limit",
            "bound",
            "forward",
            "pass",
            "expose",
            "route",
            "propagate",
            "respect",
        ]) || matches(&[
            "not", "never", "avoid", "remove", "without", "forbid", "reject", "exclude", "deny",
            "disable", "don", "shouldn", "mustn",
        ]) || !std::iter::once(&self.option)
            .chain(self.checks.keys())
            .any(|n| {
                n.to_ascii_lowercase()
                    .split(tokens)
                    .any(|t| t.len() >= 3 && terms.contains(t))
            })
        {
            return Err("request the checked option or the affected operation explicitly".into());
        }
        let Some(detail) = lines.next() else {
            return Ok(None);
        };
        let policy = detail
            .strip_prefix("Policy `")
            .and_then(|p| p.strip_suffix('`'))
            .filter(|v| !v.contains('`') && v.len() <= 1024 && lines.next().is_none())
            .ok_or("expected one ticket line and an optional Policy `{...}` line")?;
        Ok(Some(policy))
    }
}

struct Candidate {
    request: Request,
    patch: String,
    revisions: Vec<Revision>,
    digest: String,
}

impl Candidate {
    fn bind(ctx: &Context<'_>, diagnosis: Diagnosis) -> Result<Self> {
        let request = diagnosis.request;
        if request.sources.iter().any(|s| {
            !ctx.editable(&s.path) || ctx.files.get(s.path.as_str()) != Some(&s.text.as_str())
        }) {
            return Err("the route would leave the editable source inventory".into());
        }
        let (patch, revisions) = crate::plan(&request, &mut Evidence::new(&request.instructions))?;
        let digest = identity(&revisions)?;
        Ok(Self {
            request,
            patch,
            revisions,
            digest,
        })
    }

    fn compare(&self, parent: &Reading, reading: &Reading) -> Result<assessment::Assessment> {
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

    fn release(
        &self,
        ctx: &Context<'_>,
        graph: &mut Evidence,
        node: NodeID,
    ) -> Result<(String, Vec<Revision>)> {
        let (patch, revisions) = crate::stage(&self.request, graph)?;
        if revisions != self.revisions || patch != self.patch {
            return Err("the checked route changed on final reconstruction".into());
        }
        graph.bind_rejections(node)?;
        let program = graph.program()?;
        if program.len() != revisions.len() {
            return Err("every revised module must have one verified route obligation".into());
        }
        for (step, _, instruction) in program {
            if instruction != self.request.instructions {
                return Err("the reconstructed option route has a different instruction".into());
            }
            graph.repair_binding(step, node, &self.digest)?;
        }
        graph.release(ctx.ticket, &patch, &revisions)?;
        Ok((patch, revisions))
    }
}

fn overlay<'a>(ctx: &'a Context<'a>, candidate: Option<&'a Candidate>) -> Context<'a> {
    let mut files = ctx.files.clone();
    if let Some(c) = candidate {
        for r in &c.revisions {
            if let Some(text) = &r.updated {
                files.insert(r.path.as_str(), text.as_str());
            }
        }
    }
    Context {
        ticket: ctx.ticket,
        corpus: ctx.corpus,
        files,
        protected: ctx.protected.clone(),
        records: None,
    }
}

fn check_frames(
    view: &Context<'_>,
    reading: &Reading,
    rejected: &Rejections,
    d: &Diagnosis,
) -> Result<()> {
    for entry in &d.entries {
        let Some(checks) = rejected.checks.get(&entry.name) else {
            continue;
        };
        let (start, end) = if entry.name.contains('.') {
            // A method route never extends a previously edited module.
            (entry.line, entry.end)
        } else {
            let s = Source::parse(&entry.path, view.files[entry.path.as_str()])?;
            let f = crate::source::nodes(s.root(), "function_definition")
                .find(|&n| s.is(n, "name", &entry.name))
                .ok_or("missing rejected entry in measured source")?;
            (f.start_position().row + 1, f.end_position().row + 1)
        };
        if reading.traces.iter().any(|t| {
            t.path == entry.path
                && checks.contains(&t.check)
                && t.frames.iter().any(|v| (start..=end).contains(v))
        }) {
            return Err(format!(
                "the failure entered {}. Check its implementation before changing arguments",
                entry.name
            ));
        }
    }
    Ok(())
}

impl<F: FnMut(&Probe<'_>) -> Result<Reading>> Experiment<'_, F> {
    fn measure_route(&mut self, phase: &'static str, plan: &Candidate) -> Result<Reading> {
        if !self.checks.routes || self.trial >= self.checks.budget {
            return Err("joint trial outside the route budget".into());
        }
        self.trial += 1;
        let token = sha(&format!(
            "{}:{}:{}:{}:{}:{}:route:{}",
            self.run_id,
            self.ctx.corpus,
            sha(self.ctx.ticket),
            self.checks.suite_sha256,
            phase,
            self.trial,
            plan.digest
        ));
        let probe = Probe {
            token,
            phase,
            suite_sha256: &self.checks.suite_sha256,
            corpus_sha256: self.ctx.corpus,
            revision: None,
            revisions: Some(&plan.revisions),
            trace_revision: phase == "candidate",
            watch: None,
            only: None,
            questions: None,
            pair_sources: None,
        };
        let reading = (self.observe)(&probe)?;
        reading.validate(&probe)?;
        if probe.trace_revision {
            trace::validate(&overlay(self.ctx, Some(plan)), &reading)?;
        }
        Ok(reading)
    }

    pub(super) fn routes(
        &mut self,
        graph: &mut Evidence,
        goal: NodeID,
        sources: &[Snapshot],
    ) -> Result<(String, Vec<Revision>)> {
        let parent = self.measure("parent", None)?;
        if let Some(error) = &parent.invalid {
            return Err(format!("could not establish the parent outcome: {error}"));
        }
        trace::validate(self.ctx, &parent)?;
        graph.repair_observation(goal, "parent", &parent, None)?;
        if parent.failed.is_empty()
            || parent.passed.is_empty()
            || parent.failed.len() + parent.passed.len() > 128
        {
            return Err(
                "use up to 128 named checks with a failing call and a passing control".into(),
            );
        }
        let mut names = BTreeSet::new();
        let mut previous = None;
        let mut plan = None;
        let mut last = None;
        let initial = Rejections::observe(&parent)?;
        let policy = initial.policy(self.ctx.ticket)?;
        loop {
            let reading = last.as_ref().unwrap_or(&parent);
            let rejected = Rejections::observe(reading)?;
            if initial.option != rejected.option
                || rejected.checks.keys().any(|n| names.contains(n))
            {
                return Err(
                    "the remaining failures do not identify new callers of the same option".into(),
                );
            }
            let proof = graph.rejected_option(goal, previous, reading, &rejected)?;
            names.extend(rejected.checks.keys().cloned());
            let diagnosis = infer_route(sources, &rejected.option, &names, policy)?;
            check_frames(
                &overlay(self.ctx, plan.as_ref()),
                reading,
                &rejected,
                &diagnosis,
            )?;
            graph.route_candidate(goal, previous, proof, &diagnosis)?;
            let current = Candidate::bind(self.ctx, diagnosis)?;
            loop {
                let (node, phase) = match graph.next_repair(goal)? {
                    Action::Release(n, _) => return current.release(self.ctx, graph, n),
                    Action::Try(n, _) => (n, "candidate"),
                    Action::Confirm(n, _) => (n, "confirmation"),
                    Action::Contrast(..) => return Err("ambiguous route".into()),
                };
                let measured = self.measure_route(phase, &current)?;
                let result = measured
                    .invalid
                    .is_none()
                    .then(|| current.compare(&parent, &measured))
                    .transpose()?;
                graph.repair_observation(node, phase, &measured, result.as_ref())?;
                if phase == "candidate"
                    && result
                        .as_ref()
                        .is_some_and(|a| a.status == "incomplete" && a.fixed.is_empty())
                {
                    return Err("no failing check cleared. Split consecutive rejected calls into separate checks".into());
                }
                if phase == "candidate" && graph.advances(goal, node)? {
                    if self.checks.budget - self.trial < 2 {
                        return Err("partial route withheld. Allow two more trials for a complete change and confirmation".into());
                    }
                    previous = Some(node);
                    plan = Some(current);
                    last = Some(measured);
                    break;
                }
            }
        }
    }
}
