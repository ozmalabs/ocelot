//! Add a unittest method from a fixture change and user-supplied observations.
//! The scenario has no expression or statement escape. Resolve every fixture
//! and method in the chosen class before constructing a patch.
mod rollback;
use crate::{evidence::Evidence, source::*};
use serde::Deserialize;
use serde_json::Value;
use std::collections::BTreeMap;
use tree_sitter::Node;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Scenario {
    #[serde(default)]
    given: Vec<Update>,
    #[serde(default)]
    checks: Vec<Check>,
    rollback: Option<rollback::Spec>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Update {
    mapping: String,
    key: Value,
    fields: BTreeMap<String, Value>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Check {
    method: Option<String>,
    factory: Option<String>,
    #[serde(default)]
    adapters: BTreeMap<String, Adapter>,
    #[serde(default)]
    args: Vec<Value>,
    expect: BTreeMap<String, Value>,
}

#[derive(Deserialize)]
#[serde(rename_all = "snake_case", deny_unknown_fields)]
enum Adapter {
    Contains(String),
    Lookup(String),
    Project { method: String, field: String },
}

pub(crate) fn public(name: &str) -> Result<&str> {
    if name.starts_with('_')
        || name.len() > 80
        || matches!(
            name,
            "False"
                | "None"
                | "True"
                | "and"
                | "as"
                | "assert"
                | "async"
                | "await"
                | "break"
                | "class"
                | "continue"
                | "def"
                | "del"
                | "elif"
                | "else"
                | "except"
                | "finally"
                | "for"
                | "from"
                | "global"
                | "if"
                | "import"
                | "in"
                | "is"
                | "lambda"
                | "nonlocal"
                | "not"
                | "or"
                | "pass"
                | "raise"
                | "return"
                | "try"
                | "while"
                | "with"
                | "yield"
        )
    {
        return Err("expected a public Python name".into());
    }
    identifier(name)
}

fn literal(value: &Value, depth: usize) -> Result<String> {
    if depth > 5 {
        return Err("expected a shallow literal".into());
    }
    match value {
        Value::Null => Ok("None".into()),
        Value::Bool(b) => Ok(if *b { "True" } else { "False" }.into()),
        Value::Number(n) if n.is_i64() => Ok(n.to_string()),
        Value::String(s) if s.len() <= 512 => Ok(value.to_string()),
        Value::Array(a) if a.len() <= 32 => {
            let items = a
                .iter()
                .map(|v| literal(v, depth + 1))
                .collect::<Result<Vec<_>>>()?;
            Ok(format!("[{}]", items.join(", ")))
        }
        Value::Object(data) if data.len() == 1 && data.contains_key("bytes") => {
            let s = data["bytes"].as_str().ok_or("expected ASCII bytes")?;
            if !s.is_ascii() || s.bytes().any(|b| b < 32 || b == 127) {
                return Err("expected printable ASCII bytes".into());
            }
            Ok(format!("b{}", literal(&data["bytes"], depth + 1)?))
        }
        _ => Err("expected a bounded literal, byte string or list".into()),
    }
}

/// A selector is a result field path with at most one signed list index
/// per segment. Values cannot supply call syntax, Python expressions or slices.
fn selector(path: &str) -> Result<String> {
    if path == "." {
        return Ok(String::new());
    }
    let mut suffix = String::new();
    for part in path.split('.') {
        let (name, tail) = part.split_once('[').unwrap_or((part, ""));
        suffix.push('.');
        suffix.push_str(public(name)?);
        if part != name {
            let index = tail
                .strip_suffix(']')
                .and_then(|s| s.parse::<i16>().ok())
                .ok_or("expected a signed integer index")?;
            suffix.push_str(&format!("[{index}]"));
        }
    }
    Ok(suffix)
}

struct Fixture<'a, 's> {
    src: &'a Source<'s>,
    class: Node<'a>,
    setup: Node<'a>,
}

impl Fixture<'_, '_> {
    fn field(&self, g: &mut Evidence, name: &str) -> Result<String> {
        let attr = format!("self.{}", public(name)?);
        g.one(
            &format!("fixture field {attr}"),
            nodes(self.setup, "attribute").filter(|&id| {
                if self.src.get(id) != attr
                    || enclosing(id, "function_definition") != Some(self.setup)
                {
                    return false;
                }
                let Some(assign) = enclosing(id, "assignment") else {
                    return false;
                };
                let Some(left) = assign.child_by_field_name("left") else {
                    return false;
                };
                (left == id
                    || matches!(
                        left.kind(),
                        "pattern_list" | "tuple_pattern" | "list_pattern"
                    ) && id.parent() == Some(left))
                    && assign.parent().and_then(|p| p.parent())
                        == self.setup.child_by_field_name("body")
                    && self.src.check_reachable(assign).is_ok()
            }),
        )?;
        Ok(attr)
    }

    fn method(&self, g: &mut Evidence, name: &str) -> Result<Vec<String>> {
        public(name)?;
        if name.starts_with("test") || matches!(name, "setUp" | "tearDown") {
            return Err("expected a fixture helper".into());
        }
        let method = g.one(
            &format!("fixture method {name}"),
            nodes(self.class, "function_definition").filter(|&f| {
                self.src.is(f, "name", name) && enclosing(f, "class_definition") == Some(self.class)
            }),
        )?;
        if method.parent() != self.class.child_by_field_name("body")
            || self.src.get(method).starts_with("async ")
        {
            return Err("expected a synchronous instance helper".into());
        }
        let params = children(field(method, "parameters")?);
        if params.first().is_none_or(|&n| self.src.get(n) != "self") {
            return Err("expected self as the first parameter".into());
        }
        let mut names = Vec::new();
        for p in &params[1..] {
            match p.kind() {
                "identifier" => names.push(self.src.get(*p).to_owned()),
                "typed_parameter" => names.push(
                    self.src
                        .get(
                            p.named_child(0)
                                .filter(|n| n.kind() == "identifier")
                                .ok_or("expected positional argument")?,
                        )
                        .to_owned(),
                ),
                "dictionary_splat_pattern" | "default_parameter" | "typed_default_parameter" => (),
                _ => return Err("expected simple positional parameters".into()),
            }
        }
        if names.iter().any(|n| n == "self") {
            return Err("duplicate self parameter".into());
        }
        Ok(names)
    }

    fn adapter(&self, g: &mut Evidence, spec: &Adapter) -> Result<String> {
        match spec {
            Adapter::Contains(name) => Ok(format!("{}.__contains__", self.field(g, name)?)),
            Adapter::Lookup(name) => Ok(format!("dict({}).__getitem__", self.field(g, name)?)),
            Adapter::Project { method, field } => {
                let arguments = self.method(g, method)?;
                if !(1..=6).contains(&arguments.len()) {
                    return Err("expected a callback with 1 to 6 inputs".into());
                }
                let params = arguments.join(", ");
                Ok(format!(
                    "lambda {params}: self.{method}({params}).{}",
                    public(field)?
                ))
            }
        }
    }

    fn argument(&self, g: &mut Evidence, value: &Value) -> Result<String> {
        if let Some(obj) = value.as_object() {
            if let Some(name) = obj
                .get("fixture")
                .and_then(Value::as_str)
                .filter(|_| obj.len() == 1)
            {
                return self.field(g, name);
            }
        }
        literal(value, 0)
    }

    fn setup_change(&self, g: &mut Evidence, spec: &Update) -> Result<String> {
        if !matches!(spec.key, Value::String(_) | Value::Number(_))
            || !(1..=8).contains(&spec.fields.len())
        {
            return Err("provide one mapping key and changed fields".into());
        }
        let target = format!(
            "{}[{}]",
            self.field(g, &spec.mapping)?,
            literal(&spec.key, 0)?
        );
        let fields = spec
            .fields
            .iter()
            .map(|(k, v)| Ok(format!("{}={}", public(k)?, literal(v, 0)?)))
            .collect::<Result<Vec<_>>>()?;
        Ok(format!(
            "{target} = replace({target}, {})",
            fields.join(", ")
        ))
    }

    fn check(
        &self,
        g: &mut Evidence,
        spec: &Check,
        index: usize,
        unit: &str,
        lines: &mut Vec<String>,
    ) -> Result<()> {
        if spec.args.len() > 8 || !(1..=16).contains(&spec.expect.len()) {
            return Err(
                "each call needs one to sixteen expected values and at most eight inputs".into(),
            );
        }
        let callee = match (&spec.method, &spec.factory) {
            (Some(method), None) if spec.adapters.is_empty() => {
                if self.method(g, method)?.len() != spec.args.len() {
                    return Err("fixture method arity does not match".into());
                }
                format!("self.{method}")
            }
            (None, Some(factory)) if (1..=8).contains(&spec.adapters.len()) => {
                let (module, name) = factory
                    .rsplit_once('.')
                    .ok_or("supply a qualified factory")?;
                for segment in factory.split('.') {
                    public(segment)?;
                }
                g.one(
                    &format!("existing import from {module}"),
                    children(self.src.root()).into_iter().filter(|&n| {
                        n.kind() == "import_from_statement" && self.src.is(n, "module_name", module)
                    }),
                )?;
                let local = format!("make_{name}");
                let import = format!("from {module} import {name} as {local}");
                if !lines.contains(&import) {
                    if lines
                        .iter()
                        .any(|line| line.ends_with(&format!(" as {local}")))
                    {
                        return Err("conflicting factory names".into());
                    }
                    lines.insert(0, import);
                }
                let bound = format!("run_{name}");
                lines.push(format!("{bound} = {local}("));
                for (key, adapter) in &spec.adapters {
                    lines.push(format!(
                        "{unit}{}={},",
                        public(key)?,
                        self.adapter(g, adapter)?
                    ));
                }
                lines.push(")".into());
                bound
            }
            _ => return Err("name one helper or an imported factory with bound callbacks".into()),
        };
        let args = spec
            .args
            .iter()
            .map(|arg| self.argument(g, arg))
            .collect::<Result<Vec<_>>>()?;
        let result = format!("result_{index}");
        lines.push(format!("{result} = {callee}({})", args.join(", ")));
        for (path, expected) in &spec.expect {
            let actual = format!("{result}{}", selector(path)?);
            let assertion = if matches!(expected, Value::Null | Value::Bool(_)) {
                "assertIs"
            } else {
                "assertEqual"
            };
            lines.push(format!(
                "self.{assertion}({actual}, {})",
                literal(expected, 0)?
            ));
            g.observe(
                "CodeTestExpectation",
                &[
                    ("call", &callee),
                    ("observation", path),
                    ("assertion", assertion),
                ],
            )?;
        }
        Ok(())
    }
}

/// Include the imported API for validation even when a ticket only
/// changes a test. The ordinary setUp-based scenario needs no other file.
pub(crate) fn supporting_api<'a>(
    sources: &'a [crate::Snapshot],
    target: &str,
    owner: &str,
    raw: &str,
    budget: &mut usize,
) -> Result<Option<&'a str>> {
    let Ok(Scenario {
        rollback: Some(spec),
        ..
    }) = serde_json::from_str(raw)
    else {
        return Ok(None);
    };
    let test = sources
        .iter()
        .find(|file| file.path == target)
        .ok_or("missing target test")?;
    let src = Source::snapshot(target, &test.text)?;
    let mut graph = Evidence::new("identify transaction API");
    let class = graph.one(
        "test class",
        nodes(src.root(), "class_definition").filter(|n| src.is(*n, "name", owner)),
    )?;
    let fixture = spec.setup(&src, &mut graph, class)?;
    let (path, _) = fixture.locate(
        &src,
        &mut graph,
        class,
        sources.iter().map(|f| (f.path.as_str(), f.text.as_str())),
        budget,
    )?;
    Ok(Some(path))
}

