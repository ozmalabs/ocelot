//! Extract a length limit and a label-width limit from two consuming
//! validators. Follow the row parameter to the rejection branch in each
//! function. A constant elsewhere in the file cannot supply a bound.
use super::*;

#[derive(Clone, serde::Serialize)]
pub(super) struct Readers {
    pub browser: String,
    pub native: String,
    pub permission: String,
}

impl Readers {
    pub(super) fn find(
        &self,
        file: &Snapshot,
        paths: &mut BTreeMap<&'static str, String>,
        budget: &mut usize,
    ) -> Result<()> {
        let (role, keyword, kind, member) = match file.path.rsplit('.').next() {
            Some("js" | "mjs") => ("browser", "function", "function_declaration", &self.browser),
            Some("rs") => ("native", "fn", "function_item", &self.native),
            _ => return Ok(()),
        };
        if !might_define(&file.text, keyword, member)
            || file
                .path
                .split('/')
                .any(|s| matches!(s, "tests" | "test" | "fixtures" | "vendor"))
        {
            return Ok(());
        }
        *budget = budget.checked_sub(1).ok_or("narrow the decoder inputs")?;
        let s = Source::snapshot(&file.path, &file.text)?;
        for n in nodes(s.root(), kind).filter(|&n| s.is(n, "name", member)) {
            if !(n.parent() == Some(s.root())
                || n.parent().is_some_and(|p| {
                    p.kind() == "export_statement" && p.parent() == Some(s.root())
                }))
                || paths.insert(role, file.path.clone()).is_some()
            {
                return Err(format!("ambiguous consumer {member}"));
            }
        }
        Ok(())
    }
    pub(super) fn paths(&self, mut found: BTreeMap<&str, String>) -> Result<Vec<String>> {
        ["browser", "native"]
            .into_iter()
            .map(|k| found.remove(k).ok_or_else(|| format!("missing {k} limits")))
            .collect()
    }
}

pub(super) fn inspect(s: &Source<'_>, g: &Goal, pair: &Readers) -> Result<(usize, usize, usize)> {
    let (member, kind) = match s.language {
        Language::JavaScript => (&pair.browser, "function_declaration"),
        Language::Rust => (&pair.native, "function_item"),
        _ => return Err("expected JavaScript and Rust consumers".into()),
    };
    let function = one(
        nodes(s.root(), kind).filter(|&n| s.is(n, "name", member)),
        member,
    )?;
    s.check_reachable(function)?;
    let (count, width) = match s.language {
        Language::JavaScript => browser(s, g, function)?,
        _ => native(s, g, function)?,
    };
    Ok((count, width, function.start_position().row + 1))
}

fn clauses<'n>(s: &Source<'_>, root: Node<'n>, op: &str) -> Result<Vec<Node<'n>>> {
    let mut pending = vec![root];
    let mut parts = vec![];
    while let Some(node) = pending.pop() {
        let n = ungroup(node);
        if parts.len() + pending.len() > 32 {
            return Err("narrow the validation predicate".into());
        }
        if n.kind() == "binary_expression" && s.is(n, "operator", op) {
            pending.push(field(n, "right")?);
            pending.push(field(n, "left")?);
        } else {
            parts.push(n);
        }
    }
    Ok(parts)
}

fn number(s: &Source<'_>, n: Node<'_>) -> Result<usize> {
    if !matches!(n.kind(), "number" | "integer_literal") {
        return Err("expected a literal row limit".into());
    }
    s.get(n)
        .parse()
        .map_err(|_| "expected a positive integer limit".into())
}

fn compact(s: &Source<'_>, n: Node<'_>) -> String {
    s.get(n).split_ascii_whitespace().collect()
}

