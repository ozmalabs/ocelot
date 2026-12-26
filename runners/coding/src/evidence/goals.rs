//! Work backwards from the requested block lessons. Every generated step
//! stays inside the supplied scope and goes through the normal two passes.
use super::{Evidence, NodeID, Result, Value};
use crate::{operations, source::identifier, words};
use std::collections::{BTreeMap, VecDeque};

impl Evidence {
    // A function signature needs an explicit instruction. A lesson input
    // by itself says nothing about the default or the calling convention.
    fn earlier_parameters(&mut self, source: NodeID) -> Result<BTreeMap<String, Vec<NodeID>>> {
        let mut params: BTreeMap<String, Vec<NodeID>> = BTreeMap::new();
        if self.has("requires") {
            for (step, file, line) in self.program()? {
                if file == source {
                    let tokens = words(&line)?;
                    let args = tokens.iter().map(String::as_str).collect::<Vec<_>>();
                    if let Some((function, name, _)) = operations::parameter(&args) {
                        params
                            .entry(format!("{function}.{name}"))
                            .or_default()
                            .push(step);
                    }
                }
            }
        }
        Ok(params)
    }

    pub(crate) fn achieve(
        &mut self,
        source: NodeID,
        instruction: &str,
        args: &[&str],
    ) -> Result<Vec<NodeID>> {
        let (names, owner) = match args {
            [names @ .., "in", owner] => (names, Some(identifier(owner)?)),
            _ => (args, None),
        };
        let roots = operations::conjunction(names)?;
        let goal = self.node("CodeEditGoal", &[("instruction", instruction)]);
        self.link(self.request, "seeks", goal)?;
        self.link(goal, "targets", source)?;
        let params = self.earlier_parameters(source)?;
        let inputs = self.symbols.intern("identifier_inputs");
        let example = self.symbols.intern("example");
        let mut queue: VecDeque<_> = roots.iter().map(|n| (n.to_string(), None)).collect();
        let mut planned = BTreeMap::new();
        let mut pending = Vec::new();
        while let Some((name, consumer)) = queue.pop_front() {
            let step = if let Some(&step) = planned.get(&name) {
                step
            } else {
                identifier(&name)?;
                let [lesson] = self.demonstrations(&name)[..] else {
                    return Err(format!("expected one block lesson for {name}"));
                };
                let Some(Value::Str(line)) = self.graph.node(lesson).attrs.get(&example) else {
                    return Err("missing example".into());
                };
                if !matches!(words(self.symbols.resolve(*line))?.as_slice(), [_, _, form, _] if form == "block")
                {
                    return Err(format!("Achieve needs a block lesson for {name}"));
                }
                let action = match owner {
                    Some(owner) => format!("Apply {name} in {owner}."),
                    None => format!("Adapt {name}."),
                };
                let step = self.draft(source, &action)?;
                self.link(goal, "plans", step)?;
                self.link(step, "instantiates", lesson)?;
                planned.insert(name, step);
                pending.push(step);
                if let Some(Value::Str(references)) = self.graph.node(lesson).attrs.get(&inputs) {
                    let references = self.symbols.resolve(*references).to_owned();
                    for reference in references.split(',') {
                        let (producer, _) =
                            reference.split_once('.').ok_or("invalid lesson input")?;
                        match params.get(reference).map(Vec::as_slice) {
                            Some([p]) if self.demonstrations(producer).is_empty() => {
                                self.depend(step, *p)?;
                            }
                            Some(_) => return Err(format!("ambiguous producer for {reference}")),
                            None => queue.push_back((producer.to_owned(), Some(step))),
                        }
                    }
                }
                step
            };
            match consumer {
                Some(parent) => self.depend(parent, step)?,
                None => self.link(goal, "requests_step", step)?,
            }
        }

        // Preserve the requested order when independent steps are ready.
        // No source is edited until the graph admits a complete schedule.
        let mut ordered = Vec::new();
        while !pending.is_empty() {
            let i = pending
                .iter()
                .position(|&step| {
                    self.related(step, "depends_on_step")
                        .iter()
                        .all(|p| !pending.contains(p))
                })
                .ok_or("cyclic lesson dependencies")?;
            let step = pending.remove(i);
            self.schedule(step)?;
            ordered.push(step);
        }
        Ok(ordered)
    }

    fn depend(&mut self, step: NodeID, producer: NodeID) -> Result<()> {
        if step == producer {
            return Err("cyclic lesson dependencies".into());
        }
        if !self.related(step, "depends_on_step").contains(&producer) {
            self.link(step, "depends_on_step", producer)?;
        }
        Ok(())
    }
}

impl Evidence {
    /// On the untouched plan, use the first failed recheck to postpone
    /// one carried body. A consumer or the end of this goal is a hard
    /// boundary. Explicit operations have no originating goal.
    pub(crate) fn reschedule(&mut self, failed: &mut Self) -> Result<bool> {
        let [current] = failed.related(failed.step, "binds_operands")[..] else {
            return Ok(false);
        };
        let [original] = failed.related(current, "changed_body")[..] else {
            return Ok(false);
        };
        let rechecks = failed.symbols.intern("rechecks");
        let [step] = failed.graph.in_neighbours(failed.step, Some(rechecks))[..] else {
            return Ok(false);
        };
        let plans = self.symbols.intern("plans");
        let [goal] = self.graph.in_neighbours(step, Some(plans))[..] else {
            return Ok(false);
        };
        let group = self.related(goal, "plans");
        let mut chain = self
            .program()?
            .into_iter()
            .map(|(s, _, _)| s)
            .collect::<Vec<_>>();
        let start = chain
            .iter()
            .position(|s| *s == step)
            .ok_or("missing goal step")?;
        let mut end = start;
        for (i, &other) in chain.iter().enumerate().skip(start + 1) {
            if !group.contains(&other) || self.related(other, "depends_on_step").contains(&step) {
                break;
            }
            let [read] = failed.related(other, "reads")[..] else {
                return Ok(false);
            };
            if !failed.related(read, "edits").is_empty() {
                end = i;
            }
        }
        if start == end {
            return Ok(false);
        }

        // Retain the original discrepancy and both positions without
        // retaining the contents of either version of the body.
        let sha = failed.symbols.intern("sha256");
        let digest = |id| match failed.graph.node(id).attrs.get(&sha) {
            Some(Value::Str(v)) => Ok(failed.symbols.resolve(*v)),
            _ => Err("missing operand digest"),
        };
        let repair = self.node(
            "CodeReschedule",
            &[
                ("reason", "changed carried body"),
                ("before_sha256", digest(original)?),
                ("recheck_sha256", digest(current)?),
                ("from", &(start + 1).to_string()),
                ("to", &(end + 1).to_string()),
            ],
        );
        self.link(goal, "reordered_by", repair)?;
        self.link(repair, "delays", step)?;
        self.link(repair, "after_step", chain[end])?;
        chain[start..=end].rotate_left(1);
        let next = self.symbols.intern("next_obligation");
        let edges = self.graph.edges_by_type(next).to_vec();
        self.graph.delete_edges_batch(&edges);
        self.step = self.request;
        for step in chain {
            self.schedule(step)?;
        }
        Ok(true)
    }
}
