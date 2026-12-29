//! Each operation must have one source, unambiguous bindings and a stable
//! postcondition on the final revision. A partial plan has no release edge.
use crate::source::Result;
use substrate_rs::{
    graph::{Attrs, NodeID, TypedGraph},
    persist::graph_to_value,
    sym::Interner,
    value::Value,
};
use tree_sitter::Node;

mod batch;
pub(crate) use batch::{Assembly, Stage};
mod decision;
pub(crate) use decision::{Branch, Rule};
mod exports;
mod goals;
mod history;
mod limits;
mod projection;
mod repair;
mod routes;
mod schedule;

#[derive(Clone)]
pub(crate) struct Evidence {
    graph: TypedGraph,
    symbols: Interner,
    request: NodeID,
    step: NodeID,
    initial_read: Option<NodeID>,
}

impl Evidence {
    pub fn new(instructions: &str) -> Self {
        Self::root("CodeChangeRequest", &[("instructions", instructions)])
    }

    pub fn root(kind: &str, attributes: &[(&str, &str)]) -> Self {
        let mut graph = TypedGraph::new();
        let mut symbols = Interner::new();
        let mut attrs = Attrs::new();
        for (key, value) in attributes {
            attrs.insert(symbols.intern(key), Value::Str(symbols.intern(value)));
        }
        let request = graph.insert_node(symbols.intern(kind), attrs);
        Self {
            graph,
            symbols,
            request,
            step: request,
            initial_read: None,
        }
    }

    pub fn record(&mut self, relation: &str, kind: &str, attrs: &[(&str, &str)]) -> Result<()> {
        let node = self.node(kind, attrs);
        self.link(self.request, relation, node)
    }

    pub fn observe(&mut self, kind: &str, attrs: &[(&str, &str)]) -> Result<()> {
        let node = self.node(kind, attrs);
        self.link(self.step, "observed", node)
    }

    /// Only called with terms constructed by the planner. An instruction
    /// can supply examples, never an arbitrary executable graph term.
    pub fn evaluate(&mut self, term: &serde_json::Value) -> Result<Value> {
        use substrate_rs::term::{evaluate, Env, EvalCtx, TermArena};
        let mut arena = TermArena::new();
        let id = substrate_rs::jsonio::term_from_json(term, &mut arena, &mut self.symbols)
            .map_err(|_| "invalid synthesis term")?;
        let mut ctx = EvalCtx::new(&self.graph, &self.symbols);
        Ok(evaluate(&arena, id, &mut Env::new(), &mut ctx))
    }

    pub fn has(&mut self, relation: &str) -> bool {
        !self.related(self.request, relation).is_empty()
    }

    fn node(&mut self, kind: &str, attrs: &[(&str, &str)]) -> NodeID {
        let mut values = Attrs::new();
        for (key, value) in attrs {
            values.insert(
                self.symbols.intern(key),
                Value::Str(self.symbols.intern(value)),
            );
        }
        self.graph.insert_node(self.symbols.intern(kind), values)
    }
    fn link(&mut self, a: NodeID, relation: &str, b: NodeID) -> Result<()> {
        self.graph
            .insert_edge(a, self.symbols.intern(relation), b, Attrs::new())
            .map(|_| ())
            .map_err(|_| format!("invalid {relation} edge"))
    }
    fn related(&mut self, n: NodeID, rel: &str) -> Vec<NodeID> {
        self.graph.neighbours(n, Some(self.symbols.intern(rel)))
    }
    pub fn source(&mut self, path: &str, digest: &str) -> Result<NodeID> {
        let key = if digest == crate::ABSENT {
            "state"
        } else {
            "sha256"
        };
        let id = self.node("CodeSource", &[("path", path), (key, digest)]);
        self.link(self.request, "has_source", id)?;
        Ok(id)
    }

