//! A repair goal owns a finite set of alternatives. A successful public
//! reading buys a recheck, never permission to publish, teach or write.
use super::{Evidence, NodeID, Result, Value};
use crate::{
    assessment::Assessment,
    repair::{Action, Binding, Change, Checks, Reading},
    sha,
};
use std::collections::{BTreeMap, BTreeSet};

mod conditions;
mod parts;
mod program;
mod questions;
mod routes;
mod screening;

impl Evidence {
    fn repair_attr(&mut self, id: NodeID, name: &str) -> Result<&str> {
        let key = self.symbols.intern(name);
        let Some(Value::Str(value)) = self.graph.node(id).attrs.get(&key) else {
            return Err(format!("missing {name} in the repair graph"));
        };
        Ok(self.symbols.resolve(*value))
    }

    pub(crate) fn repair_goal(
        &mut self,
        checks: Option<&Checks>,
        records: Option<&str>,
        assertions: Option<&str>,
    ) -> Result<NodeID> {
        let budget = checks.map_or(0, |s| s.budget).to_string();
        let mut attrs = vec![
            ("budget", budget.as_str()),
            (
                "suite_sha256",
                checks.map_or("", |s| s.suite_sha256.as_str()),
            ),
        ];
        if let Some(root) = checks.and_then(|s| s.python_root.as_deref()) {
            attrs.push(("python_root", root));
        }
        if let Some(digest) = records {
            attrs.push(("records_sha256", digest));
        }
        if let Some(digest) = assertions {
            attrs.push(("assertions_sha256", digest));
        }
        if checks.is_some_and(|c| c.conditions) {
            attrs.push(("conditions", "observed"));
        }
        if checks.is_some_and(|c| c.failures_first) {
            attrs.push(("order", "failures_first"));
        }
        if checks.is_some_and(|c| c.routes) {
            attrs.push(("routes", "observed"));
        }
        let goal = self.node("CodeRepairGoal", &attrs);
        self.link(self.request, "diagnoses", goal)?;
        Ok(goal)
    }

    pub(crate) fn order_sample(
        &mut self,
        goal: NodeID,
        reading: &Reading,
        status: &str,
        additional: usize,
        relocated: usize,
    ) -> Result<()> {
        let order = serde_json::to_string(&reading.execution_order).map_err(|e| e.to_string())?;
        let receipt = self.node(
            "CodeFailureOrder",
            &[
                ("trial", &reading.token),
                ("suite_sha256", &reading.suite_sha256),
                ("parent_sha256", &reading.snapshot_sha256),
                ("order_sha256", &sha(&order)),
                ("status", status),
                ("additional_lines", &additional.to_string()),
                ("relocated_messages", &relocated.to_string()),
            ],
        );
        self.link(goal, "order_trial", receipt)
    }

