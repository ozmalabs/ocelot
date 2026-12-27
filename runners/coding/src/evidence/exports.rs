//! Cross-file dependencies are explicit. A spelling shared by two modules
//! cannot provide the binding. The matching obligation must have exported
//! the declaration on this same pass over the exact sibling source.
use super::{Evidence, Result, Value};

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
