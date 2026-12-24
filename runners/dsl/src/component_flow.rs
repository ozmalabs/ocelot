//! Diagnostic lexical and effect facts over an Ozagia component graph.
//!
//! This module is deliberately read-only and diagnostic.  It consumes the
//! ordered syntax graph (`nodes`, tree edges and `binds_to` edges) and emits
//! counts plus facts carrying the graph's local source-node IDs and spans.
//! It does not choose candidate matches, compare files, or treat node IDs as
//! meaningful across graph snapshots.  The same graph produces the same facts
//! regardless of how a caller later chooses to aperture/view it.
//!
//! Ambiguous or unsupported constructs are reported as `unsupported` /
//! `dynamic` flags rather than silently guessed.  In particular:
//! - lexical definitions/uses come from declaration positions and `binds_to`
//!   (or `symbol`) links; public/free names are kept in `free_uses`;
//! - assignment to an identifier is a binding write, while `a.x = ...` and
//!   `a[k] = ...` are member writes that only read the base object;
//! - uses inside a nested function that resolve to an outer lexical binding
//!   are aggregated as closure captures;
//! - calls, DOM/network/storage/throw/callback events are emitted in source
//!   order with branch-scope paths;
//! - computed/dynamic callees, `eval`/`Function`/`require`/dynamic import,
//!   destructuring, module syntax and unsupported control-flow constructs are
//!   flagged conservatively.

use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet, HashMap};

type Result<T> = std::result::Result<T, String>;

const MAX_NODES: usize = 12000;
const MAX_DEPTH: usize = 96;

const CALLBACK_METHODS: &[&str] = &[
    "addEventListener",
    "removeEventListener",
    "setTimeout",
    "setInterval",
    "setImmediate",
    "queueMicrotask",
    "requestAnimationFrame",
    "then",
    "catch",
    "finally",
    "map",
    "filter",
    "reduce",
    "reduceRight",
    "forEach",
    "some",
    "every",
    "find",
    "findIndex",
    "flatMap",
    "sort",
    "replace",
    "Promise",
    "MutationObserver",
    "IntersectionObserver",
    "ResizeObserver",
    "on",
    "once",
    "subscribe",
];

const CALLBACK_FUNCTIONS: &[&str] = &[
    "setTimeout",
    "setInterval",
    "setImmediate",
    "queueMicrotask",
    "requestAnimationFrame",
    "Promise",
];

const DOM_NAMES: &[&str] = &[
    "querySelector",
    "querySelectorAll",
    "getElementById",
    "getElementsByClassName",
    "getElementsByTagName",
    "getElementsByName",
    "createElement",
    "createElementNS",
    "createTextNode",
    "createDocumentFragment",
    "createComment",
    "createRange",
    "createTreeWalker",
    "appendChild",
    "removeChild",
    "replaceChild",
    "insertBefore",
    "append",
    "prepend",
    "after",
    "before",
    "remove",
    "replaceWith",
    "cloneNode",
    "contains",
    "matches",
    "closest",
    "addEventListener",
    "removeEventListener",
    "dispatchEvent",
    "setAttribute",
    "getAttribute",
    "removeAttribute",
    "hasAttribute",
    "toggleAttribute",
    "classList",
    "className",
    "innerHTML",
    "outerHTML",
    "textContent",
    "innerText",
    "style",
    "value",
    "checked",
    "focus",
    "blur",
    "click",
    "submit",
    "reset",
    "preventDefault",
    "stopPropagation",
    "scrollIntoView",
    "scrollTo",
    "scrollBy",
    "getBoundingClientRect",
    "getComputedStyle",
    "body",
    "head",
    "documentElement",
    "cookie",
    "MutationObserver",
    "IntersectionObserver",
    "ResizeObserver",
    "CustomEvent",
    "Event",
    "DOMParser",
    "HTMLElement",
    "HTMLInputElement",
    "Element",
    "Node",
];

/// DOM APIs whose return value is itself a DOM object.  Used only for
/// receiver provenance: a `.value` access is DOM only when its receiver is
/// proven to come from one of these (or from `document`).
const DOM_RETURNING_NAMES: &[&str] = &[
    "querySelector",
    "querySelectorAll",
    "getElementById",
    "getElementsByClassName",
    "getElementsByTagName",
    "getElementsByName",
    "createElement",
    "createElementNS",
    "createTextNode",
    "createDocumentFragment",
    "createComment",
    "createRange",
    "createTreeWalker",
    "cloneNode",
    "closest",
    "appendChild",
    "insertBefore",
    "replaceChild",
    "removeChild",
];

/// Property names that are too common outside the DOM to infer DOM-ness
/// from the name alone.  These require a DOM-proven receiver.
fn receiver_sensitive_dom_name(name: &str) -> bool {
    matches!(name, "value")
}

/// DOM member properties whose value is a primitive/string rather than a
/// further DOM receiver (so chaining through them loses DOM provenance).
fn dom_primitive_member_name(name: &str) -> bool {
    matches!(
        name,
        "value"
            | "checked"
            | "id"
            | "textContent"
            | "innerHTML"
            | "outerHTML"
            | "innerText"
            | "className"
            | "tagName"
            | "nodeName"
            | "length"
            | "href"
            | "src"
    )
}

const UNSUPPORTED_KINDS: &[(&str, &str)] = &[
    ("with_statement", "with_statement"),
    ("labeled_statement", "labeled_statement"),
    ("switch_statement", "switch_statement"),
    ("try_statement", "try_statement"),
    ("generator_function", "generator_function"),
    ("generator_function_declaration", "generator_function"),
    ("yield_expression", "yield_expression"),
    ("await_expression", "await_expression"),
    ("import_statement", "module_import"),
    ("export_statement", "module_export"),
    ("tagged_template_expression", "tagged_template_expression"),
    ("enum_declaration", "unsupported_declaration"),
    ("internal_module", "unsupported_declaration"),
    ("module", "unsupported_declaration"),
    ("using_declaration", "unsupported_declaration"),
    ("ambient_declaration", "unsupported_declaration"),
    ("type_alias_declaration", "unsupported_declaration"),
    ("interface_declaration", "unsupported_declaration"),
    ("object_pattern", "destructuring_pattern"),
    ("array_pattern", "destructuring_pattern"),
    (
        "shorthand_property_identifier_pattern",
        "destructuring_pattern",
    ),
    ("ERROR", "syntax_error_node"),
    ("jsx_element", "jsx"),
    ("jsx_self_closing_element", "jsx"),
    ("debugger_statement", "debugger_statement"),
];

#[derive(Clone, Debug)]
struct Node {
    id: usize,
    kind: String,
    named: bool,
    ordered: usize,
    field: String,
    start: usize,
    end: usize,
    token: Option<String>,
    symbol: Option<usize>,
    private: bool,
}

#[derive(Clone, Debug)]
struct Child {
    idx: usize,
    ordinal: usize,
    field: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum ScopeKind {
    Program,
    Function,
    Block,
    For,
    Catch,
    Switch,
    Class,
}

#[derive(Clone, Debug)]
struct Scope {
    source_id: usize,
    kind: ScopeKind,
    parent: Option<usize>,
    function_depth: usize,
}

#[derive(Clone, Debug)]
struct Def {
    node_idx: usize,
    source_id: usize,
    kind: String,
    storage: Option<String>,
    scope: usize,
    private: bool,
}

#[derive(Clone, Debug)]
struct BranchFrame {
    scope_id: usize,
}

#[derive(Clone, Debug)]
struct Segment {
    token: Option<String>,
    private: bool,
    decl_id: Option<usize>,
    is_property: bool,
    computed: bool,
}

#[derive(Clone, Debug)]
struct PathInfo {
    segments: Vec<Segment>,
    dynamic: bool,
    display: String,
    /// Whether this expression evaluates to a DOM value (for receiver
    /// provenance of ambiguous DOM property names such as `.value`).
    is_dom: bool,
    /// Whether the receiver of the last property segment is a DOM value.
    receiver_is_dom: bool,
}

#[derive(Clone, Debug)]
struct WriteEffect {
    source_id: usize,
    start: usize,
    end: usize,
    scope_id: usize,
    categories: BTreeSet<String>,
}

struct EffectRecord {
    start: usize,
    order: usize,
    value: Value,
}

struct Analysis {
    nodes: Vec<Node>,
    index: HashMap<usize, usize>,
    children: Vec<Vec<Child>>,
    parent: Vec<Option<usize>>,
    parent_field: Vec<String>,
    bindings: HashMap<usize, usize>,
    edge_count: usize,
    root: usize,

    scopes: Vec<Scope>,
    node_scope: Vec<Option<usize>>,
    defs: Vec<Option<Def>>,
    use_target: Vec<Option<usize>>,
    function_nodes: Vec<usize>,
    function_scope_for: HashMap<usize, usize>,
    /// Definition source_id -> proven DOM receiver provenance.
    dom_bindings: HashMap<usize, bool>,

    branch_stack: Vec<BranchFrame>,
    branch_scopes: Vec<Value>,
    effect_records: Vec<EffectRecord>,
    effect_order: usize,

    uses: Vec<Value>,
    use_records: Vec<(usize, usize)>,
    free_uses: Vec<Value>,
    binding_writes: Vec<Value>,
    member_writes: Vec<Value>,
    unsupported_flags: Vec<Value>,
    dynamic_flags: Vec<Value>,
    seen_unsupported: BTreeSet<(usize, String)>,
    seen_dynamic: BTreeSet<(usize, String)>,
}

fn parse_usize(value: &Value, what: &str) -> Result<usize> {
    value
        .as_u64()
        .and_then(|n| usize::try_from(n).ok())
        .ok_or_else(|| format!("invalid {what}"))
}

fn optional_usize(attrs: &serde_json::Map<String, Value>, key: &str) -> Result<Option<usize>> {
    match attrs.get(key) {
        None | Some(Value::Null) => Ok(None),
        Some(v) => Ok(Some(parse_usize(v, key)?)),
    }
}

fn optional_bool(attrs: &serde_json::Map<String, Value>, key: &str) -> Result<bool> {
    match attrs.get(key) {
        None | Some(Value::Null) => Ok(false),
        Some(Value::Bool(v)) => Ok(*v),
        Some(_) => Err(format!("invalid {key}")),
    }
}

fn parse_node(value: &Value, pos: usize) -> Result<Node> {
    let obj = value
        .as_object()
        .ok_or_else(|| format!("nodes[{pos}] is not an object"))?;
    let id = parse_usize(
        obj.get("id")
            .ok_or_else(|| format!("nodes[{pos}].id missing"))?,
        "graph id",
    )?;
    let kind = obj
        .get("type")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| format!("nodes[{pos}].type invalid"))?
        .to_string();
    let attrs = obj
        .get("attrs")
        .and_then(Value::as_object)
        .ok_or_else(|| format!("nodes[{pos}].attrs missing"))?;
    let named = attrs
        .get("named")
        .and_then(Value::as_bool)
        .ok_or_else(|| format!("nodes[{pos}].attrs.named invalid"))?;
    let ordered = parse_usize(
        attrs
            .get("ordered")
            .ok_or_else(|| format!("nodes[{pos}].attrs.ordered missing"))?,
        "ordinal",
    )?;
    let field = match attrs.get("field") {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => s.clone(),
        Some(_) => return Err(format!("nodes[{pos}].attrs.field invalid")),
    };
    let start = optional_usize(attrs, "start")?.unwrap_or(0);
    let end = optional_usize(attrs, "end")?.unwrap_or(start);
    if end < start {
        return Err(format!("nodes[{pos}].attrs span invalid"));
    }
    let token = match attrs.get("token") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) => Some(s.clone()),
        Some(_) => return Err(format!("nodes[{pos}].attrs.token invalid")),
    };
    let symbol = optional_usize(attrs, "symbol")?;
    let private = optional_bool(attrs, "private")?;
    Ok(Node {
        id,
        kind,
        named,
        ordered,
        field,
        start,
        end,
        token,
        symbol,
        private,
    })
}