    pub(crate) fn repair_candidates(
        &mut self,
        goal: NodeID,
        changes: &[Change],
        parent: Option<&Reading>,
        previous: Option<NodeID>,
    ) -> Result<()> {
        let first = self.related(goal, "considers").len();
        if previous.is_some() && (changes.len() != 1 || parent.is_none()) {
            return Err("one measured predecessor must identify one next comparison".into());
        }
        let mut sites = BTreeMap::new();
        if let Some(parent) = parent {
            let [baseline] = self.related(previous.unwrap_or(goal), "measured_by")[..] else {
                return Err("missing baseline for repair".into());
            };
            if self.repair_attr(baseline, "sha256")? != parent.snapshot_sha256 {
                return Err("the trace belongs to a different repair snapshot".into());
            }
            let failed: BTreeSet<_> = parent.failed.iter().collect();
            let mut coverage = BTreeMap::new();
            for c in changes {
                coverage
                    .entry((c.path.as_str(), c.line))
                    .or_insert((0, 0, 0));
            }
            for t in &parent.traces {
                let bad = failed.contains(&t.check);
                for &line in t.lines.iter().collect::<BTreeSet<_>>() {
                    if let Some(counts) = coverage.get_mut(&(t.path.as_str(), line)) {
                        if bad {
                            counts.0 += 1;
                        } else {
                            counts.1 += 1;
                        }
                    }
                }
                if bad {
                    for &line in &t.frames {
                        if let Some(counts) = coverage.get_mut(&(t.path.as_str(), line)) {
                            counts.2 += 1;
                        }
                    }
                }
            }
            let diagnosis = matches!(changes, [change] if matches!(change.binding.as_deref(),
                Some(Binding::MeasuredRows(proof)) if proof.supported_by(parent)));
            let rejected = matches!(changes,[change] if matches!(change.binding.as_deref(),
                Some(Binding::Api(proof)) if proof.rejected_call(parent)));
            let missing = matches!(changes,[change] if matches!(change.binding.as_deref(),
                Some(Binding::Api(proof)) if proof.missing_method(parent)));
            for ((path, line), (fail, pass, frames)) in coverage {
                let (kind, relation) = if rejected {
                    ("CodeCallSite", "rejects_keyword")
                } else if missing {
                    ("CodeMissingMethod", "reports_missing_method")
                } else if fail + frames > 0 {
                    ("CodeRepairSite", "reaches")
                } else if diagnosis {
                    ("CodeDiagnosticSite", "reports_widths")
                } else {
                    return Err("repair site is outside failing execution".into());
                };
                let site = self.node(
                    kind,
                    &[
                        ("path", path),
                        ("line", &line.to_string()),
                        ("failing_checks", &fail.to_string()),
                        ("passing_checks", &pass.to_string()),
                        ("failure_frames", &frames.to_string()),
                    ],
                );
                let source = match self.related(goal, "order_trial").as_slice() {
                    [] => baseline,
                    [sample]
                        if self.repair_attr(*sample, "status")? == "repeated"
                            && self.repair_attr(*sample, "trial")? == parent.token =>
                    {
                        *sample
                    }
                    _ => return Err("coverage does not match the reordered observation".into()),
                };
                self.link(source, relation, site)?;
                if rejected || missing {
                    for check in self.related(baseline, "reproduces") {
                        self.link(site, "reported_by", check)?;
                    }
                }
                sites.insert((path, line), site);
            }
        }
        for (i, change) in changes.iter().enumerate() {
            let alternative = self.node(
                "CodeRepairCandidate",
                &[
                    ("path", &change.path),
                    ("line", &change.line.to_string()),
                    ("start_byte", &change.start.to_string()),
                    ("end_byte", &change.end.to_string()),
                    ("replacement", &change.replacement),
                    ("operation", change.operation),
                    ("index", &(first + i).to_string()),
                    ("priority", &change.priority.to_string()),
                ],
            );
            self.link(goal, "considers", alternative)?;
            if let Some(prior) = previous {
                self.link(alternative, "extends_repair", prior)?;
            }
            match change.binding.as_deref() {
                Some(Binding::GuardConflict {
                    reason,
                    subject,
                    witness,
                }) => {
                    let fact = self.node(
                        "CodeGuardConflict",
                        &[
                            ("reason", reason),
                            ("subject", subject),
                            ("witness", &witness.to_string()),
                        ],
                    );
                    self.link(alternative, "conflicts_with", fact)?;
                }
                Some(Binding::Assertion(proof)) => {
                    if previous.is_some()
                        || self.repair_attr(goal, "assertions_sha256")? != proof.digest
                        || !parent.is_some_and(|reading| proof.supported(reading, &change.path))
                    {
                        return Err("missing the observed protocol examples".into());
                    }
                    let [baseline] = self.related(goal, "measured_by")[..] else {
                        return Err("missing protocol baseline".into());
                    };
                    let rule = self.node(
                        "CodeProtocolContract",
                        &[
                            ("owner", &proof.owner),
                            ("member", proof.member),
                            ("rule", proof.rule),
                            ("assertions_sha256", &proof.digest),
                        ],
                    );
                    self.link(alternative, "follows_assertions", rule)?;
                    for f in &proof.facts {
                        let prior = if f.passed { "passes" } else { "reproduces" };
                        let check = self
                            .related(baseline, prior)
                            .into_iter()
                            .find(|&id| self.repair_attr(id, "name").is_ok_and(|s| s == f.test))
                            .ok_or("assertion is missing from measured results")?;
                        let example = self.node(
                            "CodeProtocolExample",
                            &[
                                ("path", &f.file),
                                ("line", &f.line.to_string()),
                                ("relation", f.relation),
                                ("passed", &f.passed.to_string()),
                                ("production_line", &f.reached.to_string()),
                            ],
                        );
                        self.link(rule, "supported_by_assertion", example)?;
                        self.link(example, "in_check", check)?;
                    }
                }
                Some(Binding::Relation(proof)) => {
                    if !parent.is_some_and(|reading| proof.supported(reading, &change.path)) {
                        return Err("declaration relationship is missing required coverage".into());
                    }
                    let fact = if let Some(wrapper) = &proof.callback {
                        let fact = self.node(
                            "CodeDecoratorContract",
                            &[
                                ("factory", &proof.owner),
                                ("callback", &wrapper.parameter),
                                ("adapter", &wrapper.helper),
                                ("default", &wrapper.default),
                                ("path", &wrapper.path),
                                ("line", &wrapper.line.to_string()),
                            ],
                        );
                        self.link(alternative, "uses_decorator_contract", fact)?;
                        fact
                    } else {
                        let fact = self.node(
                            "CodeClassContract",
                            &[
                                ("class", &proof.owner),
                                ("subject", &proof.subject),
                                ("target", &change.replacement),
                            ],
                        );
                        self.link(alternative, "uses_class_contract", fact)?;
                        fact
                    };
                    for site in &proof.sites {
                        let evidence = self.node(
                            "CodeMemberSite",
                            &[
                                ("member", &site.member),
                                ("role", site.role),
                                ("line", &site.line.to_string()),
                                ("every_failure", &site.required.to_string()),
                            ],
                        );
                        self.link(fact, "needs_site", evidence)?;
                    }
                }
                Some(Binding::Hook(proof)) => {
                    let fact = self.node(
                        "CodeBatchHook",
                        &[
                            ("owner", &proof.owner),
                            ("batch", &proof.batch),
                            ("member", &proof.method),
                            ("child", &proof.child),
                            ("path", &proof.path),
                            ("delegate", &proof.delegate.to_string()),
                            ("effect", &proof.effect.to_string()),
                            ("wrapper", &proof.wrapper.to_string()),
                            ("outer", &proof.outer.to_string()),
                            ("lock", &proof.mutex),
                            ("hook", &proof.callback),
                        ],
                    );
                    self.link(alternative, "dispatches_through", fact)?;
                }
                Some(Binding::Api(proof)) => {
                    let mut attrs = vec![
                        ("owner", proof.owner.as_str()),
                        ("member", proof.name.as_str()),
                    ];
                    let (kind, link) = if proof.fallback() {
                        attrs.push(("default", "bool"));
                        ("CodeCallbackDefault", "uses_callback_default")
                    } else if let Some((old, receiver)) = proof.rename() {
                        attrs.extend([("old", old), ("receiver", receiver)]);
                        ("CodeMethodRename", "renames_method")
                    } else {
                        ("CodeApiChange", "extends_api")
                    };
                    let contract = self.node(kind, &attrs);
                    self.link(alternative, link, contract)?;
                    for (path, name, line) in proof.inherited() {
                        let child = self.node(
                            "CodeInheritedMethod",
                            &[("path", path), ("class", name), ("line", &line.to_string())],
                        );
                        self.link(contract, "inherited_by", child)?;
                    }
                    for &(role, line) in &proof.uses {
                        let anchor = self.node(
                            "CodeApiSite",
                            &[("role", role), ("line", &line.to_string())],
                        );
                        self.link(contract, "needs_site", anchor)?;
                    }
                }
                Some(Binding::Combined(parts)) => {
                    self.joint_sites(
                        goal,
                        alternative,
                        parts,
                        parent.ok_or("missing measurements for combined repair")?,
                    )?;
                    continue;
                }
                Some(Binding::Condition(proof)) => {
                    self.bind_condition(goal, alternative, proof, &change.path, change.line)?;
                }
                Some(Binding::Access(proof)) => {
                    let declaration = self.node(
                        "CodeCollectionAccessor",
                        &[
                            ("class", &proof.class),
                            ("path", &proof.path),
                            ("line", &proof.declaration.to_string()),
                            ("example", &proof.example.to_string()),
                            ("call", &change.replacement),
                        ],
                    );
                    self.link(alternative, "reads_collection", declaration)?;
                    for line in &proof.lines {
                        let consumer = self.node(
                            "CodeCollectionConsumer",
                            &[("path", &change.path), ("line", &line.to_string())],
                        );
                        self.link(declaration, "iterated_by", consumer)?;
                    }
                }
                Some(Binding::Summary(proof)) => {
                    let pair = &proof.pair;
                    let example = self.node(
                        "CodeRecordSummary",
                        &[
                            ("example", &pair.example),
                            ("attributes", &pair.attributes.to_string()),
                            ("reduction", &pair.reduction.to_string()),
                            ("receiver", &pair.receiver),
                            ("count", &pair.count),
                            ("total", &pair.total),
                            ("record", &proof.record),
                            ("factory", &pair.factory),
                            ("failures", &proof.failures.to_string()),
                            ("instruction", &proof.instruction),
                        ],
                    );
                    self.link(alternative, "summarizes_record", example)?;
                }
                Some(Binding::RecordSteps(steps)) => {
                    let step = steps.last().ok_or("missing record comparison")?;
                    let proof = self.node(
                        "CodeRecordComparison",
                        &[
                            ("step", &steps.len().to_string()),
                            ("example", &step.example),
                            ("line", &step.example_line.to_string()),
                            ("builder", &step.builder.to_string()),
                            ("record", &step.record),
                            ("field", &step.field),
                            ("agreements", &step.agrees.join(",")),
                            ("rule", step.rule),
                            ("caller", &step.caller.to_string()),
                            ("rejection", &step.rejection.to_string()),
                            ("failures", &step.failures.to_string()),
                        ],
                    );
                    self.link(alternative, "checks_record", proof)?;
                }
                Some(Binding::MeasuredRows(proof)) => {
                    let widths = proof
                        .widths
                        .iter()
                        .map(usize::to_string)
                        .collect::<Vec<_>>()
                        .join(",");
                    let rows = self.node(
                        "CodeMeasuredRows",
                        &[
                            ("symbol", &proof.symbol),
                            ("check", &proof.check),
                            ("diagnostic_sha256", &proof.digest),
                            ("widths", &widths),
                            ("row", &proof.row.to_string()),
                            ("removed", &proof.removed.to_string()),
                        ],
                    );
                    self.link(alternative, "aligns_rows", rows)?;
                }
                Some(Binding::WholeMatch { family, calls }) => {
                    let group = self.node(
                        "CodeWholeMatch",
                        &[
                            ("family", family),
                            ("path", &change.path),
                            ("calls", &calls.len().to_string()),
                        ],
                    );
                    self.link(alternative, "matches_in_full", group)?;
                    for call in calls {
                        let reached = match parent {
                            None => "unmeasured",
                            Some(r) if call.reached(&change.path, r) => "yes",
                            Some(_) => "no",
                        };
                        let target = self.node(
                            "CodePatternCall",
                            &[
                                ("receiver", &call.receiver),
                                ("line", &call.line.to_string()),
                                ("reached_by_failure", reached),
                            ],
                        );
                        self.link(group, "updates_call", target)?;
                    }
                }
                Some(Binding::Linked(link)) => {
                    let proof = self.node(
                        "CodeRecordLink",
                        &[
                            ("example", &link.example),
                            ("line", &link.line.to_string()),
                            ("key", &link.key),
                            ("field", &link.field),
                            ("input", &link.input),
                            ("rule", "positive_integer"),
                            ("failures", &link.failures.to_string()),
                            ("rejection", &link.rejection.to_string()),
                        ],
                    );
                    self.link(alternative, "links_fields", proof)?;
                    for (id, field) in &link.mapping {
                        let mapping =
                            self.node("CodeRecordField", &[("identity", id), ("value", field)]);
                        self.link(proof, "reads_field", mapping)?;
                        for (line, _) in link.uses.iter().filter(|(_, name)| name == field) {
                            let site = self.node("CodeRecordUse", &[("line", &line.to_string())]);
                            self.link(mapping, "used_at", site)?;
                        }
                    }
                }
                Some(Binding::Record {
                    example,
                    line,
                    receiver,
                    field,
                    agreements,
                    rejection,
                    failures,
                }) => {
                    let proof = self.node(
                        "CodeRecordMatch",
                        &[
                            ("example", example),
                            ("line", &line.to_string()),
                            ("receiver", receiver),
                            ("field", field),
                            ("agreements", &agreements.join(",")),
                            ("rejection", &rejection.to_string()),
                            ("failures", &failures.to_string()),
                        ],
                    );
                    self.link(alternative, "matches_record", proof)?;
                }
                Some(Binding::Transfer {
                    origin,
                    pattern,
                    comparison,
                }) => {
                    let proof = self.node(
                        "CodePriorRepair",
                        &[
                            ("request_id", &origin.to_string()),
                            ("pattern_sha256", pattern),
                            ("comparison_sha256", comparison),
                        ],
                    );
                    self.link(alternative, "adapts_repair", proof)?;
                }
                Some(Binding::Invariant {
                    dependencies,
                    import_edit,
                    related_methods,
                    supports,
                    anchor,
                    anchor_end,
                    syntax,
                    value,
                    sites,
                }) => {
                    let proof = self.node(
                        "CodeRepairInvariant",
                        &[
                            ("path", &change.path),
                            ("rule", change.operation),
                            ("syntax", syntax),
                            ("anchor_byte", &anchor.to_string()),
                            ("anchor_end_byte", &anchor_end.to_string()),
                            ("value", value),
                        ],
                    );
                    self.link(alternative, "preserves_invariant", proof)?;
                    for related in related_methods {
                        let point = self.node(
                            "CodeRelatedMethodEdit",
                            &[
                                ("path", &change.path),
                                ("start_byte", &related.range.start.to_string()),
                                ("end_byte", &related.range.end.to_string()),
                                ("replacement", &related.value),
                            ],
                        );
                        self.link(proof, "updates_related_method", point)?;
                    }
                    if let Some(import) = import_edit {
                        let (kind, link) = if import.value.is_empty() {
                            ("CodeRemovedImport", "removes_unused_import")
                        } else {
                            ("CodeExtendedImport", "extends_import")
                        };
                        let update = self.node(
                            kind,
                            &[
                                ("path", &change.path),
                                ("start_byte", &import.range.start.to_string()),
                                ("end_byte", &import.range.end.to_string()),
                                ("replacement", &import.value),
                            ],
                        );
                        self.link(proof, link, update)?;
                    }
                    for helper in dependencies {
                        let (kind, link) = match helper.kind {
                            "iterator" => ("CodeImportedIteration", "uses_iterator"),
                            "exception" => ("CodeImportedException", "raises_exception"),
                            "export" => ("CodePublicExport", "exported_by"),
                            "decorator" => ("CodeImportedDecorator", "uses_decorator"),
                            _ => return Err("unknown declaration role".into()),
                        };
                        let imported = self.node(
                            kind,
                            &[
                                ("path", &helper.path),
                                ("sha256", &helper.sha256),
                                ("line", &helper.line.to_string()),
                                ("symbol", &helper.symbol),
                            ],
                        );
                        self.link(proof, link, imported)?;
                        for (role, line) in &helper.supports {
                            let fact = self.node(
                                "CodeFlowEvidence",
                                &[
                                    ("path", &helper.path),
                                    ("role", role),
                                    ("line", &line.to_string()),
                                ],
                            );
                            self.link(imported, "supported_by", fact)?;
                        }
                    }
                    for (role, line) in supports {
                        let example = self.node(
                            "CodeFlowEvidence",
                            &[("role", role), ("line", &line.to_string())],
                        );
                        self.link(proof, "supported_by", example)?;
                    }
                    for start in sites {
                        let point =
                            self.node("CodeRepairUse", &[("start_byte", &start.to_string())]);
                        self.link(proof, "binds_use", point)?;
                    }
                }
                Some(Binding::Default {
                    function,
                    parameter,
                    original,
                    line,
                }) => {
                    let proof = self.node(
                        "CodeDefaultBinding",
                        &[
                            ("path", &change.path),
                            ("function", function),
                            ("parameter", parameter),
                            ("original", original),
                            ("declaration_line", &line.to_string()),
                            ("use_line", &change.line.to_string()),
                        ],
                    );
                    self.link(alternative, "uses_default", proof)?;
                }
                Some(Binding::Sequence { role, source, line }) => {
                    let proof = self.node(
                        "CodeSequenceBinding",
                        &[
                            ("path", &change.path),
                            ("role", role),
                            ("source", source),
                            ("line", &line.to_string()),
                        ],
                    );
                    self.link(alternative, "uses_sequence", proof)?;
                }
                Some(Binding::Collection {
                    line,
                    original,
                    filtered,
                    removal,
                }) => {
                    let collection = self.node(
                        "CodeCollectionBinding",
                        &[
                            ("path", &change.path),
                            ("line", &line.to_string()),
                            ("original", original),
                            ("filtered", filtered),
                            ("removal", &removal.to_string()),
                        ],
                    );
                    self.link(alternative, "checks_against", collection)?;
                }
                Some(Binding::Protocol {
                    path,
                    line,
                    method,
                    flag,
                    operand,
                }) => {
                    let example = self.node(
                        "CodeOperatorProtocol",
                        &[
                            ("path", path),
                            ("line", &line.to_string()),
                            ("method", method),
                            ("flag", flag),
                            ("operand", operand),
                        ],
                    );
                    self.link(alternative, "transfers", example)?;
                }
                Some(Binding::Member {
                    path,
                    line,
                    receiver,
                    example,
                }) => {
                    let donor = self.node(
                        "CodeMemberBinding",
                        &[
                            ("path", path),
                            ("line", &line.to_string()),
                            ("receiver", receiver),
                            ("example", example),
                        ],
                    );
                    self.link(alternative, "transfers", donor)?;
                }
                Some(Binding::Call {
                    caller,
                    callee,
                    parameter,
                    argument,
                    declaration,
                    line,
                }) => {
                    let decl = self.node(
                        "CodeCallBinding",
                        &[
                            ("caller", caller),
                            ("callee", callee),
                            ("parameter", parameter),
                            ("argument", argument),
                            ("path", declaration),
                            ("line", &line.to_string()),
                        ],
                    );
                    self.link(alternative, "forwards_to", decl)?;
                }
                Some(Binding::LoopGuard {
                    line,
                    function,
                    collection,
                    variable,
                    bound,
                    fields,
                }) => {
                    let donor = self.node(
                        "CodeLoopGuard",
                        &[
                            ("path", &change.path),
                            ("line", &line.to_string()),
                            ("function", function),
                            ("collection", collection),
                            ("variable", variable),
                            ("bound", bound),
                            ("fields", fields),
                        ],
                    );
                    self.link(alternative, "transfers", donor)?;
                }
                Some(Binding::Example {
                    line,
                    variable,
                    bound,
                    member,
                }) => {
                    let example = self.node(
                        "CodeRepairExample",
                        &[
                            ("path", &change.path),
                            ("line", &line.to_string()),
                            ("variable", variable),
                            ("bound", bound),
                            ("member", member),
                        ],
                    );
                    self.link(alternative, "transfers", example)?;
                }
                None => {}
            }
            if let Some(&site) = sites.get(&(change.path.as_str(), change.line)) {
                self.link(alternative, "at_site", site)?;
                // Flipping a general condition can hide the symptom at
                // its consumer. Require a previously passing execution
                // at this very site or an explicit before/after request.
                if !self.has("requires_effect") && self.repair_attr(site, "passing_checks")? == "0"
                {
                    let reason = match change.operation {
                        "reverse_operator" | "negate_condition" | "remove_negation"
                        | "boolean_literal" => "polarity_change_needs_passing_coverage",
                        "call_absence" | "call_presence" => "call_result_needs_passing_coverage",
                        "change_accumulation" => "accumulator_needs_passing_coverage",
                        "compound_presence" => "compound_condition_needs_passing_coverage",
                        "sibling_loop_guard" => "loop_guard_needs_passing_coverage",
                        "local_operand" | "instance_field" | "sibling_attribute" => {
                            "substitution_needs_passing_coverage"
                        }
                        _ => continue,
                    };
                    self.repair_reject(alternative, reason)?;
                    if self.related(goal, "needs_control").is_empty() {
                        self.link(goal, "needs_control", site)?;
                    }
                }
            }
        }
        Ok(())
    }

