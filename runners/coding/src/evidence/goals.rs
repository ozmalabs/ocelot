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