pub(super) fn add(
    src: &Source<'_>,
    g: &mut Evidence,
    class: &str,
    name: &str,
    raw: &str,
    files: &crate::Contents<'_>,
) -> Result<Vec<Edit>> {
    let scenario: Scenario =
        serde_json::from_str(raw).map_err(|e| format!("invalid regression scenario: {e}"))?;
    if !public(name)?.starts_with("test_") {
        return Err("provide a test_ method name".into());
    }
    if scenario.rollback.is_some() {
        if !scenario.given.is_empty() || !scenario.checks.is_empty() {
            return Err(
                "use a rollback scenario without additional calls or fixture changes".into(),
            );
        }
    } else if scenario.given.len() > 8 || !(1..=8).contains(&scenario.checks.len()) {
        return Err(
            "provide a test_ name, up to eight changes and one to eight checked calls".into(),
        );
    }
    public(class)?;
    let owner = g.one(
        &format!("test class {class}"),
        nodes(src.root(), "class_definition").filter(|&c| src.is(c, "name", class)),
    )?;
    if owner.parent() != Some(src.root()) || !src.is(owner, "superclasses", "(unittest.TestCase)") {
        return Err("expected an undecorated unittest.TestCase".into());
    }
    for name in ["unittest", "replace"]
        .iter()
        .take(if scenario.given.is_empty() { 1 } else { 2 })
    {
        let id = g.one(
            &format!("one binding of {name}"),
            nodes(src.root(), "identifier")
                .filter(|&n| src.get(n) == *name && super::binds_name(n)),
        )?;
        let import = id
            .parent()
            .and_then(|p| p.parent())
            .ok_or("missing import")?;
        if import.parent() != Some(src.root())
            || import.end_byte() > owner.start_byte()
            || id
                .parent()
                .is_none_or(|p| p.kind() != "dotted_name" || src.get(p) != *name)
            || if *name == "unittest" {
                import.kind() != "import_statement"
            } else {
                import.kind() != "import_from_statement"
                    || !src.is(import, "module_name", "dataclasses")
            }
        {
            return Err(format!("expected the unaliased standard import for {name}"));
        }
    }
    let body = field(owner, "body")?;
    if let Some(spec) = scenario.rollback {
        let text = spec.render(src, g, owner, name, files)?;
        return insert(src, owner, name, "    ", &text);
    }
    let setup = g.one(
        "unittest setup",
        children(body).into_iter().filter(|&f| {
            f.kind() == "function_definition"
                && src.is(f, "name", "setUp")
                && src.is(f, "parameters", "(self)")
        }),
    )?;
    let fixture = Fixture {
        src,
        class: owner,
        setup,
    };
    let indent = src.indent(setup)?;
    let inside = src.indent(field(setup, "body")?)?;
    let unit = inside
        .strip_prefix(indent)
        .filter(|u| !u.is_empty())
        .ok_or("expected an indented setUp")?;
    let mut lines = vec![];
    for update in &scenario.given {
        lines.push(fixture.setup_change(g, update)?);
    }
    for (i, check) in scenario.checks.iter().enumerate() {
        fixture.check(g, check, i + 1, unit, &mut lines)?;
    }
    let mut text = format!("def {name}(self):");
    for line in &lines {
        text.push_str(&format!("\n{inside}{line}"));
    }
    insert(src, owner, name, indent, &text)
}

