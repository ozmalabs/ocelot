//! Keep the pre-existing text recoverable. Recognition uses the same
//! syntax anchors as generation. A mixture of old and new sites fails.
use super::*;
use crate::sha;
use tree_sitter::Node;

pub(super) struct Placements<'s, 'g> {
    pub src: &'s Source<'s>,
    pub graph: &'g mut Evidence,
    pending: Vec<Edit>,
    present: Vec<Edit>,
}

impl<'s, 'g> Placements<'s, 'g> {
    pub fn new(src: &'s Source<'s>, graph: &'g mut Evidence) -> Self {
        Self {
            src,
            graph,
            pending: vec![],
            present: vec![],
        }
    }

    pub fn record(&mut self, site: Node<'_>, effect: &str, bound: &str) -> Result<()> {
        let method = enclosing(site, "function_definition")
            .and_then(|m| m.child_by_field_name("name"))
            .map(|name| self.src.get(name))
            .unwrap_or_default();
        self.graph.file_use(&[
            ("method", method),
            ("effect", effect),
            ("bound", bound),
            ("line", &(site.start_position().row + 1).to_string()),
        ])
    }

    pub fn preceding(&mut self, pos: usize, fragment: String) {
        if let Some(before) = self.src.text[..pos].strip_suffix(&fragment) {
            self.present.push(Edit {
                range: before.len()..pos,
                value: String::new(),
            });
        } else {
            self.pending.push(Edit::insert(pos, fragment));
        }
    }

    fn lines(&self, site: Node<'_>, code: &str) -> Result<(usize, String)> {
        self.src.check_reachable(site)?;
        let base = self.src.indent(site)?;
        if !base.bytes().all(|b| b == b' ') {
            return Err("use space indents in the workspace and writer".into());
        }
        let mut block = String::new();
        for line in code.split('\n') {
            if !line.is_empty() {
                block.push_str(base);
                block.push_str(line);
            }
            block.push('\n');
        }
        Ok((site.start_byte() - base.len(), block))
    }

    pub fn before(&mut self, site: Node<'_>, code: &str) -> Result<()> {
        let (pos, block) = self.lines(site, code)?;
        self.preceding(pos, block);
        Ok(())
    }

    /// Place the check before the first effect and preserve __doc__.
    pub fn entry(&mut self, method: Node<'_>, code: &str) -> Result<()> {
        let mut statements = children(field(method, "body")?)
            .into_iter()
            .filter(|n| !n.is_extra())
            .peekable();
        if statements.peek().is_some_and(|n| {
            n.kind() == "expression_statement"
                && n.named_child(0).is_some_and(|v| v.kind() == "string")
        }) {
            statements.next();
        }
        let anchor = statements
            .find(|s| !matches!(s.kind(), "import_statement" | "import_from_statement"))
            .ok_or("expected a method body")?;
        let (pos, block) = self.lines(anchor, code)?;
        if self.src.text[pos..].starts_with(&block) {
            self.present.push(Edit {
                range: pos..pos + block.len(),
                value: String::new(),
            });
        } else {
            self.pending.push(Edit::insert(pos, block));
        }
        Ok(())
    }

    pub fn finish(self, limit: &Limit) -> Result<Vec<Edit>> {
        if !self.pending.is_empty() && !self.present.is_empty() {
            return Err("file limit is only partly installed or has changed".into());
        }
        let original = self.src.rewrite(self.present)?;
        let prior = Source::snapshot("original.py", &original)?;
        let names = [limit.parameter.as_str(), &limit.state, &limit.guard];
        if nodes(prior.root(), "identifier").any(|id| names.contains(&prior.get(id))) {
            return Err(
                "file limit conflicts with an existing name or different implementation".into(),
            );
        }
        if nodes(prior.root(), "wildcard_import").next().is_some()
            || nodes(prior.root(), "identifier").any(|id| {
                matches!(
                    prior.get(id),
                    "ValueError" | "type" | "int" | "max" | "memoryview" | "BaseException"
                ) && (tail::declares(id)
                    || id.parent().is_some_and(|n| {
                        matches!(
                            n.kind(),
                            "global_statement" | "nonlocal_statement" | "delete_statement"
                        )
                    }))
            })
        {
            return Err("a required built-in could be shadowed".into());
        }
        self.graph.operands(&sha(&original), None)?;
        Ok(self.pending)
    }
}