impl Analysis {
    fn parse(graph: &Value) -> Result<Self> {
        let root_obj = graph
            .as_object()
            .ok_or_else(|| "graph is not an object".to_string())?;
        let raw_nodes = root_obj
            .get("nodes")
            .and_then(Value::as_array)
            .ok_or_else(|| "missing nodes".to_string())?;
        if raw_nodes.is_empty() {
            return Err("missing nodes".into());
        }
        if raw_nodes.len() > MAX_NODES {
            return Err("graph budget exceeded".into());
        }
        let mut nodes = Vec::with_capacity(raw_nodes.len());
        let mut index = HashMap::new();
        for (pos, raw) in raw_nodes.iter().enumerate() {
            let node = parse_node(raw, pos)?;
            if index.insert(node.id, pos).is_some() {
                return Err("duplicate graph id".into());
            }
            nodes.push(node);
        }
        if nodes[0].kind != "program" {
            return Err("unsupported graph root".into());
        }
        let n = nodes.len();
        let mut children: Vec<Vec<Child>> = vec![Vec::new(); n];
        let mut parent: Vec<Option<usize>> = vec![None; n];
        let mut parent_field: Vec<String> = vec![String::new(); n];
        let mut bindings = HashMap::new();
        let raw_edges = root_obj
            .get("edges")
            .and_then(Value::as_array)
            .ok_or_else(|| "missing edges".to_string())?;
        let mut edge_count = 0usize;
        for edge in raw_edges {
            let obj = edge
                .as_object()
                .ok_or_else(|| "edge is not an object".to_string())?;
            let src_id = parse_usize(
                obj.get("src")
                    .ok_or_else(|| "edge src missing".to_string())?,
                "edge src",
            )?;
            let tgt_id = parse_usize(
                obj.get("tgt")
                    .ok_or_else(|| "edge tgt missing".to_string())?,
                "edge tgt",
            )?;
            let edge_type = obj
                .get("type")
                .and_then(Value::as_str)
                .filter(|s| !s.is_empty())
                .ok_or_else(|| "edge type invalid".to_string())?
                .to_string();
            let s = *index
                .get(&src_id)
                .ok_or_else(|| "bad endpoint".to_string())?;
            let t = *index
                .get(&tgt_id)
                .ok_or_else(|| "bad endpoint".to_string())?;
            if edge_type == "binds_to" {
                if bindings.insert(s, t).is_some() {
                    return Err("duplicate binding".into());
                }
                edge_count += 1;
                continue;
            }
            let edge_ordinal = match obj.get("attrs") {
                None | Some(Value::Null) => None,
                Some(Value::Object(attrs)) => match attrs.get("ordinal") {
                    None | Some(Value::Null) => None,
                    Some(v) => Some(parse_usize(v, "edge ordinal")?),
                },
                Some(_) => return Err("edge attrs invalid".into()),
            };
            let _ = edge_ordinal;
            if parent[t].is_some() {
                return Err("expected ordered syntax tree".into());
            }
            if t == 0 {
                return Err("expected ordered syntax tree".into());
            }
            let field = if !nodes[t].field.is_empty() {
                nodes[t].field.clone()
            } else if edge_type != "child" {
                edge_type
            } else {
                String::new()
            };
            if nodes[t].field.is_empty() {
                nodes[t].field = field.clone();
            }
            parent[t] = Some(s);
            parent_field[t] = field.clone();
            children[s].push(Child {
                idx: t,
                ordinal: nodes[t].ordered,
                field,
            });
            edge_count += 1;
        }
        if nodes[0].symbol.is_some() || nodes[0].private {
            // Root is a program node, not an identifier; leave normal validation
            // below to report this consistently.
        }
        for list in &mut children {
            list.sort_by_key(|c| (c.ordinal, nodes[c.idx].id));
            for (k, child) in list.iter().enumerate() {
                if child.ordinal != k {
                    return Err("invalid ordinal".into());
                }
            }
        }
        // Reachability, single-root and depth validation without recursion.
        let mut seen = vec![false; n];
        let mut stack = vec![(0usize, 0usize)];
        let mut seen_count = 0usize;
        while let Some((i, depth)) = stack.pop() {
            if seen[i] {
                return Err("expected ordered syntax tree".into());
            }
            seen[i] = true;
            seen_count += 1;
            if depth > MAX_DEPTH {
                return Err("depth limit".into());
            }
            for child in &children[i] {
                stack.push((child.idx, depth + 1));
            }
        }
        if seen_count != n {
            return Err("disconnected syntax".into());
        }
        Ok(Self {
            nodes,
            index,
            children,
            parent,
            parent_field,
            bindings,
            edge_count,
            root: 0,
            scopes: Vec::new(),
            node_scope: vec![None; n],
            defs: vec![None; n],
            use_target: vec![None; n],
            function_nodes: Vec::new(),
            function_scope_for: HashMap::new(),
            dom_bindings: HashMap::new(),
            branch_stack: Vec::new(),
            branch_scopes: Vec::new(),
            effect_records: Vec::new(),
            effect_order: 0,
            uses: Vec::new(),
            use_records: Vec::new(),
            free_uses: Vec::new(),
            binding_writes: Vec::new(),
            member_writes: Vec::new(),
            unsupported_flags: Vec::new(),
            dynamic_flags: Vec::new(),
            seen_unsupported: BTreeSet::new(),
            seen_dynamic: BTreeSet::new(),
        })
    }

    fn kind(&self, idx: usize) -> &str {
        &self.nodes[idx].kind
    }

    fn named_children(&self, idx: usize) -> Vec<usize> {
        self.children[idx]
            .iter()
            .filter(|c| self.nodes[c.idx].named)
            .map(|c| c.idx)
            .collect()
    }

    fn field_child(&self, idx: usize, field: &str) -> Option<usize> {
        self.children[idx]
            .iter()
            .find(|c| !c.field.is_empty() && c.field == field)
            .map(|c| c.idx)
    }

    fn nth_named(&self, idx: usize, n: usize) -> Option<usize> {
        self.named_children(idx).get(n).copied()
    }

    fn leaf_text(&self, idx: usize) -> Option<&str> {
        if let Some(token) = &self.nodes[idx].token {
            return Some(token.as_str());
        }
        if !self.nodes[idx].named {
            return Some(self.nodes[idx].kind.as_str());
        }
        None
    }

    fn operator_text(&self, idx: usize) -> String {
        if let Some(child) = self.children[idx].iter().find(|c| c.field == "operator") {
            return self
                .leaf_text(child.idx)
                .unwrap_or(&self.nodes[child.idx].kind)
                .to_string();
        }
        for child in &self.children[idx] {
            let text = self
                .leaf_text(child.idx)
                .unwrap_or(&self.nodes[child.idx].kind);
            if matches!(
                text,
                "=" | "+="
                    | "-="
                    | "*="
                    | "/="
                    | "%="
                    | "**="
                    | "<<="
                    | ">>="
                    | ">>>="
                    | "&="
                    | "|="
                    | "^="
                    | "&&="
                    | "||="
                    | "??="
                    | "++"
                    | "--"
                    | "&&"
                    | "||"
                    | "??"
                    | "+"
                    | "-"
                    | "*"
                    | "/"
                    | "%"
                    | "**"
                    | "=="
                    | "==="
                    | "!="
                    | "!=="
                    | "<"
                    | ">"
                    | "<="
                    | ">="
                    | "&"
                    | "|"
                    | "^"
                    | "<<"
                    | ">>"
                    | ">>>"
                    | "in"
                    | "instanceof"
            ) {
                return text.to_string();
            }
        }
        String::new()
    }

    fn declaration_keyword(&self, idx: usize) -> Option<String> {
        for child in &self.children[idx] {
            let text = self
                .leaf_text(child.idx)
                .unwrap_or(&self.nodes[child.idx].kind);
            if matches!(text, "const" | "let" | "var") {
                return Some(text.to_string());
            }
        }
        match self.kind(idx) {
            "variable_declaration" => Some("var".into()),
            "lexical_declaration" => None,
            _ => None,
        }
    }

    fn unwrap_paren(&self, mut idx: usize) -> usize {
        let mut guard = 0usize;
        while self.kind(idx) == "parenthesized_expression" && guard < MAX_DEPTH {
            guard += 1;
            if let Some(inner) = self.nth_named(idx, 0) {
                idx = inner;
            } else {
                break;
            }
        }
        idx
    }

    fn new_scope(
        &mut self,
        kind: ScopeKind,
        source_id: usize,
        parent: Option<usize>,
        _node_idx: Option<usize>,
    ) -> usize {
        let parent_depth = parent.map(|p| self.scopes[p].function_depth).unwrap_or(0);
        let function_depth = parent_depth + usize::from(kind == ScopeKind::Function);
        let idx = self.scopes.len();
        self.scopes.push(Scope {
            source_id,
            kind,
            parent,
            function_depth,
        });
        idx
    }

    fn nearest_function_scope(&self, mut scope: usize) -> usize {
        loop {
            let s = &self.scopes[scope];
            if matches!(s.kind, ScopeKind::Function | ScopeKind::Program) {
                return scope;
            }
            match s.parent {
                Some(p) => scope = p,
                None => return scope,
            }
        }
    }

    fn is_function_kind(kind: &str) -> bool {
        matches!(
            kind,
            "function_declaration"
                | "function_expression"
                | "arrow_function"
                | "generator_function"
                | "generator_function_declaration"
                | "method_definition"
                | "class_static_block"
        )
    }

    fn is_function_body(&self, idx: usize) -> bool {
        if let Some(parent) = self.parent[idx] {
            if Self::is_function_kind(self.kind(parent))
                && (self.parent_field[idx] == "body"
                    || self.parent_field[idx].is_empty()
                    || self.kind(parent) == "class_static_block")
            {
                return true;
            }
        }
        false
    }

    fn register_def(&mut self, idx: usize, kind: &str, storage: Option<String>, scope: usize) {
        self.node_scope[idx] = Some(scope);
        if self.defs[idx].is_none() {
            self.defs[idx] = Some(Def {
                node_idx: idx,
                source_id: self.nodes[idx].id,
                kind: kind.to_string(),
                storage,
                scope,
                private: false,
            });
        }
    }

    fn register_pattern(
        &mut self,
        idx: usize,
        kind: &str,
        storage: &Option<String>,
        target_scope: usize,
        expr_scope: usize,
    ) {
        self.node_scope[idx] = Some(target_scope);
        let k = self.kind(idx).to_string();
        match k.as_str() {
            "identifier" => {
                self.register_def(idx, kind, storage.clone(), target_scope);
            }
            "shorthand_property_identifier_pattern" => {
                self.register_def(idx, kind, storage.clone(), target_scope);
            }
            "parenthesized_pattern" => {
                for c in self.named_children(idx) {
                    self.register_pattern(c, kind, storage, target_scope, expr_scope);
                }
            }
            "rest_pattern" => {
                for c in self.named_children(idx) {
                    self.register_pattern(c, kind, storage, target_scope, expr_scope);
                }
            }
            "assignment_pattern" => {
                let left = self
                    .field_child(idx, "left")
                    .or_else(|| self.nth_named(idx, 0));
                let right = self
                    .field_child(idx, "right")
                    .or_else(|| self.nth_named(idx, 1));
                if let Some(left) = left {
                    self.register_pattern(left, kind, storage, target_scope, expr_scope);
                }
                if let Some(right) = right {
                    self.walk_scope(right, expr_scope);
                }
            }
            "object_pattern" => {
                for c in self.named_children(idx) {
                    let ck = self.kind(c).to_string();
                    match ck.as_str() {
                        "pair_pattern" => {
                            if let Some(key) = self.field_child(c, "key") {
                                if self.kind(key) == "computed_property_name" {
                                    self.walk_scope(key, expr_scope);
                                }
                            }
                            if let Some(value) = self
                                .field_child(c, "value")
                                .or_else(|| self.nth_named(c, 1))
                            {
                                self.register_pattern(
                                    value,
                                    kind,
                                    storage,
                                    target_scope,
                                    expr_scope,
                                );
                            }
                        }
                        "object_assignment_pattern" => {
                            let named = self.named_children(c);
                            if let Some(&first) = named.first() {
                                self.register_pattern(
                                    first,
                                    kind,
                                    storage,
                                    target_scope,
                                    expr_scope,
                                );
                                for &rest in named.iter().skip(1) {
                                    self.walk_scope(rest, expr_scope);
                                }
                            }
                        }
                        _ => self.register_pattern(c, kind, storage, target_scope, expr_scope),
                    }
                }
            }
            "array_pattern" => {
                for c in self.named_children(idx) {
                    self.register_pattern(c, kind, storage, target_scope, expr_scope);
                }
            }
            "pair_pattern" => {
                if let Some(key) = self.field_child(idx, "key") {
                    if self.kind(key) == "computed_property_name" {
                        self.walk_scope(key, expr_scope);
                    }
                }
                if let Some(value) = self
                    .field_child(idx, "value")
                    .or_else(|| self.nth_named(idx, 1))
                {
                    self.register_pattern(value, kind, storage, target_scope, expr_scope);
                }
            }
            "object_assignment_pattern" => {
                let named = self.named_children(idx);
                if let Some(&first) = named.first() {
                    self.register_pattern(first, kind, storage, target_scope, expr_scope);
                    for &rest in named.iter().skip(1) {
                        self.walk_scope(rest, expr_scope);
                    }
                }
            }
            "required_parameter" | "optional_parameter" => {
                let pattern = self.field_child(idx, "pattern").or_else(|| {
                    self.named_children(idx)
                        .into_iter()
                        .find(|&c| self.kind(c) != "type_annotation")
                });
                if let Some(pattern) = pattern {
                    self.register_pattern(pattern, kind, storage, target_scope, expr_scope);
                }
                if let Some(value) = self.field_child(idx, "value") {
                    self.walk_scope(value, expr_scope);
                }
            }
            _ => {
                for c in self.named_children(idx) {
                    let ck = self.kind(c).to_string();
                    if matches!(
                        ck.as_str(),
                        "identifier"
                            | "object_pattern"
                            | "array_pattern"
                            | "assignment_pattern"
                            | "rest_pattern"
                            | "pair_pattern"
                            | "object_assignment_pattern"
                            | "shorthand_property_identifier_pattern"
                            | "parenthesized_pattern"
                    ) {
                        self.register_pattern(c, kind, storage, target_scope, expr_scope);
                    } else {
                        self.walk_scope(c, expr_scope);
                    }
                }
            }
        }
    }

    fn register_parameter(&mut self, idx: usize, func_scope: usize) {
        let k = self.kind(idx).to_string();
        self.node_scope[idx] = Some(func_scope);
        match k.as_str() {
            "required_parameter" | "optional_parameter" => {
                let pattern = self.field_child(idx, "pattern").or_else(|| {
                    self.named_children(idx)
                        .into_iter()
                        .find(|&c| self.kind(c) != "type_annotation")
                });
                if let Some(pattern) = pattern {
                    self.register_pattern(pattern, "parameter", &None, func_scope, func_scope);
                }
                if let Some(value) = self.field_child(idx, "value") {
                    self.walk_scope(value, func_scope);
                }
                for c in self.named_children(idx) {
                    if Some(c) != pattern && Some(c) != self.field_child(idx, "value") {
                        self.walk_scope(c, func_scope);
                    }
                }
            }
            "type_annotation" => {
                // Types do not bind runtime names.  Walk for nested scopes only.
                for c in self.named_children(idx) {
                    self.walk_scope(c, func_scope);
                }
            }
            "assignment_pattern" => {
                let left = self
                    .field_child(idx, "left")
                    .or_else(|| self.nth_named(idx, 0));
                let right = self
                    .field_child(idx, "right")
                    .or_else(|| self.nth_named(idx, 1));
                if let Some(left) = left {
                    self.register_pattern(left, "parameter", &None, func_scope, func_scope);
                }
                if let Some(right) = right {
                    self.walk_scope(right, func_scope);
                }
            }
            _ => self.register_pattern(idx, "parameter", &None, func_scope, func_scope),
        }
    }

    fn register_parameters(&mut self, idx: usize, func_scope: usize) {
        self.node_scope[idx] = Some(func_scope);
        if self.kind(idx) == "formal_parameters" {
            for c in self.named_children(idx) {
                self.register_parameter(c, func_scope);
            }
        } else {
            self.register_parameter(idx, func_scope);
        }
    }

