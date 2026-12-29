//! Attach an extremum and its original position after a whole traversal.
//! A provisional result may be constructed on an earlier iteration.
mod infer;
pub(crate) use infer::{recurrences, Recurrence};
mod record;

use super::{file_limit::statements, python, regression::public, summary, tail};
use crate::{evidence::Evidence, source::*};
use std::collections::BTreeSet;
use tree_sitter::Node;

struct Goal<'a> {
    tie: &'a str,
    direction: &'a str,
    measured: &'a str,
    seed: &'a str,
    value: &'a str,
    index: &'a str,
    record: &'a str,
    factory: &'a str,
}

impl<'a> Goal<'a> {
    fn parse(args: &[&'a str]) -> Result<Self> {
        let &["track", tie, direction, measured, "from", seed, "as", value, "and", index, "on", class, "in", factory] =
            args
        else {
            return Err("expected Track first maximum measure from initial as value and position on Record in factory".into());
        };
        let mut reserved =
            BTreeSet::from(["replace", "dataclass", "enumerate", "int", "self", "None"]);
        for id in [measured, seed, value, index, class, factory] {
            if !reserved.insert(identifier(id)?) {
                return Err(
                    "use distinct names for the measurement, seed, outputs, record and factory"
                        .into(),
                );
            }
        }
        Ok(Self {
            tie,
            direction,
            measured,
            seed,
            value: public(value)?,
            index: public(index)?,
            record: public(class)?,
            factory,
        })
    }
    fn comparison(&self) -> Result<&'static str> {
        match (self.direction, self.tie) {
            ("maximum", "first") => Ok(">"),
            ("minimum", "first") => Ok("<"),
            ("maximum", "last") => Ok(">="),
            ("minimum", "last") => Ok("<="),
            _ => Err("select the first or last minimum or maximum".into()),
        }
    }
}

struct Plan<'a, 's> {
    s: &'a Source<'s>,
    goal: Goal<'a>,
    installed: bool,
    edits: Vec<Edit>,
}

impl Plan<'_, '_> {
    fn insert(&mut self, at: usize, text: String) -> Result<()> {
        if !self.installed {
            self.edits.push(Edit::insert(at, text));
        } else if !self.s.text[at..].starts_with(&text) {
            return Err("incomplete or different extremum calculation".into());
        }
        Ok(())
    }
}

// An assignment on every iteration and an intact enumerate index are
// essential. Reuse the computed value, even if the RHS is an expensive call.
fn traversal<'a>(
    s: &Source<'_>,
    g: &mut Evidence,
    f: Node<'a>,
    goal: &Goal<'_>,
) -> Result<(Node<'a>, Node<'a>, Node<'a>)> {
    let body = field(f, "body")?;
    let outer = g.one(
        "single numbered traversal",
        statements(body)
            .into_iter()
            .filter(|n| n.kind() == "for_statement"),
    )?;
    let right = field(outer, "right")?;
    let left = field(outer, "left")?;
    let index = left.named_child(0).ok_or("missing position")?;
    if right.kind() != "call"
        || !s.is(right, "function", "enumerate")
        || !matches!(statements(field(right,"arguments")?).as_slice(),[_,start] if s.get(*start)=="1")
        || left.kind() != "pattern_list"
        || left.named_child_count() != 2
        || index.kind() != "identifier"
        || s.get(outer).starts_with("async")
        || outer.child_by_field_name("alternative").is_some()
    {
        return Err("expected an ordinary enumerate loop starting at position 1".into());
    }
    let counter = s.get(index);
    if [goal.value, goal.index, goal.seed, goal.measured].contains(&counter)
        || nodes(f, "identifier").any(|n| n != index && s.get(n) == counter && tail::declares(n))
    {
        return Err("the position must have a single binding".into());
    }
    for kind in ["break_statement", "continue_statement"] {
        if nodes(outer, kind).any(|n| enclosing(n, "for_statement") == Some(outer)) {
            return Err("the loop can skip a measurement".into());
        }
    }
    let measure = g.one(
        "measurement on every iteration",
        statements(field(outer, "body")?)
            .into_iter()
            .filter(|&n| tail::assignment(n).is_some_and(|(id, _)| s.get(id) == goal.measured)),
    )?;
    let (id, _) = tail::assignment(measure).ok_or("missing measurement")?;
    if nodes(f, "identifier").any(|n| n != id && s.get(n) == goal.measured && tail::declares(n)) {
        return Err("the measurement must have one definition".into());
    }
    let seed = g.one(
        "initial value before traversal",
        statements(body).into_iter().filter(|&stmt| {
            stmt.end_byte() < outer.start_byte()
                && tail::assignment(stmt).is_some_and(|(id, _)| s.get(id) == goal.seed)
        }),
    )?;
    let (id, _) = tail::assignment(seed).ok_or("missing initial value")?;
    if nodes(f, "identifier").any(|n| {
        n != id && n.start_byte() < outer.start_byte() && s.get(n) == goal.seed && tail::declares(n)
    }) {
        return Err("the initial measurement has another binding".into());
    }
    for n in [seed, outer, measure] {
        s.check_reachable(n)?;
    }
    Ok((outer, index, measure))
}

pub(super) fn add(s: &Source<'_>, g: &mut Evidence, args: &[&str]) -> Result<Vec<Edit>> {
    let goal = Goal::parse(args)?;
    let f = python::function(s, g, goal.factory)?;
    if f.parent() != Some(s.root())
        || !s.get(f).starts_with("def ")
        || nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "identifier")
            .any(|n| matches!(s.get(n), "int" | "enumerate") && tail::declares(n))
    {
        return Err("expected an ordinary factory with unshadowed enumeration and integers".into());
    }
    tail::supported(s, f)?;
    let (class, _) = summary::frozen(s, g, goal.record)?;
    let (outer, counter, measure) = traversal(s, g, f, &goal)?;
    let installed =
        nodes(class, "identifier").any(|n| [goal.value, goal.index].contains(&s.get(n)));
    let mut plan = Plan {
        s,
        goal,
        installed,
        edits: vec![],
    };
    record::attach(&mut plan, g, class, f, outer)?;
    let Goal {
        measured,
        seed,
        value,
        index,
        ..
    } = plan.goal;
    for (name, count) in [(value, 5), (index, 4)] {
        if nodes(f, "identifier").filter(|&n| s.get(n) == name).count()
            != if installed { count } else { 0 }
        {
            return Err(format!("{name} is already in use or only partly installed"));
        }
    }
    let indent = s.indent(outer)?;
    let inner = s.indent(measure)?;
    if indent != "    " || inner != "        " {
        return Err("expected four-space traversal indentation".into());
    }
    let comparison = plan.goal.comparison()?;
    let start = format!("{indent}{value} = {seed}\n{indent}{index} = 0\n");
    let at = outer.start_byte() - indent.len();
    if installed {
        if !s.text[..at].ends_with(&start) {
            return Err("missing extremum initialization".into());
        }
    } else {
        plan.insert(at, start)?;
    }
    let update=format!("{inner}if {measured} {comparison} {value}:\n{inner}    {value} = {measured}\n{inner}    {index} = {}\n",s.get(counter));
    plan.insert(s.line(measure)?.end, update)?;
    g.observe(
        "CodeExtremum",
        &[
            ("record", plan.goal.record),
            ("factory", plan.goal.factory),
            ("measure", measured),
            ("seed", seed),
            ("counter", s.get(counter)),
            ("value", value),
            ("position", index),
            ("comparison", comparison),
            ("line", &(measure.start_position().row + 1).to_string()),
        ],
    )?;
    Ok(plan.edits)
}
