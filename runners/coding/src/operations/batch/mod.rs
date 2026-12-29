//! Compose a gated selection, a scoped planner and an independent preview.
mod calls;
mod gate;
mod infer;
pub(crate) use infer::{find_batch, BatchPlan};
mod preview;
mod select;

use super::{decision::literal, fields, file_limit::statements, python, regression::public, tail};
use crate::{
    evidence::{Assembly, Evidence, Stage},
    sha,
    source::*,
};
use calls::{arguments, assigned, assignments, local, returned, Signature};
use gate::Gate;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn call(lhs: &str, reader: &str, args: &[String]) -> String {
    let prefix = format!("{lhs} = {reader}(");
    let inline = format!("{prefix}{})", args.join(", "));
    if inline.len() <= 92 {
        return inline;
    }
    let mut lines = Vec::new();
    let mut line = String::new();
    for arg in args {
        if !line.is_empty() && line.len() + arg.len() > 86 {
            lines.push(std::mem::take(&mut line));
        }
        if !line.is_empty() {
            line.push(' ');
        }
        line.push_str(arg);
        line.push(',');
    }
    lines.push(line);
    format!("{prefix}\n    {}\n)", lines.join("\n    "))
}

pub(super) fn add(s: &Source<'_>, g: &mut Evidence, args: &[&str]) -> Result<Vec<Edit>> {
    let ["prepare", name, "in", owner, "from", planner, "through", preview, "when", gate, "returns", key, state, "as", out] =
        args
    else {
        return Err("specify the planner, preview, gate, required label and result key".into());
    };
    for word in [name, owner, planner, preview, gate, key, state, out] {
        public(word)?;
    }
    if BTreeSet::from([name, planner, preview, gate]).len() != 4
        || *out == "authority"
        || nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "identifier").any(|n| {
            matches!(
                s.get(n),
                "ValueError" | "isinstance" | "dict" | "len" | "set"
            ) && tail::declares(n)
        })
    {
        return Err("expected distinct operations and unshadowed mapping checks".into());
    }
    let class = tail::owner(s, g, owner)?;
    let action = tail::method(s, g, class, gate)?;
    let prior = tail::method(s, g, class, preview)?;
    let plan = local(s, g, planner)?;
    let decision = gate::bind(s, g, class, action)?;
    if decision.field != *key || !decision.states.contains(state) {
        return Err(format!("the gate does not offer {key} {state}"));
    }
    let pick = select::selector(s, g, plan, &decision)?;
    let view = preview::preview(s, g, prior, &pick, &decision)?;
    let (items, id, path, approved) = (
        view.projection.items,
        view.projection.key,
        view.projection.value,
        view.projection.argument,
    );
    let (selector, pins, result, collection) = (pick.name, pick.pins, pick.result, view.collection);
    let Gate {
        input,
        snapshot,
        paused,
        cursor,
        store,
        subject,
        ..
    } = decision;
    let sig = &view.signature;
    let resource = sig.positional[1];
    let locals = [
        "selected",
        "trusted",
        "planned",
        "inspected",
        "chosen",
        "initial",
        "row",
        "key",
        "self",
        "ValueError",
        "isinstance",
        "dict",
        "set",
        "len",
        planner,
        selector,
    ];
    if sig
        .keys
        .iter()
        .copied()
        .chain([resource, pins])
        .any(|n| locals.contains(&n))
        || pins == resource
        || result == *out
        || pick.fixed.contains(out)
        || result == "authority"
        || s.indent(prior)? != "    "
    {
        return Err("the group contains conflicting arguments or results".into());
    }
    let mut inputs = sig
        .keys
        .iter()
        .copied()
        .filter(|k| *k != approved && !sig.defaults.contains_key(k))
        .map(str::to_owned)
        .collect::<Vec<_>>();
    inputs.push(pins.into());
    for &key in &sig.keys {
        if let Some(default) = sig.defaults.get(key) {
            inputs.push(format!("{key}={default}"));
        }
    }
    let prepare = |scoped: bool| {
        let mut args = vec![format!("self.{store}"), format!("self.{subject}")];
        for &k in &pick.signature.keys {
            let value = if scoped && k == collection {
                "chosen"
            } else {
                view.mapping[k]
            };
            args.push(format!("{k}={value}"));
        }
        if scoped {
            args.push(format!("{pins}=trusted"));
        }
        args
    };
    let pass = std::iter::once(resource.to_owned())
        .chain(sig.keys.iter().map(|k| {
            let value = if *k == approved { "chosen" } else { *k };
            format!("{k}={value}")
        }))
        .collect::<Vec<_>>();
    let mut output = vec![
        format!("'{result}': planned['{result}']"),
        format!("'{out}': inspected"),
    ];
    output.extend(pick.fixed.iter().map(|n| format!("'{n}': 'none'")));
    let record = Assembly {
        gate,
        field: key,
        state,
        selector,
        planner,
        preview,
        validator: view.projection.validator,
        pins,
        collection,
        key: id,
        value: path,
        output: out,
        method: name,
    };
    let check_gate = format!(
        "if self.{gate}({input}={input})['{key}'] != '{state}':\n    raise ValueError('Expected {key} {state} before preparation.')"
    );
    let validate = format!(
        "if not isinstance({pins}, dict) or not {pins}.keys() <= self.{collection}.keys():\n    raise ValueError('Unknown or invalid review keys.')"
    );
    let restrict = format!(
        "chosen = {{row['{id}']: row['{path}'] for row in selected['{items}']}}\n\
         if (not chosen or len(chosen) != len(selected['{items}'])\n        or not chosen.keys() <= {pins}.keys()):\n    raise ValueError('Expected one review for every selected entry.')\n\
         trusted = {{key: {pins}[key] for key in chosen}}"
    );
    let compare = format!(
        "if ('{result}' not in planned or planned != {{**selected, '{result}': planned['{result}']}}\n        or inspected != selected):\n    raise ValueError('Inconsistent selection during preparation.')"
    );
    let recheck = format!(
        "if self.{paused}() or {snapshot}['{cursor}'] != initial:\n    raise ValueError('State changed during preparation.')"
    );
    let steps = vec![
        Stage("snapshot", &[], format!("initial = {snapshot}['{cursor}']")),
        Stage("gate", &["snapshot"], check_gate),
        Stage("validate", &["gate"], validate),
        Stage(
            "select",
            &["gate", "validate"],
            call("selected", selector, &prepare(false)),
        ),
        Stage("scope", &["select", "validate"], restrict),
        Stage("plan", &["scope"], call("planned", planner, &prepare(true))),
        Stage(
            "preview",
            &["plan", "scope"],
            call("inspected", &format!("self.{preview}"), &pass),
        ),
        Stage("agree", &["select", "plan", "preview"], compare),
        Stage("recheck", &["agree", "snapshot"], recheck),
        Stage(
            "return",
            &["agree", "recheck"],
            format!("return {{{}}}", output.join(", ")),
        ),
    ];
    let body = g.assemble(record, steps)?;
    let declaration = format!(
        "def {name}(self, {resource}, *, {}):\n        \"\"\"Return the reviewed selection after a final state check.\n\n        Select across the full collection before restricting reviews.\n        Recheck current state before acting on this preview.\n        \"\"\"\n        {}",
        inputs.join(", "),
        body.join("\n        ")
    );
    let dependencies = [
        action,
        prior,
        plan,
        local(s, g, selector)?,
        local(s, g, view.projection.validator)?,
        tail::method(s, g, class, paused)?,
    ];
    let evidence = dependencies
        .into_iter()
        .map(|f| s.get(f))
        .chain([declaration.as_str()])
        .collect::<Vec<_>>()
        .join("\n");
    g.operands(&sha(&evidence), None)?;
    if nodes(class, "identifier").any(|n| s.get(n) == *name) {
        let old = tail::method(s, g, class, name)?;
        if old.prev_named_sibling() != Some(prior) || s.get(old) != declaration {
            return Err(format!("partial or conflicting preparation method {name}"));
        }
        return Ok(vec![]);
    }
    Ok(vec![Edit::insert(
        s.line(prior)?.end,
        format!("\n    {declaration}\n"),
    )])
}