    fn walk_function(&mut self, idx: usize, scope: usize) {
        self.node_scope[idx] = Some(scope);
        let kind = self.kind(idx).to_string();
        let named = self.named_children(idx);
        let name_child = self.field_child(idx, "name");
        let params_child = self
            .field_child(idx, "parameters")
            .or_else(|| self.field_child(idx, "parameter"))
            .or_else(|| {
                named
                    .iter()
                    .copied()
                    .find(|&c| self.kind(c) == "formal_parameters")
            });
        let body_child = self.field_child(idx, "body").or_else(|| {
            named
                .iter()
                .copied()
                .find(|&c| self.kind(c) == "statement_block")
        });
        let func_scope = self.new_scope(
            ScopeKind::Function,
            self.nodes[idx].id,
            Some(scope),
            Some(idx),
        );
        self.function_scope_for.insert(idx, func_scope);
        self.function_nodes.push(idx);
        for c in named {
            if Some(c) == name_child {
                let ck = self.kind(c).to_string();
                if matches!(
                    kind.as_str(),
                    "function_declaration" | "generator_function_declaration"
                ) && ck == "identifier"
                {
                    let k = if kind.contains("generator") {
                        "generator_function"
                    } else {
                        "function"
                    };
                    self.register_def(c, k, None, scope);
                } else if matches!(kind.as_str(), "function_expression" | "generator_function")
                    && ck == "identifier"
                {
                    self.register_def(c, "function_name", None, func_scope);
                } else {
                    self.walk_scope(c, scope);
                }
            } else if Some(c) == params_child || self.kind(c) == "formal_parameters" {
                self.register_parameters(c, func_scope);
            } else if Some(c) == body_child && self.kind(c) == "statement_block" {
                self.walk_scope(c, func_scope);
            } else {
                self.walk_scope(c, func_scope);
            }
        }
    }

    fn walk_scope(&mut self, idx: usize, scope: usize) {
        if self.node_scope[idx].is_some() && self.node_scope[idx] != Some(scope) {
            // A node is normally visited once; keep the first lexical scope.
        }
        self.node_scope[idx] = Some(scope);
        let kind = self.kind(idx).to_string();
        match kind.as_str() {
            "program" => {
                for c in self.named_children(idx) {
                    self.walk_scope(c, scope);
                }
            }
            "function_declaration"
            | "function_expression"
            | "arrow_function"
            | "generator_function"
            | "generator_function_declaration"
            | "method_definition"
            | "class_static_block" => {
                self.walk_function(idx, scope);
            }
            "statement_block" => {
                if self.is_function_body(idx) {
                    for c in self.named_children(idx) {
                        self.walk_scope(c, scope);
                    }
                } else {
                    let block_scope = self.new_scope(
                        ScopeKind::Block,
                        self.nodes[idx].id,
                        Some(scope),
                        Some(idx),
                    );
                    for c in self.named_children(idx) {
                        self.walk_scope(c, block_scope);
                    }
                }
            }
            "class_declaration" | "class_expression" | "class" => {
                let named = self.named_children(idx);
                let name_child = self.field_child(idx, "name");
                let class_scope =
                    self.new_scope(ScopeKind::Class, self.nodes[idx].id, Some(scope), Some(idx));
                for c in named {
                    if Some(c) == name_child && self.kind(c) == "identifier" {
                        if kind == "class_declaration" {
                            self.register_def(c, "class", None, scope);
                        } else {
                            self.register_def(c, "class_name", None, class_scope);
                        }
                    } else {
                        self.walk_scope(c, class_scope);
                    }
                }
            }
            "lexical_declaration" | "variable_declaration" => {
                let storage = self.declaration_keyword(idx).or_else(|| {
                    if kind == "variable_declaration" {
                        Some("var".into())
                    } else {
                        None
                    }
                });
                let target_scope = if storage.as_deref() == Some("var") {
                    self.nearest_function_scope(scope)
                } else {
                    scope
                };
                for c in self.named_children(idx) {
                    if self.kind(c) == "variable_declarator" {
                        self.node_scope[c] = Some(scope);
                        let name = self.field_child(c, "name").or_else(|| self.nth_named(c, 0));
                        let value = self
                            .field_child(c, "value")
                            .or_else(|| self.nth_named(c, 1));
                        if let Some(name) = name {
                            self.register_pattern(name, "variable", &storage, target_scope, scope);
                        }
                        if let Some(value) = value {
                            self.walk_scope(value, scope);
                        }
                        for extra in self.named_children(c) {
                            if Some(extra) != name && Some(extra) != value {
                                self.walk_scope(extra, scope);
                            }
                        }
                    } else {
                        self.walk_scope(c, scope);
                    }
                }
            }
            "catch_clause" => {
                let catch_scope =
                    self.new_scope(ScopeKind::Catch, self.nodes[idx].id, Some(scope), Some(idx));
                let parameter = self.field_child(idx, "parameter").or_else(|| {
                    self.named_children(idx)
                        .into_iter()
                        .find(|&c| self.kind(c) != "statement_block")
                });
                let body = self.field_child(idx, "body").or_else(|| {
                    self.named_children(idx)
                        .into_iter()
                        .find(|&c| self.kind(c) == "statement_block")
                });
                for c in self.named_children(idx) {
                    if Some(c) == parameter {
                        self.register_pattern(c, "catch", &None, catch_scope, catch_scope);
                    } else if Some(c) == body {
                        self.walk_scope(c, catch_scope);
                    } else {
                        self.walk_scope(c, catch_scope);
                    }
                }
            }
            "for_statement" | "for_in_statement" => {
                let named = self.named_children(idx);
                let for_scope =
                    self.new_scope(ScopeKind::For, self.nodes[idx].id, Some(scope), Some(idx));
                if kind == "for_in_statement" {
                    let keyword = self.declaration_keyword(idx);
                    let left = self
                        .field_child(idx, "left")
                        .or_else(|| named.first().copied());
                    let right = self.field_child(idx, "right").or_else(|| {
                        named
                            .iter()
                            .copied()
                            .find(|&c| Some(c) != left && self.kind(c) != "statement_block")
                    });
                    let body = self.field_child(idx, "body").or_else(|| {
                        named.iter().copied().find(|&c| {
                            self.kind(c) == "statement_block" || Some(c) != left && Some(c) != right
                        })
                    });
                    for c in named {
                        if Some(c) == left {
                            if let Some(keyword) = &keyword {
                                let target_scope = if keyword == "var" {
                                    self.nearest_function_scope(scope)
                                } else {
                                    for_scope
                                };
                                self.register_pattern(
                                    c,
                                    "variable",
                                    &Some(keyword.clone()),
                                    target_scope,
                                    for_scope,
                                );
                            } else {
                                self.walk_scope(c, for_scope);
                            }
                        } else if Some(c) == right {
                            self.walk_scope(c, scope);
                        } else if Some(c) == body {
                            self.walk_scope(c, for_scope);
                        } else {
                            self.walk_scope(c, for_scope);
                        }
                    }
                } else {
                    for c in named {
                        self.walk_scope(c, for_scope);
                    }
                }
            }
            "switch_statement" => {
                let named = self.named_children(idx);
                let value = self.field_child(idx, "value").or_else(|| {
                    named
                        .iter()
                        .copied()
                        .find(|&c| self.kind(c) != "switch_body")
                });
                let switch_scope = self.new_scope(
                    ScopeKind::Switch,
                    self.nodes[idx].id,
                    Some(scope),
                    Some(idx),
                );
                for c in named {
                    if Some(c) == value {
                        self.walk_scope(c, scope);
                    } else {
                        self.walk_scope(c, switch_scope);
                    }
                }
            }
            _ => {
                for c in self.named_children(idx) {
                    self.walk_scope(c, scope);
                }
            }
        }
    }

    fn infer_def_kind(&self, idx: usize) -> String {
        if let Some(parent) = self.parent[idx] {
            let pk = self.kind(parent);
            let field = &self.parent_field[idx];
            if pk == "variable_declarator" {
                return "variable".into();
            }
            if matches!(
                pk,
                "function_declaration" | "generator_function_declaration"
            ) && field == "name"
            {
                return "function".into();
            }
            if matches!(pk, "function_expression" | "generator_function") && field == "name" {
                return "function_name".into();
            }
            if matches!(pk, "class_declaration" | "class_expression" | "class") && field == "name" {
                return "class".into();
            }
            if matches!(
                pk,
                "formal_parameters"
                    | "required_parameter"
                    | "optional_parameter"
                    | "rest_pattern"
                    | "assignment_pattern"
                    | "object_pattern"
                    | "array_pattern"
                    | "pair_pattern"
                    | "parenthesized_pattern"
            ) {
                // Walk through pattern wrappers to see if a parameter is nearby.
                let mut cur = parent;
                for _ in 0..8 {
                    if let Some(p) = self.parent[cur] {
                        let k = self.kind(p);
                        if matches!(
                            k,
                            "formal_parameters"
                                | "required_parameter"
                                | "optional_parameter"
                                | "function_declaration"
                                | "function_expression"
                                | "arrow_function"
                                | "method_definition"
                        ) {
                            if matches!(
                                k,
                                "formal_parameters" | "required_parameter" | "optional_parameter"
                            ) {
                                return "parameter".into();
                            }
                        }
                        cur = p;
                    } else {
                        break;
                    }
                }
                return "parameter".into();
            }
            if pk == "catch_clause" {
                return "catch".into();
            }
            if pk == "for_in_statement" && field == "left" {
                return "loop".into();
            }
        }
        "binding".into()
    }

    fn infer_storage(&self, idx: usize) -> Option<String> {
        let mut cur = idx;
        for _ in 0..12 {
            let p = self.parent[cur]?;
            let k = self.kind(p);
            if matches!(k, "lexical_declaration" | "variable_declaration") {
                return self.declaration_keyword(p);
            }
            if matches!(k, "for_in_statement") {
                return self.declaration_keyword(p);
            }
            if matches!(
                k,
                "function_declaration"
                    | "function_expression"
                    | "arrow_function"
                    | "method_definition"
                    | "program"
            ) {
                return None;
            }
            cur = p;
        }
        None
    }

    fn make_fallback_def(&mut self, idx: usize, private: bool) -> Def {
        let scope = self.node_scope[idx].unwrap_or(0);
        let kind = self.infer_def_kind(idx);
        let storage = self.infer_storage(idx);
        let def = Def {
            node_idx: idx,
            source_id: self.nodes[idx].id,
            kind,
            storage,
            scope,
            private,
        };
        self.node_scope[idx] = Some(scope);
        def
    }

    fn build_scopes_and_defs(&mut self) -> Result<()> {
        let root_scope = self.new_scope(
            ScopeKind::Program,
            self.nodes[self.root].id,
            None,
            Some(self.root),
        );
        self.walk_scope(self.root, root_scope);
        self.finalize_defs()
    }

    fn compute_dom_bindings(&mut self) {
        let n = self.nodes.len();
        let mut candidates: Vec<(usize, usize)> = Vec::new();
        for i in 0..n {
            match self.kind(i) {
                "variable_declarator" => {
                    let name = self.field_child(i, "name").or_else(|| self.nth_named(i, 0));
                    let value = self
                        .field_child(i, "value")
                        .or_else(|| self.nth_named(i, 1));
                    if let (Some(name), Some(value)) = (name, value) {
                        let name = self.unwrap_paren(name);
                        if let Some(def) = self.defs[name].as_ref() {
                            candidates.push((def.source_id, value));
                        }
                    }
                }
                "assignment_expression" => {
                    let named = self.named_children(i);
                    let left = self
                        .field_child(i, "left")
                        .or_else(|| named.first().copied());
                    let right = self
                        .field_child(i, "right")
                        .or_else(|| named.iter().copied().rev().find(|&c| Some(c) != left));
                    if let (Some(left), Some(right)) = (left, right) {
                        let left = self.unwrap_paren(left);
                        if self.kind(left) == "identifier" {
                            let target = if self.defs[left].is_some() {
                                Some(left)
                            } else {
                                self.use_target[left]
                            };
                            if let Some(source_id) =
                                target.and_then(|t| self.defs[t].as_ref().map(|d| d.source_id))
                            {
                                candidates.push((source_id, right));
                            }
                        }
                    }
                }
                _ => {}
            }
        }
        for _ in 0..=n.min(32) {
            let mut changed = false;
            let mut updates = Vec::new();
            for &(source_id, value) in &candidates {
                if self.dom_bindings.get(&source_id).copied().unwrap_or(false) {
                    continue;
                }
                if self.build_path(value).is_dom {
                    updates.push(source_id);
                }
            }
            for source_id in updates {
                if self.dom_bindings.insert(source_id, true).is_none() {
                    changed = true;
                }
            }
            if !changed {
                break;
            }
        }
    }

    fn finalize_defs(&mut self) -> Result<()> {
        let n = self.nodes.len();
        let bindings = self.bindings.clone();
        for (&src, &tgt) in &bindings {
            if self.kind(src) != "identifier" || self.kind(tgt) != "identifier" {
                return Err("invalid binding edge".into());
            }
            if self.defs[tgt].is_none() {
                let def = self.make_fallback_def(tgt, true);
                self.defs[tgt] = Some(def);
            }
            if let Some(def) = self.defs[tgt].as_mut() {
                def.private = true;
            }
        }
        for i in 0..n {
            let kind = self.kind(i).to_string();
            let private_flag = self.nodes[i].private;
            let symbol = self.nodes[i].symbol;
            if private_flag && kind != "identifier" {
                return Err("invalid private marker".into());
            }
            if let Some(s) = symbol {
                if kind != "identifier" {
                    return Err("invalid symbol marker".into());
                }
                let target = *self
                    .index
                    .get(&s)
                    .ok_or_else(|| "unknown symbol target".to_string())?;
                if self.kind(target) != "identifier" {
                    return Err("invalid declaration edge".into());
                }
                if target == i {
                    if self.defs[i].is_none() {
                        let def = self.make_fallback_def(i, true);
                        self.defs[i] = Some(def);
                    }
                    if let Some(def) = self.defs[i].as_mut() {
                        def.private = true;
                    }
                } else {
                    if self.defs[target].is_none() {
                        let def = self.make_fallback_def(target, true);
                        self.defs[target] = Some(def);
                    }
                    if let Some(def) = self.defs[target].as_mut() {
                        def.private = true;
                    }
                    if let Some(&bound) = bindings.get(&i) {
                        if bound != target {
                            return Err("conflicting binding".into());
                        }
                    }
                }
            }
            if private_flag {
                if self.defs[i].is_none() {
                    let def = self.make_fallback_def(i, true);
                    self.defs[i] = Some(def);
                }
                if let Some(def) = self.defs[i].as_mut() {
                    def.private = true;
                }
                if let Some(&bound) = bindings.get(&i) {
                    if bound != i {
                        return Err("declaration has binding use".into());
                    }
                }
            }
        }
        for i in 0..n {
            if self.kind(i) != "identifier" {
                continue;
            }
            let bound = bindings.get(&i).copied().filter(|&t| t != i).or_else(|| {
                self.nodes[i]
                    .symbol
                    .and_then(|s| self.index.get(&s).copied())
                    .filter(|&t| t != i)
            });
            if self.defs[i].is_some() {
                if let Some(t) = bound {
                    if t != i {
                        return Err("declaration has binding target".into());
                    }
                }
                self.use_target[i] = None;
            } else if let Some(t) = bound {
                if self.defs[t].is_none() {
                    let def = self.make_fallback_def(t, true);
                    self.defs[t] = Some(def);
                }
                if let Some(def) = self.defs[t].as_mut() {
                    def.private = true;
                }
                self.use_target[i] = Some(t);
            } else {
                if self.nodes[i].token.is_none() {
                    return Err("unbound token".into());
                }
                self.use_target[i] = None;
            }
        }
        Ok(())
    }

