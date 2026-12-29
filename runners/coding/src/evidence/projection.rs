//! Projection dependencies must agree on the route and the row contract.
//! Constructor and authority are witnesses. A partial installation cannot
//! count as an already satisfied request.
use super::*;

pub(crate) const PROJECTION_ROLES: [&str; 5] = [
    "inherits_from",
    "checks_binding",
    "supplies_rows",
    "checks_audience",
    "projects_rows",
];

impl Evidence {
    pub(crate) fn projection(
        &mut self,
        sources: [NodeID; 5],
        instruction: &str,
        attrs: &[(&str, &str)],
    ) -> Result<()> {
        let contract = self.node("CodeRowProjection", attrs);
        self.link(self.request, "offers_rows", contract)?;
        for (source, role) in sources.into_iter().zip(PROJECTION_ROLES) {
            let step = self.obligation(source, instruction)?;
            self.link(contract, role, step)?;
        }
        Ok(())
    }

    pub(crate) fn projection_site(&mut self, digest: &str, line: usize) -> Result<()> {
        let site = self.node(
            "CodeProjectionSite",
            &[("sha256", digest), ("line", &line.to_string())],
        );
        self.link(self.step, "uses_projection", site)
    }

    pub(super) fn check_projections(&mut self) -> Result<()> {
        let digest = self.symbols.intern("sha256");
        for request in self.related(self.request, "offers_rows") {
            let mut effects = vec![];
            let mut first = None;
            for role in PROJECTION_ROLES {
                let [step] = self.related(request, role)[..] else {
                    return Err("missing projection role".into());
                };
                let [initial] = self.related(step, "reads")[..] else {
                    return Err("missing projection source".into());
                };
                let [verified] = self.related(step, "satisfied_by")[..] else {
                    return Err("unverified projection".into());
                };
                for revision in [initial, verified] {
                    let [fact] = self.related(revision, "uses_projection")[..] else {
                        return Err("unbound projection site".into());
                    };
                    if self.graph.node(fact).attrs.get(&digest)
                        != self.graph.node(request).attrs.get(&digest)
                    {
                        return Err("disagreement on the projection route".into());
                    }
                    if let Some(source) = first {
                        self.link(fact, "agrees_with", source)?;
                    } else {
                        first = Some(fact);
                    }
                }
                effects.push(!self.related(initial, "edits").is_empty());
            }
            if !matches!(
                effects.as_slice(),
                [false, false, false, false, false] | [false, false, true, true, true]
            ) {
                return Err(
                    "projection changes require all three sites and unchanged witnesses".into(),
                );
            }
        }
        Ok(())
    }
}