    pub fn supplied_paths(&mut self, tests_only: bool) -> Result<Vec<String>> {
        let key = self.symbols.intern("path");
        let mut tests = Vec::new();
        for file in self.related(self.request, "has_source") {
            let Some(Value::Str(value)) = self.graph.node(file).attrs.get(&key) else {
                return Err("missing source path".into());
            };
            let path = self.symbols.resolve(*value);
            if tests_only && (path.ends_with(".yml") || path.ends_with(".yaml")) {
                continue;
            }
            tests.push(path.to_owned());
            self.link(
                self.step,
                if tests_only {
                    "includes_test"
                } else {
                    "watches_input"
                },
                file,
            )?;
        }
        if tests.is_empty() {
            return Err("supply at least one Python test file".into());
        }
        tests.sort();
        Ok(tests)
    }
    /// Search only within the supplied snapshots. Ambiguity is determined
    /// before testing whether a particular edit happens to be easy to make.
    pub fn locate(
        &mut self,
        line: &str,
        candidates: &[(&str, NodeID)],
        verifying: bool,
    ) -> Result<(NodeID, NodeID)> {
        let selector = self.node(
            "CodeSourceSelection",
            &[
                ("instruction", line),
                ("phase", if verifying { "recheck" } else { "initial" }),
            ],
        );
        self.link(self.request, "searches", selector)?;
        for &(_, id) in candidates {
            self.link(selector, "candidate_source", id)?;
        }
        let matches = self.related(selector, "candidate_source");
        let [chosen] = matches[..] else {
            return Err(if matches.is_empty() {
                format!("no source declares the requested context for {line:?}. Specify In <path>")
            } else {
                let paths = candidates.iter().map(|&(path, _)| path).collect::<Vec<_>>();
                format!(
                    "ambiguous source for {line:?}: {}. Specify In <path>",
                    paths.join(", ")
                )
            });
        };
        self.link(selector, "selects", chosen)?;
        Ok((chosen, selector))
    }
    pub fn bind_selection(&mut self, step: NodeID, selector: NodeID) -> Result<()> {
        if self.related(step, "targets") != self.related(selector, "selects") {
            return Err("the source of an instruction changed after editing".into());
        }
        self.link(step, "located_by", selector)
    }
    pub fn teach(&mut self, name: &str, instruction: &str, inputs: &[String]) -> Result<()> {
        let references = inputs.join(",");
        let mut attrs = vec![("name", name), ("example", instruction)];
        if !references.is_empty() {
            attrs.push(("identifier_inputs", &references));
        }
        let lesson = self.node("CodeDemonstration", &attrs);
        self.link(self.request, "demonstrates", lesson)
    }
    fn demonstrations(&mut self, name: &str) -> Vec<NodeID> {
        let key = self.symbols.intern("name");
        let lookup = Value::Str(self.symbols.intern(name));
        self.related(self.request, "demonstrates")
            .into_iter()
            .filter(|id| self.graph.node(*id).attrs.get(&key) == Some(&lookup))
            .collect()
    }
    pub fn example(&mut self, name: &str) -> Result<String> {
        let [lesson] = self.demonstrations(name)[..] else {
            return Err(format!("expected one example for {name}"));
        };
        self.link(lesson, "applies_to", self.step)?;
        let example = self.symbols.intern("example");
        let Some(Value::Str(text)) = self.graph.node(lesson).attrs.get(&example) else {
            return Err("missing example".into());
        };
        Ok(self.symbols.resolve(*text).to_owned())
    }
    fn draft(&mut self, source: NodeID, instruction: &str) -> Result<NodeID> {
        if self.related(self.request, "requires").len() >= 64 {
            return Err("at most 64 editing steps after expanding goals".into());
        }
        let step = self.node("CodeObligation", &[("instruction", instruction)]);
        self.link(self.request, "requires", step)?;
        self.link(step, "targets", source)?;
        Ok(step)
    }
    fn schedule(&mut self, step: NodeID) -> Result<()> {
        self.link(self.step, "next_obligation", step)?;
        self.step = step;
        Ok(())
    }
    pub fn obligation(&mut self, source: NodeID, instruction: &str) -> Result<NodeID> {
        let step = self.draft(source, instruction)?;
        self.schedule(step)?;
        Ok(step)
    }

