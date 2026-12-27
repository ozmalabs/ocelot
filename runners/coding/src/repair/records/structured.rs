//! Repair one equality at a time. The failing call must use a local
//! rejection helper. Subsequent edits preserve line numbers, so a fresh
//! trace can identify a different comparison on the pinned parent.
use super::{
    atom, key, linked, pairs, terms, Atom, Binding, Catalog, Change, Reading, Result, Site,
};
use crate::{
    repair::edits::builtin_at,
    source::{children, enclosing, nodes, ungroup, Edit, Source},
};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

pub(in crate::repair) const LIMIT: usize = 4;

#[derive(Debug, PartialEq, Eq)]
enum Value {
    Flag(bool),
    Scalar(Atom),
    List(Vec<String>),
}

fn sequence(src: &Source<'_>, node: Node<'_>) -> Option<Vec<String>> {
    if !matches!(node.kind(), "list" | "set") || !(1..=64).contains(&node.named_child_count()) {
        return None;
    }
    let names = children(node)
        .into_iter()
        .map(|n| key(src, n).map(str::to_owned))
        .collect::<Option<Vec<_>>>()?;
    (names.iter().collect::<BTreeSet<_>>().len() == names.len()).then_some(names)
}

fn value(src: &Source<'_>, n: Node<'_>) -> Option<Value> {
    match n.kind() {
        "true" | "false" => Some(Value::Flag(n.kind() == "true")),
        "list" => Some(Value::List(sequence(src, n)?)),
        _ => Some(Value::Scalar(atom(src, n)?)),
    }
}

struct Fixture {
    file: String,
    line: usize,
    builder: usize,
    fields: BTreeMap<String, Option<Value>>,
}

#[derive(Default)]
pub(super) struct Fixtures(BTreeMap<String, Option<Fixture>>);

impl Fixtures {
    pub(super) fn insert(&mut self, path: &str, src: &Source<'_>, dict: Node<'_>) -> Result<()> {
        let Some((_, name)) = linked::parent(src, dict) else {
            return Ok(());
        };
        if let Some(prior) = self.0.get_mut(&name) {
            *prior = None;
            return Ok(());
        }
        if self.0.len() >= 512 {
            return Err("supply at most 512 named record examples".into());
        }
        // Only a dictionary under a named key returned by a fixture
        // builder is a positive example. Duplicate names are ambiguous.
        let row = (|| {
            let returned = enclosing(dict, "return_statement")?;
            let function = enclosing(returned, "function_definition")?;
            if dict.parent()?.kind() != "pair"
                || returned.named_child(0)?.kind() != "dictionary"
                || returned.parent()? != function.child_by_field_name("body")?
                || function.parent()? != src.root()
                || src
                    .get(function.child_by_field_name("name")?)
                    .starts_with("test_")
                || nodes(function, "return_statement").count() != 1
            {
                return None;
            }
            let mut item = dict;
            for _ in 0..16 {
                if item == returned {
                    break;
                }
                match item.kind() {
                    "dictionary" if item == dict || pairs(src, item).is_some() => {}
                    "list" if item.named_child_count() == 1 => {}
                    "pair" if key(src, item.child_by_field_name("key")?).is_some() => {}
                    "list_comprehension"
                        if item.child_by_field_name("body")?.kind() == "dictionary" => {}
                    _ => return None,
                }
                item = item.parent()?;
            }
            if item != returned {
                return None;
            }
            let fields = pairs(src, dict)?
                .into_iter()
                .map(|(k, n)| (k.to_owned(), value(src, n)))
                .collect();
            Some(Fixture {
                file: path.into(),
                line: dict.start_position().row + 1,
                builder: function.start_position().row + 1,
                fields,
            })
        })();
        self.0.insert(name, row);
        Ok(())
    }
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Step {
    pub example: String,
    pub example_line: usize,
    pub builder: usize,
    pub record: String,
    pub field: String,
    pub agrees: Vec<String>,
    pub rule: &'static str,
    pub caller: usize,
    pub rejection: usize,
    pub line: usize,
    pub function: usize,
    pub failures: usize,
    start: usize,
    end: usize,
    replacement: String,
}

struct Difference {
    start: usize,
    end: usize,
    replacement: String,
    field: String,
    agrees: Vec<String>,
    rule: &'static str,
    line: usize,
}

fn name<'s>(src: &Source<'s>, n: Node<'_>) -> Option<&'s str> {
    (n.kind() == "identifier").then(|| src.get(n))
}

fn read<'s>(src: &Source<'s>, call: Node<'_>, default: &str) -> Option<(&'s str, &'s str)> {
    let method = call.child_by_field_name("function")?;
    if call.kind() != "call" || !src.is(method, "attribute", "get") {
        return None;
    }
    let args = children(call.child_by_field_name("arguments")?);
    let receiver = name(src, method.child_by_field_name("object")?)?;
    match args.as_slice() {
        [arg] => Some((receiver, key(src, *arg)?)),
        [arg, fallback] if src.get(*fallback) == default => Some((receiver, key(src, *arg)?)),
        _ => None,
    }
}