    // ---------------------------------------------------------------------
    // Static flags and path extraction
    // ---------------------------------------------------------------------

    fn push_flag(&mut self, unsupported: bool, idx: usize, reason: &str) {
        let source_id = self.nodes[idx].id;
        if unsupported {
            if !self
                .seen_unsupported
                .insert((source_id, reason.to_string()))
            {
                return;
            }
        } else if !self.seen_dynamic.insert((source_id, reason.to_string())) {
            return;
        }
        let scope_id = self.scope_source_id(idx);
        let function_id = self.nearest_function_source_id_for_node(idx);
        let branch_path = self.branch_path_ids();
        let value = json!({
            "source_id": source_id,
            "kind": if unsupported { "unsupported" } else { "dynamic" },
            "reason": reason,
            "scope_id": scope_id,
            "function_id": function_id,
            "branch_path": branch_path,
            "start": self.nodes[idx].start,
            "end": self.nodes[idx].end,
        });
        if unsupported {
            self.unsupported_flags.push(value);
        } else {
            self.dynamic_flags.push(value);
        }
    }

    fn collect_static_flags(&mut self) {
        let n = self.nodes.len();
        for i in 0..n {
            let kind = self.kind(i).to_string();
            if let Some((_, reason)) = UNSUPPORTED_KINDS.iter().find(|(k, _)| *k == kind) {
                self.push_flag(true, i, reason);
            }
            if kind == "subscript_expression" {
                let index = self
                    .field_child(i, "index")
                    .or_else(|| self.nth_named(i, 1));
                let static_name = index.and_then(|ix| self.static_property_name(ix));
                if static_name.is_none() {
                    self.push_flag(false, i, "computed_member_access");
                }
            } else if kind == "member_expression" {
                if let Some(prop) = self
                    .field_child(i, "property")
                    .or_else(|| self.nth_named(i, 1))
                {
                    if !matches!(
                        self.kind(prop),
                        "property_identifier" | "private_property_identifier"
                    ) {
                        self.push_flag(false, i, "computed_member_access");
                    }
                }
            }
        }
    }

    fn collect_leaf_text(&self, idx: usize, out: &mut String, depth: usize) {
        if depth > MAX_DEPTH {
            return;
        }
        let children = &self.children[idx];
        if children.is_empty() {
            if let Some(text) = self.leaf_text(idx) {
                out.push_str(text);
            }
        } else {
            for child in children {
                self.collect_leaf_text(child.idx, out, depth + 1);
            }
        }
    }

    fn static_property_name(&self, idx: usize) -> Option<String> {
        let idx = self.unwrap_paren(idx);
        match self.kind(idx) {
            "string" | "template_string" => {
                if self.kind(idx) == "template_string"
                    && self
                        .named_children(idx)
                        .iter()
                        .any(|&c| self.kind(c) == "template_substitution")
                {
                    return None;
                }
                let mut raw = String::new();
                self.collect_leaf_text(idx, &mut raw, 0);
                if raw.is_empty() {
                    if let Some(t) = &self.nodes[idx].token {
                        raw.push_str(t);
                    }
                }
                if raw.len() >= 2 {
                    let first = raw.as_bytes()[0];
                    let last = raw.as_bytes()[raw.len() - 1];
                    if (first == b'"' || first == b'\'' || first == b'`') && first == last {
                        return Some(raw[1..raw.len() - 1].to_string());
                    }
                }
                if raw.is_empty() {
                    None
                } else {
                    Some(raw)
                }
            }
            "number" => {
                let mut raw = String::new();
                self.collect_leaf_text(idx, &mut raw, 0);
                if raw.is_empty() {
                    self.nodes[idx].token.clone()
                } else {
                    Some(raw)
                }
            }
            _ => None,
        }
    }

    fn call_result_is_dom(&self, idx: usize, is_new: bool) -> bool {
        let named = self.named_children(idx);
        let callee = self
            .field_child(idx, "function")
            .or_else(|| self.field_child(idx, "constructor"))
            .or_else(|| named.first().copied());
        let Some(callee) = callee else {
            return false;
        };
        let cu = self.unwrap_paren(callee);
        let path = self.build_path(cu);
        if is_new {
            return Self::classify_domains(&path, true).contains("dom");
        }
        let (base_public, _props, _all) = Self::path_public_texts(&path);
        let last = path
            .segments
            .last()
            .and_then(|s| s.token.as_deref())
            .or(base_public.as_deref());
        let Some(last) = last else {
            return false;
        };
        if !DOM_RETURNING_NAMES.iter().any(|&n| n == last) {
            return false;
        }
        base_public.as_deref() == Some("document") || path.receiver_is_dom || path.is_dom
    }

    fn build_path(&self, idx: usize) -> PathInfo {
        let idx = self.unwrap_paren(idx);
        let kind = self.kind(idx).to_string();
        let mut path = match kind.as_str() {
            "identifier" => {
                if let Some(def) = self.defs[idx].as_ref() {
                    let token = if def.private {
                        None
                    } else {
                        self.leaf_text(idx).map(str::to_owned)
                    };
                    PathInfo {
                        segments: vec![Segment {
                            token,
                            private: def.private,
                            decl_id: Some(def.source_id),
                            is_property: false,
                            computed: false,
                        }],
                        dynamic: false,
                        display: String::new(),
                        is_dom: self
                            .dom_bindings
                            .get(&def.source_id)
                            .copied()
                            .unwrap_or(false),
                        receiver_is_dom: false,
                    }
                } else if let Some(target) = self.use_target[idx] {
                    let decl_id = self.defs[target].as_ref().map(|d| d.source_id);
                    PathInfo {
                        segments: vec![Segment {
                            token: None,
                            private: true,
                            decl_id,
                            is_property: false,
                            computed: false,
                        }],
                        dynamic: false,
                        display: String::new(),
                        is_dom: decl_id
                            .and_then(|d| self.dom_bindings.get(&d).copied())
                            .unwrap_or(false),
                        receiver_is_dom: false,
                    }
                } else {
                    let token = self.leaf_text(idx).map(str::to_owned);
                    let private = token.is_none();
                    let is_dom = token.as_deref() == Some("document");
                    PathInfo {
                        segments: vec![Segment {
                            token,
                            private,
                            decl_id: None,
                            is_property: false,
                            computed: false,
                        }],
                        dynamic: false,
                        display: String::new(),
                        is_dom,
                        receiver_is_dom: false,
                    }
                }
            }
            "member_expression" => {
                let obj = self
                    .field_child(idx, "object")
                    .or_else(|| self.nth_named(idx, 0));
                let prop = self
                    .field_child(idx, "property")
                    .or_else(|| self.nth_named(idx, 1));
                let mut p = obj.map(|o| self.build_path(o)).unwrap_or_else(|| PathInfo {
                    segments: Vec::new(),
                    dynamic: true,
                    display: String::new(),
                    is_dom: false,
                    receiver_is_dom: false,
                });
                let receiver_is_dom = p.is_dom;
                if let Some(prop) = prop {
                    let pk = self.kind(prop).to_string();
                    if matches!(
                        pk.as_str(),
                        "property_identifier" | "private_property_identifier"
                    ) {
                        let token = self.leaf_text(prop).map(str::to_owned);
                        if token.is_none() {
                            p.dynamic = true;
                        }
                        p.segments.push(Segment {
                            token,
                            private: false,
                            decl_id: None,
                            is_property: true,
                            computed: false,
                        });
                    } else {
                        p.dynamic = true;
                        p.segments.push(Segment {
                            token: None,
                            private: false,
                            decl_id: None,
                            is_property: true,
                            computed: true,
                        });
                    }
                } else {
                    p.dynamic = true;
                }
                let prop_name = p.segments.last().and_then(|s| s.token.as_deref());
                let base_is_global = p
                    .segments
                    .first()
                    .and_then(|s| s.token.as_deref())
                    .map(|t| matches!(t, "window" | "globalThis" | "self"))
                    .unwrap_or(false);
                p.receiver_is_dom = receiver_is_dom;
                p.is_dom = (base_is_global && prop_name == Some("document"))
                    || (receiver_is_dom
                        && prop_name
                            .map(|n| !dom_primitive_member_name(n))
                            .unwrap_or(false));
                p
            }
            "subscript_expression" => {
                let obj = self
                    .field_child(idx, "object")
                    .or_else(|| self.nth_named(idx, 0));
                let index = self
                    .field_child(idx, "index")
                    .or_else(|| self.nth_named(idx, 1));
                let mut p = obj.map(|o| self.build_path(o)).unwrap_or_else(|| PathInfo {
                    segments: Vec::new(),
                    dynamic: true,
                    display: String::new(),
                    is_dom: false,
                    receiver_is_dom: false,
                });
                let receiver_is_dom = p.is_dom;
                if let Some(index) = index {
                    if let Some(token) = self.static_property_name(index) {
                        p.segments.push(Segment {
                            token: Some(token),
                            private: false,
                            decl_id: None,
                            is_property: true,
                            computed: true,
                        });
                    } else {
                        p.dynamic = true;
                        p.segments.push(Segment {
                            token: None,
                            private: false,
                            decl_id: None,
                            is_property: true,
                            computed: true,
                        });
                    }
                } else {
                    p.dynamic = true;
                    p.segments.push(Segment {
                        token: None,
                        private: false,
                        decl_id: None,
                        is_property: true,
                        computed: true,
                    });
                }
                p.receiver_is_dom = receiver_is_dom;
                p.is_dom = receiver_is_dom;
                p
            }
            "call_expression" | "new_expression" => {
                // A call result used as a member receiver is an opaque value,
                // but its properties (e.g. fetch(...).then) remain statically
                // named by the enclosing member expression.  Receiver
                // provenance is preserved for DOM-producing calls.
                let is_new = kind == "new_expression";
                let is_dom = self.call_result_is_dom(idx, is_new);
                PathInfo {
                    segments: vec![Segment {
                        token: None,
                        private: false,
                        decl_id: None,
                        is_property: false,
                        computed: false,
                    }],
                    dynamic: false,
                    display: String::new(),
                    is_dom,
                    receiver_is_dom: false,
                }
            }
            "this" | "super" | "import" => PathInfo {
                segments: vec![Segment {
                    token: Some(kind.clone()),
                    private: false,
                    decl_id: None,
                    is_property: false,
                    computed: false,
                }],
                dynamic: false,
                display: String::new(),
                is_dom: false,
                receiver_is_dom: false,
            },
            _ => {
                let token = if self.children[idx].is_empty() {
                    self.leaf_text(idx).map(str::to_owned)
                } else {
                    None
                };
                let computed = token.is_none();
                PathInfo {
                    segments: vec![Segment {
                        token,
                        private: false,
                        decl_id: None,
                        is_property: false,
                        computed,
                    }],
                    dynamic: false,
                    display: String::new(),
                    is_dom: false,
                    receiver_is_dom: false,
                }
            }
        };
        let mut parts = Vec::new();
        for seg in &path.segments {
            if let Some(token) = &seg.token {
                parts.push(token.clone());
            } else if seg.private {
                parts.push("<local>".into());
            } else if seg.computed {
                parts.push("<computed>".into());
            } else {
                parts.push("<expr>".into());
            }
        }
        path.display = if parts.is_empty() {
            "<dynamic>".into()
        } else {
            parts.join(".")
        };
        path
    }

    fn path_public_texts(path: &PathInfo) -> (Option<String>, Vec<String>, Vec<String>) {
        let mut base_public = None;
        let mut props = Vec::new();
        let mut all = Vec::new();
        for seg in &path.segments {
            if let Some(token) = &seg.token {
                all.push(token.clone());
                if seg.is_property {
                    props.push(token.clone());
                } else if base_public.is_none() && !seg.private {
                    base_public = Some(token.clone());
                }
            } else if !seg.is_property && !seg.private && base_public.is_none() {
                // Opaque root expression: no public base name.
            }
        }
        (base_public, props, all)
    }

    fn classify_domains(path: &PathInfo, is_new: bool) -> BTreeSet<String> {
        let mut out = BTreeSet::new();
        let (base_public, props, all) = Self::path_public_texts(path);
        let last_all = all.last().map(String::as_str);
        let last_prop = if let Some(seg) = path
            .segments
            .iter()
            .rev()
            .find(|s| s.is_property || s.token.is_some())
        {
            seg.token.as_deref()
        } else {
            None
        };
        let has_public = |name: &str| all.iter().any(|t| t == name);
        let has_prop = |name: &str| props.iter().any(|t| t == name);

        // Network: fetch/new transport APIs, sendBeacon, location navigation.
        if base_public.as_deref() == Some("fetch")
            || base_public.as_deref() == Some("axios")
            || has_prop("fetch")
            || has_prop("axios")
            || has_prop("sendBeacon")
        {
            out.insert("network".into());
        }
        if is_new
            && matches!(
                last_prop.or(last_all),
                Some("XMLHttpRequest" | "WebSocket" | "EventSource" | "Request" | "Worker")
            )
        {
            out.insert("network".into());
        }
        if has_public("location")
            && matches!(
                last_prop.or(last_all),
                Some("href" | "assign" | "replace" | "reload" | "pathname" | "search")
            )
        {
            out.insert("network".into());
        }
        if base_public.as_deref() == Some("location") && last_prop.is_none() {
            out.insert("network".into());
        }

        // Storage: Web Storage / IndexedDB / CacheStorage and cookies.
        if has_public("localStorage")
            || has_public("sessionStorage")
            || has_public("indexedDB")
            || has_public("caches")
        {
            out.insert("storage".into());
        }
        if has_public("document") && has_prop("cookie") {
            out.insert("storage".into());
        }

        // DOM: document APIs, element methods/properties and DOM constructors.
        // Ambiguous names such as `.value` only count as DOM when the
        // receiver carries DOM provenance; otherwise plain objects/state
        // reducers using `.value` are false positives.
        let is_dom_name = |name: &str| {
            DOM_NAMES.iter().any(|&n| n == name)
                && (!receiver_sensitive_dom_name(name) || path.receiver_is_dom)
        };
        if base_public.as_deref() == Some("document") {
            out.insert("dom".into());
        }
        if matches!(last_prop.or(last_all), Some(name) if is_dom_name(name)) {
            // Direct identifier named e.g. "Element" is only a DOM constructor
            // when called with `new`; member/property names count as DOM APIs.
            let direct_id = path.segments.len() == 1 && !path.segments[0].is_property;
            if !direct_id || is_new || props.iter().any(|p| is_dom_name(p)) {
                out.insert("dom".into());
            }
        }
        if path.segments.iter().any(|s| s.is_property) {
            if let Some(last) = last_prop {
                if is_dom_name(last) {
                    out.insert("dom".into());
                }
            }
        }
        if is_new
            && matches!(
                last_prop.or(last_all),
                Some(
                    "MutationObserver"
                        | "IntersectionObserver"
                        | "ResizeObserver"
                        | "CustomEvent"
                        | "Event"
                        | "DOMParser"
                        | "HTMLElement"
                        | "HTMLInputElement"
                        | "Element"
                        | "Node"
                )
            )
        {
            out.insert("dom".into());
        }
        out
    }

