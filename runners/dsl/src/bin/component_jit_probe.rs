//! Bounded probe: translate one integer arithmetic expression from an
//! Ozagia JS component graph into a substrate Term, compile it with the
//! existing public Rust JIT (`jit::compile`), and compare the native result
//! with the interpreter on the same Term and arguments.
//!
//! Input (stdin, <= 2 MiB):
//!   {"graph": <ozagia.js-component/2>, "root": <optional node id>,
//!    "args": {"x": 3, ...},
//!    "ranges": {"x": [lo, hi], ...}}   // optional
//! `root` may be omitted when the graph contains exactly one maximal
//! arithmetic expression. Output (stdout): one JSON report.
//!
//! When `ranges` is supplied, every expression variable must have an
//! inclusive `[lo, hi]` range. Rust interval propagation runs over the
//! translated Term arithmetic and requires the inputs, literals, and every
//! intermediate result to stay within the JS safe integer range
//! `[-(2^53-1), 2^53-1]`; declared args must also fall inside their declared
//! ranges. Any unsafe interval (including bound-arithmetic overflow) refuses
//! the request before standalone `jit::compile` is called. Without `ranges`,
//! the existing standalone compile path is unchanged. Production
//! `CompiledWhere` is not loosened.
//!
//! Supported JS arithmetic nodes: `binary_expression` with `+`, `-`, `*`,
//! `unary_expression` with unary `-` / `+`, `parenthesized_expression`,
//! integer `number` literals, and `identifier` operands. Everything else
//! (notably JS Float numbers, `/`, `%`, `**`, bitwise ops) is rejected.
//! No machine-code emitter or runtime code is added; this only reuses the
//! existing JIT API.

#[cfg(not(all(target_arch = "x86_64", target_os = "linux")))]
fn main() {
    eprintln!("component_jit_probe: existing jit::compile is only available on x86_64 Linux");
    std::process::exit(1);
}

#[cfg(all(target_arch = "x86_64", target_os = "linux"))]
fn main() {
    if let Err(error) = run() {
        eprintln!("component_jit_probe: {error}");
        std::process::exit(1);
    }
}

#[cfg(all(target_arch = "x86_64", target_os = "linux"))]
mod probe {
    use rustc_hash::FxHashMap;
    use serde_json::{json, Map, Value};
    use smallvec::SmallVec;
    use std::io::Read;
    use substrate_rs::component_aperture;
    use substrate_rs::graph::TypedGraph;
    use substrate_rs::jit;
    use substrate_rs::jsonio::term_to_json;
    use substrate_rs::sym::{Interner, Sym};
    use substrate_rs::term::{evaluate, Env, EvalCtx, TermArena, TermIdx, TermNode};
    use substrate_rs::value::Value as TermValue;

    const INPUT_LIMIT: u64 = 2 * 1024 * 1024;
    const MAX_NODES: usize = 12_000;
    const MAX_DEPTH: usize = 32;
    const MAX_TERMS: usize = 256;
    const MAX_VARS: usize = 5;
    const JS_SAFE_INT_MIN: i64 = -9_007_199_254_740_991;
    const JS_SAFE_INT_MAX: i64 = 9_007_199_254_740_991;

    type Result<T> = std::result::Result<T, String>;

    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    struct Interval {
        lo: i64,
        hi: i64,
    }

    impl Interval {
        fn from_bounds(lo: i64, hi: i64, context: &str) -> Result<Self> {
            if lo > hi {
                return Err(format!(
                    "{context}: lower bound {lo} exceeds upper bound {hi}"
                ));
            }
            Self::checked(i128::from(lo), i128::from(hi), context)
        }

        fn checked(lo: i128, hi: i128, context: &str) -> Result<Self> {
            if lo > hi {
                return Err(format!(
                    "{context}: interval lower bound {lo} exceeds upper bound {hi}"
                ));
            }
            if lo < i128::from(JS_SAFE_INT_MIN) || hi > i128::from(JS_SAFE_INT_MAX) {
                return Err(format!(
                    "{context}: interval [{lo}, {hi}] outside JS safe integer range [{JS_SAFE_INT_MIN}, {JS_SAFE_INT_MAX}]"
                ));
            }
            Ok(Self {
                lo: lo as i64,
                hi: hi as i64,
            })
        }

