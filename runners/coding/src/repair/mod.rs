//! A bounded repair experiment. Rust owns the hypotheses and all decisions.
//! The caller may observe a specified snapshot but cannot choose a replacement.
mod access;
mod analogy;
mod api;
mod assertions;
pub(crate) mod conditions;
mod contracts;
mod edits;
mod forward;
mod guards;
mod hierarchy;
mod hook;
mod intent;
mod invariants;
mod loop_guard;
mod mapping;
mod member;
mod memory;
mod metadata;
mod order;
mod patterns;
mod program;
mod protocol;
mod questions;
mod records;
mod relations;
pub(crate) mod routes;
mod rows;
mod screening;
mod semantics;
mod sequence;
mod signals;
mod suggestions;
mod ticket;
mod trace;

use crate::{
    assessment::{self, File, Observation, Trial},
    discovery::{self, Lead},
    evidence::Evidence,
    sha,
    source::{Edit, Result, Source},
    Proposal, Revision, Snapshot,
};
pub(crate) use questions::PairSource;
pub use questions::{Contract, Prediction, Question};
pub(crate) use records::{Batch, Decision, Extremum, Schedule};
use serde::{Deserialize, Serialize};
use similar::TextDiff;
use std::collections::{BTreeMap, BTreeSet};
use std::hash::BuildHasher;
use substrate_rs::graph::NodeID;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Repair {
    pub ticket: String,
    pub sources: Vec<Snapshot>,
    pub checks: Option<Checks>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Checks {
    pub suite_sha256: String,
    pub budget: usize,
    /// Restrict executable inputs and repair sites while retaining Git paths.
    pub python_root: Option<String>,
    #[serde(default)]
    pub protected: Vec<String>,
    /// Run these methods and all known failures before spending a full check.
    #[serde(default)]
    pub screen: Vec<String>,
    pub examples: Option<Contract>,
    /// Explicit, non-editable examples for validating or deriving record fields.
    pub records: Option<Vec<Snapshot>>,
    /// Separately staged test bodies, made available only by direct opt-in.
    pub assertions: Option<Vec<Snapshot>>,
    #[serde(default)]
    pub conditions: bool,
    /// Repeat the complete pytest inventory starting with the observed failures.
    #[serde(default)]
    pub failures_first: bool,
    #[serde(default)]
    pub routes: bool,
    pub(crate) transfer: Option<memory::Transfer>,
}

/// Every request describes the original corpus or overlays on that parent.
/// The token also distinguishes repeated executions of the same revision.
#[derive(Serialize)]
pub struct Probe<'a> {
    pub token: String,
    pub phase: &'static str,
    pub suite_sha256: &'a str,
    pub corpus_sha256: &'a str,
    pub revision: Option<&'a Revision>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub revisions: Option<&'a [Revision]>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub watch: Option<&'a [conditions::Watch]>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub first: Option<&'a [String]>,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub trace_revision: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub only: Option<&'a [String]>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub questions: Option<&'a [Vec<serde_json::Value>]>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pair_sources: Option<&'a BTreeMap<usize, PairSource>>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Reading {
    pub token: String,
    pub suite_sha256: String,
    pub snapshot_sha256: String,
    pub passed: Vec<String>,
    pub failed: Vec<String>,
    #[serde(default)]
    pub traces: Vec<Trace>,
    #[serde(default)]
    pub assertion_traces: Vec<Trace>,
    pub execution_order: Option<Vec<String>>,
    #[serde(default)]
    pub diagnostics: BTreeMap<String, String>,
    // A checked program may fail to import, time out or lose a required test.
    // Such a trial can never supply evidence of improved behaviour.
    pub invalid: Option<String>,
    pub predictions: Option<Vec<Prediction>>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Trace {
    pub check: String,
    pub path: String,
    pub lines: Vec<usize>,
    #[serde(default)]
    pub frames: Vec<usize>,
    #[serde(default)]
    pub visits: Vec<conditions::Visit>,
}

#[derive(Serialize)]
pub struct Outcome {
    #[serde(flatten)]
    pub proposal: Proposal,
    pub corpus_sha256: String,
    pub leads: Vec<Lead>,
    pub files: usize,
    pub bytes: usize,
    pub trials: usize,
    pub public_checks: &'static str,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub question: Option<Question>,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) enum Binding {
    GuardConflict {
        reason: &'static str,
        subject: String,
        witness: usize,
    },
    Access(access::Access),
    Api(api::Proof),
    Hook(hook::Proof),
    Relation(relations::Proof),
    Assertion(assertions::Proof),
    Combined(Vec<(NodeID, Change)>),
    Condition(conditions::Proof),
    RecordSteps(Vec<records::Step>),
    Summary(records::summary::Proof),
    MeasuredRows(rows::Proof),
    WholeMatch {
        family: String,
        calls: Vec<patterns::Call>,
    },
    Linked(records::Link),
    Record {
        example: String,
        line: usize,
        receiver: String,
        field: String,
        agreements: Vec<String>,
        rejection: usize,
        failures: usize,
    },
    Transfer {
        origin: u32,
        pattern: String,
        comparison: String,
    },
    Invariant {
        dependencies: Vec<invariants::Dependency>,
        import_edit: Option<Edit>,
        related_methods: Vec<Edit>,
        supports: Vec<(&'static str, usize)>,
        anchor: usize,
        anchor_end: usize,
        syntax: &'static str,
        value: String,
        sites: Vec<usize>,
    },
    Default {
        function: String,
        parameter: String,
        original: String,
        line: usize,
    },
    Sequence {
        role: &'static str,
        source: String,
        line: usize,
    },
    Collection {
        line: usize,
        original: String,
        filtered: String,
        removal: usize,
    },
    LoopGuard {
        line: usize,
        function: String,
        collection: String,
        variable: String,
        bound: String,
        fields: String,
    },
    Protocol {
        path: String,
        line: usize,
        method: String,
        flag: String,
        operand: String,
    },
    Member {
        path: String,
        line: usize,
        receiver: String,
        example: String,
    },
    Call {
        caller: String,
        callee: String,
        parameter: String,
        argument: String,
        declaration: String,
        line: usize,
    },
    Example {
        line: usize,
        variable: String,
        bound: String,
        member: String,
    },
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Change {
    pub binding: Option<Box<Binding>>,
    pub path: String,
    pub line: usize,
    pub start: usize,
    pub end: usize,
    pub replacement: String,
    pub operation: &'static str,
    pub priority: i32,
}

pub(crate) enum Action {
    Try(NodeID, usize),
    Confirm(NodeID, usize),
    Contrast((NodeID, usize), (NodeID, usize)),
    Release(NodeID, usize),
}

struct Context<'a> {
    ticket: &'a str,
    files: BTreeMap<&'a str, &'a str>,
    corpus: &'a str,
    protected: BTreeSet<&'a str>,
    referenced_tests: BTreeMap<String, String>,
    records: Option<records::Catalog>,
    assertions: Option<assertions::Suite>,
}

impl Context<'_> {
    // Validate line numbers against the exact source that was executed.
    fn overlay<'a>(&'a self, revisions: &'a [Revision]) -> Context<'a> {
        let mut files = self.files.clone();
        for r in revisions {
            if let Some(text) = &r.updated {
                files.insert(r.path.as_str(), text.as_str());
            }
        }
        Context {
            ticket: self.ticket,
            corpus: self.corpus,
            files,
            protected: self.protected.clone(),
            referenced_tests: BTreeMap::new(),
            records: None,
            assertions: None,
        }
    }

    fn editable(&self, path: &str) -> bool {
        let name = path.rsplit('/').next().unwrap_or_default();
        path.ends_with(".py")
            && !self.protected.contains(path)
            && !name.starts_with("test_")
            && !name.ends_with("_test.py")
            && !matches!(name, "tests.py" | "test.py" | "conftest.py")
            && !path
                .split('/')
                .any(|p| matches!(p, "tests" | "test" | "fixtures" | "vendor"))
    }

    fn update(&self, source: Source<'_>, change: &Change) -> Result<String> {
        let path = &change.path;
        let edits = match change.binding.as_deref() {
            Some(Binding::Api(proof)) => return api::materialize(&source, change, proof, self),
            Some(Binding::Relation(proof)) => {
                return relations::materialize(&source, change, proof, self)
            }
            Some(Binding::Assertion(proof)) => {
                return assertions::materialize(&source, change, proof, self)
            }
            Some(Binding::Combined(parts)) => edits::combined(&source, change, parts)?,
            Some(Binding::Invariant { .. }) => invariants::edits(change),
            Some(Binding::Access(proof)) => access::edits(&source, change, proof)?,
            Some(Binding::RecordSteps(steps)) => records::edits(
                self.records.as_ref().ok_or("missing record examples")?,
                &source,
                change,
                steps,
            )?,
            Some(Binding::WholeMatch { family, calls }) => {
                patterns::edits(&source, change, family, calls)?
            }
            _ => vec![Edit {
                range: change.start..change.end,
                value: change.replacement.clone(),
            }],
        };
        let updated = source.rewrite(edits)?;
        let revised = Source::snapshot(path, &updated)?;
        if !matches!(change.binding.as_deref(), Some(Binding::Combined(_))) {
            edits::check_shape(&source, &revised, change, Some(self))?;
        }
        Ok(updated)
    }

    fn materialize(&self, change: &Change) -> Result<(String, Revision)> {
        let path = &change.path;
        let original = self.files[path.as_str()];
        let updated = self.update(Source::snapshot(path, original)?, change)?;
        let patch = TextDiff::from_lines(original, &updated)
            .unified_diff()
            .header(&format!("a/{path}"), &format!("b/{path}"))
            .to_string();
        if patch.is_empty() || patch.len() > 131072 {
            return Err("empty or oversized repair".into());
        }
        Ok((
            patch,
            Revision {
                path: path.clone(),
                before: sha(original),
                after: sha(&updated),
                updated: Some(updated),
            },
        ))
    }
}

impl Reading {
    fn all_failures_reach(&self, path: &str, lines: &[usize]) -> bool {
        !self.failed.is_empty()
            && self.failed.iter().all(|check| {
                self.traces.iter().any(|t| {
                    t.check == *check && t.path == path && lines.iter().all(|n| t.lines.contains(n))
                })
            })
    }

    pub(crate) fn named(&self, file: &str, digest: &str) -> Observation {
        Observation {
            sources: BTreeMap::from([(file.to_owned(), digest.to_owned())]),
            suite_sha256: self.suite_sha256.clone(),
            passed: self.passed.clone(),
            failed: self.failed.clone(),
        }
    }

    fn validate(&self, probe: &Probe<'_>, ctx: &Context<'_>) -> Result<()> {
        order::validate(self, probe)?;
        if !self.assertion_traces.is_empty() {
            if self.invalid.is_some() || !(probe.phase == "parent" || probe.trace_revision) {
                return Err("test lines require a valid parent or traced candidate".into());
            }
            ctx.assertions
                .as_ref()
                .ok_or("unexpected test coverage")?
                .validate(self)?;
        }
        if probe.watch.is_none() && self.traces.iter().any(|t| !t.visits.is_empty()) {
            return Err("branch observations require an explicit condition probe".into());
        }
        let joint = probe.revisions.map(routes::identity).transpose()?;
        let expected = joint.as_deref().unwrap_or_else(|| {
            probe
                .revision
                .map_or(probe.corpus_sha256, |r| r.after.as_str())
        });
        if self.token != probe.token
            || self.snapshot_sha256 != expected
            || self.suite_sha256 != probe.suite_sha256
        {
            return Err("observation does not match the requested trial, suite and source".into());
        }
        if let Some(error) = &self.invalid {
            if error.is_empty()
                || error.len() > 512
                || !self.passed.is_empty()
                || !self.failed.is_empty()
                || !self.traces.is_empty()
                || !self.diagnostics.is_empty()
                || self.predictions.is_some()
            {
                return Err("an invalid check run cannot report outcomes".into());
            }
            return Ok(());
        }
        if (probe.revision.is_some() || joint.is_some())
            && !probe.trace_revision
            && (!self.traces.is_empty() || !self.diagnostics.is_empty())
        {
            return Err("coverage and diagnostics require a requested trace".into());
        }
        if let Some(inputs) = probe.questions {
            return questions::validate_predictions(inputs, self);
        }
        if self.predictions.is_some() {
            return Err("unrequested predictions cannot supply test evidence".into());
        }
        assessment::outcomes(&self.named("", ""))?;
        Ok(())
    }
}

struct Experiment<'a, F> {
    ctx: &'a mut Context<'a>,
    checks: &'a Checks,
    observe: F,
    trial: usize,
    run_id: u64,
    first: Vec<String>,
    question: Option<Question>,
}