fn alias<'s>(src: &Source<'s>, function: Node<'_>, id: Node<'_>) -> Option<&'s str> {
    let target = name(src, id)?;
    let mut writes = nodes(function, "assignment").filter(|&a| src.is(a, "left", target));
    let assign = writes.next()?;
    if writes.next().is_some()
        || assign.end_byte() >= id.start_byte()
        || assign.parent()?.parent()? != function.child_by_field_name("body")?
        || assign.named_child_count() != 2
    {
        return None;
    }
    let binding = assign.child_by_field_name("left")?;
    for reference in nodes(function, "identifier").filter(|&n| src.get(n) == target) {
        if reference == binding || reference == id {
            continue;
        }
        let method = reference.parent()?;
        if reference.start_byte() < assign.end_byte()
            || enclosing(reference, "function_definition")? != function
            || method.child_by_field_name("object") != Some(reference)
            || !src.is(method, "attribute", "get")
            || method.parent()?.child_by_field_name("function") != Some(method)
        {
            return None;
        }
    }
    let (receiver, field) = read(src, assign.child_by_field_name("right")?, "{}")?;
    (target != receiver).then_some(field)
}

fn equality(n: Node<'_>) -> Option<(Node<'_>, Node<'_>)> {
    (n.kind() == "comparison_operator" && n.child_count() == 3 && n.child(1)?.kind() == "==")
        .then_some((ungroup(n.child(0)?), ungroup(n.child(2)?)))
}

// A local function with the sole effect 'if not condition: raise ValueError(message)'.
// The name of the helper is immaterial. A stack entry from the caller
// alone cannot show which of its many comparisons stopped the test.
fn guard(src: &Source<'_>, call: Node<'_>) -> Option<usize> {
    let id = call.child_by_field_name("function")?;
    let helper = name(src, id)?;
    if call.parent()?.kind() != "expression_statement" || !builtin_at(src, "ValueError", call) {
        return None;
    }
    let mut defs = nodes(src.root(), "function_definition").filter(|&n| src.is(n, "name", helper));
    let definition = defs.next()?;
    if defs.next().is_some()
        || definition.parent()? != src.root()
        || nodes(src.root(), "identifier").any(|n| {
            src.get(n) == helper
                && n != definition.child_by_field_name("name").unwrap_or(definition)
                && !n.parent().is_some_and(|p| {
                    p.kind() == "call" && p.child_by_field_name("function") == Some(n)
                })
        })
    {
        return None;
    }
    let params = children(definition.child_by_field_name("parameters")?);
    let [condition, message] = params.as_slice() else {
        return None;
    };
    let param = |n: Node<'_>| {
        if n.kind() == "typed_parameter" {
            name(src, n.named_child(0)?)
        } else {
            name(src, n)
        }
    };
    let body = children(definition.child_by_field_name("body")?);
    let [branch] = body.as_slice() else {
        return None;
    };
    if branch.kind() != "if_statement"
        || branch.child_by_field_name("alternative").is_some()
        || !src.is(*branch, "condition", &format!("not {}", param(*condition)?))
    {
        return None;
    }
    let block = children(branch.child_by_field_name("consequence")?);
    let [raise] = block.as_slice() else {
        return None;
    };
    (raise.kind() == "raise_statement"
        && src.get(*raise) == format!("raise ValueError({})", param(*message)?))
    .then_some(raise.start_position().row + 1)
}

fn quoted_list(items: &[String], quote: char) -> String {
    items
        .iter()
        .map(|s| format!("{quote}{s}{quote}"))
        .collect::<Vec<_>>()
        .join(", ")
}