    pub(crate) fn observed_protocol(&mut self, owner: NodeID, line: usize) -> Result<()> {
        let [rule] = self.related(owner, "follows_assertions")[..] else {
            return Err("missing assertion contract for the measured candidate".into());
        };
        let [trial] = self.related(owner, "measured_by")[..] else {
            return Err("expected a single traced candidate".into());
        };
        if self.repair_attr(trial, "phase")? != "candidate"
            || self.repair_attr(trial, "status")? != "improved"
        {
            return Err("expected a successful trial of the revised method".into());
        }
        let entry = self.node("CodeProtocolExecution", &[("line", &line.to_string())]);
        self.link(trial, "executes_method", entry)?;
        self.link(entry, "implements_protocol", rule)?;
        for example in self.related(rule, "supported_by_assertion") {
            self.link(trial, "reaches_assertion", example)?;
        }
        Ok(())
    }

    pub(crate) fn repair_reject(&mut self, alternative: NodeID, reason: &str) -> Result<()> {
        let refusal = self.node("CodeRepairRejection", &[("reason", reason)]);
        self.link(alternative, "rejected_by", refusal)
    }

    pub(crate) fn repair_observation(
        &mut self,
        owner: NodeID,
        phase: &str,
        reading: &Reading,
        result: Option<&Assessment>,
    ) -> Result<()> {
        let status = result.map_or(
            if phase == "parent" {
                "baseline"
            } else {
                "invalid"
            },
            |a| a.status,
        );
        let outcome = serde_json::to_string(&(&reading.passed, &reading.failed))
            .map_err(|e| e.to_string())?;
        let receipt = self.node(
            "CodeRepairObservation",
            &[
                ("trial", &reading.token),
                ("phase", phase),
                ("status", status),
                ("sha256", &reading.snapshot_sha256),
                ("suite_sha256", &reading.suite_sha256),
                ("outcome_sha256", &sha(&outcome)),
                ("failed", &reading.failed.len().to_string()),
                ("passed", &reading.passed.len().to_string()),
            ],
        );
        self.link(owner, "measured_by", receipt)?;
        if let Some(execution) = &reading.execution_order {
            let [goal] = self.related(self.request, "diagnoses")[..] else {
                return Err("missing goal for reordered execution".into());
            };
            let [sample] = self.related(goal, "order_trial")[..] else {
                return Err("missing failures-first observation".into());
            };
            let order = serde_json::to_string(execution).map_err(|e| e.to_string())?;
            if phase != "confirmation" || self.repair_attr(sample, "order_sha256")? != sha(&order) {
                return Err("the confirmation changed the requested execution order".into());
            }
            self.link(receipt, "repeats_order", sample)?;
        }
        if phase == "parent" {
            for (rel, checks) in [("reproduces", &reading.failed), ("passes", &reading.passed)] {
                for id in checks {
                    let check = self.node("CodeCheck", &[("name", id)]);
                    self.link(receipt, rel, check)?;
                }
            }
        } else {
            if let Some(a) = result {
                // Link to the original named checks. Bound edge growth on
                // long trials, retaining a digest of all outcomes above.
                let [goal] = self.related(self.request, "diagnoses")[..] else {
                    return Err("missing repair goal".into());
                };
                let [baseline] = self.related(goal, "measured_by")[..] else {
                    return Err("missing parent receipt".into());
                };
                for (rel, names, prior) in [
                    ("fixes", &a.fixed, "reproduces"),
                    ("regresses", &a.regressed, "passes"),
                    ("still_fails", &a.still_failing, "reproduces"),
                ] {
                    if names.is_empty() {
                        continue;
                    }
                    let limit = if self.related(owner, "checks_record").is_empty()
                        && self.related(owner, "checks_route").is_empty()
                    {
                        32
                    } else {
                        128
                    };
                    let examples: BTreeSet<_> =
                        names.iter().map(String::as_str).take(limit).collect();
                    for id in self.related(baseline, prior) {
                        if examples.contains(self.repair_attr(id, "name")?) {
                            self.link(receipt, rel, id)?;
                        }
                    }
                }
            }
            if status != "improved" {
                self.link(owner, "rejected_by", receipt)?;
            } else if !self.has("requires_effect") {
                // A passing shortcut is positive evidence of a missing
                // control. Removing the shortcut and continuing to search
                // can just find another way to bypass the same computation.
                for conflict in self.related(owner, "conflicts_with") {
                    self.link(receipt, "exposes_gap", conflict)?;
                    self.link(self.request, "needs_control_for", conflict)?;
                }
            }
        }
        Ok(())
    }