fn browser(s: &Source<'_>, g: &Goal, f: Node<'_>) -> Result<(usize, usize)> {
    let [rows, min, max] = children(field(f, "parameters")?)[..] else {
        return Err("expected rows and range arguments".into());
    };
    let (source, min, max) = (name(s, rows)?, name(s, min)?, name(s, max)?);
    let [reject, accept] = statements(field(f, "body")?)[..] else {
        return Err("expected one browser rejection path".into());
    };
    if reject.kind() != "if_statement"
        || reject.child_by_field_name("alternative").is_some()
        || compact(s, field(reject, "consequence")?).trim_end_matches(';') != "return[]"
        || accept.kind() != "return_statement"
        || accept.named_child(0).is_none_or(|n| s.get(n) != source)
    {
        return Err("expected a rejected array or the original rows".into());
    }
    let checks = clauses(s, field(reject, "condition")?, "||")?;
    if checks.len() != 5
        || !checks
            .iter()
            .any(|&n| compact(s, n) == format!("!Array.isArray({source})"))
    {
        return Err("unexpected browser rejection conditions".into());
    }
    let size = one(
        checks
            .iter()
            .copied()
            .filter(|&v| s.is(v, "operator", ">") && s.is(v, "left", &format!("{source}.length"))),
        "array length rejection",
    )?;
    let count = number(s, field(size, "right")?)?;
    let every = one(
        checks.iter().filter_map(|&n| {
            let call = n.child_by_field_name("argument")?;
            (s.is(n, "operator", "!") && s.is(call, "function", &format!("{source}.every")))
                .then_some(call)
        }),
        "per-row validation",
    )?;
    let arrow = one(
        children(field(every, "arguments")?).into_iter(),
        "row predicate",
    )?;
    let row = name(s, field(arrow, "parameter")?)?;
    let values = clauses(s, field(arrow, "body")?, "&&")?;
    let label = format!("{row}.{}", g.label);
    let value = format!("{row}.{}", g.value);
    if values.len() != 8
        || !values.iter().any(|&n| {
            s.is(n, "operator", "===")
                && compact(s, n.child_by_field_name("left").unwrap_or(n))
                    == format!("typeof{label}")
                && n.child_by_field_name("right")
                    .is_some_and(|x| matches!(s.get(x), "'string'" | "\"string\""))
        })
    {
        return Err("unexpected browser row predicate".into());
    }
    for test in [
        row.to_string(),
        format!("Object.keys({row}).length===2"),
        format!("Number.isInteger({value})"),
        format!("{value}>={min}"),
        format!("{value}<={max}"),
        format!("{label}.trim()==={label}"),
    ] {
        if !values.iter().any(|&n| compact(s, n) == test) {
            return Err("incomplete browser row constraints".into());
        }
    }
    let pattern = one(
        values.iter().filter_map(|&node| {
            let func = node.child_by_field_name("function")?;
            let regex = func.child_by_field_name("object")?;
            (regex.kind() == "regex"
                && s.is(func, "property", "test")
                && s.is(node, "arguments", &format!("({label})")))
            .then_some(regex)
        }),
        "anchored label test",
    )?;
    let regex = s.get(pattern);
    let (atom, limit) = regex
        .strip_prefix("/^")
        .and_then(|v| v.strip_suffix("}$/u"))
        .and_then(|v| v.rsplit_once("{1,"))
        .ok_or("expected one Unicode character class and a bounded repeat")?;
    if !matches!(atom, "." | r"[^\p{C}\p{Zl}\p{Zp}]") {
        return Err("ambiguous label pattern".into());
    }
    let width = limit
        .parse::<usize>()
        .map_err(|_| "missing browser label limit")?;
    for key in [&g.label, &g.value] {
        let seen = checks.iter().any(|&n| {
            let Some(mapper) = nodes(n, "arrow_function").next() else {
                return false;
            };
            let Some(arg) = mapper.child_by_field_name("parameter") else {
                return false;
            };
            let id = s.get(arg);
            s.is(n, "operator", "!==")
                && arg.kind() == "identifier"
                && nodes(n, "new_expression").any(|v| s.is(v, "constructor", "Set"))
                && compact(s, n)
                    == format!("newSet({source}.map({id}=>{id}.{key})).size!=={source}.length")
        });
        if !seen {
            return Err("missing browser uniqueness constraint".into());
        }
    }
    Ok((count, width))
}