    fn order_categories(set: &BTreeSet<String>) -> Vec<String> {
        const ORDER: &[&str] = &[
            "call", "write", "access", "throw", "dom", "network", "storage", "callback",
        ];
        let mut out = Vec::new();
        for name in ORDER {
            if set.contains(*name) {
                out.push((*name).to_string());
            }
        }
        for name in set {
            if !out.iter().any(|x| x == name) {
                out.push(name.clone());
            }
        }
        out
    }

    // ---------------------------------------------------------------------
    // Traversal, branches, uses, writes, effects
    // ---------------------------------------------------------------------

    fn branch_path_ids(&self) -> Vec<usize> {
        self.branch_stack.iter().map(|f| f.scope_id).collect()
    }

    fn current_branch_scope_id(&self) -> Option<usize> {
        self.branch_stack.last().map(|f| f.scope_id)
    }

    fn scope_source_id(&self, idx: usize) -> usize {
        let scope = self.node_scope[idx].unwrap_or(0);
        self.scopes[scope].source_id
    }

    fn nearest_function_source_id_for_node(&self, idx: usize) -> Option<usize> {
        let mut cur = self.node_scope[idx]?;
        loop {
            let scope = &self.scopes[cur];
            if scope.kind == ScopeKind::Function {
                return Some(scope.source_id);
            }
            cur = scope.parent?;
        }
    }

    fn open_branch(
        &mut self,
        owner_idx: usize,
        arm_idx: usize,
        kind: &str,
        arm: &str,
        condition_idx: Option<usize>,
    ) {
        let arm_id = self.nodes[arm_idx].id;
        let owner_id = self.nodes[owner_idx].id;
        let condition_id = condition_idx.map(|c| self.nodes[c].id);
        let parent_scope_id = self.current_branch_scope_id();
        let depth = self.branch_stack.len() + 1;
        let scope_id = arm_id;
        let fact = json!({
            "source_id": scope_id,
            "scope_id": scope_id,
            "owner_id": owner_id,
            "kind": kind,
            "arm": arm,
            "condition_id": condition_id,
            "parent_scope_id": parent_scope_id,
            "depth": depth,
            "scope_lexical_id": self.scope_source_id(arm_idx),
            "start": self.nodes[arm_idx].start,
            "end": self.nodes[arm_idx].end,
        });
        self.branch_scopes.push(fact);
        self.branch_stack.push(BranchFrame { scope_id });
    }

    fn close_branch(&mut self) {
        self.branch_stack.pop();
    }

    fn visit(&mut self, idx: usize) {
        let idx = self.unwrap_paren(idx);
        let kind = self.kind(idx).to_string();
        match kind.as_str() {
            "assignment_expression" => self.visit_assignment(idx, false),
            "augmented_assignment_expression" => self.visit_assignment(idx, true),
            "update_expression" => self.visit_update(idx),
            "if_statement" => self.visit_if(idx),
            "ternary_expression" | "conditional_expression" => self.visit_ternary(idx),
            "binary_expression" | "logical_expression" => {
                let op = self.operator_text(idx);
                if kind == "logical_expression" || matches!(op.as_str(), "&&" | "||" | "??") {
                    self.visit_logical(idx, &op);
                } else {
                    for c in self.named_children(idx) {
                        self.visit(c);
                    }
                }
            }
            "switch_statement" => self.visit_switch(idx),
            "for_in_statement" => self.visit_for_in(idx),
            "call_expression" => self.visit_call(idx, false),
            "new_expression" => self.visit_call(idx, true),
            "throw_statement" => self.visit_throw(idx),
            "member_expression" => self.visit_member_expression(idx),
            "subscript_expression" => self.visit_subscript_expression(idx),
            "identifier" => self.visit_identifier(idx, "read"),
            _ => {
                for c in self.named_children(idx) {
                    self.visit(c);
                }
            }
        }
    }

    fn visit_if(&mut self, idx: usize) {
        let named = self.named_children(idx);
        let condition = self
            .field_child(idx, "condition")
            .or_else(|| named.first().copied());
        let consequence = self
            .field_child(idx, "consequence")
            .or_else(|| named.iter().copied().find(|&c| Some(c) != condition));
        let alternative = self.field_child(idx, "alternative").or_else(|| {
            named
                .iter()
                .copied()
                .find(|&c| Some(c) != condition && Some(c) != consequence)
        });
        if let Some(c) = condition {
            self.visit(c);
        }
        if let Some(c) = consequence {
            self.open_branch(idx, c, "if", "consequent", condition);
            self.visit(c);
            self.close_branch();
        }
        if let Some(a) = alternative {
            self.open_branch(idx, a, "if", "alternate", condition);
            self.visit(a);
            self.close_branch();
        }
    }

    fn visit_ternary(&mut self, idx: usize) {
        let named = self.named_children(idx);
        let condition = self
            .field_child(idx, "condition")
            .or_else(|| named.first().copied());
        let consequence = self
            .field_child(idx, "consequence")
            .or_else(|| named.iter().copied().find(|&c| Some(c) != condition));
        let alternative = self.field_child(idx, "alternative").or_else(|| {
            named
                .iter()
                .copied()
                .find(|&c| Some(c) != condition && Some(c) != consequence)
        });
        if let Some(c) = condition {
            self.visit(c);
        }
        if let Some(c) = consequence {
            self.open_branch(idx, c, "conditional", "true", condition);
            self.visit(c);
            self.close_branch();
        }
        if let Some(a) = alternative {
            self.open_branch(idx, a, "conditional", "false", condition);
            self.visit(a);
            self.close_branch();
        }
    }

    fn visit_logical(&mut self, idx: usize, op: &str) {
        let named = self.named_children(idx);
        let left = self
            .field_child(idx, "left")
            .or_else(|| named.first().copied());
        let right = self
            .field_child(idx, "right")
            .or_else(|| named.iter().copied().find(|&c| Some(c) != left));
        if let Some(l) = left {
            self.visit(l);
        }
        if let Some(r) = right {
            let arm = match op {
                "&&" => "truthy_rhs",
                "||" => "falsy_rhs",
                "??" => "nullish_rhs",
                _ => "short_circuit_rhs",
            };
            self.open_branch(idx, r, "logical", arm, left);
            self.visit(r);
            self.close_branch();
        }
    }

    fn visit_switch(&mut self, idx: usize) {
        let named = self.named_children(idx);
        let value = self.field_child(idx, "value").or_else(|| {
            named
                .iter()
                .copied()
                .find(|&c| self.kind(c) != "switch_body")
        });
        if let Some(v) = value {
            self.visit(v);
        }
        let body = self.field_child(idx, "body").or_else(|| {
            named
                .iter()
                .copied()
                .find(|&c| self.kind(c) == "switch_body")
        });
        if let Some(body) = body {
            let cases = self.named_children(body);
            if cases.is_empty() {
                self.visit(body);
            } else {
                for case in cases {
                    let ck = self.kind(case).to_string();
                    if matches!(ck.as_str(), "switch_case" | "switch_default") {
                        let cond = if ck == "switch_case" {
                            self.field_child(case, "value")
                                .or_else(|| self.nth_named(case, 0))
                        } else {
                            None
                        };
                        if let Some(cond) = cond {
                            self.visit(cond);
                        }
                        let arm = if ck == "switch_default" {
                            "default"
                        } else {
                            "case"
                        };
                        self.open_branch(idx, case, "switch", arm, cond);
                        for child in self.named_children(case) {
                            if Some(child) != cond {
                                self.visit(child);
                            }
                        }
                        self.close_branch();
                    } else {
                        self.visit(case);
                    }
                }
            }
        }
    }

    fn visit_throw(&mut self, idx: usize) {
        let children = self.named_children(idx);
        for &c in &children {
            self.visit(c);
        }
        let value_id = children.first().map(|&c| self.nodes[c].id);
        let mut categories = BTreeSet::new();
        categories.insert("throw".into());
        let value = json!({
            "source_id": self.nodes[idx].id,
            "kind": "throw",
            "categories": Self::order_categories(&categories),
            "value_id": value_id,
            "scope_id": self.scope_source_id(idx),
            "function_id": self.nearest_function_source_id_for_node(idx),
            "branch_path": self.branch_path_ids(),
            "start": self.nodes[idx].start,
            "end": self.nodes[idx].end,
        });
        self.push_effect(idx, value);
    }

    fn visit_member_expression(&mut self, idx: usize) {
        let children = self.named_children(idx);
        for &c in &children {
            self.visit(c);
        }
        if self.is_call_callee(idx) || self.is_chain_inner(idx) {
            return;
        }
        let path = self.build_path(idx);
        let domains = Self::classify_domains(&path, false);
        if !domains.is_empty() {
            let mut categories = BTreeSet::new();
            categories.insert("access".into());
            categories.extend(domains);
            let value = json!({
                "source_id": self.nodes[idx].id,
                "kind": "access",
                "categories": Self::order_categories(&categories),
                "path": path.display,
                "dynamic": path.dynamic,
                "scope_id": self.scope_source_id(idx),
                "function_id": self.nearest_function_source_id_for_node(idx),
                "branch_path": self.branch_path_ids(),
                "start": self.nodes[idx].start,
                "end": self.nodes[idx].end,
            });
            self.push_effect(idx, value);
        }
    }

    fn visit_subscript_expression(&mut self, idx: usize) {
        let children = self.named_children(idx);
        for &c in &children {
            self.visit(c);
        }
        if self.is_call_callee(idx) || self.is_chain_inner(idx) {
            return;
        }
        let path = self.build_path(idx);
        let domains = Self::classify_domains(&path, false);
        if !domains.is_empty() {
            let mut categories = BTreeSet::new();
            categories.insert("access".into());
            categories.extend(domains);
            let value = json!({
                "source_id": self.nodes[idx].id,
                "kind": "access",
                "categories": Self::order_categories(&categories),
                "path": path.display,
                "dynamic": path.dynamic,
                "scope_id": self.scope_source_id(idx),
                "function_id": self.nearest_function_source_id_for_node(idx),
                "branch_path": self.branch_path_ids(),
                "start": self.nodes[idx].start,
                "end": self.nodes[idx].end,
            });
            self.push_effect(idx, value);
        }
    }

    fn is_call_callee(&self, idx: usize) -> bool {
        if let Some(parent) = self.parent[idx] {
            let pk = self.kind(parent);
            if matches!(pk, "call_expression" | "new_expression") {
                let callee = self
                    .field_child(parent, "function")
                    .or_else(|| self.field_child(parent, "constructor"))
                    .or_else(|| self.nth_named(parent, 0));
                return callee == Some(idx);
            }
        }
        false
    }

    fn is_chain_inner(&self, idx: usize) -> bool {
        if let Some(parent) = self.parent[idx] {
            if matches!(
                self.kind(parent),
                "member_expression" | "subscript_expression"
            ) {
                let object = self
                    .field_child(parent, "object")
                    .or_else(|| self.nth_named(parent, 0));
                return object == Some(idx);
            }
        }
        false
    }

    fn push_effect(&mut self, idx: usize, value: Value) {
        self.effect_order += 1;
        self.effect_records.push(EffectRecord {
            start: self.nodes[idx].start,
            order: self.effect_order,
            value,
        });
    }

    fn visit_identifier(&mut self, idx: usize, access: &str) {
        if self.defs[idx].is_some() {
            return;
        }
        let scope_id = self.scope_source_id(idx);
        let function_id = self.nearest_function_source_id_for_node(idx);
        let branch_path = self.branch_path_ids();
        if let Some(target) = self.use_target[idx] {
            let decl_id = self.defs[target]
                .as_ref()
                .map(|d| d.source_id)
                .unwrap_or(self.nodes[target].id);
            let fact = json!({
                "source_id": self.nodes[idx].id,
                "decl_id": decl_id,
                "scope_id": scope_id,
                "function_id": function_id,
                "branch_path": branch_path,
                "access": access,
                "token": self.nodes[idx].token,
                "start": self.nodes[idx].start,
                "end": self.nodes[idx].end,
            });
            self.uses.push(fact);
            self.use_records.push((idx, target));
        } else {
            let token = self.leaf_text(idx).unwrap_or("").to_string();
            let fact = json!({
                "source_id": self.nodes[idx].id,
                "token": token,
                "scope_id": scope_id,
                "function_id": function_id,
                "branch_path": branch_path,
                "start": self.nodes[idx].start,
                "end": self.nodes[idx].end,
            });
            self.free_uses.push(fact);
        }
    }

    fn visit_assignment(&mut self, idx: usize, augmented: bool) {
        let named = self.named_children(idx);
        let left = self
            .field_child(idx, "left")
            .or_else(|| named.first().copied());
        let right = self
            .field_child(idx, "right")
            .or_else(|| named.iter().copied().rev().find(|&c| Some(c) != left));
        let op = self.operator_text(idx);
        let access = if augmented { "read_write" } else { "write" };
        let mut write_effects = Vec::new();
        if let Some(left) = left {
            self.handle_lhs(left, idx, &op, access, &mut write_effects);
        }
        if let Some(right) = right {
            if Some(right) != left {
                self.visit(right);
            }
        }
        for write_effect in write_effects {
            self.emit_write_effect(write_effect, idx);
        }
    }

    fn visit_update(&mut self, idx: usize) {
        let argument = self
            .field_child(idx, "argument")
            .or_else(|| self.nth_named(idx, 0));
        let mut op = self.operator_text(idx);
        if op.is_empty() {
            for child in &self.children[idx] {
                let text = self
                    .leaf_text(child.idx)
                    .unwrap_or(&self.nodes[child.idx].kind);
                if matches!(text, "++" | "--") {
                    op = text.to_string();
                    break;
                }
            }
        }
        let mut write_effects = Vec::new();
        if let Some(arg) = argument {
            self.handle_lhs(arg, idx, &op, "read_write", &mut write_effects);
        }
        for write_effect in write_effects {
            self.emit_write_effect(write_effect, idx);
        }
    }

