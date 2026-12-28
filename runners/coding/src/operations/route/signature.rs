//! Extend declarations without shifting any positional arguments. Count
//! every use of the new name, including the name and value at a call.
use super::*;

pub(super) fn body(f: Node<'_>) -> Result<Vec<Node<'_>>> {
    let mut items = statements(field(f, "body")?);
    if items.first().is_some_and(|n| {
        n.kind() == "expression_statement" && n.named_child(0).is_some_and(|e| e.kind() == "string")
    }) {
        items.remove(0);
    }
    if items.is_empty() {
        return Err("missing executable function body".into());
    }
    Ok(items)
}

pub(super) fn unique_name(s: &Source<'_>, n: Node<'_>) -> Result<()> {
    let id = field(n, "name")?;
    if nodes(s.root(), "identifier").any(|i| i != id && s.get(i) == s.get(id) && tail::declares(i))
    {
        return Err(format!("{} has more than one binding", s.get(id)));
    }
    Ok(())
}

pub(super) fn function<'n>(s: &'n Source<'_>, g: &mut Evidence, name: &str) -> Result<Node<'n>> {
    let f = g.one(
        &format!("plain function {name}"),
        nodes(s.root(), "function_definition").filter(|&n| s.is(n, "name", name)),
    )?;
    if f.parent() != Some(s.root()) || !s.get(f).starts_with("def ") {
        return Err(format!("expected an undecorated top-level function {name}"));
    }
    unique_name(s, f)?;
    s.check_reachable(f)?;
    Ok(f)
}

pub(super) fn stable(s: &Source<'_>, f: Node<'_>, name: &str) -> Result<()> {
    let block = field(f, "body")?;
    if nodes(block, "identifier").any(|id| s.get(id) == name && tail::declares(id))
        || [
            "global_statement",
            "nonlocal_statement",
            "delete_statement",
            "match_statement",
            "named_expression",
            "class_definition",
        ]
        .iter()
        .any(|kind| nodes(block, kind).next().is_some())
        || nodes(block, "call").any(|n| {
            field(n, "function")
                .is_ok_and(|v| matches!(s.get(v), "exec" | "eval" | "locals" | "vars" | "dir"))
        })
        || ["yield", "await"].iter().any(|kind| {
            nodes(block, kind)
                .any(|n| n.is_named() && enclosing(n, "function_definition") == Some(f))
        })
    {
        return Err(format!(
            "expected a stable receiver and synchronous flow for {name}"
        ));
    }
    Ok(())
}

pub(super) fn optional(s: &Source<'_>, f: Node<'_>, key: &str, default: &str) -> Result<()> {
    let params = field(f, "parameters")?;
    let mut keywords = false;
    for arg in children(params) {
        if arg.kind() == "keyword_separator" {
            keywords = true;
        }
        if keywords
            && arg.kind() == "default_parameter"
            && s.is(arg, "name", key)
            && s.is(arg, "value", default)
        {
            return Ok(());
        }
    }
    Err(format!("expected keyword-only {key}={default}"))
}

pub(super) fn count(s: &Source<'_>, f: Node<'_>, key: &str, expected: usize) -> Result<()> {
    if nodes(f, "identifier")
        .filter(|&id| s.get(id) == key)
        .count()
        != expected
    {
        return Err(format!("unexpected or missing use of {key}"));
    }
    Ok(())
}

/// Retain the file's hanging indent and trailing comma, if present.
fn append(list: Node<'_>, value: String) -> Edit {
    let Some(last) = children(list).last().copied() else {
        return Edit::insert(list.start_byte() + 1, value);
    };
    let column = list.start_position().column + 1;
    let suffix = if last.end_position().column + value.len() + 4 > 108 && column <= 72 {
        format!(",\n{}{value}", " ".repeat(column))
    } else {
        format!(", {value}")
    };
    Edit::insert(last.end_byte(), suffix)
}

impl Steps<'_, '_> {
    pub(super) fn receive(&mut self, f: Node<'_>, name: &str, receiver: &str) -> Result<()> {
        let s = self.s;
        let key = &self.goal.option;
        let params = field(f, "parameters")?;
        let names = tail::parameters(s, f)?;
        if names.first() != Some(&receiver)
            || params.named_child(0).is_none_or(|a| s.get(a) != receiver)
            || names.contains(&key.as_str()) != self.installed
            || nodes(params, "comment").next().is_some()
        {
            return Err(format!(
                "expected {receiver} first and an unambiguous {key} binding in {name}"
            ));
        }
        stable(s, f, receiver)?;
        s.check_reachable(f)?;
        let args = children(params);
        let last = *args.last().ok_or("missing first argument")?;
        if self.installed {
            optional(s, f, key, "None")?;
            if !s.is(last, "name", key) {
                return Err("expected the new option at the end of the signature".into());
            }
        } else {
            let star = if args.iter().any(|n| n.kind() == "keyword_separator") {
                ""
            } else {
                "*, "
            };
            self.edits.push(append(params, format!("{star}{key}=None")));
        }
        self.graph
            .option_use(key, name, "receive", "keyword-only", f)
    }

    pub(super) fn forward(&mut self, call: Node<'_>, name: &str, to: &str) -> Result<()> {
        let s = self.s;
        let key = &self.goal.option;
        let args = field(call, "arguments")?;
        let items = children(args);
        s.check_reachable(call)?;
        if args.kind() != "argument_list"
            || items.iter().any(|n| {
                matches!(
                    n.kind(),
                    "comment" | "list_splat" | "dictionary_splat" | "generator_expression"
                )
            })
        {
            return Err("use an ordinary call without unpacked arguments".into());
        }
        if self.installed {
            if !items.last().is_some_and(|&v| {
                v.kind() == "keyword_argument" && s.is(v, "name", key) && s.is(v, "value", key)
            }) {
                return Err(format!("lost forwarding of {key} to {to}"));
            }
        } else {
            self.edits.push(append(args, format!("{key}={key}")));
        }
        self.graph.option_use(key, name, "forward", to, call)
    }

    pub(super) fn before(&mut self, anchor: Node<'_>, statement: &str) -> Result<()> {
        self.s.check_reachable(anchor)?;
        let indent = self.s.indent(anchor)?;
        let block = format!("{statement}\n").replace('\n', &format!("\n{indent}"));
        if self.installed {
            if anchor.prev_named_sibling().is_none_or(|n| {
                n.is_extra()
                    || self.s.text.get(n.start_byte()..anchor.start_byte()) != Some(block.as_str())
            }) {
                return Err("missing or altered validation at the required location".into());
            }
        } else {
            self.edits.push(Edit::insert(anchor.start_byte(), block));
        }
        Ok(())
    }

    pub(super) fn accounted(&self, f: Node<'_>, uses: usize) -> Result<()> {
        count(
            self.s,
            f,
            &self.goal.option,
            if self.installed { uses } else { 0 },
        )
    }
}
