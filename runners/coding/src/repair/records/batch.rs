//! Recover a reviewed assembly from the interface of a rejected method.
//! Test input values and expected decisions never enter the generated code.
use super::{summary, Context, Reading, Result, Source};
use crate::{
    operations::{dictionary_key, find_batch, public_name, BatchPlan},
    repair::{ticket, Checks},
    source::{children, enclosing, field, nodes},
    Request, Snapshot,
};
use std::collections::BTreeSet;
use tree_sitter::Node;

pub(crate) struct Batch {
    pub owner: String,
    pub method: String,
    pub path: String,
    pub plan: BatchPlan,
    pub request: Option<Request>,
    pub example: String,
    pub line: usize,
}

impl Batch {
    pub fn question(&self) -> String {
        let p = &self.plan;
        format!("{}.{} can select with {}, scope {} to the selection and compare {} with {}. Which {} from {} allows preparation ({})? Answer Batch requires {} LABEL.",
            self.owner,self.method,p.selector,p.pins,p.planner,p.preview,p.field,p.gate,p.states.join(", "),p.field)
    }
}

#[derive(Default)]
struct Calls {
    inputs: BTreeSet<BTreeSet<String>>,
    named: BTreeSet<String>,
    outputs: BTreeSet<String>,
    witness: Option<(String, usize)>,
}

fn keywords(s: &Source<'_>, args: &[Node<'_>]) -> Result<BTreeSet<String>> {
    let mut fields = BTreeSet::new();
    for &kw in args {
        if kw.kind() != "keyword_argument"
            || !fields.insert(public_name(s.get(field(kw, "name")?))?.to_string())
        {
            return Err("expected distinct keyword arguments for preparation".into());
        }
    }
    Ok(fields)
}

fn options(s: &Source<'_>, test: Node<'_>, spread: Node<'_>) -> Result<Option<BTreeSet<String>>> {
    let [value] = children(spread)[..] else {
        return Ok(None);
    };
    if value.kind() == "dictionary" {
        return children(value)
            .into_iter()
            .map(|n| Ok(public_name(dictionary_key(s, n)?)?.to_owned()))
            .collect::<Result<_>>()
            .map(Some);
    }
    if value.kind() != "identifier" {
        return Ok(None);
    }
    let mut previous = nodes(test, "assignment").filter(|&n| {
        enclosing(n, "function_definition") == Some(test) && s.is(n, "left", s.get(value))
    });
    let Some(definition) = previous
        .next()
        .filter(|n| n.end_byte() < spread.start_byte() && previous.next().is_none())
    else {
        return Ok(None);
    };
    let call = field(definition, "right")?;
    if !s.is(call, "function", "dict") {
        return Ok(None);
    }
    Ok(Some(keywords(s, &children(field(call, "arguments")?))?))
}

impl Calls {
    fn read(&mut self, file: &Snapshot, method: &str, name: &str) -> Result<()> {
        let s = Source::snapshot(&file.path, &file.text)?;
        let mut functions =
            nodes(s.root(), "function_definition").filter(|&f| s.is(f, "name", method));
        let test = functions
            .next()
            .filter(|_| functions.next().is_none())
            .ok_or("expected a unique failing test")?;
        let mut seen = false;
        for call in
            nodes(test, "call").filter(|n| enclosing(*n, "function_definition") == Some(test))
        {
            if !s.is(field(call, "function")?, "attribute", name) {
                continue;
            }
            seen = true;
            let args = children(field(call, "arguments")?);
            let [resource, rest @ ..] = args.as_slice() else {
                return Err("expected a positional resource".into());
            };
            if !matches!(resource.kind(), "identifier" | "attribute") {
                return Err("expected a direct positional resource".into());
            }
            let explicit = rest
                .iter()
                .copied()
                .filter(|n| n.kind() != "dictionary_splat")
                .collect::<Vec<_>>();
            let mut keys = keywords(&s, &explicit)?;
            self.named.extend(keys.clone());
            let Some(assign) = call.parent().filter(|p| {
                p.kind() == "assignment" && p.child_by_field_name("right") == Some(call)
            }) else {
                continue;
            };
            let binding = field(assign, "left")?;
            let local = public_name(s.get(binding))?;
            if nodes(test, "identifier").any(|id| {
                id != binding && s.get(id) == local && crate::operations::python_declaration(id)
            }) {
                return Err("ambiguous use of the returned preparation".into());
            }
            if let Some(&spread) = rest.iter().find(|n| n.kind() == "dictionary_splat") {
                if rest.len() != explicit.len() + 1 {
                    return Err("expected a single set of preparation options".into());
                }
                let Some(fields) = options(&s, test, spread)? else {
                    continue;
                };
                if !keys.is_disjoint(&fields) {
                    return Err("duplicate preparation inputs".into());
                }
                keys.extend(fields);
            }
            self.inputs.insert(keys);
            for n in nodes(test, "subscript") {
                if !s.is(n, "value", local)
                    || n.start_byte() < call.end_byte()
                    || enclosing(n, "function_definition") != Some(test)
                    || enclosing(n, "assert_statement").is_none()
                {
                    continue;
                }
                let key = field(n, "subscript")?;
                let label = super::quoted(&s, key)
                    .ok_or("use a literal key to identify a returned field")?;
                self.outputs.insert(public_name(label)?.to_owned());
                self.witness
                    .get_or_insert((file.path.clone(), call.start_position().row + 1));
            }
        }
        if !seen {
            return Err("a failing test has no matching preparation call".into());
        }
        Ok(())
    }
}

