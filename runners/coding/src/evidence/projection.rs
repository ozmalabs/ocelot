//! Projection dependencies must agree on the route and the row contract.
//! Constructor and authority are witnesses. A partial installation cannot
//! count as an already satisfied request.
use super::*;

const PROJECTION_ROLES: [&str; 7] = [
    "inherits_from",
    "checks_binding",
    "supplies_rows",
    "checks_audience",
    "projects_rows",
    "browser_consumer",
    "native_consumer",
];

impl Evidence {
    pub(crate) fn agree_limits(
        &mut self,
        script: &str,
        left: (usize, usize, usize),
        native: &str,
        right: (usize, usize, usize),
    ) -> Result<(usize, usize)> {
        let policy = self.node("CodeConsumerLimits", &[]);
        self.link(self.request, "compares_limits", policy)?;
        for (member, (count, width, line), role) in [
            (script, left, "browser_limits"),
            (native, right, "native_limits"),
        ] {
            let rule = self.node(
                "CodeRowBounds",
                &[
                    ("function", member),
                    ("count", &count.to_string()),
                    ("width", &width.to_string()),
                    ("line", &line.to_string()),
                    ("unique_labels", "true"),
                    ("unique_values", "true"),
                ],
            );
            self.link(policy, role, rule)?;
        }
        if left.0 != right.0 || left.1 != right.1 {
            return Err(format!(
                "consumer limits disagree between {script} and {native}"
            ));
        }
        if !(1..=64).contains(&left.0) || !(1..=256).contains(&left.1) {
            return Err("consumer policy exceeds projection bounds".into());
        }
        Ok((left.0, left.1))
    }

    pub(crate) fn projection(
        &mut self,
        sources: &[NodeID],
        instruction: &str,
        attrs: &[(&str, &str)],
    ) -> Result<()> {
        let contract = self.node("CodeRowProjection", attrs);
        self.link(self.request, "offers_rows", contract)?;
        if let [limits] = self.related(self.request, "compares_limits")[..] {
            self.link(contract, "adopts_limits", limits)?;
        }
        for (&source, role) in sources.iter().zip(PROJECTION_ROLES) {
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
            let n = match self.related(request, "adopts_limits").as_slice() {
                [] => 5,
                [policy] => {
                    for role in ["browser_limits", "native_limits"] {
                        let [fact] = self.related(*policy, role)[..] else {
                            return Err("missing consumer".into());
                        };
                        for key in ["count", "width"] {
                            let attr = self.symbols.intern(key);
                            if self.graph.node(request).attrs.get(&attr)
                                != self.graph.node(fact).attrs.get(&attr)
                            {
                                return Err("projection and client limits disagree".into());
                            }
                        }
                    }
                    7
                }
                _ => return Err("conflicting consumer policies".into()),
            };
            for role in PROJECTION_ROLES.into_iter().take(n) {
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
                &effects[..5],
                [false, false, false, false, false] | [false, false, true, true, true]
            ) || effects[5..].iter().any(|&edited| edited)
            {
                return Err(
                    "projection changes require all three sites and unchanged witnesses".into(),
                );
            }
        }
        Ok(())
    }
}