    /// A rejected partial candidate can guide another comparison only
    /// when the new failure set is a strict subset of its predecessor's.
    /// Counts alone could hide losing a previously fixed check.
    pub(crate) fn advances(&mut self, goal: NodeID, owner: NodeID) -> Result<bool> {
        let [trial] = self.related(owner, "measured_by")[..] else {
            return Ok(false);
        };
        if self.repair_attr(trial, "phase")? != "candidate"
            || self.repair_attr(trial, "status")? != "incomplete"
            || self.related(owner, "checks_record").len()
                + self.related(owner, "checks_route").len()
                != 1
        {
            return Ok(false);
        }
        let failed = self.related(trial, "still_fails");
        let (source, edge) = match self.related(owner, "extends_repair").as_slice() {
            [] => (goal, "reproduces"),
            [prior] => (*prior, "still_fails"),
            _ => return Err("ambiguous partial repair".into()),
        };
        let [prior] = self.related(source, "measured_by")[..] else {
            return Err("missing previous checks".into());
        };
        let previous = self.related(prior, edge);
        Ok(!failed.is_empty()
            && failed.len() < previous.len()
            && self.repair_attr(trial, "failed")? == failed.len().to_string()
            && self.repair_attr(prior, "failed")? == previous.len().to_string()
            && failed.iter().all(|id| previous.contains(id)))
    }