        fn neg(self, context: &str) -> Result<Self> {
            let lo = i128::from(self.hi)
                .checked_neg()
                .ok_or_else(|| format!("{context}: interval bound overflow"))?;
            let hi = i128::from(self.lo)
                .checked_neg()
                .ok_or_else(|| format!("{context}: interval bound overflow"))?;
            Self::checked(lo, hi, context)
        }

        fn add(self, other: Self, context: &str) -> Result<Self> {
            let lo = i128::from(self.lo)
                .checked_add(i128::from(other.lo))
                .ok_or_else(|| format!("{context}: interval bound overflow"))?;
            let hi = i128::from(self.hi)
                .checked_add(i128::from(other.hi))
                .ok_or_else(|| format!("{context}: interval bound overflow"))?;
            Self::checked(lo, hi, context)
        }

        fn sub(self, other: Self, context: &str) -> Result<Self> {
            let lo = i128::from(self.lo)
                .checked_sub(i128::from(other.hi))
                .ok_or_else(|| format!("{context}: interval bound overflow"))?;
            let hi = i128::from(self.hi)
                .checked_sub(i128::from(other.lo))
                .ok_or_else(|| format!("{context}: interval bound overflow"))?;
            Self::checked(lo, hi, context)
        }

        fn mul(self, other: Self, context: &str) -> Result<Self> {
            let mut lo = i128::MAX;
            let mut hi = i128::MIN;
            for (a, b) in [
                (self.lo, other.lo),
                (self.lo, other.hi),
                (self.hi, other.lo),
                (self.hi, other.hi),
            ] {
                let product = i128::from(a)
                    .checked_mul(i128::from(b))
                    .ok_or_else(|| format!("{context}: interval bound overflow"))?;
                lo = lo.min(product);
                hi = hi.max(product);
            }
            Self::checked(lo, hi, context)
        }
    }

    fn verify_term_ranges(
        arena: &TermArena,
        root: TermIdx,
        intervals: &FxHashMap<Sym, Interval>,
    ) -> Result<Interval> {
        let mut memo: FxHashMap<u32, Interval> = FxHashMap::default();
        verify_term_ranges_inner(arena, root, intervals, &mut memo)
    }

    fn verify_term_ranges_inner(
        arena: &TermArena,
        idx: TermIdx,
        intervals: &FxHashMap<Sym, Interval>,
        memo: &mut FxHashMap<u32, Interval>,
    ) -> Result<Interval> {
        if let Some(interval) = memo.get(&idx.0) {
            return Ok(*interval);
        }
        let interval = match arena.get(idx) {
            TermNode::Var { name } => *intervals.get(name).ok_or_else(|| {
                format!("range verification: missing interval for variable {name:?}")
            })?,
            TermNode::Lit {
                value: TermValue::Int(value),
            } => Interval::from_bounds(*value, *value, "integer literal")?,
            TermNode::Lit { value } => {
                return Err(format!(
                    "range verification refused non-integer literal {value:?}"
                ))
            }
            TermNode::Neg { arg } => {
                verify_term_ranges_inner(arena, *arg, intervals, memo)?.neg("unary -")?
            }
            TermNode::Plus { items } => {
                let mut acc = Interval { lo: 0, hi: 0 };
                for &item in items {
                    let next = verify_term_ranges_inner(arena, item, intervals, memo)?;
                    acc = acc.add(next, "addition")?;
                }
                acc
            }
            TermNode::Minus { a, b } => {
                let left = verify_term_ranges_inner(arena, *a, intervals, memo)?;
                let right = verify_term_ranges_inner(arena, *b, intervals, memo)?;
                left.sub(right, "subtraction")?
            }
            TermNode::Times { items } => {
                let mut acc = Interval { lo: 1, hi: 1 };
                for &item in items {
                    let next = verify_term_ranges_inner(arena, item, intervals, memo)?;
                    acc = acc.mul(next, "multiplication")?;
                }
                acc
            }
            other => {
                return Err(format!(
                    "range verification refused unsupported Term node {other:?}"
                ))
            }
        };
        memo.insert(idx.0, interval);
        Ok(interval)
    }

