use super::*;

const ROLES: [&str; 3] = ["exemplifies", "records_changes", "stores_visits"];

impl Evidence {
    /// One read-only example binds the public record layout and the endpoints
    /// of the state change. The writer and the store must agree on both.
    pub fn history(
        &mut self,
        sources: [NodeID; 3],
        instruction: &str,
        attrs: &[(&str, &str)],
    ) -> Result<bool> {
        let state = self.symbols.intern("state");
        let absent = Value::Str(self.symbols.intern(crate::ABSENT));
        let creating = self.graph.node(sources[2]).attrs.get(&state) == Some(&absent);
        let history = self.node("CodeChangeHistory", attrs);
        self.link(self.request, "tracks_changes", history)?;
        for (source, relation) in sources.into_iter().zip(ROLES) {
            let step = self.obligation(source, instruction)?;
            self.link(history, relation, step)?;
        }
        Ok(creating)
    }

    pub fn history_contract(&mut self, digest: &str) -> Result<()> {
        let contract = self.node("HistoryContract", &[("sha256", digest)]);
        self.link(self.step, "implements_history", contract)
    }

    pub(super) fn check_histories(&mut self) -> Result<()> {
        let key = self.symbols.intern("sha256");
        for history in self.related(self.request, "tracks_changes") {
            let mut example = None;
            let mut changed = Vec::new();
            for role in ROLES {
                let [step] = self.related(history, role)[..] else {
                    return Err("incomplete change history".into());
                };
                let [read] = self.related(step, "reads")[..] else {
                    return Err("missing initial history source".into());
                };
                let [verified] = self.related(step, "satisfied_by")[..] else {
                    return Err("missing verified history source".into());
                };
                for revision in [read, verified] {
                    let [binding] = self.related(revision, "implements_history")[..] else {
                        return Err("missing history contract".into());
                    };
                    if let Some(first) = example {
                        if self.graph.node(binding).attrs.get(&key)
                            != self.graph.node(first).attrs.get(&key)
                        {
                            return Err("conflicting history contracts".into());
                        }
                        self.link(binding, "agrees_with", first)?;
                    } else {
                        example = Some(binding);
                    }
                }
                changed.push(!self.related(read, "edits").is_empty());
            }
            if !matches!(
                changed.as_slice(),
                [false, false, false] | [false, true, true]
            ) {
                return Err(
                    "history must be installed on both sides and leave examples untouched".into(),
                );
            }
        }
        Ok(())
    }
}
