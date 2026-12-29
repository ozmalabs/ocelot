//! Cross-file dependencies are explicit. A spelling shared by two modules
//! cannot provide the binding. The matching obligation must have exported
//! the declaration on this same pass over the exact sibling source.
use super::{Evidence, NodeID, Result, Value};

impl Evidence {
    pub(crate) fn export_function(&mut self, name: &str, parameters: &str) -> Result<()> {
        let node = self.node(
            "CodeExportedFunction",
            &[("name", name), ("parameters", parameters)],
        );
        self.link(self.step, "defines_function", node)
    }

    pub(crate) fn use_sibling(&mut self, module: &str, name: &str) -> Result<()> {
        let pass = if self.initial_read.is_some() {
            "rechecks"
        } else {
            "reads"
        };
        let mut previous = vec![];
        let key = self.symbols.intern("path");
        let field = self.symbols.intern("name");
        let expected = Value::Str(self.symbols.intern(name));
        for (step, file, _) in self.program()? {
            let [revision] = self.related(step, pass)[..] else {
                return Err("missing the earlier module read".into());
            };
            let Some(Value::Str(path)) = self.graph.node(file).attrs.get(&key) else {
                return Err("missing module path".into());
            };
            let path = self.symbols.resolve(*path).to_owned();
            if revision == self.step {
                let (base, _) = path
                    .rsplit_once('/')
                    .ok_or("relative import needs a sibling package")?;
                let target = format!("{base}/{module}.py");
                if target == path {
                    return Err("cannot import a helper from its own module".into());
                }
                let mut found = vec![];
                for (other, prior) in previous {
                    if other == target {
                        for node in self.related(prior, "defines_function") {
                            if self.graph.node(node).attrs.get(&field) == Some(&expected) {
                                found.push(node);
                            }
                        }
                    }
                }
                let [declaration] = found[..] else {
                    return Err(format!(
                        "expected one earlier definition of {name} in {target}"
                    ));
                };
                self.link(self.step, "imports_function", declaration)?;
                return self.publish(name, "name", name);
            }
            previous.push((path, revision));
        }
        Err("current file outside the plan".into())
    }
}

impl Evidence {
    pub(crate) fn public_item(
        &mut self,
        path: &str,
        name: &str,
        kind: &str,
        scope: &str,
        variants: &[(usize, String)],
    ) -> Result<NodeID> {
        let (line, _) = variants.first().ok_or("missing public declaration")?;
        let item = self.node(
            "CodePublicItem",
            &[
                ("name", name),
                ("path", path),
                ("declaration", kind),
                ("scope", scope),
                ("line", &line.to_string()),
            ],
        );
        for (position, condition) in variants {
            let definition = self.node(
                "CodeItemVariant",
                &[("line", &position.to_string()), ("condition", condition)],
            );
            self.link(item, "defined_when", definition)?;
        }
        self.link(self.step, "declares_item", item)?;
        Ok(item)
    }

    pub(crate) fn forwarded_item(&mut self, item: NodeID, binding: NodeID) -> Result<()> {
        self.link(item, "forwarded_by", binding)
    }

    /// The provider's revision has its own obligation, read before
    /// the library on each pass. Never reuse an earlier pass's evidence.
    pub(crate) fn reexport(
        &mut self,
        provider: &str,
        module: &str,
        name: &str,
        line: usize,
        present: bool,
    ) -> Result<NodeID> {
        if self.rechecking() && !present {
            return Err(format!("the public route still omits {name}"));
        }
        let pass = if self.rechecking() {
            "rechecks"
        } else {
            "reads"
        };
        let path = self.symbols.intern("path");
        let key = self.symbols.intern("name");
        let source = Value::Str(self.symbols.intern(provider));
        let expected = Value::Str(self.symbols.intern(name));
        let mut earlier = vec![];
        for (step, file, _) in self.program()? {
            let [revision] = self.related(step, pass)[..] else {
                return Err("missing a provider observation".into());
            };
            if revision == self.step {
                let [declaration] = earlier[..] else {
                    return Err(format!("expected one public declaration for {name}"));
                };
                let binding = self.node(
                    "CodeReexport",
                    &[
                        ("name", name),
                        ("module", module),
                        ("line", &line.to_string()),
                        ("present", &present.to_string()),
                    ],
                );
                self.link(self.step, "public_binding", binding)?;
                self.link(binding, "reexports_item", declaration)?;
                return Ok(binding);
            }
            if self.graph.node(file).attrs.get(&path) == Some(&source) {
                for item in self.related(revision, "declares_item") {
                    let attrs = &self.graph.node(item).attrs;
                    if attrs.get(&key) == Some(&expected) && attrs.get(&path) == Some(&source) {
                        earlier.push(item);
                    }
                }
            }
        }
        Err("missing library observation".into())
    }
}
