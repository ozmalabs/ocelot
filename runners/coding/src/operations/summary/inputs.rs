//! Restrict the projected statements to local calculations. Names not
//! bound by the selector must be recovered from the returned record,
//! an imported constant or an earlier, uniquely defined calculation.
use super::{statements, tail, Fields};
use crate::source::*;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

type Names = BTreeSet<String>;
const BUILTINS: &[&str] = &[
    "set", "min", "max", "len", "abs", "range", "sum", "tuple", "property",
];

#[derive(Default)]
pub(super) struct Reads {
    needed: Names,
    written: Names,
    updated: bool,
}

impl Reads {
    fn write(&mut self, s: &Source<'_>, n: Node<'_>, local: &mut Names) -> Result<()> {
        let name = identifier(s.get(n))?;
        if n.kind() != "identifier"
            || name == "self"
            || BUILTINS.contains(&name)
            || !local.insert(name.into())
        {
            return Err(format!("unsupported local assignment to {name}"));
        }
        self.written.insert(name.into());
        Ok(())
    }

    fn walk(
        &mut self,
        s: &Source<'_>,
        n: Node<'_>,
        local: &mut Names,
        set: &str,
        depth: u8,
    ) -> Result<()> {
        if depth > 32 || s.get(n).len() > 8192 {
            return Err("use a smaller selection expression".into());
        }
        match n.kind() {
            "identifier" => {
                let name = identifier(s.get(n))?;
                if !local.contains(name) {
                    self.needed.insert(name.into());
                }
            }
            "comment" | "true" | "false" | "none" | "integer" | "float" => {}
            "string" if !s.get(n).contains('\n') && nodes(n, "interpolation").next().is_none() => {}
            "attribute" if !s.get(field(n, "attribute")?).starts_with("__") => {
                self.walk(s, field(n, "object")?, local, set, depth + 1)?;
            }
            "call" => {
                let f = field(n, "function")?;
                let args = field(n, "arguments")?;
                if f.kind() == "attribute"
                    && !set.is_empty()
                    && n.parent()
                        .is_some_and(|stmt| stmt.kind() == "expression_statement")
                    && s.is(f, "object", set)
                    && matches!(s.get(field(f, "attribute")?), "add" | "update")
                    && args.named_child_count() == 1
                {
                    self.updated = true;
                } else if !matches!(s.get(f), "min" | "max" | "range" | "len" | "abs") {
                    return Err(format!("unsupported call {} in summary", s.get(f)));
                }
                self.walk(s, args, local, set, depth + 1)?;
            }
            "expression_statement" if !set.is_empty() => {
                if let Some((left, right)) = tail::assignment(n) {
                    self.walk(s, right, local, set, depth + 1)?;
                    self.write(s, left, local)?;
                } else {
                    let call = n
                        .named_child(0)
                        .filter(|v| v.kind() == "call" && n.named_child_count() == 1)
                        .ok_or("unsupported statement in the selection")?;
                    self.walk(s, call, local, set, depth + 1)?;
                }
            }
            "for_statement"
                if !set.is_empty() && n.child_by_field_name("alternative").is_none() =>
            {
                self.walk(s, field(n, "right")?, local, set, depth + 1)?;
                let mut inside = local.clone();
                self.write(s, field(n, "left")?, &mut inside)?;
                self.walk(s, field(n, "body")?, &mut inside, set, depth + 1)?;
            }
            "block" | "if_statement" | "elif_clause" | "else_clause" if !set.is_empty() => {
                let mut inside = local.clone();
                for child in children(n) {
                    self.walk(s, child, &mut inside, set, depth + 1)?;
                }
            }
            "dictionary"
            | "pair"
            | "tuple"
            | "argument_list"
            | "subscript"
            | "binary_operator"
            | "boolean_operator"
            | "comparison_operator"
            | "unary_operator"
            | "not_operator"
            | "parenthesized_expression"
            | "conditional_expression" => {
                for child in children(n) {
                    self.walk(s, child, local, set, depth + 1)?;
                }
            }
            kind => return Err(format!("unsupported {kind} in summary")),
        }
        Ok(())
    }

    pub(super) fn select(
        s: &Source<'_>,
        set: &str,
        block: Node<'_>,
        item: &str,
        expr: Node<'_>,
    ) -> Result<Self> {
        let mut reads = Self::default();
        reads.walk(s, block, &mut Names::from([set.into()]), set, 0)?;
        if !reads.updated || !nodes(expr, "identifier").any(|n| s.get(n) == item) {
            return Err("expected set updates and one measure per selected item".into());
        }
        reads.walk(s, expr, &mut Names::from([item.into()]), "", 0)?;
        if reads.needed.contains(set)
            || reads.needed.contains(item)
            || !reads.needed.is_disjoint(&reads.written)
        {
            return Err("ambiguous binding across selection branches".into());
        }
        Ok(reads)
    }

    fn expression(&mut self, s: &Source<'_>, n: Node<'_>) -> Result<String> {
        if s.get(n).contains('\n') {
            return Err("use a single-line input expression".into());
        }
        self.walk(s, n, &mut Names::new(), "", 0)?;
        Ok(s.get(n).into())
    }

