//! Resolve a keyword across file boundaries. The final call graph must
//! connect every requested entry point to the same checked destination.
use super::*;
use std::collections::{BTreeMap, BTreeSet};

impl Evidence {
    pub fn option_route(
        &mut self,
        option: &str,
        starts: &[String],
        destination: &str,
        steps: &[NodeID],
    ) -> Result<()> {
        let route = self.node(
            "CodeOptionRoute",
            &[("option", option), ("destination", destination)],
        );
        self.link(self.request, "routes_option", route)?;
        for name in starts {
            let entry = self.node("CodeOptionEntry", &[("function", name)]);
            self.link(route, "starts_at", entry)?;
        }
        for &step in steps {
            self.link(route, "requires_step", step)?;
        }
        Ok(())
    }

    pub fn option_use(
        &mut self,
        option: &str,
        function: &str,
        action: &str,
        target: &str,
        site: Node<'_>,
    ) -> Result<()> {
        let fact = self.node(
            "CodeOptionUse",
            &[
                ("option", option),
                ("function", function),
                ("action", action),
                ("target", target),
                ("line", &(site.start_position().row + 1).to_string()),
            ],
        );
        self.link(self.step, "observed", fact)?;
        self.link(self.step, "option_use", fact)
    }

    fn route_value(&mut self, fact: NodeID, key: &str) -> Result<String> {
        let k = self.symbols.intern(key);
        let Some(Value::Str(value)) = self.graph.node(fact).attrs.get(&k) else {
            return Err(format!("missing route {key}"));
        };
        Ok(self.symbols.resolve(*value).to_owned())
    }

    pub(super) fn check_option_routes(&mut self) -> Result<()> {
        for route in self.related(self.request, "routes_option") {
            let option = self.route_value(route, "option")?;
            let end = self.route_value(route, "destination")?;
            let mut declarations = BTreeMap::new();
            let mut calls = BTreeMap::new();
            let mut checked = BTreeSet::new();
            for step in self.related(route, "requires_step") {
                let (&[before], &[after]) = (
                    self.related(step, "reads").as_slice(),
                    self.related(step, "satisfied_by").as_slice(),
                ) else {
                    return Err("missing option revision".into());
                };
                let original = self.related(before, "option_use");
                let revised = self.related(after, "option_use");
                if original.is_empty() || original.len() != revised.len() {
                    return Err("the number of option uses changed".into());
                }
                for (a, b) in original.into_iter().zip(revised) {
                    for key in ["option", "function", "action", "target"] {
                        if self.route_value(a, key)? != self.route_value(b, key)? {
                            return Err("a route changed after applying the patch".into());
                        }
                    }
                    if self.route_value(b, "option")? != option {
                        return Err("different routed keyword".into());
                    }
                    self.link(b, "rechecks_option_use", a)?;
                    let from = self.route_value(b, "function")?;
                    let target = self.route_value(b, "target")?;
                    match self.route_value(b, "action")?.as_str() {
                        "receive" => {
                            if declarations.insert(from, b).is_some() {
                                return Err("ambiguous keyword receiver".into());
                            }
                        }
                        "forward" => {
                            if calls.insert(from, (target, b)).is_some() {
                                return Err("ambiguous forwarded call".into());
                            }
                        }
                        "validate" | "bound" => {
                            checked.insert(from);
                        }
                        _ => return Err("unsupported option use".into()),
                    }
                }
            }
            if !checked.contains(&end) || calls.contains_key(&end) {
                return Err("the destination needs a checked terminal use".into());
            }
            let mut covered = BTreeSet::new();
            for start in self.related(route, "starts_at") {
                let mut name = self.route_value(start, "function")?;
                let mut seen = BTreeSet::new();
                let mut previous = start;
                loop {
                    if !seen.insert(name.clone()) {
                        return Err("recursive option route".into());
                    }
                    let &receiver = declarations.get(&name).ok_or("missing keyword receiver")?;
                    self.link(previous, "resolves_option_at", receiver)?;
                    if !covered.insert(name.clone()) {
                        break;
                    }
                    if name == end {
                        break;
                    }
                    let (next, site) = calls.get(&name).ok_or("missing forwarding call")?;
                    self.link(receiver, "passes_option", *site)?;
                    name = next.clone();
                    previous = *site;
                }
            }
            if covered.is_empty()
                || covered.len() != declarations.len()
                || calls
                    .keys()
                    .chain(checked.iter())
                    .any(|k| !covered.contains(k))
            {
                return Err("disconnected option use".into());
            }
        }
        Ok(())
    }
}
