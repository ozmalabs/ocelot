//! Preserve the original inspection on the unbounded route. A bounded
//! inspection may consume less than its ceiling. Subtract the measured
//! cost, leaving the rest of the caller's allowance for subsequent reads.
use super::{reader::Model, Spec};
use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

pub(super) struct Inspection<'a> {
    branch: Node<'a>,
    site: Node<'a>,
    replacement: String,
    validate: String,
}

fn requirement(s: &Source<'_>, stmt: Node<'_>, check: &str, spec: &Spec) -> Result<String> {
    let label = &spec.local;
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
    let mut guard = s.get(stmt).to_owned();
    if let Some(value) = &spec.local_error {
        // Only replace the proven message operand in the copied check.
        guard.replace_range(
            message.start_byte() - stmt.start_byte()..message.end_byte() - stmt.start_byte(),
            &format!("'{value}'"),
        );
    }
    Ok(guard)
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
        || parent.child_by_field_name("alternative").is_some()
        || s.indent(parent)? != "        "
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
        spec,
    )?;
    // Keep preconditions from the original method ahead of the new
    // checks. A supplied pair containing None must still be validated.
    let validate = format!(
        "if source_limits is None:\n\
         {i}{edges} = {bytes} = None\n\
         {j}else:\n\
         {i}{edges}, {bytes} = source_limits\n\
         {i}{check}(type({edges}) is int and {edges} >= 0 and\n\
         {i}{pad}type({bytes}) is int and {bytes} >= 0, '{invalid}')\n\
         {i}{local}\n{j}",
        bytes = spec.leaf_bytes,
        check = model.check,
        invalid = spec.invalid,
        pad = " ".repeat(model.check.len() + 1),
        i = " ".repeat(12),
        j = " ".repeat(8)
    );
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
        branch: parent,
        site,
        replacement,
        validate,
    })
}

impl Inspection<'_> {
    pub fn worker_body(
        &self,
        s: &Source<'_>,
        worker: Node<'_>,
        start: usize,
        spec: &Spec,
        arity: usize,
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
            || nodes(worker, "return_statement").count() != 1
            || end.kind() != "return_statement"
            || end.parent() != Some(field(worker, "body")?)
            || s.indent(end)? != "        "
            || call.end_byte() != worker.end_byte()
            || self.branch.end_byte() >= end.start_byte()
            || self.branch.start_byte() < start
        {
            return Err("the shared worker must end with one return of the tail call".into());
        }
        s.check_reachable(end)?;
        let args = children(field(call, "arguments")?);
        let added = if done { 2 } else { 0 };
        if args.len() != arity + added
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
        let reserved = [
            edges.as_str(),
            leaf.as_str(),
            "source_limits",
            "inspection_cost",
        ];
        if args[..arity].iter().any(|n| reserved.contains(&s.get(*n))) {
            return Err("the original tail arguments include a generated name".into());
        }
        let forward = format!("return {caller}({base}, {edges}={edges}, {leaf}={leaf})");
        let slot = format!(
            "if {edges} is not None:\n            self.{}({})\n        ",
            spec.slot.method,
            spec.slot.arguments.join(", ")
        );
        let mut prefix = &s.text[start..self.branch.start_byte()];
        let mut suffix = &s.text[self.site.end_byte()..end.start_byte()];
        if done {
            prefix = prefix
                .strip_suffix(&self.validate)
                .ok_or("the limit checks changed")?;
            suffix = suffix.strip_suffix(&slot).ok_or("the slot check changed")?;
            if s.get(end) != forward {
                return Err("the tail call does not forward both allowances".into());
            }
            let original = [
                start..start + prefix.len(),
                self.branch.start_byte()..self.site.start_byte(),
                self.site.end_byte()..self.site.end_byte() + suffix.len(),
            ];
            if nodes(worker, "identifier").any(|id| {
                reserved.contains(&s.get(id))
                    && original.iter().any(|span| span.contains(&id.start_byte()))
            }) {
                return Err("an extra use of a generated limit changed the worker".into());
            }
        }
        // No unmodelled writes or calls may intervene between inspection
        // and the final precondition.
        if !suffix
            .get(self.branch.end_byte() - self.site.end_byte()..)
            .is_some_and(|between| between.trim().is_empty())
        {
            return Err("expected the tail return immediately after inspection".into());
        }
        Ok(format!(
            "{prefix}{}{}{}{suffix}{slot}{forward}",
            self.validate,
            &s.text[self.branch.start_byte()..self.site.start_byte()],
            self.replacement
        ))
    }
}
