//! Bind both consumers to the same input convention and rank policy.
use super::*;
use crate::operations::schedule::{Interface, Policy, Rules};

impl Evidence {
    pub(crate) fn order_selection(
        &mut self,
        input: &Interface,
        rules: &Rules,
        policy: &Policy,
        stages: Vec<Stage<'_>>,
    ) -> Result<Vec<String>> {
        let source = self.node(
            "CodeSchedulingPolicy",
            &[
                ("owner", &input.owner),
                ("ready", &input.ready),
                ("rank", &input.rank),
                ("inputs", &input.inputs()),
                ("capacity", &rules.capacity.to_string()),
                ("width", &rules.width.to_string()),
                ("ordering", &policy.order()),
                ("eligibility", &policy.eligibility()),
                ("handling", &policy.handling()),
                ("date_field", policy.date.as_deref().unwrap_or("")),
                ("capacity_line", &rules.capacity_line.to_string()),
                ("width_line", &rules.width_line.to_string()),
            ],
        );
        self.link(self.step, "observed", source)?;
        self.link(self.step, "orders_selection", source)?;
        self.ordered_steps(
            source,
            "CodeSchedulingStep",
            stages,
            &[
                ("validate inputs", "match revisions"),
                ("match revisions", "verify prerequisites"),
                ("verify prerequisites", "check cycles"),
                ("check cycles", "eligible keys"),
                ("eligible keys", "lexical selection"),
                ("eligible keys", "all eligible rows"),
                ("all eligible rows", "order rows"),
                ("order rows", "one per key"),
                ("one per key", "apply limit"),
            ],
        )
    }
}
