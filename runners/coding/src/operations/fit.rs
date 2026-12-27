//! Synthesize an integer return expression from demonstrations. A second
//! block of observations can veto the result but never enters the search.
//! Nothing in the workspace is imported, compiled or executed.
use super::python;
use crate::{evidence::Evidence, source::*};
use serde_json::json;
use std::collections::{BTreeMap, BTreeSet};
use substrate_rs::value::{SurfaceKind, Value};
use tree_sitter::Node;

struct Rows(Vec<Vec<i64>>);

impl Rows {
    fn parse(
        text: &str,
        arity: usize,
        minimum: usize,
        seen: &mut BTreeSet<Vec<i64>>,
    ) -> Result<Self> {
        let rows: Vec<Vec<i64>> = serde_json::from_str(text)
            .map_err(|_| "expected arrays of integers in parameter order, with the result last")?;
        if !(minimum..=32).contains(&rows.len()) {
            return Err(format!("expected {minimum} to 32 rows"));
        }
        for row in &rows {
            if row.len() != arity + 1 {
                return Err(format!("expected {arity} arguments followed by a result"));
            }
            if !seen.insert(row[..arity].to_vec()) {
                return Err("each example and check needs a distinct input".into());
            }
        }
        Ok(Self(rows))
    }

    fn failures(&self, s: &Source<'_>, expr: Node<'_>, names: &[&str]) -> Result<usize> {
        let mut failed = 0;
        for row in &self.0 {
            let actual = read_integer(s, expr, names, row, 0)?;
            failed += usize::from(actual != row[names.len()]);
        }
        Ok(failed)
    }

    fn fit(&self, graph: &mut Evidence, names: &[&str]) -> Result<String> {
        let examples = self
            .0
            .iter()
            .map(|row| {
                let inputs: BTreeMap<_, _> = names.iter().zip(row).collect();
                json!({"inputs": inputs, "output": row[names.len()]})
            })
            .collect::<Vec<_>>();
        // These three operators have the same surface syntax in the
        // enumerator and Python. Read the text back independently below.
        let result = graph.evaluate(&json!({
            "type":"SynthEnumerate",
            "examples":{"type":"Lit","value":examples},
            "ops":{"type":"Lit","value":["Plus","Minus","Times"]},
            "max_size":9, "max_candidates":100000, "field":"term_str"
        }))?;
        match result {
            Value::Surface(SurfaceKind::Text, bytes) => {
                String::from_utf8(bytes.to_vec()).map_err(|_| "invalid synthesis output".into())
            }
            _ => Err("no matching integer expression within the search budget".into()),
        }
    }
}

// Check the spelling and precedence of both source revisions directly
// from the parsed Python. Intermediate overflow is outside this contract.
pub(super) fn read_integer(
    s: &Source<'_>,
    expr: Node<'_>,
    names: &[&str],
    row: &[i64],
    depth: usize,
) -> Result<i64> {
    if depth > 32 {
        return Err("return expression too deep".into());
    }
    let expr = ungroup(expr);
    let read = |key| read_integer(s, field(expr, key)?, names, row, depth + 1);
    let result = match expr.kind() {
        "identifier" => {
            return names
                .iter()
                .position(|x| *x == s.get(expr))
                .map(|pos| row[pos])
                .ok_or_else(|| "return uses a non-parameter".into())
        }
        "integer" => {
            return s
                .get(expr)
                .parse()
                .map_err(|_| "expected a signed 64-bit decimal integer".into())
        }
        "unary_operator" if s.is(expr, "operator", "-") => {
            // The magnitude of i64::MIN alone is outside the range.
            let arg = field(expr, "argument")?;
            if arg.kind() == "integer" && s.get(arg) == "9223372036854775808" {
                return Ok(i64::MIN);
            }
            read("argument")?.checked_neg()
        }
        "binary_operator" => {
            let (a, b) = (read("left")?, read("right")?);
            match s.get(field(expr, "operator")?) {
                "+" => a.checked_add(b),
                "-" => a.checked_sub(b),
                "*" => a.checked_mul(b),
                _ => {
                    return Err(
                        "only integer addition, subtraction and multiplication can be checked"
                            .into(),
                    )
                }
            }
        }
        _ => return Err("expected a pure integer expression over the function parameters".into()),
    };
    result.ok_or_else(|| "intermediate outside the signed 64-bit range".into())
}