    fn improved_at(&mut self, alternative: NodeID, suite: &str) -> Result<String> {
        let trials = self.related(alternative, "measured_by");
        if trials.len() != 2 {
            return Err("a public success still needs independent repetition".into());
        }
        let mut digest = String::new();
        let mut phases = BTreeSet::new();
        for (i, id) in trials.into_iter().enumerate() {
            let phase = self.repair_attr(id, "phase")?.to_owned();
            if self.repair_attr(id, "status")? != "improved"
                || self.repair_attr(id, "suite_sha256")? != suite
                || !matches!(phase.as_str(), "candidate" | "confirmation")
                || !phases.insert(phase)
            {
                return Err("the proposed repair did not repeat".into());
            }
            let revision = self.repair_attr(id, "sha256")?;
            if i == 1 && digest != revision {
                return Err("the recheck observed a different revision".into());
            }
            digest = revision.to_owned();
        }
        Ok(digest)
    }

    fn coverage_at(&mut self, site: NodeID) -> Result<(usize, usize, bool)> {
        let mut count = |key| {
            self.repair_attr(site, key)?
                .parse::<usize>()
                .map_err(|_| "invalid coverage count".to_owned())
        };
        Ok((
            count("failing_checks")?,
            count("passing_checks")?,
            count("failure_frames")? > 0,
        ))
    }