fn native(s: &Source<'_>, g: &Goal, f: Node<'_>) -> Result<(usize, usize)> {
    let body = field(f, "body")?;
    let filter = one(
        nodes(body, "let_declaration").filter(|&n| {
            n.child_by_field_name("value")
                .and_then(|value| value.child_by_field_name("function"))
                .is_some_and(|fun| s.is(fun, "field", "filter"))
        }),
        "native row filter",
    )?;
    let array = field(filter, "value")?;
    let param = field(f, "parameters")?
        .named_child(0)
        .ok_or("missing native rows")?;
    let input = name(s, field(param, "pattern")?)?;
    let receiver = field(field(array, "function")?, "value")?;
    if filter.parent() != Some(body)
        || !s.is(field(filter, "pattern")?, "type", "Some")
        || compact(s, receiver) != format!("{input}.as_array()")
        || compact(s, field(filter, "alternative")?) != "{returnvec![];}"
    {
        return Err("expected an array filter with an empty fallback".into());
    }
    let seq = name(
        s,
        field(filter, "pattern")?
            .named_child(1)
            .ok_or("expected a bound array")?,
    )?;
    let closure = one(nodes(array, "closure_expression"), "array size predicate")?;
    let limit = field(closure, "body")?;
    let local = name(
        s,
        one(
            children(field(closure, "parameters")?).into_iter(),
            "array receiver",
        )?,
    )?;
    if !s.is(limit, "operator", "<=")
        || compact(s, field(limit, "left")?) != format!("{local}.len()")
    {
        return Err("expected an inclusive native array limit".into());
    }
    let count = number(s, field(limit, "right")?)?;
    let walk = one(
        nodes(body, "for_expression").filter(|&n| s.is(n, "value", seq)),
        "validated row loop",
    )?;
    if walk.start_byte() <= filter.end_byte()
        || walk.parent().and_then(|p| p.parent()) != Some(body)
    {
        return Err("the native array filter must precede iteration".into());
    }
    let row = name(s, field(walk, "pattern")?)?;
    let [unpack, reject, append] = statements(field(walk, "body")?)[..] else {
        return Err("expected row decoding, guard and append".into());
    };
    let [number_pat, label_pat] = children(field(unpack, "pattern")?)[..] else {
        return Err("expected value and label".into());
    };
    let val = name(
        s,
        number_pat.named_child(1).ok_or("missing number binding")?,
    )?;
    let text = name(s, label_pat.named_child(1).ok_or("missing label binding")?)?;
    let [num, label] = children(field(unpack, "value")?)[..] else {
        return Err("incomplete native row read".into());
    };
    let reject = reject.named_child(0).ok_or("missing row rejection")?;
    if !s.is(number_pat, "type", "Some")
        || !s.is(label_pat, "type", "Some")
        || nodes(num, "string_literal").all(|k| s.get(k) != format!("\"{}\"", g.value))
        || nodes(label, "string_literal").all(|k| s.get(k) != format!("\"{}\"", g.label))
        || compact(s, field(num, "arguments")?) != format!("(&{row}[\"{}\"])", g.value)
        || compact(s, label) != format!("{row}[\"{}\"].as_str()", g.label)
        || compact(s, field(unpack, "alternative")?) != "{returnvec![];}"
        || reject.kind() != "if_expression"
        || reject.child_by_field_name("alternative").is_some()
        || compact(s, field(reject, "consequence")?) != "{returnvec![];}"
    {
        return Err("native reader does not reject malformed items".into());
    }
    let guards = clauses(s, field(reject, "condition")?, "||")?;
    let range = one(
        guards.iter().filter_map(|&n| {
            let call = n.named_child(0)?;
            let fun = call.child_by_field_name("function")?;
            let limits = ungroup(fun.child_by_field_name("value")?);
            (n.kind() == "unary_expression"
                && s.get(n).starts_with('!')
                && s.is(fun, "field", "contains")
                && limits.kind() == "range_expression"
                && s.get(limits.child(0)?) == "1"
                && s.get(limits.child(1)?) == "..="
                && compact(s, call.child_by_field_name("arguments")?)
                    == format!("(&{text}.chars().count())"))
            .then_some(limits)
        }),
        "native label bound",
    )?;
    let width = number(s, range.child(2).ok_or("unbounded labels")?)?;
    let result = name(
        s,
        body.named_child(body.named_child_count().saturating_sub(1))
            .ok_or("missing row result")?,
    )?;
    let stage = statements(body);
    let start = stage
        .iter()
        .position(|&v| v == filter)
        .ok_or("missing array filter")?;
    let [_, init, _loop, _result] = stage[start..] else {
        return Err("unexpected writes around the native loop".into());
    };
    if !s.is(init, "pattern", result) || compact(s, field(init, "value")?) != "vec![]" {
        return Err("the native reader must start with an empty list".into());
    }
    if !guards
        .iter()
        .any(|&node| compact(s, node) == format!("{text}.trim()!={text}"))
        || compact(s, append).trim_end_matches(';')
            != format!("{result}.push(({val},{text}.to_owned()))")
    {
        return Err("expected trimmed labels paired with values".into());
    }
    let duplicate = one(
        guards.iter().filter_map(|&n| {
            let fun = n.child_by_field_name("function")?;
            if compact(s, fun) != format!("{result}.iter().any") {
                return None;
            }
            n.child_by_field_name("arguments")?.named_child(0)
        }),
        "native duplicate rejection",
    )?;
    let pattern = field(duplicate, "parameters")?
        .named_child(0)
        .ok_or("missing compared pair")?;
    let [a, b] = children(pattern)[..] else {
        return Err("incomplete duplicate check".into());
    };
    let (a, b) = (name(s, a)?, name(s, b)?);
    if compact(s, field(duplicate, "body")?) != format!("*{a}=={val}||{b}=={text}") {
        return Err("native labels and values must both be distinct".into());
    }
    Ok((count, width))
}