fn collection(
    src: &Source<'_>,
    target: Node<'_>,
    expected: &Value,
    field: &str,
    agrees: Vec<String>,
) -> Option<Difference> {
    let Value::List(new) = expected else {
        return None;
    };
    let old = sequence(src, target)?;
    if old.len() < 2 || old.len() + 1 != new.len() || !old.iter().all(|v| new.contains(v)) {
        return None;
    }
    let first = target.named_child(0)?;
    let last = target.named_child(old.len() - 1)?;
    let quote = src.get(first).chars().next()?;
    let original = &src.text[first.start_byte()..last.end_byte()];
    if quoted_list(&old, quote) != original {
        return None;
    }
    let (rule, replacement) = if target.kind() == "set" {
        let extra = new.iter().find(|s| !old.contains(s))?;
        ("extend_set", format!("{original}, {quote}{extra}{quote}"))
    } else {
        if !new.iter().filter(|v| old.contains(v)).eq(old.iter()) {
            return None;
        }
        ("extend_list", quoted_list(new, quote))
    };
    Some(Difference {
        field: field.to_owned(),
        agrees,
        rule,
        start: first.start_byte(),
        end: last.end_byte(),
        line: first.start_position().row + 1,
        replacement,
    })
}

// Match the entire key set. Permit one insertion in an ordered list or
// one changed scalar field with a shared prefix and three other anchors.
fn dictionary(src: &Source<'_>, target: Node<'_>, row: &Fixture) -> Option<Difference> {
    let fields = pairs(src, target)?;
    if fields.len() != row.fields.len() || fields.len() < 2 {
        return None;
    }
    let mut agreed = vec![];
    let mut delta = None;
    for (&key, &node) in &fields {
        let old = value(src, node)?;
        if row.fields.get(key) == Some(&Some(old)) {
            agreed.push(key.to_owned());
        } else if delta.replace((key, node)).is_some() {
            return None;
        }
    }
    let (field, node) = delta?;
    if let Some(expected) = row.fields.get(field) {
        return collection(src, node, expected.as_ref()?, field, agreed);
    }
    if agreed.len() < 3 || !matches!(node.kind(), "integer" | "string") {
        return None;
    }
    let (new, proposed) = row
        .fields
        .iter()
        .find(|(k, _)| !fields.contains_key(k.as_str()))?;
    let Value::Scalar(Atom::Text(text)) = proposed.as_ref()? else {
        return None;
    };
    let (prefix, _) = field.split_once('_')?;
    if prefix.len() < 2 || new.split_once('_')?.0 != prefix {
        return None;
    }
    let pair = node.parent()?;
    let quote = src.get(pair.child_by_field_name("key")?).chars().next()?;
    if src.get(pair) != format!("{quote}{field}{quote}: {}", src.get(node)) {
        return None;
    }
    Some(Difference {
        field: format!("{field} -> {new}"),
        agrees: agreed,
        rule: "replace_pair",
        start: pair.start_byte(),
        end: pair.end_byte(),
        line: pair.start_position().row + 1,
        replacement: format!("{quote}{new}{quote}: {quote}{text}{quote}"),
    })
}

fn compare<'s>(
    src: &Source<'_>,
    function: Node<'_>,
    condition: Node<'_>,
    catalog: &'s Catalog,
) -> Option<(&'s str, &'s Fixture, Difference)> {
    let (left, right) = equality(condition)?;
    let lookup = |name| {
        let (k, v) = catalog.fixtures.0.get_key_value(name)?;
        Some((k.as_str(), v.as_ref()?))
    };
    if right.kind() == "dictionary" {
        let field = if left.kind() == "identifier" {
            alias(src, function, left)?
        } else {
            read(src, left, "{}")?.1
        };
        let (name, row) = lookup(field)?;
        return Some((name, row, dictionary(src, right, row)?));
    }
    if right.kind() != "set" || !src.is(left, "function", "set") || !builtin_at(src, "set", left) {
        return None;
    }
    let args = children(left.child_by_field_name("arguments")?);
    let [arg] = args.as_slice() else { return None };
    let (receiver, field) = read(src, *arg, "[]")?;
    let id = arg
        .child_by_field_name("function")?
        .child_by_field_name("object")?;
    let (name, row) = lookup(alias(src, function, id)?)?;
    let mut agrees = BTreeSet::new();
    for condition in nodes(function, "comparison_operator") {
        let Some((other, value_node)) = equality(condition) else {
            continue;
        };
        let Some((owner, k)) = read(src, other, "[]") else {
            continue;
        };
        if owner != receiver || k == field {
            continue;
        }
        if let (Some(Some(want)), Some(actual)) = (row.fields.get(k), value(src, value_node)) {
            if *want != actual {
                return None;
            }
            agrees.insert(k.to_owned());
        }
    }
    if agrees.len() < 2 {
        return None;
    }
    let edit = collection(
        src,
        right,
        row.fields.get(field)?.as_ref()?,
        field,
        agrees.into_iter().collect(),
    )?;
    Some((name, row, edit))
}