pub(in crate::repair) fn diagnose(
    ctx: &Context<'_>,
    checks: &Checks,
    parent: &Reading,
) -> Result<Option<Batch>> {
    let (Some((owner, name)), Some(tests)) = (summary::missing(parent), &checks.records) else {
        return Ok(None);
    };
    let mut lines = ctx.ticket.lines().map(str::trim).filter(|s| !s.is_empty());
    let Some(ticket) = lines.next() else {
        return Ok(None);
    };
    let lower = ticket.to_ascii_lowercase();
    let words = lower
        .split(|c: char| !c.is_ascii_alphanumeric())
        .collect::<BTreeSet<_>>();
    if !words.contains("reviewed")
        || !["prepare", "assemble"].iter().any(|v| words.contains(v))
        || [
            "don",
            "avoid",
            "never",
            "not",
            "remove",
            "delete",
            "execute",
            "dispatch",
            "run",
            "authorize",
            "disable",
            "ignore",
        ]
        .iter()
        .any(|v| words.contains(v))
    {
        return Ok(None);
    }
    public_name(owner)?;
    public_name(name)?;
    if parent.passed.is_empty() {
        return Err("include passing controls for the source readers".into());
    }
    let mut calls = Calls::default();
    for check in &parent.failed {
        let Some((path, test)) = check.split_once("::") else {
            return Ok(None);
        };
        let Some(file) = tests.iter().find(|f| f.path == path) else {
            return Ok(None);
        };
        let id = test
            .rsplit("::")
            .next()
            .unwrap_or_default()
            .split('[')
            .next()
            .unwrap_or_default();
        calls.read(file, id, name)?;
    }
    let (example, line) = calls
        .witness
        .ok_or("include an assigned result with named fields")?;
    if calls.inputs.len() != 1 {
        return Err("expected one consistent example of preparation inputs".into());
    }
    let inputs = calls.inputs.pop_first().unwrap();
    let mut found = None;
    for path in ticket::paths(ctx)? {
        let code = ctx.files[path];
        if !crate::operations::coordinated::might_define(code, "class", owner) {
            continue;
        }
        let s = Source::snapshot(path, code)?;
        if !nodes(s.root(), "class_definition").any(|c| s.is(c, "name", owner)) {
            continue;
        }
        let plan = find_batch(&s, owner, name, &inputs, &calls.outputs)?;
        if !calls
            .named
            .iter()
            .all(|k| inputs.contains(k) || plan.optional.contains(k))
        {
            return Err("unexpected extra argument in a preparation example".into());
        }
        if !parent.failed.iter().all(|check| {
            parent
                .traces
                .iter()
                .any(|t| t.check == *check && t.path == path && t.lines.contains(&plan.constructed))
        }) || found.replace((path, plan)).is_some()
        {
            return Err("expected one observed constructor for all preparation calls".into());
        }
    }
    let (path, plan) = found.ok_or("no unique exercised class for this preparation")?;
    let request = if let Some(detail) = lines.next() {
        if lines.next().is_some() {
            return Err("expected one preparation condition".into());
        }
        Some(Request {
            instructions: plan.instruction(owner, name, detail)?,
            sources: vec![Snapshot {
                path: path.into(),
                text: ctx.files[path].into(),
            }],
        })
    } else {
        None
    };
    Ok(Some(Batch {
        owner: owner.into(),
        method: name.into(),
        path: path.into(),
        plan,
        request,
        example,
        line,
    }))
}