    /// Read both the order of composition and the file bindings from the
    /// graph. Rechecking follows the same chain on the final snapshots.
    pub fn program(&mut self) -> Result<Vec<(NodeID, NodeID, String)>> {
        let instruction = self.symbols.intern("instruction");
        let mut current = self.request;
        let mut rows = vec![];
        let mut pending = self.related(self.request, "requires");
        if pending.is_empty() {
            return Err("no change requested".into());
        }
        while !pending.is_empty() {
            let [step] = self.related(current, "next_obligation")[..] else {
                return Err("need a unique next obligation".into());
            };
            let i = pending
                .iter()
                .position(|n| *n == step)
                .ok_or("invalid obligation sequence")?;
            pending.swap_remove(i);
            let [file] = self.related(step, "targets")[..] else {
                return Err("an obligation needs exactly one source".into());
            };
            let Some(Value::Str(text)) = self.graph.node(step).attrs.get(&instruction) else {
                return Err("missing instruction".into());
            };
            rows.push((step, file, self.symbols.resolve(*text).to_owned()));
            current = step;
        }
        Ok(rows)
    }
    /// Digest of the exact bytes under the active obligation, before newline normalisation.
    pub fn revision_digest(&mut self) -> Result<&str> {
        let key = self.symbols.intern("sha256");
        let Some(Value::Str(digest)) = self.graph.node(self.step).attrs.get(&key) else {
            return Err("missing source revision".into());
        };
        Ok(self.symbols.resolve(*digest))
    }

    pub fn rechecking(&self) -> bool {
        self.initial_read.is_some()
    }

    pub fn focus(&mut self, step: NodeID, revision: &str, verifying: bool) -> Result<()> {
        self.initial_read = if verifying {
            let [original] = self.related(step, "reads")[..] else {
                return Err("need a single original revision for recheck".into());
            };
            Some(original)
        } else {
            None
        };
        let key = if revision == crate::ABSENT {
            "state"
        } else {
            "sha256"
        };
        let binding = self.node("SourceRevision", &[(key, revision)]);
        self.link(step, if verifying { "rechecks" } else { "reads" }, binding)?;
        self.step = binding;
        Ok(())
    }

    /// A later instruction could leave the same number of matches while
    /// silently changing a captured argument. Compare the ordered operands
    /// with those on the original read of this particular obligation.
    pub fn operands(&mut self, digest: &str, outside_body: Option<&str>) -> Result<()> {
        let mut attrs = vec![("sha256", digest)];
        if let Some(stable) = outside_body {
            attrs.push(("outside_body_sha256", stable));
        }
        let node = self.node("BoundOperands", &attrs);
        self.link(self.step, "binds_operands", node)?;
        if let Some(initial) = self.initial_read {
            let [original] = self.related(initial, "binds_operands")[..] else {
                return Err("missing original operands".into());
            };
            let key = self.symbols.intern("sha256");
            if self.graph.node(original).attrs.get(&key) != self.graph.node(node).attrs.get(&key) {
                let stable = self.symbols.intern("outside_body_sha256");
                if outside_body.is_some()
                    && self.graph.node(original).attrs.get(&stable)
                        == self.graph.node(node).attrs.get(&stable)
                {
                    self.link(node, "changed_body", original)?;
                }
                return Err("a later edit changed the captured operands".into());
            }
            self.link(node, "agrees_with", original)?;
        }
        Ok(())
    }