fn plan(catalog: &Catalog, src: &Source<'_>, call: Node<'_>, failures: usize) -> Option<Step> {
    let args = children(call.child_by_field_name("arguments")?);
    let [condition, msg] = args.as_slice() else {
        return None;
    };
    if !matches!(msg.kind(), "string" | "concatenated_string") || atom(src, *msg).is_none() {
        return None;
    }
    let rejection = guard(src, call)?;
    let function = enclosing(call, "function_definition")?;
    let mut changes = terms(src, *condition, "and")
        .into_iter()
        .filter_map(|part| compare(src, function, part, catalog));
    let (record, row, edit) = changes.next()?;
    if changes.next().is_some()
        || edit.replacement.contains(['\n', '\r'])
        || src.text[edit.start..edit.end].contains(['\n', '\r'])
        || src.check_reachable(call).is_err()
    {
        return None;
    }
    Some(Step {
        start: edit.start,
        end: edit.end,
        replacement: edit.replacement,
        line: edit.line,
        failures,
        rejection,
        caller: call.start_position().row + 1,
        function: function.start_position().row + 1,
        example: row.file.clone(),
        example_line: row.line,
        builder: row.builder,
        record: record.to_owned(),
        field: edit.field,
        agrees: edit.agrees,
        rule: edit.rule,
    })
}

pub(super) fn enumerate(
    catalog: &Catalog,
    path: &str,
    src: &Source<'_>,
    reading: &Reading,
    sites: &[Site],
    out: &mut Vec<Change>,
) {
    let traces = reading
        .traces
        .iter()
        .filter(|t| t.path == path && reading.failed.contains(&t.check))
        .collect::<Vec<_>>();
    if traces.is_empty() || traces.len() != reading.failed.len() || traces.len() > 128 {
        return;
    }
    for call in nodes(src.root(), "call") {
        let caller = call.start_position().row + 1;
        if !traces.iter().any(|t| t.frames.contains(&caller)) {
            continue;
        }
        let Some(step) = plan(catalog, src, call, traces.len()) else {
            continue;
        };
        if !traces
            .iter()
            .any(|t| t.frames.windows(2).any(|f| f == [caller, step.rejection]))
            || traces
                .iter()
                .any(|t| !t.lines.contains(&step.line) || !t.lines.contains(&step.rejection))
        {
            continue;
        }
        let Some(site) = sites.iter().find(|s| s.line == step.line) else {
            continue;
        };
        out.push(Change {
            path: path.into(),
            line: step.line,
            start: step.start,
            end: step.end,
            replacement: step.replacement.clone(),
            priority: site.priority,
            operation: "checked_record",
            binding: Some(Box::new(Binding::RecordSteps(vec![step]))),
        });
    }
}

fn steps(edit: &Change) -> Option<&[Step]> {
    let Binding::RecordSteps(steps) = edit.binding.as_deref()? else {
        return None;
    };
    Some(steps)
}

pub(in crate::repair) fn extend(previous: &Change, next: &mut Change) -> Result<()> {
    let bad = "provide another unambiguous record check in the same function";
    let prefix = steps(previous).ok_or(bad)?;
    let [step] = steps(next).ok_or(bad)? else {
        return Err(bad.into());
    };
    if prefix.len() >= LIMIT
        || previous.path != next.path
        || prefix.iter().any(|s| {
            s.function != step.function
                || s.example != step.example
                || s.builder != step.builder
                || s.caller == step.caller
                || s.line == step.line
                || step.failures >= s.failures
        })
    {
        return Err(bad.into());
    }
    let mut all = prefix.to_vec();
    all.push(step.clone());
    next.binding = Some(Box::new(Binding::RecordSteps(all)));
    Ok(())
}

pub(in crate::repair) fn edits(
    catalog: &Catalog,
    src: &Source<'_>,
    change: &Change,
    steps: &[Step],
) -> Result<Vec<Edit>> {
    let bad = "inconsistent record comparison or source binding";
    let last = steps.last().ok_or(bad)?;
    if steps.len() > LIMIT
        || last.line != change.line
        || last.start != change.start
        || last.end != change.end
        || last.replacement != change.replacement
        || change.operation != "checked_record"
    {
        return Err(bad.into());
    }
    let mut edits = vec![];
    for step in steps {
        let Some(node) = src
            .root()
            .named_descendant_for_byte_range(step.start, step.end)
        else {
            return Err(bad.into());
        };
        let call = enclosing(node, "call").ok_or(bad)?;
        if plan(catalog, src, call, step.failures).as_ref() != Some(step) {
            return Err(bad.into());
        }
        edits.push(Edit {
            range: step.start..step.end,
            value: step.replacement.clone(),
        });
    }
    Ok(edits)
}