fn signature<'a>(s: &'a Source<'_>, function: Node<'a>) -> Result<Vec<&'a str>> {
    if function.parent() != Some(s.root()) || !s.get(function).starts_with("def ") {
        return Err("expected a plain top-level Python function".into());
    }
    let mut names = Vec::new();
    for mut param in children(field(function, "parameters")?) {
        if param.kind() == "typed_parameter" && s.is(param, "type", "int") {
            param = param.named_child(0).ok_or("missing parameter")?;
        }
        if param.kind() != "identifier" {
            return Err("expected positional integer parameters".into());
        }
        let name = identifier(s.get(param))?;
        if names.contains(&name) || name.starts_with("__") {
            return Err("expected distinct non-reserved parameter names".into());
        }
        names.push(name);
    }
    if !(1..=4).contains(&names.len())
        || function
            .child_by_field_name("return_type")
            .is_some_and(|n| s.get(n) != "int")
    {
        return Err("expected one to four parameters and an integer result".into());
    }
    Ok(names)
}

fn returned<'a>(function: Node<'a>) -> Result<Node<'a>> {
    let statements = children(field(function, "body")?)
        .into_iter()
        .filter(|n| n.kind() != "comment")
        .collect::<Vec<_>>();
    let stmt = match statements.as_slice() {
        [stmt] => stmt,
        [doc, stmt]
            if doc.kind() == "expression_statement"
                && doc.named_child(0).is_some_and(|n| {
                    n.kind() == "string" && nodes(n, "interpolation").next().is_none()
                }) =>
        {
            stmt
        }
        _ => return Err("expected a single return, optionally after a docstring".into()),
    };
    if stmt.kind() != "return_statement"
        || stmt.named_child_count() != 1
        || nodes(*stmt, "comment").next().is_some()
    {
        return Err("expected one uncommented return expression".into());
    }
    stmt.named_child(0)
        .ok_or_else(|| "missing expression".into())
}

/// Recheck the actual Python expression, including edits from other
/// operators. Use the same signature and checked arithmetic as synthesis.
pub(crate) fn check_return(s: &Source<'_>, function: Node<'_>, rows: &[Vec<i64>]) -> Result<bool> {
    let names = signature(s, function)?;
    let expr = returned(function)?;
    for row in rows {
        if row.len() != names.len() + 1 {
            return Err("integer examples must match the function's arity".into());
        }
        if read_integer(s, expr, &names, row, 0)? != row[names.len()] {
            return Ok(false);
        }
    }
    Ok(true)
}

pub(crate) fn plan(
    s: &Source<'_>,
    graph: &mut Evidence,
    owner: &str,
    from: &str,
    check: &str,
) -> Result<Vec<Edit>> {
    let function = python::function(s, graph, owner)?;
    let names = signature(s, function)?;
    let expr = returned(function)?;
    let mut seen = BTreeSet::new();
    let examples = Rows::parse(from, names.len(), 2, &mut seen)?;
    let checks = Rows::parse(check, names.len(), 1, &mut seen)?;
    let misses = examples.failures(s, expr, &names)?;
    let failures = checks.failures(s, expr, &names)?;
    graph.observe(
        "CodeExpressionCheck",
        &[
            ("function", owner),
            ("parameter_order", &names.join(",")),
            ("examples", &examples.0.len().to_string()),
            ("checks", &checks.0.len().to_string()),
            ("example_failures", &misses.to_string()),
            ("check_failures", &failures.to_string()),
            ("method", "checked_integer_syntax"),
        ],
    )?;
    if misses == 0 {
        return if failures == 0 {
            Ok(vec![])
        } else {
            Err("checks refute the current return, provide a distinguishing example".into())
        };
    }
    let candidate = examples.fit(graph, &names)?;
    let parsed = Source::parse("candidate.py", &candidate)?;
    let stmt = parsed.root().named_child(0).ok_or("missing candidate")?;
    let value = stmt.named_child(0).ok_or("missing candidate expression")?;
    if parsed.root().named_child_count() != 1
        || stmt.kind() != "expression_statement"
        || stmt.named_child_count() != 1
        || parsed.get(value) != candidate
    {
        return Err("expected one synthesized expression".into());
    }
    let missed = examples.failures(&parsed, value, &names)?;
    let failed = checks.failures(&parsed, value, &names)?;
    graph.observe(
        "CodeExpressionCandidate",
        &[
            ("engine", "SynthEnumerate"),
            ("expression", &candidate),
            ("example_failures", &missed.to_string()),
            ("check_failures", &failed.to_string()),
        ],
    )?;
    if missed != 0 || failed != 0 {
        return Err(format!(
            "candidate disagrees on {missed} examples and {failed} checks"
        ));
    }
    Ok(vec![Edit::replace(expr, candidate)])
}