    /// Only materialise names requested by a demonstration. All declarations
    /// are present before the first read. The independent operand digest
    /// still covers every capture, including those local to a single step.
    pub fn publish(&mut self, producer: &str, key: &str, value: &str) -> Result<()> {
        let reference = format!("{producer}.{key}");
        let inputs = self.symbols.intern("identifier_inputs");
        let requested = self
            .related(self.request, "demonstrates")
            .into_iter()
            .any(|id| {
                matches!(self.graph.node(id).attrs.get(&inputs), Some(Value::Str(names))
                if self.symbols.resolve(*names).split(',').any(|name| name == reference))
            });
        if !requested {
            return Ok(());
        }
        let operand = self.node(
            "CodeIdentifier",
            &[("reference", &reference), ("value", value)],
        );
        self.link(self.step, "exports_identifier", operand)
    }

    /// Resolve a reference from earlier obligations on this file in the
    /// current pass. Never take an initial binding as evidence in a recheck.
    pub fn identifier_from(&mut self, reference: &str) -> Result<String> {
        let relation = if self.initial_read.is_some() {
            "rechecks"
        } else {
            "reads"
        };
        let key = self.symbols.intern("reference");
        let wanted = Value::Str(self.symbols.intern(reference));
        let mut previous = Vec::new();
        let mut matches = Vec::new();
        for (step, source, _) in self.program()? {
            let [revision] = self.related(step, relation)[..] else {
                return Err("missing earlier obligation".into());
            };
            if revision == self.step {
                for (file, earlier) in previous {
                    if file == source {
                        for id in self.related(earlier, "exports_identifier") {
                            if self.graph.node(id).attrs.get(&key) == Some(&wanted) {
                                matches.push(id);
                            }
                        }
                    }
                }
                break;
            }
            previous.push((source, revision));
        }
        let [id] = matches[..] else {
            return Err(format!(
                "need one earlier binding for {reference} in this file"
            ));
        };
        self.link(self.step, "uses_identifier", id)?;
        let value = self.symbols.intern("value");
        let Some(Value::Str(name)) = self.graph.node(id).attrs.get(&value) else {
            return Err("missing identifier".into());
        };
        Ok(self.symbols.resolve(*name).to_owned())
    }