    fn parse_ranges(value: &Value, extractor: &Extractor<'_>) -> Result<FxHashMap<Sym, Interval>> {
        let object = value
            .as_object()
            .ok_or_else(|| "ranges must be an object".to_string())?;
        let mut by_name: FxHashMap<String, Interval> = FxHashMap::default();
        for (name, raw) in object {
            if !extractor.vars.contains_key(name.as_str()) {
                return Err(format!(
                    "range variable {name:?} is not used by the expression"
                ));
            }
            let pair = raw
                .as_array()
                .filter(|pair| pair.len() == 2)
                .ok_or_else(|| format!("range for {name:?} must be [lo, hi]"))?;
            let lo = pair[0]
                .as_i64()
                .ok_or_else(|| format!("range lower bound for {name:?} must be an i64"))?;
            let hi = pair[1]
                .as_i64()
                .ok_or_else(|| format!("range upper bound for {name:?} must be an i64"))?;
            let interval = Interval::from_bounds(lo, hi, &format!("range for {name:?}"))?;
            by_name.insert(name.clone(), interval);
        }
        let mut by_sym = FxHashMap::default();
        for (sym, name) in extractor.var_syms.iter().zip(extractor.var_order.iter()) {
            let interval = by_name
                .get(name)
                .copied()
                .ok_or_else(|| format!("missing range for variable {name:?}"))?;
            by_sym.insert(*sym, interval);
        }
        Ok(by_sym)
    }

