//! A conservative ordered view of an Ozagia syntax graph. Original nodes and
//! bindings remain available for diagnostics; this never rewrites source.
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};

type Result<T> = std::result::Result<T, String>;

struct View<'a> {
    nodes: &'a [Value],
    children: Vec<Vec<usize>>,
    symbols: HashMap<usize, usize>,
    program: HashMap<usize, usize>,
    writes: HashSet<usize>,
}

fn id(v: &Value) -> Result<usize> {
    v.as_u64()
        .and_then(|n| usize::try_from(n).ok())
        .ok_or_else(|| "invalid graph id".into())
}

impl<'a> View<'a> {
    fn new(graph: &'a Value, commonjs: bool) -> Result<Self> {
        let nodes = graph["nodes"].as_array().ok_or("missing nodes")?;
        if nodes.is_empty() || nodes.len() > 12000 || nodes[0]["type"] != "program" {
            return Err("unsupported graph root".into());
        }
        let mut children = vec![Vec::new(); nodes.len()];
        let mut seen = HashSet::new();
        let mut bindings = HashMap::new();
        for edge in graph["edges"].as_array().ok_or("missing edges")? {
            let (s, t) = (id(&edge["src"])?, id(&edge["tgt"])?);
            if s >= nodes.len() || t >= nodes.len() {
                return Err("bad endpoint".into());
            }
            if edge["type"] == "binds_to" {
                if bindings.insert(s, t).is_some() {
                    return Err("duplicate binding".into());
                }
            } else {
                if s >= t || !seen.insert(t) {
                    return Err("expected ordered syntax tree".into());
                }
                let attrs = &nodes[t]["attrs"];
                let field = attrs["field"].as_str().unwrap_or("");
                if edge["type"] != (if field.is_empty() { "child" } else { field })
                    || edge["attrs"]["ordinal"] != attrs["ordered"]
                {
                    return Err("inconsistent syntax edge".into());
                }
                children[s].push(t);
            }
        }
        if seen.len() + 1 != nodes.len() {
            return Err("disconnected syntax".into());
        }
        let mut depth = vec![0; nodes.len()];
        let mut symbols = HashMap::new();
        for (i, node) in nodes.iter().enumerate() {
            if id(&node["id"])? != i
                || !node["type"].is_string()
                || !node["attrs"]["named"].is_boolean()
            {
                return Err("bad node".into());
            }
            children[i].sort_unstable();
            for (k, &c) in children[i].iter().enumerate() {
                if id(&nodes[c]["attrs"]["ordered"])? != k {
                    return Err("invalid ordinal".into());
                }
                depth[c] = depth[i] + 1;
                if depth[c] > 96 {
                    return Err("depth limit".into());
                }
            }
            let a = &node["attrs"];
            if a["private"] == true {
                symbols.insert(i, symbols.len());
            }
        }
        for (i, node) in nodes.iter().enumerate() {
            let a = &node["attrs"];
            let target = if symbols.contains_key(&i) {
                Some(i)
            } else {
                bindings.remove(&i)
            };
            if let Some(t) = target {
                if node["type"] != "identifier"
                    || !symbols.contains_key(&t)
                    || id(&a["symbol"])? != t
                {
                    return Err("invalid declaration edge".into());
                }
            } else if !a["symbol"].is_null() || (children[i].is_empty() && !a["token"].is_string())
            {
                return Err("unbound token".into());
            }
        }
        if !bindings.is_empty() {
            return Err("ambiguous declaration".into());
        }
        let mut view = Self {
            nodes,
            children,
            symbols,
            program: HashMap::new(),
            writes: HashSet::new(),
        };
        if commonjs {
            view.resolve_program_bindings();
        }
        for i in 0..nodes.len() {
            match view.kind(i) {
                "assignment_expression"
                | "augmented_assignment_expression"
                | "update_expression" => {
                    let lhs = view.nth(i, 0)?;
                    if let Some(t) = view.symbol(lhs) {
                        view.writes.insert(t);
                    } else if !matches!(
                        view.kind(lhs),
                        "identifier" | "member_expression" | "subscript_expression"
                    ) {
                        return Err("complex write".into());
                    }
                }
                "optional_chain"
                | "with_statement"
                | "async"
                | "await"
                | "await_expression"
                | "yield_expression"
                | "try_statement"
                | "switch_statement"
                | "labeled_statement"
                | "generator_function"
                | "generator_function_declaration" => return Err("unsupported control flow".into()),
                _ => {}
            }
        }
        Ok(view)
    }
    fn kind(&self, i: usize) -> &str {
        self.nodes[i]["type"].as_str().unwrap()
    }
    fn symbol(&self, i: usize) -> Option<usize> {
        id(&self.nodes[i]["attrs"]["symbol"])
            .ok()
            .or_else(|| self.program.get(&i).copied())
    }
    fn resolve_program_bindings(&mut self) {
        // Top-level script declarations are conservatively public in the input
        // graph, so their spelling survives as a literal token. A module-local
        // build (for example a CommonJS bundle) may legally rename them. Bind
        // each unambiguous top-level declaration and its references to the
        // declaration node, just like the graph binds private locals.
        let mut candidates: HashMap<String, Option<usize>> = HashMap::new();
        let mut record = |token: String, node: usize| {
            let entry = candidates.entry(token).or_insert(Some(node));
            if *entry != Some(node) {
                *entry = None;
            }
        };
        for &stmt in &self.children[0] {
            match self.kind(stmt) {
                "function_declaration" | "class_declaration" => {
                    if let Some(name) = self.field(stmt, "name") {
                        if self.kind(name) == "identifier" {
                            if let Some(token) = self.nodes[name]["attrs"]["token"].as_str() {
                                record(token.to_string(), name);
                            }
                        }
                    }
                }
                "variable_declaration" | "lexical_declaration" => {
                    for d in self.named(stmt) {
                        if self.kind(d) == "variable_declarator" {
                            if let Ok(name) = self.nth(d, 0) {
                                if self.kind(name) == "identifier" {
                                    if let Some(token) = self.nodes[name]["attrs"]["token"].as_str()
                                    {
                                        record(token.to_string(), name);
                                    }
                                }
                            }
                        }
                    }
                }
                _ => {}
            }
        }
        let mut resolved: Vec<(usize, String)> = candidates
            .into_iter()
            .filter_map(|(token, node)| node.map(|node| (node, token)))
            .collect();
        resolved.sort_unstable_by_key(|(node, _)| *node);
        let mut by_token: HashMap<String, usize> = HashMap::new();
        let mut next = self.symbols.len();
        for (node, token) in resolved {
            if let std::collections::hash_map::Entry::Vacant(e) = self.symbols.entry(node) {
                e.insert(next);
                next += 1;
            }
            by_token.insert(token, node);
        }
        for i in 0..self.nodes.len() {
            if self.kind(i) != "identifier" || !self.nodes[i]["attrs"]["symbol"].is_null() {
                continue;
            }
            if let Some(token) = self.nodes[i]["attrs"]["token"].as_str() {
                if let Some(&decl) = by_token.get(token) {
                    self.program.insert(i, decl);
                }
            }
        }
    }
    fn named(&self, i: usize) -> Vec<usize> {
        self.children[i]
            .iter()
            .copied()
            .filter(|&n| self.nodes[n]["attrs"]["named"] == true)
            .collect()
    }
    fn nth(&self, i: usize, n: usize) -> Result<usize> {
        self.named(i)
            .get(n)
            .copied()
            .ok_or_else(|| format!("missing child of {}", self.kind(i)))
    }
    fn field(&self, i: usize, name: &str) -> Option<usize> {
        self.children[i]
            .iter()
            .copied()
            .find(|&n| self.nodes[n]["attrs"]["field"] == name)
    }
    fn unparen(&self, mut i: usize) -> Result<usize> {
        while self.kind(i) == "parenthesized_expression" {
            i = self.nth(i, 0)?;
        }
        Ok(i)
    }
    fn op(&self, i: usize) -> &str {
        self.children[i]
            .iter()
            .find(|&&n| self.nodes[n]["attrs"]["field"] == "operator")
            .map_or("", |&n| self.kind(n))
    }
    fn guard(&self, i: usize, positive: bool, body: Vec<Value>) -> Result<Value> {
        let i = self.unparen(i)?;
        if self.op(i) == "!" {
            return self.guard(self.nth(i, 0)?, !positive, body);
        }
        Ok(json!(["guard", positive, self.expr(i)?, body]))
    }
    fn discard(&self, i: usize, out: &mut Vec<Value>) -> Result<()> {
        let i = self.unparen(i)?;
        if self.kind(i) == "sequence_expression" {
            for child in self.named(i) {
                self.discard(child, out)?;
            }
        } else if self.kind(i) == "ternary_expression" {
            // The result is discarded here only. Keep both arms distinct and
            // preserve their order; value-producing ternaries stay literal.
            let mut yes = vec![];
            let mut no = vec![];
            self.discard(self.nth(i, 1)?, &mut yes)?;
            self.discard(self.nth(i, 2)?, &mut no)?;
            out.push(json!([
                "branch",
                self.expr(self.unparen(self.nth(i, 0)?)?)?,
                yes,
                no
            ]));
        } else if matches!(self.op(i), "&&" | "||") {
            let mut body = vec![];
            self.discard(self.nth(i, 1)?, &mut body)?;
            out.push(self.guard(self.nth(i, 0)?, self.op(i) == "&&", body)?);
        } else {
            out.push(json!(["effect", self.expr(i)?]));
        }
        Ok(())
    }
    fn block(&self, i: usize, tail: bool) -> Result<Vec<Value>> {
        if self.kind(i) == "statement_block" {
            self.sequence(&self.named(i), tail)
        } else {
            self.sequence(&[i], tail)
        }
    }
    fn declaration(&self, i: usize, out: &mut Vec<Value>) -> Result<()> {
        let ns = self.named(i);
        let kind_child = self.children[i]
            .first()
            .copied()
            .ok_or("empty declaration")?;
        let kind = self.kind(kind_child);
        if !matches!(kind, "var" | "let" | "const") {
            return Err("unsupported declaration kind".into());
        }
        for d in ns {
            let name = self.nth(d, 0)?;
            let unparen_name = self.unparen(name)?;
            if self.kind(unparen_name) != "identifier" {
                return Err("unsupported declaration".into());
            }
            let immutable = kind != "var"
                && self.symbol(name).is_some_and(|s| !self.writes.contains(&s))
                && self.named(d).len() == 2;
            out.push(json!([
                "declare",
                if immutable { "fixed" } else { kind },
                self.expr(d)?
            ]));
        }
        Ok(())
    }
    fn return_value(&self, i: usize, out: &mut Vec<Value>) -> Result<()> {
        let i = self.unparen(i)?;
        match self.kind(i) {
            "sequence_expression" => {
                let mut values = self.named(i);
                let last = values.pop().ok_or("empty return")?;
                for part in values {
                    self.discard(part, out)?;
                }
                self.return_value(last, out)
            }
            "ternary_expression" => {
                let cond = self.nth(i, 0)?;
                let yes = self.nth(i, 1)?;
                let no = self.nth(i, 2)?;
                let mut yes_steps = Vec::new();
                self.return_value(yes, &mut yes_steps)?;
                out.push(self.guard(cond, true, yes_steps)?);
                self.return_value(no, out)
            }
            _ => {
                out.push(json!(["return", self.expr(i)?]));
                Ok(())
            }
        }
    }
    fn sequence(&self, items: &[usize], tail: bool) -> Result<Vec<Value>> {
        let mut out = vec![];
        for (k, &i) in items.iter().enumerate() {
            let ns = self.named(i);
            match self.kind(i) {
                "expression_statement" => {
                    let term = self.nth(i, 0)?;
                    if self.kind(term) == "string" {
                        out.push(json!(["directive_literal", self.expr(term)?]));
                    } else {
                        self.discard(term, &mut out)?;
                    }
                }
                "lexical_declaration" | "variable_declaration" => {
                    self.declaration(i, &mut out)?;
                }
                "return_statement" => {
                    if let Some(&v) = ns.first() {
                        self.return_value(v, &mut out)?;
                    } else {
                        out.push(json!(["return"]));
                    }
                }
                "if_statement" => {
                    let cond = self.nth(i, 0)?;
                    let yes = self.block(self.nth(i, 1)?, false)?;
                    if ns.len() == 3 {
                        out.push(json!([
                            "branch",
                            self.expr(self.unparen(cond)?)?,
                            yes,
                            self.block(self.nth(ns[2], 0)?, false)?
                        ]));
                    } else if tail && yes == [json!(["return"])] && k + 1 < items.len() {
                        if items.len() - k > 32 {
                            return Err("tail budget".into());
                        }
                        let rest = self.sequence(&items[k + 1..], true)?;
                        out.push(self.guard(cond, false, rest)?);
                        break;
                    } else {
                        out.push(self.guard(cond, true, yes)?);
                    }
                }
                "for_in_statement" => {
                    let lhs = self.nth(i, 0)?;
                    let kind = self.children[i]
                        .iter()
                        .find(|&&n| self.nodes[n]["attrs"]["field"] == "kind")
                        .map(|&n| self.kind(n))
                        .ok_or("nonlexical loop")?;
                    if !matches!(kind, "const" | "let") {
                        return Err("unsupported loop binding".into());
                    }
                    let fixed = self.symbol(lhs).is_some_and(|s| !self.writes.contains(&s));
                    out.push(json!([
                        "for",
                        self.op(i),
                        if fixed { "fixed" } else { kind },
                        self.expr(lhs)?,
                        self.expr(self.nth(i, 1)?)?,
                        self.block(self.nth(i, 2)?, false)?
                    ]));
                }
                "for_statement" => {
                    let init = self.field(i, "initializer");
                    let splittable = match init {
                        None => true,
                        Some(node)
                            if matches!(
                                self.kind(node),
                                "variable_declaration" | "lexical_declaration"
                            ) =>
                        {
                            self.children[node]
                                .first()
                                .is_some_and(|&first| self.kind(first) == "var")
                        }
                        Some(_) => true,
                    };
                    if !splittable {
                        out.push(self.expr(i)?);
                    } else {
                        if let Some(node) = init {
                            if matches!(
                                self.kind(node),
                                "variable_declaration" | "lexical_declaration"
                            ) {
                                self.declaration(node, &mut out)?;
                            } else {
                                self.discard(node, &mut out)?;
                            }
                        }
                        let cond = match self.field(i, "condition") {
                            Some(c) => self.expr(self.unparen(c)?)?,
                            None => Value::Null,
                        };
                        let update = match self.field(i, "increment") {
                            Some(u) => self.expr(self.unparen(u)?)?,
                            None => Value::Null,
                        };
                        let body_node = self.field(i, "body").ok_or("missing loop body")?;
                        out.push(json!(["loop", cond, update, self.block(body_node, false)?]));
                    }
                }
                "while_statement" => {
                    let cond = self.field(i, "condition").ok_or("missing loop condition")?;
                    let body = self.field(i, "body").ok_or("missing loop body")?;
                    out.push(json!([
                        "loop",
                        self.expr(self.unparen(cond)?)?,
                        Value::Null,
                        self.block(body, false)?
                    ]));
                }
                _ => out.push(self.expr(i)?),
            }
        }
        Ok(out)
    }
    fn expr(&self, i: usize) -> Result<Value> {
        let kind = self.kind(i);
        if let Some(t) = self.symbol(i) {
            return Ok(json!([
                if t == i { "binding" } else { "local" },
                self.symbols[&t]
            ]));
        }
        if kind == "parenthesized_expression" {
            return self.expr(self.nth(i, 0)?);
        }
        if kind == "statement_block" {
            return Ok(json!(["block", self.block(i, false)?]));
        }
        if kind == "string" {
            let mut terms = vec![json!("string")];
            for &child in &self.children[i] {
                if matches!(self.kind(child), "'" | "\"") {
                    continue;
                }
                terms.push(self.expr(child)?);
            }
            return Ok(Value::Array(terms));
        }
        if kind == "unary_expression" && self.op(i) == "!" {
            let arg = self.unparen(self.nth(i, 0)?)?;
            if self.kind(arg) == "number" && self.children[arg].is_empty() {
                if let Some(tok) = self.nodes[arg]["attrs"]["token"].as_str() {
                    if tok == "0" {
                        return Ok(json!(["true", "true"]));
                    }
                    if tok == "1" {
                        return Ok(json!(["false", "false"]));
                    }
                }
            }
        }
        if kind == "unary_expression" && self.op(i) == "void" {
            let arg = self.unparen(self.nth(i, 0)?)?;
            if self.kind(arg) == "number"
                && self.children[arg].is_empty()
                && self.nodes[arg]["attrs"]["token"] == "0"
            {
                return Ok(json!(["undefined", "undefined"]));
            }
        }
        if self.children[i].is_empty() {
            return Ok(json!([kind, self.nodes[i]["attrs"]["token"]]));
        }
        let mut terms = vec![json!(kind)];
        let binop = self.op(i);
        let typeof_string =
            kind == "binary_expression" && matches!(binop, "===" | "==" | "!==" | "!=") && {
                let left = self.unparen(self.nth(i, 0)?)?;
                self.op(left) == "typeof" && self.kind(self.unparen(self.nth(i, 1)?)?) == "string"
            };
        let canonical_equality = match binop {
            "===" | "==" => Some("=="),
            "!==" | "!=" => Some("!="),
            _ => None,
        };
        for &child in &self.children[i] {
            if kind == "new_expression"
                && self.kind(child) == "arguments"
                && self.named(child).is_empty()
            {
                continue;
            }
            let t = if self.kind(child) == "statement_block"
                && matches!(
                    kind,
                    "function_declaration" | "function_expression" | "arrow_function"
                ) {
                json!(["function_body", self.block(child, true)?])
            } else if typeof_string
                && canonical_equality.is_some()
                && matches!(self.kind(child), "===" | "==" | "!==" | "!=")
            {
                let equality = canonical_equality.unwrap();
                json!([equality, equality])
            } else {
                self.expr(child)?
            };
            terms.push(t);
        }
        Ok(Value::Array(terms))
    }
}