    /// A lexical preference can favour the caller over the actual fault in
    /// a callee. Once an edit passes, challenge it with the strongest group
    /// on other sites that have at least as much execution evidence.
    fn challenge(
        &mut self,
        goal: NodeID,
        winner: NodeID,
        remaining: usize,
    ) -> Result<Option<Action>> {
        // A checked route is one coordinated program with several
        // declarations. Single-statement coverage cannot rank its parts.
        if !self.related(winner, "checks_route").is_empty() {
            return Ok(None);
        }
        let [site] = self.related(winner, "at_site")[..] else {
            return Err("a tested repair must identify a site".into());
        };
        let mut pending = self.related(winner, "challenged_by");
        if pending.is_empty() {
            let (fails, passes, stack) = self.coverage_at(site)?;
            let mut high = i32::MIN;
            let compare = self.has("tests_behavior");
            let mut rivals = Vec::new();
            let mut callers = BTreeSet::new();
            for proof in self.related(winner, "preserves_invariant") {
                for fact in self.related(proof, "supported_by") {
                    if self.repair_attr(fact, "role")? == "direct forwarding caller" {
                        callers.insert(self.repair_attr(fact, "line")?.to_owned());
                    }
                }
            }
            let path = self.repair_attr(winner, "path")?.to_owned();
            for node in self.related(goal, "considers") {
                if !self.related(node, "measured_by").is_empty()
                    || !self.related(node, "rejected_by").is_empty()
                {
                    continue;
                }
                let [other] = self.related(node, "at_site")[..] else {
                    continue;
                };
                if site == other {
                    if compare && self.same_expression(winner, node)? {
                        rivals.push(node);
                    }
                    continue;
                }
                let (bad, good, frame) = self.coverage_at(other)?;
                if bad > 0
                    && !callers.is_empty()
                    && self.repair_attr(node, "operation")? == "argument_order"
                    && self.repair_attr(node, "path")? == path
                    && callers.contains(self.repair_attr(node, "line")?)
                {
                    rivals.push(node);
                }
                if bad < fails || good > passes || stack && !frame {
                    continue;
                }
                let score = self
                    .repair_attr(node, "priority")?
                    .parse::<i32>()
                    .map_err(|_| "invalid priority")?;
                if score > high {
                    pending.clear();
                    high = score;
                }
                if score == high {
                    pending.push(node);
                }
            }
            // Keep the ordinary strongest challenge even when a direct
            // caller also warrants testing. Never count the same trial twice.
            for rival in rivals {
                if !pending.contains(&rival) {
                    pending.push(rival);
                }
            }
            for &other in &pending {
                self.link(winner, "challenged_by", other)?;
            }
        }
        let mut next = None;
        for node in pending {
            if !self.related(node, "rejected_by").is_empty() {
                continue;
            }
            if !self.related(node, "measured_by").is_empty() {
                if self.has("tests_behavior") {
                    return Ok(Some(self.contrast(winner, node)?));
                }
                return Err(self.distinguish_repairs(
                    goal,
                    winner,
                    node,
                    "repairs at different sites both pass",
                )?);
            }
            let index = self
                .repair_attr(node, "index")?
                .parse()
                .map_err(|_| "invalid index")?;
            next.get_or_insert(Action::Try(node, index));
        }
        if next.is_some() && remaining < 2 {
            return Err("repair budget exhausted before testing the competing site".into());
        }
        Ok(next)
    }