fn insert(
    src: &Source<'_>,
    owner: Node<'_>,
    name: &str,
    indent: &str,
    text: &str,
) -> Result<Vec<Edit>> {
    let body = field(owner, "body")?;
    let mut same =
        nodes(owner, "identifier").filter(|&id| src.get(id) == name && super::binds_name(id));
    if let Some(id) = same.next() {
        if same.next().is_none()
            && id.parent().is_some_and(|f| {
                f.kind() == "function_definition" && f.parent() == Some(body) && src.get(f) == text
            })
        {
            return Ok(vec![]);
        }
        return Err("a different binding already uses the proposed test name".into());
    }
    // Keep comments directly above a sibling with that sibling.
    let first = children(body)
        .into_iter()
        .find(|&n| {
            n.kind() == "function_definition"
                && n.child_by_field_name("name")
                    .is_some_and(|id| src.get(id).starts_with("test_"))
        })
        .ok_or("expected an existing sibling test")?;
    if src.indent(first)? != indent {
        return Err("inconsistent method indentation".into());
    }
    let mut at = first.start_byte() - indent.len();
    for line in src.text[..at].split_inclusive('\n').rev() {
        if !line.starts_with(&format!("{indent}#")) {
            break;
        }
        at -= line.len();
    }
    Ok(vec![Edit {
        range: at..at,
        value: format!("{indent}{text}\n\n"),
    }])
}
