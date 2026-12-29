//! Release a reviewed selection only through its dependency order. The
//! selection must stay independent of the contents of a partial review.
use super::*;
use std::collections::BTreeMap;

pub(crate) struct Assembly<'a> {
    pub gate: &'a str,
    pub field: &'a str,
    pub state: &'a str,
    pub selector: &'a str,
    pub planner: &'a str,
    pub preview: &'a str,
    pub validator: &'a str,
    pub pins: &'a str,
    pub collection: &'a str,
    pub key: &'a str,
    pub value: &'a str,
    pub output: &'a str,
    pub method: &'a str,
}

pub(crate) struct Stage<'a>(pub &'a str, pub &'a [&'a str], pub String);

impl Evidence {
    pub(crate) fn assemble(
        &mut self,
        a: Assembly<'_>,
        stages: Vec<Stage<'_>>,
    ) -> Result<Vec<String>> {
        let source = self.node(
            "CodeReviewedSelection",
            &[
                ("gate", a.gate),
                ("field", a.field),
                ("state", a.state),
                ("selector", a.selector),
                ("planner", a.planner),
                ("preview", a.preview),
                ("validator", a.validator),
                ("pins", a.pins),
                ("collection", a.collection),
                ("key", a.key),
                ("value", a.value),
                ("output", a.output),
                ("method", a.method),
            ],
        );
        self.link(self.step, "observed", source)?;
        self.link(self.step, "assembles", source)?;
        self.ordered_steps(
            source,
            "CodePreparationStep",
            stages,
            &[
                ("select", "scope"),
                ("scope", "plan"),
                ("plan", "agree"),
                ("preview", "agree"),
                ("agree", "recheck"),
                ("recheck", "return"),
            ],
        )
    }

    /// Use the graph order both when proposing and checking a program.
    /// A missing obligation, ambiguous next step or cycle blocks release.
    pub(super) fn ordered_steps(
        &mut self,
        source: NodeID,
        kind: &str,
        stages: Vec<Stage<'_>>,
        required: &[(&str, &str)],
    ) -> Result<Vec<String>> {
        let mut all = BTreeMap::new();
        for Stage(name, _, text) in &stages {
            let stage = self.node(kind, &[("name", name), ("source", text)]);
            self.link(source, "includes_step", stage)?;
            if all.insert(*name, stage).is_some() {
                return Err("duplicate preparation step".into());
            }
        }
        for Stage(name, needs, _) in stages {
            for before in needs {
                let dep = all.get(before).ok_or("missing preparation dependency")?;
                self.link(all[name], "requires_step", *dep)?;
            }
        }
        let mut done = vec![];
        let mut body = vec![];
        let code = self.symbols.intern("source");
        let schedule = self.related(source, "includes_step");
        while done.len() < schedule.len() {
            let ready = schedule
                .iter()
                .copied()
                .filter(|node| {
                    !done.contains(node)
                        && self
                            .related(*node, "requires_step")
                            .iter()
                            .all(|dep| done.contains(dep))
                })
                .collect::<Vec<_>>();
            let [step] = ready[..] else {
                return Err("ambiguous or cyclic preparation order".into());
            };
            let Some(Value::Str(value)) = self.graph.node(step).attrs.get(&code) else {
                return Err("missing preparation source".into());
            };
            body.extend(self.symbols.resolve(*value).lines().map(str::to_owned));
            self.link(done.last().copied().unwrap_or(source), "next_step", step)?;
            done.push(step);
        }
        for &(earlier, later) in required {
            let at = |name: &str| {
                all.get(name)
                    .and_then(|n| done.iter().position(|item| item == n))
                    .ok_or("missing required review")
            };
            if at(earlier)? >= at(later)? {
                return Err("invalid selection or review order".into());
            }
        }
        Ok(body)
    }
}