    fn visit_for_in(&mut self, idx: usize) {
        let named = self.named_children(idx);
        let keyword = self.declaration_keyword(idx);
        let left = self
            .field_child(idx, "left")
            .or_else(|| named.first().copied());
        let right = self.field_child(idx, "right").or_else(|| {
            named
                .iter()
                .copied()
                .find(|&c| Some(c) != left && self.kind(c) != "statement_block")
        });
        let body = self.field_child(idx, "body").or_else(|| {
            named.iter().copied().find(|&c| {
                self.kind(c) == "statement_block" || (Some(c) != left && Some(c) != right)
            })
        });
        let mut write_effects = Vec::new();
        if let Some(left) = left {
            if keyword.is_none() {
                self.handle_lhs(left, idx, "for_in", "write", &mut write_effects);
            }
        }
        if let Some(right) = right {
            self.visit(right);
        }
        for write_effect in write_effects {
            self.emit_write_effect(write_effect, idx);
        }
        if let Some(body) = body {
            self.visit(body);
        }
        for c in named {
            if Some(c) != left && Some(c) != right && Some(c) != body {
                self.visit(c);
            }
        }
    }

    fn handle_lhs(
        &mut self,
        target: usize,
        assignment_idx: usize,
        op: &str,
        access: &str,
        write_effects: &mut Vec<WriteEffect>,
    ) {
        let target = self.unwrap_paren(target);
        let kind = self.kind(target).to_string();
        match kind.as_str() {
            "identifier" => {
                self.visit_identifier(target, access);
                let target_def = if self.defs[target].is_some() {
                    Some(target)
                } else {
                    self.use_target[target]
                };
                let decl_id = target_def.and_then(|t| self.defs[t].as_ref().map(|d| d.source_id));
                let scope_id = self.scope_source_id(target);
                let function_id = self.nearest_function_source_id_for_node(target);
                let fact = json!({
                    "source_id": self.nodes[target].id,
                    "assignment_id": self.nodes[assignment_idx].id,
                    "decl_id": decl_id,
                    "operator": op,
                    "access": access,
                    "scope_id": scope_id,
                    "function_id": function_id,
                    "branch_path": self.branch_path_ids(),
                    "token": self.nodes[target].token,
                    "start": self.nodes[target].start,
                    "end": self.nodes[target].end,
                });
                self.binding_writes.push(fact);
                if decl_id.is_none() {
                    self.push_flag(false, target, "unbound_assignment_target");
                }
            }
            "member_expression" | "subscript_expression" => {
                let obj = self
                    .field_child(target, "object")
                    .or_else(|| self.nth_named(target, 0));
                let prop = if kind == "member_expression" {
                    self.field_child(target, "property")
                        .or_else(|| self.nth_named(target, 1))
                } else {
                    self.field_child(target, "index")
                        .or_else(|| self.nth_named(target, 1))
                };
                if let Some(obj) = obj {
                    self.visit(obj);
                }
                if let Some(prop) = prop {
                    if kind == "subscript_expression" {
                        self.visit(prop);
                    } else if !matches!(
                        self.kind(prop),
                        "property_identifier" | "private_property_identifier"
                    ) {
                        self.visit(prop);
                    }
                }
                let path = self.build_path(target);
                let property = if kind == "subscript_expression" {
                    prop.and_then(|p| self.static_property_name(p))
                } else {
                    prop.and_then(|p| self.leaf_text(p).map(str::to_owned))
                };
                if kind == "subscript_expression" {
                    let static_index = prop.and_then(|p| self.static_property_name(p));
                    if static_index.is_none() {
                        self.push_flag(false, target, "computed_member_access");
                    }
                }
                let computed = kind == "subscript_expression";
                let fact = json!({
                    "source_id": self.nodes[target].id,
                    "assignment_id": self.nodes[assignment_idx].id,
                    "object_id": obj.map(|o| self.nodes[o].id),
                    "property_id": prop.map(|p| self.nodes[p].id),
                    "property": property,
                    "computed": computed,
                    "operator": op,
                    "access": access,
                    "scope_id": self.scope_source_id(target),
                    "function_id": self.nearest_function_source_id_for_node(target),
                    "branch_path": self.branch_path_ids(),
                    "start": self.nodes[target].start,
                    "end": self.nodes[target].end,
                });
                self.member_writes.push(fact);
                let domains = Self::classify_domains(&path, false);
                if !domains.is_empty() {
                    let mut categories = BTreeSet::new();
                    categories.insert("write".into());
                    categories.extend(domains);
                    write_effects.push(WriteEffect {
                        source_id: self.nodes[target].id,
                        start: self.nodes[target].start,
                        end: self.nodes[target].end,
                        scope_id: self.scope_source_id(target),
                        categories,
                    });
                }
            }
            "object_pattern"
            | "array_pattern"
            | "assignment_pattern"
            | "rest_pattern"
            | "pair_pattern"
            | "object_assignment_pattern" => {
                let named = self.named_children(target);
                match kind.as_str() {
                    "assignment_pattern" => {
                        let left = self
                            .field_child(target, "left")
                            .or_else(|| named.first().copied());
                        let right = self
                            .field_child(target, "right")
                            .or_else(|| named.get(1).copied());
                        if let Some(left) = left {
                            self.handle_lhs(left, assignment_idx, op, access, write_effects);
                        }
                        if let Some(right) = right {
                            self.visit(right);
                        }
                    }
                    "pair_pattern" => {
                        if let Some(key) = self.field_child(target, "key") {
                            if self.kind(key) == "computed_property_name" {
                                self.visit(key);
                            }
                        }
                        if let Some(value) = self
                            .field_child(target, "value")
                            .or_else(|| named.get(1).copied())
                        {
                            self.handle_lhs(value, assignment_idx, op, access, write_effects);
                        }
                    }
                    "object_assignment_pattern" => {
                        if let Some(&first) = named.first() {
                            self.handle_lhs(first, assignment_idx, op, access, write_effects);
                        }
                        for &rest in named.iter().skip(1) {
                            self.visit(rest);
                        }
                    }
                    _ => {
                        for c in named {
                            if matches!(
                                self.kind(c),
                                "identifier"
                                    | "member_expression"
                                    | "subscript_expression"
                                    | "object_pattern"
                                    | "array_pattern"
                                    | "assignment_pattern"
                                    | "rest_pattern"
                                    | "pair_pattern"
                                    | "object_assignment_pattern"
                                    | "parenthesized_expression"
                            ) {
                                self.handle_lhs(c, assignment_idx, op, access, write_effects);
                            } else if self.kind(c) == "shorthand_property_identifier_pattern" {
                                let scope_id = self.scope_source_id(c);
                                let fact = json!({
                                    "source_id": self.nodes[c].id,
                                    "assignment_id": self.nodes[assignment_idx].id,
                                    "decl_id": null,
                                    "operator": op,
                                    "access": access,
                                    "scope_id": scope_id,
                                    "function_id": self.nearest_function_source_id_for_node(c),
                                    "branch_path": self.branch_path_ids(),
                                    "token": self.nodes[c].token,
                                    "start": self.nodes[c].start,
                                    "end": self.nodes[c].end,
                                });
                                self.binding_writes.push(fact);
                                self.push_flag(false, c, "unbound_assignment_target");
                            } else {
                                self.visit(c);
                            }
                        }
                    }
                }
            }
            _ => {
                self.push_flag(false, target, "unsupported_assignment_target");
                for c in self.named_children(target) {
                    self.visit(c);
                }
            }
        }
    }

    fn emit_write_effect(&mut self, effect: WriteEffect, _assignment_idx: usize) {
        let value = json!({
            "source_id": effect.source_id,
            "kind": "write",
            "categories": Self::order_categories(&effect.categories),
            "scope_id": effect.scope_id,
            "function_id": self.nearest_function_source_id_for_node(
                *self.index.get(&effect.source_id).unwrap_or(&self.root)
            ),
            "branch_path": self.branch_path_ids(),
            "start": effect.start,
            "end": effect.end,
        });
        self.effect_order += 1;
        self.effect_records.push(EffectRecord {
            start: effect.start,
            order: self.effect_order,
            value,
        });
    }

    fn visit_call(&mut self, idx: usize, is_new: bool) {
        let named = self.named_children(idx);
        for &c in &named {
            self.visit(c);
        }
        let callee = self
            .field_child(idx, "function")
            .or_else(|| self.field_child(idx, "constructor"))
            .or_else(|| named.first().copied());
        let args_node = self
            .field_child(idx, "arguments")
            .or_else(|| named.iter().copied().find(|&c| self.kind(c) == "arguments"));
        let arg_nodes = args_node
            .map(|a| self.named_children(a))
            .unwrap_or_default();

        let mut callee_kind = "missing";
        let mut callee_decl_id = None;
        let mut callee_base_decl_id = None;
        let path = if let Some(callee) = callee {
            let cu = self.unwrap_paren(callee);
            let ck = self.kind(cu).to_string();
            if ck == "identifier" {
                if let Some(target) = self.use_target[cu] {
                    callee_kind = "local_binding";
                    callee_decl_id = self.defs[target].as_ref().map(|d| d.source_id);
                    if let Some(def) = self.defs[target].as_ref() {
                        match def.kind.as_str() {
                            "function" | "function_name" => {}
                            "parameter" => {
                                self.push_flag(false, cu, "dynamic_callback_target");
                            }
                            _ => {
                                self.push_flag(false, cu, "dynamic_callee_binding");
                            }
                        }
                    }
                } else {
                    callee_kind = "public_identifier";
                    let token = self.leaf_text(cu).unwrap_or("").to_string();
                    callee_decl_id = None;
                    match token.as_str() {
                        "eval" => self.push_flag(false, cu, "dynamic_eval"),
                        "Function" => self.push_flag(false, cu, "dynamic_function_constructor"),
                        "require" => self.push_flag(false, cu, "dynamic_require"),
                        "import" => self.push_flag(false, cu, "dynamic_import"),
                        _ => {}
                    }
                }
            } else if matches!(ck.as_str(), "member_expression" | "subscript_expression") {
                callee_kind = "member";
            } else if matches!(
                ck.as_str(),
                "arrow_function" | "function_expression" | "generator_function"
            ) {
                callee_kind = "function_literal";
            } else if ck == "import" {
                callee_kind = "dynamic";
                self.push_flag(false, cu, "dynamic_import");
            } else {
                callee_kind = "dynamic";
                self.push_flag(false, cu, "dynamic_callee_expression");
            }
            self.build_path(cu)
        } else {
            PathInfo {
                segments: Vec::new(),
                dynamic: true,
                display: "<dynamic>".into(),
                is_dom: false,
                receiver_is_dom: false,
            }
        };
        if callee_kind == "member" {
            if let Some(first) = path.segments.first() {
                if first.private {
                    callee_base_decl_id = first.decl_id;
                }
            }
            if path.dynamic {
                if let Some(callee) = callee {
                    self.push_flag(false, callee, "dynamic_callee");
                }
            }
        }
        if callee.is_none() {
            self.push_flag(false, idx, "dynamic_callee_expression");
        }
        let (base_public, props, _all) = Self::path_public_texts(&path);
        let last_prop = path
            .segments
            .last()
            .and_then(|s| s.token.as_deref())
            .or(base_public.as_deref());
        let is_callback_api = last_prop
            .map(|p| {
                CALLBACK_METHODS.iter().any(|&m| m == p)
                    || (props.is_empty() && CALLBACK_FUNCTIONS.iter().any(|&m| m == p))
            })
            .unwrap_or(false);

        let mut callbacks = Vec::new();
        for (position, &arg) in arg_nodes.iter().enumerate() {
            // Listener registration takes an event name, a callback and
            // optional flags. An event name is never executable code.
            if matches!(last_prop, Some("addEventListener" | "removeEventListener"))
                && position != 1
            {
                continue;
            }
            let au = self.unwrap_paren(arg);
            let ak = self.kind(au).to_string();
            if matches!(
                ak.as_str(),
                "arrow_function" | "function_expression" | "generator_function"
            ) {
                callbacks.push(json!({
                    "source_id": self.nodes[au].id,
                    "kind": "function_literal",
                    "decl_id": null,
                    "token": null,
                }));
            } else if ak == "identifier" {
                if let Some(target) = self.use_target[au] {
                    if let Some(def) = self.defs[target].as_ref() {
                        let callable = matches!(def.kind.as_str(), "function" | "function_name");
                        if callable || is_callback_api {
                            callbacks.push(json!({
                                "source_id": self.nodes[au].id,
                                "kind": "binding",
                                "decl_id": def.source_id,
                                "token": self.nodes[au].token,
                            }));
                        }
                    }
                } else if is_callback_api {
                    callbacks.push(json!({
                        "source_id": self.nodes[au].id,
                        "kind": "free_identifier",
                        "decl_id": null,
                        "token": self.leaf_text(au),
                    }));
                }
            } else if matches!(ak.as_str(), "member_expression" | "subscript_expression")
                && is_callback_api
            {
                let cb_path = self.build_path(au);
                callbacks.push(json!({
                    "source_id": self.nodes[au].id,
                    "kind": "member_callback",
                    "decl_id": cb_path.segments.first().and_then(|s| s.decl_id),
                    "token": cb_path.display,
                }));
            } else if is_callback_api && matches!(ak.as_str(), "string" | "template_string") {
                self.push_flag(false, au, "string_callback");
            }
        }
        let callback_invocation = callee_kind == "local_binding"
            && callee
                .map(|c| {
                    self.use_target[self.unwrap_paren(c)]
                        .and_then(|t| self.defs[t].as_ref())
                        .map(|d| d.kind == "parameter")
                        .unwrap_or(false)
                })
                .unwrap_or(false);

        let mut categories = BTreeSet::new();
        categories.insert("call".into());
        categories.extend(Self::classify_domains(&path, is_new));
        if !callbacks.is_empty() || callback_invocation {
            categories.insert("callback".into());
        }
        let argument_ids: Vec<usize> = arg_nodes.iter().map(|&a| self.nodes[a].id).collect();
        let fact = json!({
            "source_id": self.nodes[idx].id,
            "kind": "call",
            "new": is_new,
            "categories": Self::order_categories(&categories),
            "callee_id": callee.map(|c| self.nodes[c].id),
            "callee_kind": callee_kind,
            "callee_path": path.display,
            "callee_decl_id": callee_decl_id,
            "callee_base_decl_id": callee_base_decl_id,
            "argument_ids": argument_ids,
            "callbacks": callbacks,
            "callback_invocation": callback_invocation,
            "scope_id": self.scope_source_id(idx),
            "function_id": self.nearest_function_source_id_for_node(idx),
            "branch_path": self.branch_path_ids(),
            "start": self.nodes[idx].start,
            "end": self.nodes[idx].end,
        });
        self.push_effect(idx, fact);
    }

