//! Conservative ownership classification for direct calls in an Ozagia syntax
//! graph.  Only `call_expression` nodes whose callee is an identifier bound to
//! a private declaration are reported.  A parameter is an external callback
//! supplied by the caller; a binding that is mutated or whose initializer is
//! not a unique local function is left unresolved rather than granted as
//! external.
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};

type Result<T> = std::result::Result<T, String>;

fn id(v: &Value) -> Result<usize> {
    v.as_u64()
        .and_then(|n| usize::try_from(n).ok())
        .ok_or_else(|| "invalid graph id".into())
}

struct View<'a> {
    nodes: &'a [Value],
    children: Vec<Vec<usize>>,
    parent: Vec<Option<usize>>,
    bindings: HashMap<usize, usize>,
    symbols: HashSet<usize>,
    writes: HashSet<usize>,
}

#[derive(Clone, Copy)]
enum Owner {
    Local,
    External,
    Unresolved,
}

impl Owner {
    fn as_str(self) -> &'static str {
        match self {
            Owner::Local => "local",
            Owner::External => "external",
            Owner::Unresolved => "unresolved",
        }
    }
}

impl<'a> View<'a> {
    fn new(graph: &'a Value) -> Result<Self> {
        let nodes = graph["nodes"].as_array().ok_or("missing nodes")?;
        if nodes.is_empty() || nodes.len() > 12000 || nodes[0]["type"] != "program" {
            return Err("unsupported graph root".into());
        }
        let n = nodes.len();
        let mut children = vec![Vec::new(); n];
        let mut parent = vec![None; n];
        let mut seen = HashSet::new();
        let mut bindings = HashMap::new();
        for edge in graph["edges"].as_array().ok_or("missing edges")? {
            let (s, t) = (id(&edge["src"])?, id(&edge["tgt"])?);
            if s >= n || t >= n {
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
                parent[t] = Some(s);
            }
        }
        if seen.len() + 1 != n {
            return Err("disconnected syntax".into());
        }
        let mut depth = vec![0; n];
        let mut symbols = HashSet::new();
        for (i, node) in nodes.iter().enumerate() {
            if id(&node["id"])? != i
                || !node["type"].is_string()
                || !node["attrs"]["named"].is_boolean()
            {
                return Err("bad node".into());
            }
            if node["attrs"]["private"] == true {
                symbols.insert(i);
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
        }
        for i in 0..n {
            let attrs = &nodes[i]["attrs"];
            if symbols.contains(&i) {
                if nodes[i]["type"] != "identifier" || id(&attrs["symbol"])? != i {
                    return Err("invalid declaration edge".into());
                }
            } else if let Some(&t) = bindings.get(&i) {
                if nodes[i]["type"] != "identifier"
                    || !symbols.contains(&t)
                    || id(&attrs["symbol"])? != t
                {
                    return Err("invalid declaration edge".into());
                }
            } else if !attrs["symbol"].is_null()
                || (children[i].is_empty() && !attrs["token"].is_string())
            {
                return Err("unbound token".into());
            }
        }
        if bindings.keys().any(|s| symbols.contains(s)) {
            return Err("ambiguous declaration".into());
        }
        let mut view = Self {
            nodes,
            children,
            parent,
            bindings,
            symbols,
            writes: HashSet::new(),
        };
        view.collect_writes()?;
        Ok(view)
    }

    fn kind(&self, i: usize) -> &str {
        self.nodes[i]["type"].as_str().unwrap()
    }

    fn field(&self, i: usize) -> &str {
        self.nodes[i]["attrs"]["field"].as_str().unwrap_or("")
    }

    fn named(&self, i: usize) -> Vec<usize> {
        self.children[i]
            .iter()
            .copied()
            .filter(|&n| self.nodes[n]["attrs"]["named"] == true)
            .collect()
    }

    fn nth_named(&self, i: usize, n: usize) -> Option<usize> {
        self.named(i).get(n).copied()
    }

    fn field_child(&self, i: usize, field: &str) -> Option<usize> {
        self.children[i]
            .iter()
            .copied()
            .find(|&n| self.field(n) == field)
    }

    fn unparen(&self, mut i: usize) -> usize {
        while self.kind(i) == "parenthesized_expression" {
            match self.nth_named(i, 0) {
                Some(inner) => i = inner,
                None => break,
            }
        }
        i
    }

    fn resolve_identifier(&self, i: usize) -> Option<usize> {
        if self.kind(i) != "identifier" {
            return None;
        }
        if self.symbols.contains(&i) {
            Some(i)
        } else {
            self.bindings.get(&i).copied()
        }
    }

    fn collect_writes(&mut self) -> Result<()> {
        let n = self.nodes.len();
        for i in 0..n {
            if matches!(
                self.kind(i),
                "assignment_expression"
                    | "augmented_assignment_expression"
                    | "update_expression"
            ) {
                let lhs = self
                    .field_child(i, "left")
                    .or_else(|| self.nth_named(i, 0))
                    .ok_or("missing write target")?;
                let lhs = self.unparen(lhs);
                if self.kind(lhs) == "identifier" {
                    if let Some(t) = self.resolve_identifier(lhs) {
                        self.writes.insert(t);
                    }
                } else if !matches!(
                    self.kind(lhs),
                    "member_expression" | "subscript_expression"
                ) {
                    return Err("complex write".into());
                }
            }
        }
        Ok(())
    }

    fn is_parameter(&self, decl: usize) -> bool {
        let mut cur = decl;
        for _ in 0..96 {
            let Some(p) = self.parent[cur] else {
                return false;
            };
            let pk = self.kind(p);
            if matches!(
                pk,
                "variable_declarator"
                    | "lexical_declaration"
                    | "variable_declaration"
                    | "catch_clause"
                    | "program"
            ) {
                return false;
            }
            if pk == "formal_parameters" {
                return true;
            }
            if matches!(
                pk,
                "function_declaration"
                    | "function_expression"
                    | "arrow_function"
                    | "generator_function"
                    | "generator_function_declaration"
                    | "method_definition"
            ) {
                let field = self.field(cur);
                return field == "parameter"
                    || field == "parameters"
                    || (pk == "arrow_function" && field != "body" && field != "name");
            }
            cur = p;
        }
        false
    }

    fn lexical_keyword(&self, i: usize) -> &str {
        if let Some(first) = self.children[i].first() {
            let k = self.kind(*first);
            if matches!(k, "const" | "let" | "var") {
                return k;
            }
        }
        for &c in &self.children[i] {
            let k = self.kind(c);
            if matches!(k, "const" | "let" | "var") {
                return k;
            }
        }
        ""
    }

    fn arrow_initializer(&self, decl: usize) -> Option<bool> {
        let declarator = self.parent[decl]?;
        if self.kind(declarator) != "variable_declarator" {
            return None;
        }
        let name = self
            .field_child(declarator, "name")
            .or_else(|| self.nth_named(declarator, 0));
        if name != Some(decl) {
            return Some(false);
        }
        let value = self
            .field_child(declarator, "value")
            .or_else(|| self.nth_named(declarator, 1));
        let Some(value) = value else {
            return Some(false);
        };
        let value = self.unparen(value);
        if self.kind(value) != "arrow_function" {
            return Some(false);
        }
        let decl_parent = self.parent[declarator]?;
        if self.kind(decl_parent) != "lexical_declaration" {
            return Some(false);
        }
        Some(matches!(self.lexical_keyword(decl_parent), "const" | "let"))
    }

    fn is_function_declaration_name(&self, decl: usize) -> bool {
        let Some(p) = self.parent[decl] else {
            return false;
        };
        if !matches!(
            self.kind(p),
            "function_declaration" | "generator_function_declaration"
        ) {
            return false;
        }
        let name = self
            .field_child(p, "name")
            .or_else(|| self.nth_named(p, 0));
        name == Some(decl)
    }

    fn classify_declaration(&self, decl: usize) -> (Owner, Option<usize>) {
        // A mutated binding no longer names a unique local callee.
        if self.writes.contains(&decl) {
            return (Owner::Unresolved, None);
        }
        if self.is_parameter(decl) {
            return (Owner::External, None);
        }
        if self.is_function_declaration_name(decl) {
            return (Owner::Local, Some(decl));
        }
        if let Some(true) = self.arrow_initializer(decl) {
            return (Owner::Local, Some(decl));
        }
        // Unknown initializers, mutable/non-lexical storage, destructuring,
        // and other ambiguous declarations are not promoted to external.
        (Owner::Unresolved, None)
    }

    fn calls(&self) -> Result<Value> {
        let mut calls = Vec::new();
        for site in 0..self.nodes.len() {
            if self.kind(site) != "call_expression" {
                continue;
            }
            let Some(callee) = self
                .field_child(site, "function")
                .or_else(|| self.nth_named(site, 0))
            else {
                continue;
            };
            let callee = self.unparen(callee);
            if self.kind(callee) != "identifier" {
                continue;
            }
            let Some(decl) = self.resolve_identifier(callee) else {
                continue;
            };
            if !self.symbols.contains(&decl) {
                continue;
            }
            let (owner, target) = self.classify_declaration(decl);
            calls.push(json!({
                "site": site,
                "owner": owner.as_str(),
                "target": target.map(|t| json!(t)).unwrap_or(Value::Null),
            }));
        }
        Ok(json!({ "calls": calls }))
    }
}

/// Analyse one Ozagia component graph and classify direct calls to private
/// identifier bindings.  Calls through public/free identifiers and member
/// callees are not reported and never receive an external grant.
pub fn analyze(graph: &Value) -> Result<Value> {
    let view = View::new(graph)?;
    view.calls()
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    struct Builder {
        nodes: Vec<Value>,
        edges: Vec<Value>,
        ordinals: HashMap<usize, usize>,
        cursor: usize,
    }

    impl Builder {
        fn new() -> Self {
            let mut b = Self {
                nodes: Vec::new(),
                edges: Vec::new(),
                ordinals: HashMap::new(),
                cursor: 0,
            };
            let id = b.raw_node(
                0,
                "program",
                true,
                "",
                None,
                json!({"schema": "ozagia.js-component/2", "extractor": "test"}),
            );
            assert_eq!(id, 0);
            b
        }

        fn raw_node(
            &mut self,
            parent: usize,
            kind: &str,
            named: bool,
            field: &str,
            token: Option<&str>,
            extra: Value,
        ) -> usize {
            let id = self.nodes.len();
            let is_root = parent == id;
            let ordinal = if is_root {
                0
            } else {
                let ordinal = *self.ordinals.get(&parent).unwrap_or(&0);
                self.ordinals.insert(parent, ordinal + 1);
                ordinal
            };
            let start = self.cursor;
            let len = token.map(|t| t.len()).unwrap_or(kind.len()).max(1);
            self.cursor += len;
            let end = self.cursor;
            let mut attrs = json!({
                "named": named,
                "ordered": ordinal,
                "field": field,
                "start": start,
                "end": end,
            });
            if let Some(t) = token {
                attrs["token"] = json!(t);
            }
            if let Some(obj) = extra.as_object() {
                for (k, v) in obj {
                    attrs[k] = v.clone();
                }
            }
            self.nodes
                .push(json!({"id": id, "type": kind, "attrs": attrs}));
            if !is_root {
                self.edges.push(json!({
                    "src": parent,
                    "type": if field.is_empty() { "child" } else { field },
                    "tgt": id,
                    "attrs": {"ordinal": ordinal},
                }));
            }
            id
        }

        fn node(&mut self, parent: usize, kind: &str, field: &str) -> usize {
            self.raw_node(parent, kind, true, field, None, json!({}))
        }

        fn leaf(&mut self, parent: usize, kind: &str, field: &str, token: &str) -> usize {
            self.raw_node(parent, kind, true, field, Some(token), json!({}))
        }

        fn token(&mut self, parent: usize, kind: &str, field: &str) -> usize {
            self.raw_node(parent, kind, false, field, Some(kind), json!({}))
        }

        fn decl(&mut self, parent: usize, field: &str) -> usize {
            let id = self.raw_node(
                parent,
                "identifier",
                true,
                field,
                None,
                json!({"private": true}),
            );
            self.nodes[id]["attrs"]["symbol"] = json!(id);
            id
        }

        fn private_use(&mut self, parent: usize, field: &str, decl_id: usize) -> usize {
            let id = self.raw_node(
                parent,
                "identifier",
                true,
                field,
                None,
                json!({"symbol": decl_id}),
            );
            self.edges.push(json!({
                "src": id,
                "type": "binds_to",
                "tgt": decl_id,
            }));
            id
        }

        fn public_ident(&mut self, parent: usize, field: &str, name: &str) -> usize {
            self.leaf(parent, "identifier", field, name)
        }

        fn finish(self) -> Value {
            json!({"nodes": self.nodes, "edges": self.edges})
        }
    }

    fn arrow_lexical(b: &mut Builder, parent: usize, keyword: &str) -> (usize, usize, usize) {
        let lex = b.node(parent, "lexical_declaration", "");
        b.token(lex, keyword, "");
        let declarator = b.node(lex, "variable_declarator", "");
        let name = b.decl(declarator, "name");
        let arrow = b.node(declarator, "arrow_function", "value");
        b.token(arrow, "=>", "");
        let _body = b.leaf(arrow, "statement_block", "body", "{}");
        (lex, name, arrow)
    }

    #[test]
    fn arrow_initializer_resolves_both_apply_sites_locally() {
        let mut b = Builder::new();
        let (_lex, apply_decl, _arrow) = arrow_lexical(&mut b, 0, "const");

        let stmt1 = b.node(0, "expression_statement", "");
        let call1 = b.node(stmt1, "call_expression", "");
        b.private_use(call1, "function", apply_decl);
        b.leaf(call1, "arguments", "arguments", "()");

        let stmt2 = b.node(0, "expression_statement", "");
        let call2 = b.node(stmt2, "call_expression", "");
        b.private_use(call2, "function", apply_decl);
        b.leaf(call2, "arguments", "arguments", "()");

        let graph = b.finish();
        let source = graph.clone();
        let result = analyze(&graph).unwrap();
        assert_eq!(
            result,
            json!({"calls": [
                {"site": call1, "owner": "local", "target": apply_decl},
                {"site": call2, "owner": "local", "target": apply_decl}
            ]})
        );
        assert_eq!(graph, source);
    }

    #[test]
    fn function_declaration_is_local_and_parameter_is_external() {
        let mut b = Builder::new();
        let func = b.node(0, "function_declaration", "");
        b.token(func, "function", "");
        let name = b.decl(func, "name");
        let params = b.node(func, "formal_parameters", "parameters");
        let parameter = b.decl(params, "parameter");
        let body = b.node(func, "statement_block", "body");

        // Local function declaration call.
        let stmt_local = b.node(body, "expression_statement", "");
        let call_local = b.node(stmt_local, "call_expression", "");
        b.private_use(call_local, "function", name);
        b.leaf(call_local, "arguments", "arguments", "()");

        // External callback parameter call (pager onChange).
        let stmt_external = b.node(body, "expression_statement", "");
        let call_external = b.node(stmt_external, "call_expression", "");
        b.private_use(call_external, "function", parameter);
        b.leaf(call_external, "arguments", "arguments", "()");

        let result = analyze(&b.finish()).unwrap();
        assert_eq!(
            result,
            json!({"calls": [
                {"site": call_local, "owner": "local", "target": name},
                {"site": call_external, "owner": "external", "target": null}
            ]})
        );
    }

    #[test]
    fn mutation_and_ambiguous_initializer_are_unresolved() {
        let mut b = Builder::new();
        let (_lex, f_decl, _arrow) = arrow_lexical(&mut b, 0, "let");
        let assign_stmt = b.node(0, "expression_statement", "");
        let assign = b.node(assign_stmt, "assignment_expression", "");
        b.private_use(assign, "left", f_decl);
        b.token(assign, "=", "operator");
        b.public_ident(assign, "right", "other");
        let call_stmt = b.node(0, "expression_statement", "");
        let call_site = b.node(call_stmt, "call_expression", "");
        b.private_use(call_site, "function", f_decl);
        b.leaf(call_site, "arguments", "arguments", "()");

        // const ambiguous = cond ? one : two; ambiguous();
        let lex = b.node(0, "lexical_declaration", "");
        b.token(lex, "const", "");
        let declarator = b.node(lex, "variable_declarator", "");
        let ambiguous = b.decl(declarator, "name");
        let conditional = b.node(declarator, "ternary_expression", "value");
        b.public_ident(conditional, "condition", "cond");
        b.public_ident(conditional, "consequence", "one");
        b.public_ident(conditional, "alternative", "two");
        let stmt2 = b.node(0, "expression_statement", "");
        let call2 = b.node(stmt2, "call_expression", "");
        b.private_use(call2, "function", ambiguous);
        b.leaf(call2, "arguments", "arguments", "()");

        let result = analyze(&b.finish()).unwrap();
        assert_eq!(
            result,
            json!({"calls": [
                {"site": call_site, "owner": "unresolved", "target": null},
                {"site": call2, "owner": "unresolved", "target": null}
            ]})
        );
    }

    #[test]
    fn public_and_member_callees_are_not_reported_or_granted_external() {
        let mut b = Builder::new();
        let (_lex, local_decl, _arrow) = arrow_lexical(&mut b, 0, "const");

        let stmt_public = b.node(0, "expression_statement", "");
        let call_public = b.node(stmt_public, "call_expression", "");
        b.public_ident(call_public, "function", "fetch");
        b.leaf(call_public, "arguments", "arguments", "()");

        let stmt_member = b.node(0, "expression_statement", "");
        let call_member = b.node(stmt_member, "call_expression", "");
        let member = b.node(call_member, "member_expression", "function");
        b.private_use(member, "object", local_decl);
        b.leaf(member, "property_identifier", "property", "apply");
        b.leaf(call_member, "arguments", "arguments", "()");

        let stmt_local = b.node(0, "expression_statement", "");
        let call_local = b.node(stmt_local, "call_expression", "");
        b.private_use(call_local, "function", local_decl);
        b.leaf(call_local, "arguments", "arguments", "()");

        let result = analyze(&b.finish()).unwrap();
        assert_eq!(
            result,
            json!({"calls": [
                {"site": call_local, "owner": "local", "target": local_decl}
            ]})
        );
    }

    #[test]
    fn validates_syntax_edges_and_bindings() {
        let mut b = Builder::new();
        let stmt = b.node(0, "expression_statement", "");
        let call = b.node(stmt, "call_expression", "");
        let public = b.public_ident(call, "function", "fetch");
        let _ = public;
        let mut graph = b.finish();
        graph["edges"][0]["attrs"]["ordinal"] = json!(4);
        assert!(analyze(&graph).is_err());

        let mut b = Builder::new();
        let stmt = b.node(0, "expression_statement", "");
        let call = b.node(stmt, "call_expression", "");
        let public = b.public_ident(call, "function", "fetch");
        let bad = b.private_use(call, "arguments", public);
        let _ = bad;
        let graph = b.finish();
        assert!(analyze(&graph).is_err());
    }
}