    struct Extractor<'a> {
        nodes: &'a [Value],
        children: Vec<Vec<usize>>,
        parent: Vec<Option<usize>>,
        arena: TermArena,
        interner: Interner,
        vars: FxHashMap<String, u32>,
        var_order: Vec<String>,
        var_syms: Vec<Sym>,
        terms: usize,
    }

    impl<'a> Extractor<'a> {
        fn new(graph: &'a Value) -> Result<Self> {
            let nodes = graph["nodes"]
                .as_array()
                .ok_or_else(|| "missing graph.nodes".to_string())?;
            if nodes.is_empty() || nodes.len() > MAX_NODES {
                return Err("graph node count outside bounds".into());
            }
            let edges = graph["edges"]
                .as_array()
                .ok_or_else(|| "missing graph.edges".to_string())?;
            let mut children = vec![Vec::new(); nodes.len()];
            let mut parent = vec![None; nodes.len()];
            for edge in edges {
                if edge["type"] == "binds_to" {
                    continue;
                }
                let src = edge["src"]
                    .as_u64()
                    .and_then(|n| usize::try_from(n).ok())
                    .ok_or_else(|| "invalid edge src".to_string())?;
                let tgt = edge["tgt"]
                    .as_u64()
                    .and_then(|n| usize::try_from(n).ok())
                    .ok_or_else(|| "invalid edge tgt".to_string())?;
                if src >= nodes.len() || tgt >= nodes.len() || src >= tgt {
                    return Err("edge endpoint outside ordered graph".into());
                }
                if parent[tgt].replace(src).is_some() {
                    return Err("syntax node has multiple parents".into());
                }
                children[src].push(tgt);
            }
            for row in &mut children {
                row.sort_unstable_by_key(|&child| {
                    nodes[child]["attrs"]["ordered"]
                        .as_u64()
                        .unwrap_or(u64::MAX)
                });
            }
            Ok(Self {
                nodes,
                children,
                parent,
                arena: TermArena::new(),
                interner: Interner::new(),
                vars: FxHashMap::default(),
                var_order: Vec::new(),
                var_syms: Vec::new(),
                terms: 0,
            })
        }

        fn kind(&self, idx: usize) -> Result<&str> {
            self.nodes[idx]["type"]
                .as_str()
                .ok_or_else(|| format!("node {idx}: missing type"))
        }

        fn field_child(&self, idx: usize, field: &str) -> Option<usize> {
            self.children[idx]
                .iter()
                .copied()
                .find(|&child| self.nodes[child]["attrs"]["field"].as_str() == Some(field))
        }

        fn named_child(&self, idx: usize, nth: usize) -> Option<usize> {
            self.children[idx]
                .iter()
                .copied()
                .filter(|&child| self.nodes[child]["attrs"]["named"] == true)
                .nth(nth)
        }

        fn first_named_child(&self, idx: usize) -> Option<usize> {
            self.named_child(idx, 0)
        }

        fn leaf_token(&self, idx: usize) -> Result<String> {
            if let Some(token) = self.nodes[idx]["attrs"]["token"].as_str() {
                if !token.is_empty() {
                    return Ok(token.to_string());
                }
            }
            let kind = self.kind(idx)?;
            if self.children[idx].is_empty() && !kind.is_empty() {
                return Ok(kind.to_string());
            }
            Err(format!("node {idx}: missing token"))
        }

        fn operator(&self, idx: usize) -> Result<String> {
            if let Some(op_child) = self.field_child(idx, "operator") {
                return self.leaf_token(op_child);
            }
            for &child in &self.children[idx] {
                if self.nodes[child]["attrs"]["named"] == false {
                    if let Ok(text) = self.leaf_token(child) {
                        if is_operator(&text) {
                            return Ok(text);
                        }
                    }
                }
            }
            Err(format!("node {idx}: missing operator"))
        }

        fn push_term(&mut self, node: TermNode) -> Result<TermIdx> {
            if self.terms >= MAX_TERMS {
                return Err("expression exceeds JIT term budget (256)".into());
            }
            self.terms += 1;
            Ok(self.arena.add(node))
        }

        fn var_term(&mut self, name: &str) -> Result<TermIdx> {
            if !self.vars.contains_key(name) {
                if self.vars.len() >= MAX_VARS {
                    return Err("expression exceeds JIT variable budget (5)".into());
                }
                let position = self.vars.len() as u32;
                let sym = self.interner.intern(name);
                self.vars.insert(name.to_string(), position);
                self.var_order.push(name.to_string());
                self.var_syms.push(sym);
            }
            let index = self.vars[name] as usize;
            let sym = self.var_syms[index];
            self.push_term(TermNode::Var { name: sym })
        }

        fn translate(&mut self, mut idx: usize, depth: usize) -> Result<TermIdx> {
            if depth >= MAX_DEPTH {
                return Err("expression exceeds JIT depth budget (32)".into());
            }
            let mut paren_guard = 0usize;
            while self.kind(idx)? == "parenthesized_expression" {
                paren_guard += 1;
                if paren_guard > MAX_DEPTH {
                    return Err("parenthesized_expression nesting exceeds bound".into());
                }
                idx = self.first_named_child(idx).ok_or_else(|| {
                    "parenthesized_expression has no inner expression".to_string()
                })?;
            }
            let kind = self.kind(idx)?.to_string();
            match kind.as_str() {
                "number" => {
                    let token = self.nodes[idx]["attrs"]["token"]
                        .as_str()
                        .ok_or_else(|| format!("number node {idx}: missing token"))?;
                    let value: i64 = token
                        .parse()
                        .map_err(|_| format!("unsupported non-i64 number literal {token:?}"))?;
                    self.push_term(TermNode::Lit {
                        value: TermValue::Int(value),
                    })
                }
                "identifier" => {
                    let attrs = &self.nodes[idx]["attrs"];
                    let name = if let Some(token) =
                        attrs["token"].as_str().filter(|token| !token.is_empty())
                    {
                        token.to_string()
                    } else if let Some(symbol) = attrs["symbol"].as_u64() {
                        // ':' cannot occur in a JS identifier. Keep bound slots
                        // disjoint from free source names such as `sym12`.
                        format!("slot:{symbol}")
                    } else {
                        return Err(format!(
                            "identifier node {idx}: needs token or bound symbol"
                        ));
                    };
                    self.var_term(&name)
                }
                "unary_expression" => {
                    let op = self.operator(idx)?;
                    let arg = self
                        .field_child(idx, "argument")
                        .or_else(|| self.first_named_child(idx))
                        .ok_or_else(|| "unary_expression missing argument".to_string())?;
                    let operand = self.translate(arg, depth + 1)?;
                    match op.as_str() {
                        "-" => self.push_term(TermNode::Neg { arg: operand }),
                        "+" => Ok(operand),
                        other => Err(format!("unsupported unary operator {other:?}")),
                    }
                }
                "binary_expression" => {
                    let op = self.operator(idx)?;
                    let left = self
                        .field_child(idx, "left")
                        .or_else(|| self.named_child(idx, 0))
                        .ok_or_else(|| "binary_expression missing left operand".to_string())?;
                    let right = self
                        .field_child(idx, "right")
                        .or_else(|| self.named_child(idx, 1))
                        .ok_or_else(|| "binary_expression missing right operand".to_string())?;
                    let left = self.translate(left, depth + 1)?;
                    let right = self.translate(right, depth + 1)?;
                    match op.as_str() {
                        "+" => self.push_term(TermNode::Plus {
                            items: vec![left, right],
                        }),
                        "-" => self.push_term(TermNode::Minus { a: left, b: right }),
                        "*" => self.push_term(TermNode::Times {
                            items: vec![left, right],
                        }),
                        other => Err(format!("unsupported binary operator {other:?}")),
                    }
                }
                other => Err(format!("unsupported expression node type {other:?}")),
            }
        }

        fn auto_root(&self) -> Result<usize> {
            let mut roots = Vec::new();
            for idx in 0..self.nodes.len() {
                let is_arithmetic = match self.kind(idx).unwrap_or("") {
                    "binary_expression" => self
                        .operator(idx)
                        .is_ok_and(|op| matches!(op.as_str(), "+" | "-" | "*")),
                    "unary_expression" => self
                        .operator(idx)
                        .is_ok_and(|op| matches!(op.as_str(), "+" | "-")),
                    _ => false,
                };
                if !is_arithmetic {
                    continue;
                }
                let mut nested = false;
                let mut ancestor = self.parent[idx];
                while let Some(up) = ancestor {
                    if matches!(
                        self.kind(up).unwrap_or(""),
                        "binary_expression" | "unary_expression"
                    ) {
                        nested = true;
                        break;
                    }
                    ancestor = self.parent[up];
                }
                if !nested {
                    roots.push(idx);
                }
            }
            match roots.as_slice() {
                [only] => Ok(*only),
                [] => Err("no arithmetic expression root found; pass root".into()),
                many => Err(format!(
                    "ambiguous arithmetic roots {many:?}; pass explicit root"
                )),
            }
        }
    }

    fn is_operator(text: &str) -> bool {
        matches!(
            text,
            "+" | "-"
                | "*"
                | "/"
                | "%"
                | "**"
                | "=="
                | "==="
                | "!="
                | "!=="
                | "<"
                | "<="
                | ">"
                | ">="
                | "&&"
                | "||"
                | "??"
                | "!"
                | "~"
                | "&"
                | "|"
                | "^"
                | "<<"
                | ">>"
                | ">>>"
        )
    }

    pub fn run() -> Result<()> {
        let mut bytes = Vec::new();
        std::io::stdin()
            .take(INPUT_LIMIT + 1)
            .read_to_end(&mut bytes)
            .map_err(|error| format!("stdin read failed: {error}"))?;
        if bytes.len() as u64 > INPUT_LIMIT {
            return Err("input exceeds 2 MiB budget".into());
        }
        let request: Value =
            serde_json::from_slice(&bytes).map_err(|error| format!("invalid JSON: {error}"))?;
        let request_object = request
            .as_object()
            .ok_or_else(|| "request must be a JSON object".to_string())?;
        for key in request_object.keys() {
            if !matches!(key.as_str(), "graph" | "root" | "args" | "ranges") {
                return Err(format!("unknown request field {key:?}"));
            }
        }
        let graph = request
            .get("graph")
            .ok_or_else(|| "missing request.graph".to_string())?;
        component_aperture::project(graph, false)
            .map_err(|error| format!("invalid Ozagia JS component graph: {error}"))?;

        let mut extractor = Extractor::new(graph)?;
        let root = match request.get("root") {
            Some(value) => value
                .as_u64()
                .and_then(|n| usize::try_from(n).ok())
                .filter(|&n| n < extractor.nodes.len())
                .ok_or_else(|| "root must be an in-range node id".to_string())?,
            None => extractor.auto_root()?,
        };
        let root_term = extractor.translate(root, 0)?;

        let mut parsed_args: FxHashMap<String, i64> = FxHashMap::default();
        if let Some(args) = request.get("args") {
            let args = args
                .as_object()
                .ok_or_else(|| "args must be an object".to_string())?;
            for (name, value) in args {
                let integer = value
                    .as_i64()
                    .ok_or_else(|| format!("arg {name:?} must be an i64"))?;
                parsed_args.insert(name.clone(), integer);
            }
        }
        for name in &extractor.var_order {
            if !parsed_args.contains_key(name) {
                return Err(format!("missing integer arg for variable {name:?}"));
            }
        }
        if let Some(extra) = parsed_args
            .keys()
            .find(|name| !extractor.vars.contains_key(name.as_str()))
        {
            return Err(format!("argument {extra:?} is not used by the expression"));
        }

        let range_intervals = match request.get("ranges") {
            Some(raw_ranges) => Some(parse_ranges(raw_ranges, &extractor)?),
            None => None,
        };
        let mut verified_root_range = None;
        if let Some(ref intervals) = range_intervals {
            for (sym, name) in extractor.var_syms.iter().zip(extractor.var_order.iter()) {
                let value = parsed_args[name];
                if !(JS_SAFE_INT_MIN..=JS_SAFE_INT_MAX).contains(&value) {
                    return Err(format!(
                        "argument {name:?}={value} outside JS safe integer range [{JS_SAFE_INT_MIN}, {JS_SAFE_INT_MAX}]"
                    ));
                }
                let interval = intervals[sym];
                if value < interval.lo || value > interval.hi {
                    return Err(format!(
                        "argument {name:?}={value} outside declared range [{}, {}]",
                        interval.lo, interval.hi
                    ));
                }
            }
            let root_interval = verify_term_ranges(&extractor.arena, root_term, intervals)?;
            verified_root_range = Some(root_interval);
        }

        let mut env: Env = SmallVec::new();
        let mut arg_values = Vec::with_capacity(extractor.var_order.len());
        let mut args_json = Map::new();
        for (sym, name) in extractor.var_syms.iter().zip(extractor.var_order.iter()) {
            let value = parsed_args[name];
            env.push((*sym, TermValue::Int(value)));
            arg_values.push(value);
            args_json.insert(name.clone(), json!(value));
        }

        let empty_graph = TypedGraph::new();
        let mut eval_ctx = EvalCtx::new(&empty_graph, &extractor.interner);
        let interpreted = evaluate(&extractor.arena, root_term, &mut env, &mut eval_ctx);
        let interpreter_result = match interpreted {
            TermValue::Int(value) => value,
            TermValue::Bool(value) => i64::from(value),
            other => return Err(format!("interpreter returned non-integer {other:?}")),
        };

        let mut var_indices: FxHashMap<Sym, u32> = FxHashMap::default();
        for (index, sym) in extractor.var_syms.iter().enumerate() {
            var_indices.insert(*sym, index as u32);
        }
        // When ranges were supplied, reaching this point means the interval
        // proof above already admitted every input and intermediate; unsafe
        // requests returned before standalone jit::compile was called.
        let jitted = jit::compile(&extractor.arena, root_term, &var_indices)
            .ok_or_else(|| "existing JIT declined the translated Term".to_string())?;
        if jitted.needs_ctx() {
            return Err("arithmetic probe unexpectedly needs graph context".into());
        }
        let jit_result = jitted.call_pure(&arg_values);
        if jit_result != interpreter_result {
            return Err(format!(
                "JIT/interpreter mismatch: jit={jit_result} interp={interpreter_result}"
            ));
        }

        // Diagnostic only: the rule-where path is the production JIT
        // integration point. Report whether it accepts this same Term.
        let rule_where_jit_accepted =
            jit::CompiledWhere::try_compile(&extractor.arena, root_term, &extractor.var_syms)
                .is_some();

        let range_verification = match verified_root_range {
            Some(root_interval) => {
                let mut variable_ranges = Map::new();
                if let Some(ref intervals) = range_intervals {
                    for (sym, name) in extractor.var_syms.iter().zip(extractor.var_order.iter()) {
                        let interval = intervals[sym];
                        variable_ranges.insert(name.clone(), json!([interval.lo, interval.hi]));
                    }
                }
                json!({
                    "checked": true,
                    "safe": true,
                    "variables": variable_ranges,
                    "root_interval": [root_interval.lo, root_interval.hi],
                })
            }
            None => Value::Null,
        };

        let mut report = json!({
            "schema_version": 1,
            "root": root,
            "variables": extractor.var_order,
            "args": args_json,
            "term_nodes": extractor.arena.len(),
            "term": term_to_json(&extractor.arena, root_term, &extractor.interner),
            "jit": {
                "compiled": true,
                "needs_ctx": jitted.needs_ctx(),
                "arity": jitted.arity(),
                "code_bytes": jitted.code_len(),
                "result": jit_result,
                "interpreter_result": interpreter_result,
                "matches_interpreter": true,
            },
            "rule_where_jit_accepted": rule_where_jit_accepted,
        });
        if !range_verification.is_null() {
            report["range_verification"] = range_verification;
        }
        println!(
            "{}",
            serde_json::to_string(&report)
                .map_err(|error| format!("report serialization failed: {error}"))?
        );
        Ok(())
    }

    #[cfg(test)]
    mod tests {
        use super::*;

        fn lit(arena: &mut TermArena, value: i64) -> TermIdx {
            arena.add(TermNode::Lit {
                value: TermValue::Int(value),
            })
        }

        fn var(arena: &mut TermArena, interner: &mut Interner, name: &str) -> TermIdx {
            let name = interner.intern(name);
            arena.add(TermNode::Var { name })
        }

        fn sym_intervals(
            interner: &mut Interner,
            pairs: &[(&str, i64, i64)],
        ) -> FxHashMap<Sym, Interval> {
            pairs
                .iter()
                .map(|(name, lo, hi)| {
                    (
                        interner.intern(name),
                        Interval::from_bounds(*lo, *hi, "test range").unwrap(),
                    )
                })
                .collect()
        }

        #[test]
        fn interval_propagates_through_translated_arithmetic() {
            let mut arena = TermArena::new();
            let mut interner = Interner::new();
            let a = var(&mut arena, &mut interner, "a");
            let two = lit(&mut arena, 2);
            let plus = arena.add(TermNode::Plus {
                items: vec![a, two],
            });
            let three = lit(&mut arena, 3);
            let b = var(&mut arena, &mut interner, "b");
            let minus = arena.add(TermNode::Minus { a: three, b });
            let root = arena.add(TermNode::Times {
                items: vec![plus, minus],
            });
            let vars = sym_intervals(&mut interner, &[("a", 1, 4), ("b", -2, 5)]);
            assert_eq!(
                verify_term_ranges(&arena, root, &vars).unwrap(),
                Interval { lo: -12, hi: 30 }
            );
        }

        #[test]
        fn interval_refuses_unsafe_intermediates_and_bound_overflow() {
            let mut arena = TermArena::new();
            let mut interner = Interner::new();
            let a = var(&mut arena, &mut interner, "a");
            let root = arena.add(TermNode::Times { items: vec![a, a] });
            let vars = sym_intervals(&mut interner, &[("a", 3_000_000_000, 3_000_000_000)]);
            let error = verify_term_ranges(&arena, root, &vars).unwrap_err();
            assert!(error.contains("outside JS safe integer range"), "{error}");

            let edge = Interval::from_bounds(JS_SAFE_INT_MAX, JS_SAFE_INT_MAX, "edge").unwrap();
            assert!(edge.add(Interval { lo: 1, hi: 1 }, "add").is_err());
            assert!(edge.mul(edge, "mul").is_err());
            assert!(Interval::from_bounds(
                9_007_199_254_740_992,
                9_007_199_254_740_992,
                "too large",
            )
            .is_err());
            assert_eq!(
                Interval::from_bounds(JS_SAFE_INT_MIN, JS_SAFE_INT_MAX, "full")
                    .unwrap()
                    .neg("neg")
                    .unwrap(),
                Interval {
                    lo: JS_SAFE_INT_MIN,
                    hi: JS_SAFE_INT_MAX
                }
            );

            let big_literal = lit(&mut arena, JS_SAFE_INT_MAX + 1);
            let vars = sym_intervals(&mut interner, &[("a", 0, 1)]);
            let error = verify_term_ranges(&arena, big_literal, &vars).unwrap_err();
            assert!(error.contains("outside JS safe integer range"), "{error}");
        }

        #[test]
        fn range_parser_requires_complete_safe_intervals() {
            let graph = json!({
                "nodes": [{"type": "identifier", "attrs": {"token": "x"}}],
                "edges": []
            });
            let mut extractor = Extractor::new(&graph).unwrap();
            let _ = extractor.translate(0, 0).unwrap();
            assert!(parse_ranges(&json!({"x": [1, 2]}), &extractor).is_ok());
            assert!(parse_ranges(&json!({}), &extractor).is_err());
            assert!(parse_ranges(&json!({"x": [2, 1]}), &extractor).is_err());
            assert!(parse_ranges(&json!({"x": [1, 2], "y": [0, 1]}), &extractor).is_err());
            assert!(
                parse_ranges(&json!({"x": [-9_007_199_254_740_992_i64, 0]}), &extractor).is_err()
            );
        }
    }
}

#[cfg(all(target_arch = "x86_64", target_os = "linux"))]
fn run() -> Result<(), String> {
    probe::run()
}