    /// Search the highest remaining priority group. Do not let order of
    /// files, alternatives or results break a tie between viable repairs.
    pub(crate) fn next_repair(&mut self, goal: NodeID) -> Result<Action> {
        if let Some(&guard) = self.related(self.request, "needs_control_for").first() {
            let subject = self.repair_attr(guard, "subject")?.to_owned();
            let line = self.repair_attr(guard, "witness")?.to_owned();
            let example = match self.repair_attr(guard,"reason")? {
                "nonempty_return_would_skip_iteration" => format!("a nonempty {subject} where the loop on line {line} affects the result"),
                "literal_equality_does_not_establish_order" => format!("a value on each side of {subject} that must stay outside the category on line {line}"),
                "singleton_branch_uses_a_fixed_index" => format!("a multi-item {subject} that needs the calculated index on line {line}"),
                "changes_returned_collection" => format!("the result type, ordering and duplicate behavior of {subject} on line {line} when called directly"),
                "membership_controls_lookup" => format!("a missing {subject} that must skip the lookup on line {line}"),
                "membership_controls_callback" => format!("a present and a missing key that determine whether to call {subject} on line {line}"),
                "offset_membership_key" => format!("membership with an unshifted {subject} on line {line}, including a nonnumeric key when supported"),
                "different_bounds" => format!("a value of {subject} different from the limit on line {line}"),
                "changes_distinct_count_check" => format!("{subject} with distinct, valid items and with one repeated item at the check on line {line}"),
                "lookup_uses_stored_value" => format!("an update where the new value is another key and the refresh on line {line} must still select {subject}"),
                "null_value_confused_with_absent_key" => format!("the refresh of {subject} on line {line} when the stored value is None"),
                "refreshes_absent_key" => format!("a missing {subject} that must bypass the refresh on line {line}"),
                "collapses_constructor_inputs" => format!("independent inputs for {subject} and the attribute assigned on line {line}"),
                "collapses_output_inputs" => format!("{subject} varying independently of the other return value on line {line}"),
                _ => return Err("unrecognized guard conflict".into()),
            };
            return Err(format!(
                "a shortcut also passes the supplied checks. Add a check for {example}"
            ));
        }
        let budget: usize = self
            .repair_attr(goal, "budget")?
            .parse()
            .map_err(|_| "invalid repair budget")?;
        let mut remaining = budget
            .checked_sub(
                self.related(goal, "condition_trial").len()
                    + self.related(goal, "order_trial").len(),
            )
            .ok_or("diagnoses exceed the repair budget")?;
        let mut group = Vec::new();
        let mut best = i32::MIN;
        for node in self.related(goal, "considers") {
            let trials = self.related(node, "measured_by");
            remaining = remaining
                .checked_sub(trials.len() + self.related(node, "screened_by").len())
                .ok_or("trial budget exceeded")?;
            if !self.related(node, "rejected_by").is_empty() {
                if trials.len() == 2 {
                    return Err(
                        "public result changed on confirmation. Check for an unstable test".into(),
                    );
                }
                continue;
            }
            let priority = self
                .repair_attr(node, "priority")?
                .parse::<i32>()
                .map_err(|_| "invalid repair priority")?;
            if priority < best {
                continue;
            }
            if priority > best {
                group.clear();
                best = priority;
            }
            let index = self
                .repair_attr(node, "index")?
                .parse::<usize>()
                .map_err(|_| "invalid repair index")?;
            group.push((node, index, trials.len()));
        }
        if group.is_empty() {
            if let [site] = self.related(goal, "needs_control")[..] {
                let path = self.repair_attr(site, "path")?.to_owned();
                let line = self.repair_attr(site, "line")?;
                return Err(format!("no supported repair passed. Include a passing check that exercises {path}:{line} alongside the failing check"));
            }
            return Err("no supported edit resolved the failure. Supply a smaller reproduction or an example".into());
        }
        if budget == 0 {
            return match group[..] {
                [(id, index, 0)] => Ok(Action::Release(id, index)),
                _ => Err(
                    "multiple possible edits. Specify the file or the surrounding declaration"
                        .into(),
                ),
            };
        }
        let mut passed = group.iter().filter(|(_, _, n)| *n > 0);
        if let (Some(a), Some(b)) = (passed.next(), passed.next()) {
            if self.has("tests_behavior") {
                return self.contrast(a.0, b.0);
            }
            if let Some(question) = self.distinguish_conditions(a.0, b.0)? {
                return Err(question);
            }
            return Err(self.distinguish_repairs(
                goal,
                a.0,
                b.0,
                "two equally supported repairs pass",
            )?);
        }
        if let Some(&(id, index, _)) = group.iter().find(|(_, _, n)| *n == 0) {
            if remaining < 2 {
                return Err(
                    "repair budget exhausted before identifying a repeatable change".into(),
                );
            }
            return Ok(Action::Try(id, index));
        }
        match group[..] {
            [(id, index, 1)] if remaining > 0 => Ok(self
                .challenge(goal, id, remaining)?
                .unwrap_or(Action::Confirm(id, index))),
            [(id, index, 2)] => Ok(Action::Release(id, index)),
            _ => Err("no single confirmed repair within budget".into()),
        }
    }

