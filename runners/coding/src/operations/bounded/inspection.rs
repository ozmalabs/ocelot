//! Preserve the original inspection on the unbounded route. A bounded
//! inspection may consume less than its ceiling. Subtract the measured
//! cost, leaving the rest of the caller's allowance for subsequent reads.
use super::{reader::Model, Spec};
use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

pub(super) struct Inspection<'a> {
    site: Node<'a>,
    replacement: String,
    pub local: &'a str,
}

fn requirement<'a>(s: &'a Source<'_>, stmt: Node<'a>, check: &str, label: &str) -> Result<&'a str> {
    let call = stmt
        .named_child(0)
        .filter(|n| n.kind() == "call" && s.is(*n, "function", check))
        .ok_or("expected a local source requirement before inspection")?;
    let args = children(field(call, "arguments")?);
    let [condition, message] = args.as_slice() else {
        return Err("expected a source condition and message".into());
    };
    if stmt.kind() != "expression_statement"
        || ![format!("'{label}'"), format!("\"{label}\"")].contains(&s.get(*message).to_owned())
        || nodes(*condition, "identifier").any(|n| {
            s.get(n) != "self"
                && !n.parent().is_some_and(|p| {
                    p.kind() == "attribute" && p.child_by_field_name("attribute") == Some(n)
                })
        })
        || ["call", "lambda", "named_expression", "await", "yield"]
            .iter()
            .any(|kind| nodes(*condition, kind).next().is_some())
    {
        return Err("the local requirement must depend only on instance fields".into());
    }
    Ok(s.get(stmt))
}

pub(super) fn bind<'a>(
    s: &'a Source<'a>,
    g: &mut Evidence,
    worker: Node<'a>,
    spec: &Spec,
    model: &Model<'_>,
    done: bool,
) -> Result<Inspection<'a>> {
    let inspect = &spec.inspection;
    let (name, flag, edges) = (&inspect.function, &inspect.flag, &spec.edges);
    let mut calls = nodes(worker, "call").filter(|n| s.is(*n, "function", name));
    let original = calls.next().ok_or("missing inspection call")?;
    if calls.count() != usize::from(done)
        || enclosing(original, "function_definition") != Some(worker)
    {
        return Err("expected a single inspection site".into());
    }
    let assignment = original
        .parent()
        .filter(|n| n.kind() == "assignment" && n.child_by_field_name("right") == Some(original))
        .ok_or("expected to unpack inspection results")?;
    let statement = super::super::methods::statement(assignment)?;
    let site = if done {
        statement
            .parent()
            .and_then(|n| n.parent())
            .filter(|n| n.kind() == "if_statement")
            .ok_or("missing inspection budget branch")?
    } else {
        statement
    };
    let block = site.parent().ok_or("missing inspection block")?;
    let parent = block
        .parent()
        .filter(|n| {
            n.kind() == "if_statement" && n.child_by_field_name("consequence") == Some(block)
        })
        .ok_or("expected a conditional source inspection")?;
    if parent.parent() != Some(field(worker, "body")?)
        || s.indent(site)? != "            "
        || nodes(statement, "comment").next().is_some()
        || s.get(statement).contains('\n')
    {
        return Err("expected one direct inspection assignment without a comment".into());
    }
    let local = requirement(
        s,
        site.prev_named_sibling()
            .ok_or("missing local source requirement")?,
        model.check,
        &spec.local,
    )?;
    let lhs = field(assignment, "left")?;
    let names = children(lhs);
    let args = children(field(original, "arguments")?);
    if lhs.kind() != "pattern_list"
        || !names.iter().all(|n| n.kind() == "identifier")
        || !args
            .iter()
            .all(|n| matches!(n.kind(), "attribute" | "identifier" | "integer"))
        || !names
            .get(inspect.cost - 1)
            .is_some_and(|n| s.get(*n) == "_")
        || !args
            .get(inspect.limit - 1)
            .is_some_and(|n| n.kind() == "integer")
    {
        return Err(
            "choose a discarded result and a literal inspection ceiling by position".into(),
        );
    }
    let mut outputs = names.iter().map(|&n| s.get(n)).collect::<Vec<_>>();
    outputs[inspect.cost - 1] = "inspection_cost";
    let mut inputs = args
        .iter()
        .map(|&n| s.get(n).to_owned())
        .collect::<Vec<_>>();
    let ceiling = inputs[inspect.limit - 1].clone();
    inputs[inspect.limit - 1] = format!("min({ceiling}, {edges})");
    inputs.push(format!("{flag}=True"));
    let replacement = format!(
        "if {edges} is None:\n{inside}{original}\n{indent}else:\n\
         {inside}{outputs} = {name}(\n{inside}    {inputs})\n\
         {inside}{edges} -= inspection_cost",
        inside = " ".repeat(16),
        indent = " ".repeat(12),
        original = s.get(statement),
        outputs = outputs.join(", "),
        inputs = inputs.join(", ")
    );
    if done && s.get(site) != replacement {
        return Err("inspection cost or ceiling changed".into());
    }
    s.check_reachable(statement)?;
    g.observe(
        "CodeInspectionCost",
        &[
            ("call", name),
            ("ceiling", &ceiling),
            ("flag", flag),
            ("budget", edges),
            ("limit_position", &inspect.limit.to_string()),
            ("cost_position", &inspect.cost.to_string()),
        ],
    )?;
    Ok(Inspection {
        site,
        replacement,
        local,
    })
}

impl Inspection<'_> {
    pub fn worker_body(
        &self,
        s: &Source<'_>,
        worker: Node<'_>,
        start: usize,
        spec: &Spec,
        done: bool,
    ) -> Result<String> {
        let caller = format!("self.{}", spec.tail);
        let mut calls = nodes(worker, "attribute").filter(|n| s.get(*n) == caller);
        let call = calls
            .next()
            .and_then(|n| n.parent())
            .filter(|n| n.kind() == "call" && s.is(*n, "function", &caller))
            .ok_or("expected a direct tail call")?;
        let end = call.parent().ok_or("missing tail return")?;
        if calls.next().is_some()
            || end.kind() != "return_statement"
            || end.parent() != Some(field(worker, "body")?)
            || call.end_byte() != worker.end_byte()
            || self.site.end_byte() >= call.start_byte()
            || self.site.start_byte() < start
        {
            return Err("the shared worker must end with one return of the tail call".into());
        }
        s.check_reachable(end)?;
        let args = children(field(call, "arguments")?);
        let added = if done { 2 } else { 0 };
        if args.len() <= added
            || args[..args.len() - added]
                .iter()
                .any(|n| n.kind() != "identifier")
        {
            return Err("expected simple positional arguments to the tail method".into());
        }
        let base = args[..args.len() - added]
            .iter()
            .map(|&n| s.get(n))
            .collect::<Vec<_>>()
            .join(", ");
        let (edges, leaf) = (&spec.edges, &spec.leaf_bytes);
        let forward = format!("{caller}({base}, {edges}={edges}, {leaf}={leaf})");
        if done && s.get(call) != forward {
            return Err("the tail call does not forward both allowances".into());
        }
        Ok(format!(
            "{}{}{}{forward}",
            &s.text[start..self.site.start_byte()],
            self.replacement,
            &s.text[self.site.end_byte()..call.start_byte()]
        ))
    }
}
