use super::*;

impl Evidence {
    /// The public option and its resource checks are a single request.
    /// Both revisions are required for release, including on replay.
    pub fn file_limit(
        &mut self,
        caller: NodeID,
        writer: NodeID,
        instruction: &str,
        option: &str,
        acquire: &str,
        release: &str,
    ) -> Result<()> {
        let policy = self.node(
            "CodeFileLimit",
            &[
                ("option", option),
                ("acquire", acquire),
                ("release", release),
            ],
        );
        self.link(self.request, "limits_length", policy)?;
        let from = self.obligation(caller, instruction)?;
        let to = self.obligation(writer, instruction)?;
        self.link(policy, "receives_limit", from)?;
        self.link(policy, "enforces_limit", to)?;
        self.link(from, "forwards_limit", to)
    }

    pub fn file_use(&mut self, attrs: &[(&str, &str)]) -> Result<()> {
        let fact = self.node("CodeFileUse", attrs);
        self.link(self.step, "observed", fact)?;
        self.link(self.step, "file_use", fact)
    }

    /// Check a bijection by effect and bound, ignoring shifted line numbers.
    /// A fresh parse after editing must still account for every write in
    /// the original body and must enforce the same acquisition and reset.
    pub(super) fn check_file_limits(&mut self) -> Result<()> {
        for policy in self.related(self.request, "limits_length") {
            let (&[sender], &[receiver]) = (
                self.related(policy, "receives_limit").as_slice(),
                self.related(policy, "enforces_limit").as_slice(),
            ) else {
                return Err("incomplete file limit".into());
            };
            if self.related(sender, "forwards_limit") != [receiver] {
                return Err("unbound file limit".into());
            }
            let method = self.symbols.intern("method");
            let action = self.symbols.intern("effect");
            let bound = self.symbols.intern("bound");
            for obligation in [sender, receiver] {
                let (&[before], &[after]) = (
                    self.related(obligation, "reads").as_slice(),
                    self.related(obligation, "satisfied_by").as_slice(),
                ) else {
                    return Err("missing lifetime revision".into());
                };
                let original = self.related(before, "file_use");
                let verified = self.related(after, "file_use");
                if original.len() != verified.len() {
                    return Err("number of file uses changed".into());
                }
                for (&a, &b) in original.iter().zip(&verified) {
                    if [method, action, bound].into_iter().any(|k| {
                        self.graph.node(a).attrs.get(&k) != self.graph.node(b).attrs.get(&k)
                    }) {
                        return Err("the effect or byte bound changed".into());
                    }
                    self.link(b, "rechecks_file_use", a)?;
                }
                let mut matched = |effect: &str, role: Option<&str>| {
                    let effect = Value::Str(self.symbols.intern(effect));
                    let role = role.map(|key| self.symbols.intern(key));
                    verified.iter().any(|&id| {
                        let facts = &self.graph.node(id).attrs;
                        facts.get(&action) == Some(&effect)
                            && role.is_none_or(|k| {
                                facts.get(&method) == self.graph.node(policy).attrs.get(&k)
                            })
                    })
                };
                if obligation == sender {
                    if !matched("forward", None) {
                        return Err("missing forwarded option".into());
                    }
                } else if !matched("reset", Some("release"))
                    || !matched("truncate", Some("acquire"))
                    || !["write", "copy", "positioned write"]
                        .iter()
                        .any(|effect| matched(effect, None))
                {
                    return Err("incomplete writer coverage".into());
                }
            }
        }
        Ok(())
    }
}
