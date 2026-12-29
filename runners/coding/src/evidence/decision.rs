//! Compile ordered observations into a decision program. The linked
//! priorities and the explicit default determine the emitted branches.
use super::*;
use std::collections::BTreeSet;

pub(crate) struct Rule {
    pub kind: &'static str,
    pub test: String,
    pub label: String,
}
pub(crate) struct Branch {
    pub state: String,
    pub prepare: Vec<String>,
    pub rules: Vec<Rule>,
    pub fallback: String,
}

impl Evidence {
    fn decision_value(&mut self, node: NodeID, key: &str) -> Result<String> {
        let attr = self.symbols.intern(key);
        let Some(Value::Str(value)) = self.graph.node(node).attrs.get(&attr) else {
            return Err(format!("missing decision operand {key}"));
        };
        Ok(self.symbols.resolve(*value).to_owned())
    }

    fn chain(&mut self, start: NodeID, relation: &str, count: usize) -> Result<Vec<NodeID>> {
        let mut at = start;
        let mut steps = Vec::new();
        loop {
            match self.related(at, relation).as_slice() {
                [] if steps.len() == count => return Ok(steps),
                [next] if steps.len() < count && !steps.contains(next) => {
                    at = *next;
                    steps.push(*next);
                }
                _ => return Err(format!("ambiguous or partial {relation} order")),
            }
        }
    }

    pub(crate) fn decision_table(
        &mut self,
        reader: &str,
        key: &str,
        fallback: &str,
        cases: Vec<Branch>,
    ) -> Result<Vec<String>> {
        let table = self.node(
            "CodeDecisionTable",
            &[("reader", reader), ("field", key), ("otherwise", fallback)],
        );
        self.link(self.step, "observed", table)?;
        self.link(self.step, "decides_by", table)?;
        let mut preceding = table;
        let mut unique = BTreeSet::new();
        for case in cases {
            if !unique.insert(case.state.clone()) {
                return Err("repeated decision state".into());
            }
            let branch = self.node(
                "CodeDecisionCase",
                &[("state", &case.state), ("fallback", &case.fallback)],
            );
            self.link(table, "handles_state", branch)?;
            self.link(preceding, "next_case", branch)?;
            preceding = branch;
            let mut previous = branch;
            for expression in case.prepare {
                let setup = self.node("CodeDecisionRead", &[("statement", &expression)]);
                self.link(branch, "reads_first", setup)?;
                self.link(previous, "next_read", setup)?;
                previous = setup;
            }
            previous = branch;
            let mut tests = BTreeSet::new();
            for rule in case.rules {
                if !tests.insert(rule.test.clone()) {
                    return Err("unreachable repeated condition".into());
                }
                let choice = self.node(
                    "CodeDecisionRule",
                    &[
                        ("rule", rule.kind),
                        ("condition", &rule.test),
                        ("label", &rule.label),
                    ],
                );
                self.link(branch, "considers_case", choice)?;
                self.link(previous, "next_condition", choice)?;
                previous = choice;
            }
        }
        let mut body = vec![format!(
            "choice = '{}'",
            self.decision_value(table, "otherwise")?
        )];
        let count = self.related(table, "handles_state").len();
        for (i, branch) in self
            .chain(table, "next_case", count)?
            .into_iter()
            .enumerate()
        {
            let state = self.decision_value(branch, "state")?;
            let prefix = if i == 0 { "if" } else { "elif" };
            body.push(format!("{prefix} report['{key}'] == '{state}':"));
            let reads = self.related(branch, "reads_first").len();
            for setup in self.chain(branch, "next_read", reads)? {
                body.push(format!("    {}", self.decision_value(setup, "statement")?));
            }
            let tests = self.related(branch, "considers_case").len();
            for (j, rule) in self
                .chain(branch, "next_condition", tests)?
                .into_iter()
                .enumerate()
            {
                let test = self.decision_value(rule, "condition")?;
                let label = self.decision_value(rule, "label")?;
                let if_kind = if j == 0 { "if" } else { "elif" };
                body.extend([
                    format!("    {if_kind} {test}:"),
                    format!("        choice = '{label}'"),
                ]);
            }
            let indent = if tests > 0 {
                body.push("    else:".into());
                "        "
            } else {
                "    "
            };
            body.push(format!(
                "{indent}choice = '{}'",
                self.decision_value(branch, "fallback")?
            ));
        }
        Ok(body)
    }
}