    /// Identify the two measured alternatives without treating one as
    /// correct. Ask for a separating control without inventing its label.
    fn distinguish_repairs(
        &mut self,
        goal: NodeID,
        a: NodeID,
        b: NodeID,
        reason: &str,
    ) -> Result<String> {
        let mut sites = Vec::new();
        let mut operations = BTreeSet::new();
        for candidate in [a, b] {
            let operation = self.repair_attr(candidate, "operation")?.to_owned();
            let path = self.repair_attr(candidate, "path")?.to_owned();
            let line = self.repair_attr(candidate, "line")?;
            sites.push(format!("{} at {path}:{line}", operation.replace('_', " ")));
            operations.insert(operation);
        }
        let request = if operations.contains("argument_order")
            && operations.contains("literal_mapping_keys")
        {
            "Add a check where one mapping has an extra key and specify which direction should match."
        } else if operations.contains("argument_order") {
            "Add a check where reversing the two arguments changes the result and assert the intended order."
        } else if operations.contains("literal_mapping_keys") {
            "Add a check that distinguishes a literal key from its converted form."
        } else {
            "Add a check that distinguishes the two edits."
        };
        let choice = self.node("CodeRepairComparison", &[("request", request)]);
        self.link(goal, "needs_comparison", choice)?;
        for candidate in [a, b] {
            self.link(choice, "compares_repair", candidate)?;
        }
        Ok(format!(
            "{reason}. The alternatives are {} and {}. {request}",
            sites[0], sites[1]
        ))
    }

    pub(crate) fn repair_binding(
        &mut self,
        step: NodeID,
        candidate: NodeID,
        after: &str,
    ) -> Result<()> {
        let [goal] = self.related(self.request, "diagnoses")[..] else {
            return Err("expected one repair goal".into());
        };
        let Action::Release(chosen, _) = self.next_repair(goal)? else {
            return Err("repair still has open checks".into());
        };
        let suite = self.repair_attr(goal, "suite_sha256")?.to_owned();
        if chosen != candidate || !suite.is_empty() && self.improved_at(candidate, &suite)? != after
        {
            return Err("wrong repair or revision".into());
        }
        self.link(step, "implements_repair", candidate)
    }
}