    /// A match on the text of an identifier alone never breaks ties. Keep
    /// both conflicting locations on the graph for a clarification request.
    pub fn one<'a>(
        &mut self,
        role: &str,
        candidates: impl IntoIterator<Item = Node<'a>>,
    ) -> Result<Node<'a>> {
        self.exact(role, candidates, 1).map(|nodes| nodes[0])
    }
    pub fn exact<'a>(
        &mut self,
        role: &str,
        candidates: impl IntoIterator<Item = Node<'a>>,
        count: usize,
    ) -> Result<Vec<Node<'a>>> {
        let selector = self.node("SyntaxSelection", &[("role", role)]);
        self.link(self.step, "needs", selector)?;
        let mut bindings = Vec::new();
        for candidate in candidates.into_iter().take(count + 1) {
            let point = candidate.start_position();
            let at = self.node(
                "CodeAnchor",
                &[
                    ("kind", candidate.kind()),
                    ("line", &(point.row + 1).to_string()),
                    ("column", &(point.column + 1).to_string()),
                ],
            );
            self.link(selector, "matches", at)?;
            bindings.push((at, candidate));
        }
        let matches = self.related(selector, "matches");
        if matches.is_empty() {
            return Err(format!("no matching {role}"));
        }
        if count == 1 && matches.len() > 1 {
            return Err(format!(
                "ambiguous {role} at lines {} and {}",
                bindings[0].1.start_position().row + 1,
                bindings[1].1.start_position().row + 1
            ));
        }
        if matches.len() != count {
            return Err(format!("expected {count} matches for {role}"));
        }
        for id in matches {
            self.link(selector, "binds", id)?;
        }
        Ok(bindings.into_iter().map(|(_, v)| v).collect())
    }

    pub fn satisfy(&mut self, step: NodeID) -> Result<()> {
        // A derived prerequisite must supply an actual operand again on
        // the finished file. An unrelated earlier export cannot replace it.
        for prerequisite in self.related(step, "depends_on_step") {
            let [producer] = self.related(prerequisite, "rechecks")[..] else {
                return Err("missing recheck of an earlier prerequisite".into());
            };
            let used = self.related(self.step, "uses_identifier");
            if !self
                .related(producer, "exports_identifier")
                .iter()
                .any(|id| used.contains(id))
            {
                return Err("a required step supplied no identifier".into());
            }
        }
        self.link(step, "satisfied_by", self.step)
    }
    pub fn edited(&mut self, source: NodeID) -> Result<()> {
        self.link(self.step, "edits", source)
    }
    pub fn clarify(&mut self, reason: &str) -> Result<()> {
        let node = self.node("CodeClarification", &[("reason", reason)]);
        self.link(self.request, "needs_clarification", node)
    }
    pub fn release(
        &mut self,
        instructions: &str,
        patch: &str,
        files: &[crate::Revision],
    ) -> Result<()> {
        let examples = self.related(self.request, "demonstrates");
        let mut demonstrated = vec![];
        for &lesson in &examples {
            let uses = self.related(lesson, "applies_to");
            if uses.is_empty() {
                return Err("unused demonstration".into());
            }
            // Checking an already-satisfied example is not evidence that the
            // learner could produce it. Keep only examples that made an edit.
            if uses
                .into_iter()
                .any(|n| !self.related(n, "edits").is_empty())
            {
                demonstrated.push(lesson);
            }
        }
        let obligations = self.related(self.request, "requires");
        if obligations.is_empty() {
            return Err("no change requested".into());
        }
        let mut revisions = vec![];
        let mut public = vec![];
        for step in obligations {
            for candidate in self.related(step, "implements_repair") {
                public.extend(self.related(candidate, "measured_by"));
            }
            let completed = self.related(step, "satisfied_by");
            if completed.len() != 1 || completed != self.related(step, "rechecks") {
                return Err("unverified obligation".into());
            }
            revisions.push(completed[0]);
        }
        self.check_file_limits()?;
        self.check_option_routes()?;
        self.check_histories()?;
        self.check_projections()?;
        let patch_hash = crate::sha(patch);
        let mut attrs = vec![
            ("patch_sha256", patch_hash.as_str()),
            ("structural_checks", "satisfied"),
            ("behavioral_checks", "unmeasured"),
        ];
        // Replaying a whole plan must not sneak an already-satisfied
        // example past the individual demonstration rule above.
        let (plan_hash, count);
        // A repair is bound to an exercise of this particular source. Its
        // ticket is never a reusable set of edit instructions.
        if !patch.is_empty() && demonstrated.len() == examples.len() && !self.has("diagnoses") {
            plan_hash = crate::sha(instructions);
            count = examples.len().to_string();
            attrs.push(("plan_sha256", &plan_hash));
            attrs.push(("plan_lessons", &count));
        }
        if !public.is_empty() {
            // One measured joint revision may implement several obligations.
            public.sort_unstable_by_key(|id| id.0);
            public.dedup();
            if public.len() != 2 {
                return Err(
                    "expected a single candidate and confirmation for all obligations".into(),
                );
            }
            // Public tests guided search. Keep them separate from a
            // subsequent independent comparison on the proposal.
            attrs.push(("public_checks", "improved_twice"));
        }
        let proposal = self.node("CodeProposal", &attrs);
        for receipt in public {
            self.link(proposal, "public_observation", receipt)?;
        }
        for revision in revisions {
            self.link(proposal, "rechecked_against", revision)?;
        }
        for file in files {
            let binding = self.node(
                "CodeRevision",
                &[
                    ("path", &file.path),
                    ("before", &file.before),
                    ("after", &file.after),
                ],
            );
            self.link(proposal, "covers_revision", binding)?;
        }
        if !patch.is_empty() {
            for lesson in demonstrated {
                self.link(lesson, "demonstrated_in", proposal)?;
            }
        }
        self.link(self.request, "proposes", proposal)
    }
    pub fn export(&self) -> serde_json::Value {
        graph_to_value(&self.graph, &self.symbols)
    }
}