    // ---------------------------------------------------------------------
    // Final fact assembly
    // ---------------------------------------------------------------------

    fn captures_and_closures(&mut self) -> (Vec<Value>, Vec<Value>, usize) {
        let mut captures: BTreeMap<(usize, usize), BTreeSet<usize>> = BTreeMap::new();
        for &(use_idx, decl_idx) in &self.use_records {
            let decl_scope = match self.defs[decl_idx].as_ref() {
                Some(def) => def.scope,
                None => continue,
            };
            let use_scope = match self.node_scope[use_idx] {
                Some(s) => s,
                None => continue,
            };
            if use_scope == decl_scope {
                continue;
            }
            let mut cur = Some(use_scope);
            let mut closure_scope = None;
            while let Some(scope_idx) = cur {
                if scope_idx == decl_scope {
                    break;
                }
                if self.scopes[scope_idx].kind == ScopeKind::Function && closure_scope.is_none() {
                    closure_scope = Some(scope_idx);
                }
                cur = self.scopes[scope_idx].parent;
            }
            if cur.is_none() {
                continue;
            }
            if let Some(closure_scope) = closure_scope {
                let closure_id = self.scopes[closure_scope].source_id;
                let decl_id = self.defs[decl_idx].as_ref().unwrap().source_id;
                let use_id = self.nodes[use_idx].id;
                captures
                    .entry((closure_id, decl_id))
                    .or_default()
                    .insert(use_id);
            }
        }
        let mut capture_facts = Vec::new();
        let mut captured_uses = 0usize;
        let mut per_closure: BTreeMap<usize, Vec<usize>> = BTreeMap::new();
        for ((closure_id, decl_id), use_ids) in captures {
            captured_uses += use_ids.len();
            per_closure.entry(closure_id).or_default().push(decl_id);
            let span = self
                .index
                .get(&closure_id)
                .map(|&i| (self.nodes[i].start, self.nodes[i].end))
                .unwrap_or((0, 0));
            capture_facts.push(json!({
                "source_id": closure_id,
                "closure_id": closure_id,
                "decl_id": decl_id,
                "use_ids": use_ids.into_iter().collect::<Vec<_>>(),
                "scope_id": closure_id,
                "start": span.0,
                "end": span.1,
            }));
        }
        let mut closure_facts = Vec::new();
        for &fn_idx in &self.function_nodes {
            let fn_id = self.nodes[fn_idx].id;
            let func_scope = self.function_scope_for.get(&fn_idx).copied();
            let parent_scope_id = func_scope
                .and_then(|s| self.scopes[s].parent)
                .map(|p| self.scopes[p].source_id);
            let mut parameter_ids = Vec::new();
            if let Some(fs) = func_scope {
                for def in self.defs.iter().flatten() {
                    if def.scope == fs && def.kind == "parameter" {
                        parameter_ids.push(def.source_id);
                    }
                }
            }
            parameter_ids.sort_unstable();
            let mut captured_decl_ids = per_closure.get(&fn_id).cloned().unwrap_or_default();
            captured_decl_ids.sort_unstable();
            let capture_count = captured_decl_ids.len();
            closure_facts.push(json!({
                "source_id": fn_id,
                "kind": self.nodes[fn_idx].kind,
                "scope_id": fn_id,
                "parent_scope_id": parent_scope_id,
                "parameter_ids": parameter_ids,
                "captured_decl_ids": captured_decl_ids,
                "capture_count": capture_count,
                "start": self.nodes[fn_idx].start,
                "end": self.nodes[fn_idx].end,
            }));
        }
        capture_facts.sort_by_key(|v| {
            (
                v["start"].as_u64().unwrap_or(0),
                v["source_id"].as_u64().unwrap_or(0),
                v["decl_id"].as_u64().unwrap_or(0),
            )
        });
        closure_facts.sort_by_key(|v| {
            (
                v["start"].as_u64().unwrap_or(0),
                v["source_id"].as_u64().unwrap_or(0),
            )
        });
        (capture_facts, closure_facts, captured_uses)
    }

    fn definition_facts(&self) -> Vec<Value> {
        let mut out = Vec::new();
        for def in self.defs.iter().flatten() {
            let node = &self.nodes[def.node_idx];
            out.push(json!({
                "source_id": def.source_id,
                "kind": def.kind,
                "storage": def.storage,
                "scope_id": self.scopes[def.scope].source_id,
                "private": def.private,
                "token": node.token,
                "field": node.field,
                "start": node.start,
                "end": node.end,
            }));
        }
        out.sort_by_key(|v| {
            (
                v["start"].as_u64().unwrap_or(0),
                v["source_id"].as_u64().unwrap_or(0),
            )
        });
        out
    }

    fn finish(mut self) -> Value {
        self.compute_dom_bindings();
        self.collect_static_flags();
        self.visit(self.root);
        let (captures, closures, captured_uses) = self.captures_and_closures();

        let mut definitions = self.definition_facts();
        let definition_count = definitions.len();
        let mut uses = std::mem::take(&mut self.uses);
        let use_count = uses.len();
        let mut free_uses = std::mem::take(&mut self.free_uses);
        let free_use_count = free_uses.len();
        let mut binding_writes = std::mem::take(&mut self.binding_writes);
        let binding_write_count = binding_writes.len();
        let mut member_writes = std::mem::take(&mut self.member_writes);
        let member_write_count = member_writes.len();
        let mut branch_scopes = std::mem::take(&mut self.branch_scopes);
        let branch_scope_count = branch_scopes.len();
        let mut unsupported_flags = std::mem::take(&mut self.unsupported_flags);
        let unsupported_count = unsupported_flags.len();
        let mut dynamic_flags = std::mem::take(&mut self.dynamic_flags);
        let dynamic_count = dynamic_flags.len();
        let mut closures = closures;
        let closure_count = closures.len();
        let capture_count = captures.len();

        sort_facts_by_source(&mut definitions);
        sort_facts_by_source(&mut uses);
        sort_facts_by_source(&mut free_uses);
        sort_writes(&mut binding_writes);
        sort_writes(&mut member_writes);
        sort_facts_by_source(&mut branch_scopes);
        sort_flags(&mut unsupported_flags);
        sort_flags(&mut dynamic_flags);
        closures.sort_by_key(|v| {
            (
                v["start"].as_u64().unwrap_or(0),
                v["source_id"].as_u64().unwrap_or(0),
            )
        });

        let mut effects_raw = std::mem::take(&mut self.effect_records);
        effects_raw.sort_by_key(|r| (r.start, r.order));
        let mut effects = Vec::with_capacity(effects_raw.len());
        let mut call_effects = 0usize;
        let mut dom_effects = 0usize;
        let mut network_effects = 0usize;
        let mut storage_effects = 0usize;
        let mut throw_effects = 0usize;
        let mut callback_effects = 0usize;
        for (seq, record) in effects_raw.into_iter().enumerate() {
            let mut value = record.value;
            if let Value::Object(map) = &mut value {
                map.insert("sequence".into(), json!(seq));
                let cats: Vec<String> = map
                    .get("categories")
                    .and_then(Value::as_array)
                    .map(|a| {
                        a.iter()
                            .filter_map(Value::as_str)
                            .map(str::to_owned)
                            .collect()
                    })
                    .unwrap_or_default();
                if cats.iter().any(|c| c == "call") {
                    call_effects += 1;
                }
                if cats.iter().any(|c| c == "dom") {
                    dom_effects += 1;
                }
                if cats.iter().any(|c| c == "network") {
                    network_effects += 1;
                }
                if cats.iter().any(|c| c == "storage") {
                    storage_effects += 1;
                }
                if cats.iter().any(|c| c == "throw") {
                    throw_effects += 1;
                }
                if cats.iter().any(|c| c == "callback") {
                    callback_effects += 1;
                }
            }
            effects.push(value);
        }
        let effect_count = effects.len();

        let counts = json!({
            "nodes": self.nodes.len(),
            "edges": self.edge_count,
            "definitions": definition_count,
            "uses": use_count,
            "free_uses": free_use_count,
            "binding_writes": binding_write_count,
            "member_writes": member_write_count,
            "closures": closure_count,
            "captures": capture_count,
            "captured_uses": captured_uses,
            "effects": effect_count,
            "call_effects": call_effects,
            "dom_effects": dom_effects,
            "network_effects": network_effects,
            "storage_effects": storage_effects,
            "throw_effects": throw_effects,
            "callback_effects": callback_effects,
            "branch_scopes": branch_scope_count,
            "unsupported": unsupported_count,
            "dynamic": dynamic_count,
        });
        json!({
            "schema": "ozagia.component_flow/1",
            "diagnostic_only": true,
            "source_root_id": self.nodes[self.root].id,
            "counts": counts,
            "facts": {
                "definitions": definitions,
                "uses": uses,
                "free_uses": free_uses,
                "binding_writes": binding_writes,
                "member_writes": member_writes,
                "closures": closures,
                "captures": captures,
                "effects": effects,
                "branch_scopes": branch_scopes,
                "unsupported": unsupported_flags,
                "dynamic": dynamic_flags,
            }
        })
    }
}

fn sort_facts_by_source(facts: &mut Vec<Value>) {
    facts.sort_by_key(|v| {
        (
            v["start"].as_u64().unwrap_or(0),
            v["source_id"].as_u64().unwrap_or(0),
            v["decl_id"].as_u64().unwrap_or(0),
            v["access"].as_str().unwrap_or("").to_string(),
        )
    });
}

fn sort_writes(facts: &mut Vec<Value>) {
    facts.sort_by_key(|v| {
        (
            v["start"].as_u64().unwrap_or(0),
            v["source_id"].as_u64().unwrap_or(0),
            v["assignment_id"].as_u64().unwrap_or(0),
        )
    });
}

fn sort_flags(facts: &mut Vec<Value>) {
    facts.sort_by_key(|v| {
        (
            v["start"].as_u64().unwrap_or(0),
            v["source_id"].as_u64().unwrap_or(0),
            v["reason"].as_str().unwrap_or("").to_string(),
        )
    });
}

