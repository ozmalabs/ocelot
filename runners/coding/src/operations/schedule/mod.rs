//! Synthesize two read-only selectors over the same validated dependency
//! graph. Limit the sorted frontier for one API. The row API has to
//! consider every eligible project before applying the same limit.
mod context;
mod policy;
mod render;
pub(crate) use policy::Policy;

use super::{regression::public, tail};
use crate::{
    evidence::{Evidence, Stage},
    sha,
    source::*,
};
use std::collections::BTreeSet;
use tree_sitter::Node;

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct Interface {
    pub ready: String,
    pub rank: String,
    pub owner: String,
    pub heads: String,
    pub requirements: String,
    pub verified: String,
    pub slots: String,
    pub rows: String,
}

impl Interface {
    pub fn instruction(&self, policy: &Policy) -> String {
        format!(
            "Schedule {} and {} before {} on {} {} {} {} {} using `{}`",
            self.ready,
            self.rank,
            self.owner,
            self.heads,
            self.requirements,
            self.verified,
            self.slots,
            self.rows,
            policy.text()
        )
    }

    pub fn inputs(&self) -> String {
        [
            &self.heads,
            &self.requirements,
            &self.verified,
            &self.slots,
            &self.rows,
        ]
        .map(String::as_str)
        .join(" ")
    }

    fn helper(&self) -> String {
        format!("_eligible_{}", self.ready)
    }

    fn check(&self) -> Result<()> {
        let names = [
            &self.ready,
            &self.rank,
            &self.owner,
            &self.heads,
            &self.requirements,
            &self.verified,
            &self.slots,
            &self.rows,
        ];
        if names.iter().collect::<BTreeSet<_>>().len() != names.len() {
            return Err("use distinct function, parameter and anchor names".into());
        }
        for name in names {
            public(name)?;
            if context::reserved(name) {
                return Err(format!("conflicting scheduling name {name}"));
            }
        }
        Ok(())
    }

    pub fn rules(&self, s: &Source<'_>) -> Result<Rules> {
        self.check()?;
        context::bind(s, self)
    }
}

pub(crate) struct Rules {
    pub capacity: usize,
    pub width: usize,
    pub position: usize,
    pub capacity_line: usize,
    pub width_line: usize,
}

fn parse(args: &[&str]) -> Result<(Interface, Policy)> {
    let ["schedule", ready, "and", rank, "before", owner, "on", heads, requirements, verified, slots, rows, "using", policy] =
        args
    else {
        return Err(
            "specify the two selectors, class anchor, five inputs and a quoted ranking policy"
                .into(),
        );
    };
    let interface = Interface {
        ready: (*ready).into(),
        rank: (*rank).into(),
        owner: (*owner).into(),
        heads: (*heads).into(),
        requirements: (*requirements).into(),
        verified: (*verified).into(),
        slots: (*slots).into(),
        rows: (*rows).into(),
    };
    Ok((interface, Policy::parse(policy)?))
}

pub(super) fn add(s: &Source<'_>, g: &mut Evidence, args: &[&str]) -> Result<Vec<Edit>> {
    let (inputs, policy) = parse(args)?;
    let before = tail::top_level(s, g, &inputs.owner)?;
    let rules = inputs.rules(s)?;
    let sections = render::steps(&inputs, &rules, &policy);
    let code = g.order_selection(&inputs, &rules, &policy, sections)?;
    let newline = if s.text.contains("\r\n") {
        "\r\n"
    } else {
        "\n"
    };
    let insertion = (code.join("\n") + "\n\n\n").replace('\n', newline);
    let start = before.start_byte();
    let names = [inputs.helper(), inputs.ready.clone(), inputs.rank.clone()];
    let present = s.text[..start].strip_suffix(&insertion);
    let span = present.map(|prefix| prefix.len()..start);
    let mut existing = BTreeSet::new();
    for n in nodes(s.root(), "identifier").filter(|n| names.iter().any(|name| name == s.get(*n))) {
        if !span.as_ref().is_some_and(|r| r.contains(&n.start_byte())) {
            return Err(format!(
                "partial, referenced or conflicting selector {}",
                s.get(n)
            ));
        }
        if n.parent().is_some_and(|p| {
            p.kind() == "function_definition"
                && p.parent() == Some(s.root())
                && p.child_by_field_name("name") == Some(n)
        }) {
            existing.insert(s.get(n));
        }
    }
    g.operands(&sha(&insertion), None)?;
    if present.is_some() {
        if existing.len() != 3 {
            return Err("expected exactly three scheduler declarations".into());
        }
        return Ok(vec![]);
    }
    Ok(vec![Edit::insert(start, insertion)])
}