pub fn aperture(graph: &Value) -> Result<Value> {
    project(graph, false)
}

// The caller knows how the host loads the snapshot. A global named require
// or module by itself cannot establish a private CommonJS scope.
pub fn project(graph: &Value, commonjs: bool) -> Result<Value> {
    let view = View::new(graph, commonjs)?;
    let root = &view.nodes[0]["attrs"];
    let schema = root["schema"].as_str().ok_or("missing schema")?;
    let extractor = root["extractor"].as_str().ok_or("missing extractor")?;
    if schema != "ozagia.js-component/2" || extractor.is_empty() {
        return Err("unknown graph schema".into());
    }
    Ok(json!([
        schema,
        extractor,
        view.sequence(&view.named(0), false)?
    ]))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn graph() -> Value {
        json!({"nodes":[
            {"id":0,"type":"program","attrs":{"named":true,"schema":"ozagia.js-component/2","extractor":"test"}},
            {"id":1,"type":"expression_statement","attrs":{"ordered":0,"named":true}},
            {"id":2,"type":"identifier","attrs":{"ordered":0,"named":true,"token":"example"}}
        ],"edges":[{"src":0,"tgt":1,"type":"child","attrs":{"ordinal":0}},{"src":1,"tgt":2,"type":"child","attrs":{"ordinal":0}}]})
    }

    #[test]
    fn original_is_unchanged() {
        let source = graph();
        assert_eq!(
            aperture(&source).unwrap()[2],
            json!([["effect", ["identifier", "example"]]])
        );
        assert_eq!(source, graph());
    }

    #[test]
    fn reject_missing_and_invalid_links() {
        let mut g = graph();
        g["edges"][1]["src"] = json!(2);
        assert!(aperture(&g).is_err());
        let mut g = graph();
        g["nodes"][2]["attrs"]["symbol"] = json!(1);
        assert!(aperture(&g).is_err());
        let mut g = graph();
        g["nodes"][2]["attrs"]["ordered"] = json!(2);
        assert!(aperture(&g).is_err());
    }
}