/// Analyse one Ozagia component graph and return diagnostic counts and facts.
///
/// The returned object has `schema`, `diagnostic_only`, `source_root_id`,
/// `counts`, and `facts`.  Every fact carries numeric `source_id` (and, where
/// applicable, other source node IDs such as `decl_id`, `assignment_id`,
/// `callee_id`, `owner_id`, `closure_id`) plus byte `start`/`end` spans from
/// the input graph.  IDs are local to the supplied graph; no matching or
/// cross-file identity claim is made.
pub fn analyze(graph: &Value) -> Result<Value> {
    let analysis = Analysis::parse(graph)?;
    let mut analysis = analysis;
    analysis.build_scopes_and_defs()?;
    Ok(analysis.finish())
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
            let id = b.raw_node(0, "program", true, "", None, json!({}));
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
            if let Some(extra_obj) = extra.as_object() {
                for (k, v) in extra_obj {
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

    fn block_lexical(b: &mut Builder, parent: usize, keyword: &str, _name: &str) -> (usize, usize) {
        let decl = b.node(parent, "lexical_declaration", "");
        b.token(decl, keyword, "");
        let declarator = b.node(decl, "variable_declarator", "");
        let ident = b.decl(declarator, "name");
        (declarator, ident)
    }

    #[test]
    fn lexical_def_use_assignment_member_and_capture() {
        let mut b = Builder::new();
        let func = b.node(0, "function_declaration", "");
        b.token(func, "function", "");
        let _fname = b.decl(func, "name");
        let params = b.node(func, "formal_parameters", "parameters");
        let container_param = b.decl(params, "parameter");
        let body = b.node(func, "statement_block", "body");

        // const a = container;
        let (decl_a, a_decl) = block_lexical(&mut b, body, "const", "a");
        b.private_use(decl_a, "value", container_param);

        // a.textContent = "x";
        let stmt1 = b.node(body, "expression_statement", "");
        let assign1 = b.node(stmt1, "assignment_expression", "");
        let member1 = b.node(assign1, "member_expression", "left");
        b.private_use(member1, "object", a_decl);
        b.leaf(member1, "property_identifier", "property", "textContent");
        b.token(assign1, "=", "operator");
        b.leaf(assign1, "string", "right", "\"x\"");

        // let b = 0;
        let (decl_b, b_decl) = block_lexical(&mut b, body, "let", "b");
        b.leaf(decl_b, "number", "value", "0");

        // b = a.textContent;
        let stmt2 = b.node(body, "expression_statement", "");
        let assign2 = b.node(stmt2, "assignment_expression", "");
        let b_write = b.private_use(assign2, "left", b_decl);
        b.token(assign2, "=", "operator");
        let member2 = b.node(assign2, "member_expression", "right");
        b.private_use(member2, "object", a_decl);
        b.leaf(member2, "property_identifier", "property", "textContent");

        // return () => a.value;
        let ret = b.node(body, "return_statement", "");
        let arrow = b.node(ret, "arrow_function", "");
        let arrow_params = b.node(arrow, "formal_parameters", "parameters");
        let _ = arrow_params;
        b.token(arrow, "=>", "");
        let arrow_body = b.node(arrow, "member_expression", "body");
        b.private_use(arrow_body, "object", a_decl);
        b.leaf(arrow_body, "property_identifier", "property", "value");

        let graph = b.finish();
        let flow = analyze(&graph).expect("valid graph");
        let counts = &flow["counts"];
        assert!(counts["definitions"].as_u64().unwrap() >= 4);
        assert!(counts["uses"].as_u64().unwrap() >= 4);
        assert_eq!(counts["binding_writes"], 1);
        assert_eq!(counts["member_writes"], 1);
        assert_eq!(counts["closures"], 2);
        assert_eq!(counts["captures"], 1);
        assert!(counts["dom_effects"].as_u64().unwrap() >= 2);

        let writes = flow["facts"]["binding_writes"].as_array().unwrap();
        assert_eq!(writes.len(), 1);
        assert_eq!(writes[0]["source_id"], b_write);
        assert_eq!(writes[0]["decl_id"], b_decl);

        let members = flow["facts"]["member_writes"].as_array().unwrap();
        assert_eq!(members.len(), 1);
        assert_eq!(members[0]["property"], "textContent");
        assert!(members[0]["source_id"].is_u64());

        let captures = flow["facts"]["captures"].as_array().unwrap();
        assert_eq!(captures.len(), 1);
        assert_eq!(captures[0]["closure_id"], arrow);
        assert_eq!(captures[0]["source_id"], arrow);
        assert!(captures[0]["use_ids"]
            .as_array()
            .unwrap()
            .iter()
            .all(|v| v.is_u64()));

        // Every fact carries a local source ID and span.
        for (_, list) in flow["facts"].as_object().unwrap() {
            for fact in list.as_array().unwrap() {
                assert!(fact["source_id"].is_u64(), "missing source_id: {fact}");
                assert!(fact["start"].is_u64());
                assert!(fact["end"].is_u64());
            }
        }
        assert!(flow.get("matches").is_none());
        assert_eq!(flow, analyze(&graph).unwrap());
    }

    #[test]
    fn ordered_effects_branch_scopes_and_conservative_flags() {
        let mut b = Builder::new();
        let func = b.node(0, "function_declaration", "");
        b.token(func, "function", "");
        let _fname = b.decl(func, "name");
        let params = b.node(func, "formal_parameters", "parameters");
        let url_param = b.decl(params, "parameter");
        let cb_param = b.decl(params, "parameter");
        let body = b.node(func, "statement_block", "body");

        // if (url) { fetch(url); } else { localStorage.setItem("k", "v"); }
        let if_node = b.node(body, "if_statement", "");
        let if_cond = b.node(if_node, "parenthesized_expression", "condition");
        b.private_use(if_cond, "", url_param);
        let cons = b.node(if_node, "statement_block", "consequence");
        let call_fetch_stmt = b.node(cons, "expression_statement", "");
        let call_fetch = b.node(call_fetch_stmt, "call_expression", "");
        let _fetch_id = b.public_ident(call_fetch, "function", "fetch");
        let fetch_args = b.node(call_fetch, "arguments", "arguments");
        b.private_use(fetch_args, "", url_param);
        let alt = b.node(if_node, "statement_block", "alternative");
        let call_storage_stmt = b.node(alt, "expression_statement", "");
        let call_storage = b.node(call_storage_stmt, "call_expression", "");
        let storage_member = b.node(call_storage, "member_expression", "function");
        b.public_ident(storage_member, "object", "localStorage");
        b.leaf(storage_member, "property_identifier", "property", "setItem");
        let storage_args = b.node(call_storage, "arguments", "arguments");
        b.leaf(storage_args, "string", "", "\"k\"");
        b.leaf(storage_args, "string", "", "\"v\"");

        // document.querySelector("#x").textContent = "ok";
        let stmt_dom = b.node(body, "expression_statement", "");
        let assign_dom = b.node(stmt_dom, "assignment_expression", "");
        let dom_member = b.node(assign_dom, "member_expression", "left");
        let query_call = b.node(dom_member, "call_expression", "object");
        let q_member = b.node(query_call, "member_expression", "function");
        b.public_ident(q_member, "object", "document");
        b.leaf(q_member, "property_identifier", "property", "querySelector");
        let q_args = b.node(query_call, "arguments", "arguments");
        b.leaf(q_args, "string", "", "\"#x\"");
        b.leaf(dom_member, "property_identifier", "property", "textContent");
        b.token(assign_dom, "=", "operator");
        b.leaf(assign_dom, "string", "right", "\"ok\"");

        // throw new Error("bad");
        let throw_stmt = b.node(body, "throw_statement", "");
        let new_err = b.node(throw_stmt, "new_expression", "");
        b.public_ident(new_err, "constructor", "Error");
        let err_args = b.node(new_err, "arguments", "arguments");
        b.leaf(err_args, "string", "", "\"bad\"");

        // cb(); callback invocation
        let cb_stmt = b.node(body, "expression_statement", "");
        let cb_call = b.node(cb_stmt, "call_expression", "");
        let cb_use = b.private_use(cb_call, "function", cb_param);

        // with (x) { } unsupported and obj[key]() dynamic
        let with_stmt = b.node(body, "with_statement", "");
        let dyn_stmt = b.node(body, "expression_statement", "");
        let dyn_call = b.node(dyn_stmt, "call_expression", "");
        let dyn_sub = b.node(dyn_call, "subscript_expression", "function");
        b.private_use(dyn_sub, "object", url_param);
        b.private_use(dyn_sub, "index", cb_param);

        let graph = b.finish();
        let flow = analyze(&graph).expect("valid graph");
        let counts = &flow["counts"];
        assert_eq!(counts["call_effects"], 6); // fetch, setItem, querySelector, Error, cb, dynamic
        let effects = flow["facts"]["effects"].as_array().unwrap();
        let calls: Vec<_> = effects
            .iter()
            .filter(|e| {
                e["categories"]
                    .as_array()
                    .unwrap()
                    .iter()
                    .any(|c| c == "call")
            })
            .collect();
        assert_eq!(calls.len(), 6);
        assert_eq!(calls[0]["source_id"], call_fetch);
        assert!(calls[0]["categories"]
            .as_array()
            .unwrap()
            .iter()
            .any(|c| c == "network"));
        assert_eq!(calls[0]["callee_path"], "fetch");
        assert_eq!(calls[1]["source_id"], call_storage);
        assert!(calls[1]["categories"]
            .as_array()
            .unwrap()
            .iter()
            .any(|c| c == "storage"));
        assert_eq!(calls[2]["source_id"], query_call);
        assert!(calls[2]["categories"]
            .as_array()
            .unwrap()
            .iter()
            .any(|c| c == "dom"));
        let cb_effect = calls.iter().find(|e| e["source_id"] == cb_call).unwrap();
        assert_eq!(cb_effect["callback_invocation"], true);
        assert!(cb_effect["categories"]
            .as_array()
            .unwrap()
            .iter()
            .any(|c| c == "callback"));
        let dyn_effect = calls.iter().find(|e| e["source_id"] == dyn_call).unwrap();
        assert!(
            dyn_effect["categories"]
                .as_array()
                .unwrap()
                .iter()
                .any(|c| c == "network")
                == false
        );
        let new_error_effect = calls.iter().find(|e| e["source_id"] == new_err).unwrap();
        assert_eq!(new_error_effect["new"], true);

        assert_eq!(counts["throw_effects"], 1);
        let throw_effect = effects.iter().find(|e| e["kind"] == "throw").unwrap();
        assert_eq!(throw_effect["source_id"], throw_stmt);

        assert_eq!(counts["callback_effects"], 1);
        assert_eq!(counts["branch_scopes"], 2);
        let branches = flow["facts"]["branch_scopes"].as_array().unwrap();
        assert_eq!(branches.len(), 2);
        assert_eq!(branches[0]["owner_id"], if_node);
        assert!(branches.iter().any(|b| b["arm"] == "consequent"));
        assert!(branches.iter().any(|b| b["arm"] == "alternate"));

        // Effects inside the if branches carry their branch scope ID.
        let fetch_effect = effects
            .iter()
            .find(|e| e["source_id"] == call_fetch)
            .unwrap();
        assert_eq!(fetch_effect["branch_path"].as_array().unwrap().len(), 1);
        let storage_effect = effects
            .iter()
            .find(|e| e["source_id"] == call_storage)
            .unwrap();
        assert_eq!(storage_effect["branch_path"].as_array().unwrap().len(), 1);
        assert_ne!(fetch_effect["branch_path"], storage_effect["branch_path"]);

        let unsupported = flow["facts"]["unsupported"].as_array().unwrap();
        assert!(unsupported.iter().any(|f| f["source_id"] == with_stmt));
        let dynamic = flow["facts"]["dynamic"].as_array().unwrap();
        assert!(dynamic
            .iter()
            .any(|f| f["source_id"] == dyn_sub && f["reason"] == "computed_member_access"));
        assert!(dynamic
            .iter()
            .any(|f| f["source_id"] == cb_use && f["reason"] == "dynamic_callback_target"));
        let _ = (assign_dom, dom_member);
    }

    #[test]
    fn receiver_provenance_avoids_false_dom_value_accesses() {
        let mut b = Builder::new();
        let func = b.node(0, "function_declaration", "");
        b.token(func, "function", "");
        let _fname = b.decl(func, "name");
        let params = b.node(func, "formal_parameters", "parameters");
        let state_param = b.decl(params, "parameter");
        let action_param = b.decl(params, "parameter");
        let body = b.node(func, "statement_block", "body");

        // const next = action.value;
        let (decl_next, next_decl) = block_lexical(&mut b, body, "const", "next");
        let action_value = b.node(decl_next, "member_expression", "value");
        b.private_use(action_value, "object", action_param);
        b.leaf(action_value, "property_identifier", "property", "value");

        // state.value = next;
        let stmt_assign = b.node(body, "expression_statement", "");
        let assign_state = b.node(stmt_assign, "assignment_expression", "");
        let state_value = b.node(assign_state, "member_expression", "left");
        b.private_use(state_value, "object", state_param);
        b.leaf(state_value, "property_identifier", "property", "value");
        b.token(assign_state, "=", "operator");
        b.private_use(assign_state, "right", next_decl);

        // return wrapper.value;
        let ret = b.node(body, "return_statement", "");
        let wrapper_value = b.node(ret, "member_expression", "");
        b.public_ident(wrapper_value, "object", "wrapper");
        b.leaf(wrapper_value, "property_identifier", "property", "value");

        let graph = b.finish();
        let flow = analyze(&graph).expect("valid graph");
        assert_eq!(flow["counts"]["dom_effects"], 0);
        let effects = flow["facts"]["effects"].as_array().unwrap();
        assert!(effects.iter().all(|e| {
            !e["categories"]
                .as_array()
                .unwrap()
                .iter()
                .any(|c| c == "dom")
        }));
        let _ = (action_value, state_value, wrapper_value);
    }

    #[test]
    fn receiver_provenance_preserves_real_dom_value_accesses() {
        let mut b = Builder::new();
        let func = b.node(0, "function_declaration", "");
        b.token(func, "function", "");
        let _fname = b.decl(func, "name");
        let _params = b.node(func, "formal_parameters", "parameters");
        let body = b.node(func, "statement_block", "body");

        // const input = document.createElement("input");
        let (decl_input, input_decl) = block_lexical(&mut b, body, "const", "input");
        let create_call = b.node(decl_input, "call_expression", "value");
        let create_member = b.node(create_call, "member_expression", "function");
        b.public_ident(create_member, "object", "document");
        b.leaf(
            create_member,
            "property_identifier",
            "property",
            "createElement",
        );
        let create_args = b.node(create_call, "arguments", "arguments");
        b.leaf(create_args, "string", "", "\"input\"");

        // input.value = "x";
        let stmt_write = b.node(body, "expression_statement", "");
        let assign_input = b.node(stmt_write, "assignment_expression", "");
        let input_value_write = b.node(assign_input, "member_expression", "left");
        b.private_use(input_value_write, "object", input_decl);
        b.leaf(
            input_value_write,
            "property_identifier",
            "property",
            "value",
        );
        b.token(assign_input, "=", "operator");
        b.leaf(assign_input, "string", "right", "\"x\"");

        // let later; later = document.getElementById("x"); later.value;
        let decl_later = b.node(body, "lexical_declaration", "");
        b.token(decl_later, "let", "");
        let later_declarator = b.node(decl_later, "variable_declarator", "");
        let later_decl = b.decl(later_declarator, "name");
        let stmt_later = b.node(body, "expression_statement", "");
        let assign_later = b.node(stmt_later, "assignment_expression", "");
        b.private_use(assign_later, "left", later_decl);
        b.token(assign_later, "=", "operator");
        let later_call = b.node(assign_later, "call_expression", "right");
        let later_member = b.node(later_call, "member_expression", "function");
        b.public_ident(later_member, "object", "document");
        b.leaf(
            later_member,
            "property_identifier",
            "property",
            "getElementById",
        );
        let later_args = b.node(later_call, "arguments", "arguments");
        b.leaf(later_args, "string", "", "\"x\"");
        let stmt_read = b.node(body, "expression_statement", "");
        let later_value = b.node(stmt_read, "member_expression", "");
        b.private_use(later_value, "object", later_decl);
        b.leaf(later_value, "property_identifier", "property", "value");

        // document.querySelector("#q").value = "y";
        let stmt_direct = b.node(body, "expression_statement", "");
        let assign_direct = b.node(stmt_direct, "assignment_expression", "");
        let direct_value = b.node(assign_direct, "member_expression", "left");
        let query_call = b.node(direct_value, "call_expression", "object");
        let query_member = b.node(query_call, "member_expression", "function");
        b.public_ident(query_member, "object", "document");
        b.leaf(
            query_member,
            "property_identifier",
            "property",
            "querySelector",
        );
        let query_args = b.node(query_call, "arguments", "arguments");
        b.leaf(query_args, "string", "", "\"#q\"");
        b.leaf(direct_value, "property_identifier", "property", "value");
        b.token(assign_direct, "=", "operator");
        b.leaf(assign_direct, "string", "right", "\"y\"");

        let graph = b.finish();
        let flow = analyze(&graph).expect("valid graph");
        let effects = flow["facts"]["effects"].as_array().unwrap();
        let has_dom = |id: usize| {
            effects.iter().any(|e| {
                e["source_id"] == id
                    && e["categories"]
                        .as_array()
                        .unwrap()
                        .iter()
                        .any(|c| c == "dom")
            })
        };
        assert!(has_dom(input_value_write));
        assert!(has_dom(later_value));
        assert!(has_dom(direct_value));
        assert!(has_dom(query_call));
        assert!(flow["counts"]["dom_effects"].as_u64().unwrap() >= 4);
    }

    #[test]
    fn invalid_graphs_and_no_input_mutation() {
        assert!(analyze(&json!({})).is_err());
        assert!(analyze(&json!({"nodes": [], "edges": []})).is_err());
        let mut b = Builder::new();
        let leaf = b.leaf(0, "identifier", "", "x");
        let _ = leaf;
        let graph = b.finish();
        let before = graph.clone();
        let flow = analyze(&graph).unwrap();
        assert_eq!(graph, before);
        assert_eq!(flow["counts"]["free_uses"], 1);

        let mut bad = graph.clone();
        bad["edges"].as_array_mut().unwrap().push(json!({
            "src": 99, "type": "child", "tgt": 1, "attrs": {"ordinal": 0}
        }));
        assert!(analyze(&bad).is_err());
        let _ = leaf;
    }
}