impl<F: FnMut(&Probe<'_>) -> Result<Reading>> Experiment<'_, F> {
    fn measure(&mut self, phase: &'static str, revision: Option<&Revision>) -> Result<Reading> {
        self.execute(phase, revision, None, None, false, None)
    }

    fn execute(
        &mut self,
        phase: &'static str,
        revision: Option<&Revision>,
        only: Option<&[String]>,
        comparison: Option<&questions::Pool>,
        trace_revision: bool,
        watch: Option<&[conditions::Watch]>,
    ) -> Result<Reading> {
        let first = (!self.first.is_empty() && matches!(phase, "failures_first" | "confirmation"))
            .then_some(self.first.as_slice());
        if revision.is_some() || watch.is_some() || first.is_some() {
            if self.trial >= self.checks.budget {
                return Err("repair budget exhausted before a complete observation".into());
            }
            self.trial += 1;
        }
        let questions = comparison.map(|pool| pool.inputs.as_slice());
        let pair_sources = comparison
            .map(|pool| &pool.sources)
            .filter(|s| !s.is_empty());
        let selection = if let Some(names) = first {
            if !self.checks.failures_first
                || (phase == "confirmation") != revision.is_some()
                || only.is_some()
                || watch.is_some()
                || comparison.is_some()
                || trace_revision
            {
                return Err("a reordered trial requires the full parent or confirmation".into());
            }
            serde_json::to_string(&("first", names))
        } else if let Some(sites) = watch {
            if !self.checks.conditions
                || phase != "conditions"
                || revision.is_some()
                || only.is_some()
                || comparison.is_some()
                || trace_revision
            {
                return Err("condition probes must observe the complete parent".into());
            }
            serde_json::to_string(&("watch", sites))
        } else if trace_revision {
            if phase != "candidate"
                || only.is_some()
                || comparison.is_some()
                || revision.is_none()
                || (self.ctx.records.is_none() && self.ctx.assertions.is_none())
            {
                return Err("tracing a revision requires a complete record candidate or assertion candidate".into());
            }
            serde_json::to_string(&("trace_revision", true))
        } else if let Some(sources) = pair_sources {
            serde_json::to_string(&(only, questions, sources))
        } else {
            serde_json::to_string(&(only, questions))
        };
        let token = sha(&format!(
            "{}:{}:{}:{}:{}:{}:{}:{}",
            self.run_id,
            self.ctx.corpus,
            sha(self.ctx.ticket),
            self.checks.suite_sha256,
            phase,
            self.trial,
            revision.map_or("", |r| r.after.as_str()),
            sha(&selection.map_err(|e| e.to_string())?)
        ));
        let probe = Probe {
            token,
            phase,
            suite_sha256: &self.checks.suite_sha256,
            corpus_sha256: self.ctx.corpus,
            revision,
            revisions: None,
            watch,
            first,
            trace_revision,
            only,
            questions,
            pair_sources,
        };
        let reading = (self.observe)(&probe)?;
        reading.validate(&probe, self.ctx)?;
        if trace_revision {
            let overlay = self.ctx.overlay(std::slice::from_ref(
                revision.ok_or("missing traced revision")?,
            ));
            trace::validate(&overlay, &reading)?;
        }
        Ok(reading)
    }

    fn run(
        &mut self,
        graph: &mut Evidence,
        goal: NodeID,
        leads: &[Lead],
    ) -> Result<(String, Revision)> {
        let parent = self.measure("parent", None)?;
        if let Some(error) = &parent.invalid {
            return Err(format!("could not establish the parent outcome: {error}"));
        }
        if let Some(contract) = &self.checks.examples {
            contract.bind(&parent, graph)?;
        }
        graph.repair_observation(goal, "parent", &parent, None)?;
        if parent.failed.is_empty() {
            return Err("no failing public check on this snapshot".into());
        }
        let parent = if self.checks.failures_first {
            self.observe_order(graph, goal, &parent)?
        } else {
            parent
        };
        if self.ctx.records.is_none()
            && self.checks.transfer.is_none()
            && self.checks.examples.is_none()
        {
            self.ctx.referenced_tests = ticket::referenced_tests(self.ctx, &parent, graph)?;
        }
        if self.ctx.records.is_some() {
            trace::validate(self.ctx, &parent)?;
            if let Some(proof) = records::schedule(self.ctx, self.checks, &parent)? {
                graph.schedule_candidate(goal, &parent, &proof)?;
                let Some(request) = proof.request else {
                    return Err(proof.question());
                };
                return self.run_program(graph, goal, &parent, request);
            }
            if ranking_answer(self.ctx.ticket) {
                return Err("the ranking policy requires matching missing imports".into());
            }
            if let Some(proof) = records::batch(self.ctx, self.checks, &parent)? {
                graph.batch_candidate(goal, &parent, &proof)?;
                let Some(request) = proof.request else {
                    return Err(proof.question());
                };
                return self.run_program(graph, goal, &parent, request);
            }
            if let Some(proof) = records::decision(self.ctx, self.checks, &parent)? {
                graph.decision_candidate(goal, &parent, &proof)?;
                let Some(request) = proof.request else {
                    return Err(proof.question());
                };
                return self.run_program(graph, goal, &parent, request);
            }
            if decision_answer(self.ctx.ticket) {
                return Err("no matching rejected method call for this decision policy".into());
            }
            if let Some(proof) = records::extreme(self.ctx, self.checks, &parent)? {
                graph.extreme_candidate(goal, &parent, &proof)?;
                return self.run_program(graph, goal, &parent, proof.request);
            }
        }
        let mut screen = screening::Screen::from_parent(self.checks, &parent, graph, goal)?;
        let mut watches = vec![];
        let mut changes =
            trace::derive(self.ctx, &parent, leads, self.checks, &mut watches, graph)?;
        if !watches.is_empty() {
            self.investigate(graph, goal, &parent, watches, &mut changes)?;
            trace::rank(&mut changes, true);
        }
        ticket::constrain(self.ctx, &mut changes, graph)?;
        if self.ctx.records.is_some() {
            records::confirm(self.ctx.ticket, &changes, graph)?;
        }
        graph.repair_candidates(goal, &changes, Some(&parent), None)?;
        loop {
            let action = graph.next_repair(goal)?;
            let (candidate, index, phase) = match action {
                Action::Try(n, i) => (n, i, "candidate"),
                Action::Confirm(n, i) => (n, i, "confirmation"),
                Action::Contrast(a, b) => return self.contrast(graph, &changes, [a, b]),
                Action::Release(n, i) => {
                    return release(self.ctx, graph, n, &changes[i]);
                }
            };
            let Ok((patch, revision)) = self.ctx.materialize(&changes[index]) else {
                graph.repair_reject(candidate, "invalid_syntax_or_scope")?;
                continue;
            };
            // With only two observations left, spend both on full checks.
            let screened =
                phase == "candidate" && screen.active() && self.checks.budget - self.trial >= 3;
            if screened {
                let reading = self.execute(
                    "screen",
                    Some(&revision),
                    Some(screen.methods()),
                    None,
                    false,
                    None,
                )?;
                if !screen.observe(graph, candidate, &reading)? {
                    continue;
                }
            }
            let trace_next = phase == "candidate"
                && self.checks.budget - self.trial >= 3
                && matches!(changes[index].binding.as_deref(), Some(Binding::RecordSteps(steps))
                    if steps.len() < records::LIMIT);
            let protocol = matches!(
                changes[index].binding.as_deref(),
                Some(Binding::Assertion(_))
            );
            let trace_candidate = trace_next || (phase == "candidate" && protocol);
            let reading =
                self.execute(phase, Some(&revision), None, None, trace_candidate, None)?;
            let comparison = if reading.invalid.is_some() {
                None
            } else {
                let file = &revision.path;
                Some(assessment::compare(Trial {
                    revisions: vec![File {
                        path: file.clone(),
                        before: revision.before.clone(),
                        after: revision.after.clone(),
                    }],
                    parent: parent.named(file, &revision.before),
                    candidate: reading.named(file, &revision.after),
                    patch_sha256: sha(&patch),
                })?)
            };
            graph.repair_observation(candidate, phase, &reading, comparison.as_ref())?;
            if phase == "candidate" && comparison.is_some_and(|a| a.status == "improved") {
                if let Some(Binding::Assertion(proof)) = changes[index].binding.as_deref() {
                    let line = proof.executed(&reading, &revision)?;
                    graph.observed_protocol(candidate, line)?;
                }
            }
            if phase == "candidate"
                && self.ctx.records.is_none()
                && self.checks.examples.is_none()
                && self.checks.transfer.is_none()
                && !screen.active()
            {
                graph.combine_repairs(goal, candidate, &parent, &mut changes)?;
            }
            if phase == "candidate"
                && self.ctx.records.is_some()
                && graph.advances(goal, candidate)?
            {
                if !trace_next {
                    return Err(if self.checks.budget - self.trial < 2 {
                        "partial record repair withheld. Allow two further trials for a complete candidate and confirmation".into()
                    } else {
                        "partial record repair withheld after four different comparisons".into()
                    });
                }
                let mut next =
                    trace::derive(self.ctx, &reading, leads, self.checks, &mut vec![], graph)?;
                ticket::constrain(self.ctx, &mut next, graph)?;
                records::confirm(self.ctx.ticket, &next, graph)?;
                let [step] = next.as_mut_slice() else {
                    return Err("expected one next record comparison".into());
                };
                records::extend(&changes[index], step)?;
                graph.repair_candidates(goal, &next, Some(&reading), Some(candidate))?;
                changes.extend(next);
            }
            if screened && reading.invalid.is_none() {
                screen.refine(graph, goal, candidate, &reading)?;
            }
        }
    }
}

fn release(
    ctx: &Context<'_>,
    graph: &mut Evidence,
    candidate: NodeID,
    change: &Change,
) -> Result<(String, Revision)> {
    let (patch, revision) = ctx.materialize(change)?;
    let file = graph.source(&revision.path, &revision.before)?;
    let step = graph.obligation(file, change.operation)?;
    graph.repair_binding(step, candidate, &revision.after)?;
    graph.focus(step, &revision.before, false)?;
    graph.edited(file)?;
    graph.focus(step, &revision.after, true)?;
    graph.satisfy(step)?;
    graph.release(ctx.ticket, &patch, std::slice::from_ref(&revision))?;
    if !matches!(
        change.binding.as_deref(),
        Some(
            Binding::Combined(_)
                | Binding::Api(_)
                | Binding::Hook(_)
                | Binding::Relation(_)
                | Binding::Assertion(_)
        )
    ) && !matches!(
        change.binding.as_deref(),
        Some(Binding::Invariant { dependencies, related_methods, import_edit, .. })
            if !dependencies.is_empty() || !related_methods.is_empty() || import_edit.is_some()
    ) {
        memory::record(ctx, change, &revision, &patch, graph)?;
    }
    Ok((patch, revision))
}

pub fn repair<F>(mut request: Repair, observe: F) -> Result<Outcome>
where
    F: FnMut(&Probe<'_>) -> Result<Reading>,
{
    let ticket = request.ticket.as_str();
    if ticket.trim().is_empty()
        || ticket.len() > 65536
        || ticket
            .chars()
            .any(|c| c.is_control() && !"\r\t\n".contains(c))
    {
        return Err("supply a nonempty ticket up to 64 KiB".into());
    }
    let (bytes, corpus) = discovery::index(&mut request.sources)?;
    let files = request.sources.len();
    // Pin the whole supplied inventory before restricting the search. A
    // package import never rebases a path in a patch or a saved request.
    let mut prefix = String::new();
    if let Some(root) = request
        .checks
        .as_ref()
        .and_then(|c| c.python_root.as_deref())
    {
        crate::check_path(root)?;
        prefix = format!("{root}/");
        request
            .sources
            .retain(|s| s.path.starts_with(&prefix) && s.path.ends_with(".py"));
        if request.sources.is_empty() {
            return Err("no Python sources within the import root".into());
        }
    }
    let leads = discovery::rank::rank(&request.sources, ticket)?;
    let mut ctx = Context {
        ticket,
        corpus: &corpus,
        files: request
            .sources
            .iter()
            .map(|s| (s.path.as_str(), s.text.as_str()))
            .collect(),
        protected: BTreeSet::new(),
        referenced_tests: BTreeMap::new(),
        records: None,
        assertions: None,
    };
    if let Some(checks) = &mut request.checks {
        if let Some(files) = checks.assertions.take() {
            if checks.records.is_some()
                || checks.conditions
                || checks.routes
                || checks.failures_first
                || checks.transfer.is_some()
                || checks.examples.is_some()
                || !checks.screen.is_empty()
                || !checks.protected.is_empty()
            {
                return Err("assertion matching requires a separate, complete test suite".into());
            }
            ctx.assertions = Some(assertions::Suite::read(files, &prefix, &ctx)?);
        }
        if let Some(files) = &mut checks.records {
            if checks.transfer.is_some()
                || checks.examples.is_some()
                || !checks.screen.is_empty()
                || !checks.protected.is_empty()
            {
                return Err("record matching requires a complete, separate test suite".into());
            }
            ctx.records = Some(records::Catalog::read(files, &prefix, &ctx)?);
        }
    }
    if let Some(checks) = &request.checks {
        if checks.failures_first
            && (checks.conditions
                || checks.routes
                || checks.records.is_some()
                || checks.transfer.is_some()
                || checks.examples.is_some()
                || !checks.screen.is_empty()
                || !checks.protected.is_empty()
                || checks.budget < 3)
        {
            return Err(
                "reordering requires a complete separate suite and at least three trials".into(),
            );
        }
        if checks.routes
            && (checks.records.is_some()
                || checks.conditions
                || checks.transfer.is_some()
                || checks.examples.is_some()
                || !checks.screen.is_empty()
                || !checks.protected.is_empty())
        {
            return Err("route trials require a separate, complete test suite".into());
        }
        if checks.conditions
            && (checks.records.is_some()
                || checks.transfer.is_some()
                || checks.examples.is_some()
                || !checks.screen.is_empty()
                || !checks.protected.is_empty())
        {
            return Err("condition probes require a separate, complete test suite".into());
        }
        if let Some(transfer) = &checks.transfer {
            transfer.validate()?;
        }
        if let Some(contract) = &checks.examples {
            if !checks.screen.is_empty() {
                return Err("example checks must be observed together".into());
            }
            contract.validate(&ctx, &prefix)?;
        }
        if !(2..=256).contains(&checks.budget)
            || !assessment::digest_ok(&checks.suite_sha256)
            || !checks
                .protected
                .iter()
                .all(|p| ctx.files.contains_key(p.as_str()) && ctx.protected.insert(p))
        {
            return Err("specify 2–256 trials, a suite digest and distinct protected files from this corpus".into());
        }
    }
    let mut graph = Evidence::new(ticket);
    graph.record(
        "investigates",
        "CodeRepositorySearch",
        &[
            ("ticket", ticket),
            ("corpus_sha256", &corpus),
            ("guidance", ""),
        ],
    )?;
    let goal = graph.repair_goal(
        request.checks.as_ref(),
        ctx.records.as_ref().map(|r| r.digest.as_str()),
        ctx.assertions.as_ref().map(|r| r.digest.as_str()),
    )?;
    let mut trials = 0;
    let mut question = None;
    let result = if ranking_answer(ticket) && ctx.records.is_none() {
        Err("a ranking policy needs a trusted record suite with missing imports".into())
    } else if decision_answer(ticket) && ctx.records.is_none() {
        Err("a decision policy needs a trusted record suite with a rejected method call".into())
    } else if let Some(checks) = &request.checks {
        let mut run = Experiment {
            ctx: &mut ctx,
            checks,
            observe,
            trial: 0,
            first: Vec::new(),
            question: None,
            // Identical inputs in another experiment still need fresh
            // observations. This value never influences candidate order.
            run_id: std::hash::RandomState::new().hash_one(&corpus),
        };
        let result = if checks.routes {
            run.routes(&mut graph, goal, &request.sources)
        } else {
            run.run(&mut graph, goal, &leads).map(|(p, r)| (p, vec![r]))
        };
        trials = run.trial;
        question = run.question;
        result
    } else {
        ticket::preview(&ctx, &mut graph, goal).map(|(p, r)| (p, vec![r]))
    };
    let mut proposal = Proposal {
        engine: "ocelot:code/1",
        status: "needs_clarification",
        reason: None,
        patch: String::new(),
        revisions: Vec::new(),
        native_graph: serde_json::Value::Null,
    };
    let mut public_checks = "unmeasured";
    match result {
        Ok((patch, revisions)) => {
            proposal.patch = patch;
            proposal.revisions = revisions;
            proposal.status = "proposed";
            if request.checks.is_some() {
                public_checks = "improved_twice";
            }
        }
        Err(reason) => {
            graph.clarify(&reason)?;
            proposal.reason = Some(reason);
            if request.checks.is_some() {
                public_checks = "unresolved";
            }
        }
    }
    proposal.native_graph = graph.export();
    Ok(Outcome {
        proposal,
        corpus_sha256: corpus,
        leads,
        files,
        bytes,
        trials,
        public_checks,
        question,
    })
}

fn ranking_answer(ticket: &str) -> bool {
    ticket
        .lines()
        .skip(1)
        .any(|line| line.trim_start().starts_with("Rank by "))
}

fn decision_answer(ticket: &str) -> bool {
    ticket.lines().any(|line| {
        line.trim_start().starts_with("Decision `")
            || line.trim_start().starts_with("Batch requires ")
    })
}