    // Retain the branch conditions of an input without replaying the
    // factory's validation, I/O, or assignments to unrelated names.
    fn definition(
        &mut self,
        s: &Source<'_>,
        stmt: Node<'_>,
        name: &str,
        output: &str,
    ) -> Result<String> {
        if let Some((_, right)) = tail::assignment(stmt) {
            return Ok(format!("{output} = {}", self.expression(s, right)?));
        }
        if stmt.kind() != "if_statement" {
            return Err(format!("cannot recover {name} from the record"));
        }
        let mut lines = vec![];
        let mut alternatives = stmt
            .children_by_field_name("alternative", &mut stmt.walk())
            .collect::<Vec<_>>();
        if alternatives
            .last()
            .is_none_or(|n| n.kind() != "else_clause")
        {
            return Err(format!("incomplete branches for {name}"));
        }
        alternatives.insert(0, stmt);
        for branch in alternatives {
            let block = if branch.kind() == "else_clause" {
                lines.push("else:".to_owned());
                field(branch, "body")?
            } else {
                let condition = self.expression(s, field(branch, "condition")?)?;
                let keyword = if branch == stmt { "if" } else { "elif" };
                lines.push(format!("{keyword} {condition}:"));
                field(branch, "consequence")?
            };
            let mut found = None;
            for child in statements(block) {
                if nodes(child, "identifier").any(|id| s.get(id) == name && tail::declares(id)) {
                    let (left, right) =
                        tail::assignment(child).ok_or("unsupported branch assignment")?;
                    if s.get(left) != name || found.is_some() {
                        return Err(format!("ambiguous assignment to {name}"));
                    }
                    found = Some(self.expression(s, right)?);
                }
            }
            // A path without a definition must not use the value. Keep
            // it unbound, just as it was in the original factory.
            lines.push(found.map_or("    pass".into(), |rhs| format!("    {output} = {rhs}")));
        }
        Ok(lines.join("\n"))
    }

    pub(super) fn resolve(
        mut self,
        s: &Source<'_>,
        outer: Node<'_>,
        fields: &Fields,
        parameter: &str,
        seed: &str,
    ) -> Result<(Vec<String>, Vec<String>)> {
        if !self.needed.remove(parameter) || !self.needed.insert(seed.into()) {
            return Err("expected the varying parameter alone in the selected calculation".into());
        }
        let body = outer.parent().ok_or("missing loop context")?;
        let prefix = statements(body)
            .into_iter()
            .take_while(|n| *n != outer)
            .collect::<Vec<_>>();
        let definitions = nodes(s.root(), "identifier")
            .filter(|n| tail::declares(*n))
            .collect::<Vec<_>>();
        if definitions.iter().any(|n| BUILTINS.contains(&s.get(*n))) {
            return Err("a summary builtin is shadowed".into());
        }
        let mut seen = Names::new();
        let mut aliases = Vec::new();
        let mut derived = BTreeMap::new();
        let mut consumer = BTreeMap::<String, usize>::new();
        let mut produced = BTreeMap::new();
        while let Some(name) = self.needed.pop_first() {
            if !seen.insert(name.clone()) {
                continue;
            }
            if seen.len() > 32 || name == "self" || self.written.contains(&name) {
                return Err("ambiguous or excessive summary dependencies".into());
            }
            if name != seed
                && definitions.iter().any(|n| {
                    s.get(*n) == name
                        && n.start_byte() >= outer.start_byte()
                        && n.end_byte() <= body.end_byte()
                })
            {
                return Err(format!("input {name} changes in or after the loop"));
            }
            if let Some(attribute) = fields.get(&name) {
                if name == seed {
                    return Err(format!("changing or ambiguous result field {name}"));
                }
                aliases.push(format!("{name} = self.{attribute}"));
                continue;
            }
            let bindings = definitions
                .iter()
                .filter(|n| s.get(**n) == name)
                .copied()
                .collect::<Vec<_>>();
            if name != seed
                && name.to_ascii_uppercase() == name
                && bindings.len() == 1
                && enclosing(bindings[0], "import_from_statement")
                    .is_some_and(|n| n.parent() == Some(s.root()))
            {
                continue;
            }
            let sources = prefix
                .iter()
                .filter(|stmt| {
                    bindings.iter().any(|n| {
                        stmt.start_byte() <= n.start_byte() && n.end_byte() <= stmt.end_byte()
                    })
                })
                .collect::<Vec<_>>();
            let [stmt] = sources.as_slice() else {
                return Err(format!(
                    "no unique stored field or prior definition for {name}"
                ));
            };
            if body
                .parent()
                .and_then(|f| f.child_by_field_name("parameters"))
                .is_some_and(|p| {
                    nodes(p, "identifier").any(|n| s.get(n) == name && tail::declares(n))
                })
            {
                return Err(format!("cannot recover an earlier parameter {name}"));
            }
            let output = if name == seed { parameter } else { &name };
            let mut fresh = Self::default();
            let code = fresh.definition(s, **stmt, &name, output)?;
            for dependency in fresh.needed {
                if dependency == parameter || dependency == seed {
                    return Err("cyclic dependency on a loop input".into());
                }
                let limit = consumer
                    .entry(dependency.clone())
                    .or_insert(stmt.start_byte());
                *limit = (*limit).min(stmt.start_byte());
                self.needed.insert(dependency);
            }
            produced.insert(name.clone(), stmt.end_byte());
            derived.insert((stmt.start_byte(), output.to_owned()), code);
        }
        if consumer.iter().any(|(name, use_at)| {
            produced.get(name).is_some_and(|at| at > use_at)
                || fields.contains_key(name)
                    && definitions.iter().any(|n| {
                        s.get(*n) == name
                            && n.start_byte() >= *use_at
                            && n.end_byte() <= body.end_byte()
                    })
        }) {
            return Err("summary inputs must be available before use".into());
        }
        Ok((aliases, derived.into_values().collect()))
    }
}
