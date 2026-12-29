//! For an absent recommendation on a known class, ask for the missing
//! decision policy. Never choose an outcome label from a failing test.
use super::{summary, Context, Reading, Result, Source};
use crate::{
    operations::{decision_reader, dictionary_key, public_name, DecisionReader},
    repair::{ticket, Checks},
    source::{children, enclosing, field, nodes},
    Request, Snapshot,
};
use std::collections::BTreeSet;

pub(crate) struct Decision {
    pub path: String,
    pub owner: String,
    pub method: String,
    pub reader: DecisionReader,
    pub request: Option<Request>,
    pub example: String,
    pub line: usize,
}

impl Decision {
    pub fn question(&self) -> String {
        let r = &self.reader;
        let other = if r.fields.is_empty() {
            String::new()
        } else {
            format!(" The other fields are {}.", r.fields)
        };
        format!(
            "{}.{} can use {}({}=...) and check {}. Supply the default {} and ordered cases for {} ({}) as Decision `{{\"otherwise\":\"label\",\"cases\":[[\"state\",[],\"label\"]]}}`.{other}",
            self.owner, self.method, r.method, r.input, r.watch, r.output, r.status, r.states
        )
    }
}

#[derive(Default)]
struct Calls {
    inputs: BTreeSet<String>,
    shapes: BTreeSet<BTreeSet<String>>,
    witness: Option<(String, usize)>,
}

impl Calls {
    fn read(&mut self, file: &Snapshot, test: &str, name: &str) -> Result<()> {
        let s = Source::snapshot(&file.path, &file.text)?;
        let mut functions =
            nodes(s.root(), "function_definition").filter(|&f| s.is(f, "name", test));
        let body = functions
            .next()
            .filter(|_| functions.next().is_none())
            .ok_or("expected a unique failing test declaration")?;
        let mut seen = false;
        for call in
            nodes(body, "call").filter(|n| enclosing(*n, "function_definition") == Some(body))
        {
            let func = field(call, "function")?;
            if !s.is(func, "attribute", name) {
                continue;
            }
            seen = true;
            let [kw] = children(field(call, "arguments")?)[..] else {
                return Err("expected one decision argument".into());
            };
            if kw.kind() != "keyword_argument" {
                return Err("use one named decision argument".into());
            }
            self.inputs
                .insert(public_name(s.get(field(kw, "name")?))?.into());
            let Some(cmp) = call.parent().filter(|p| {
                p.kind() == "comparison_operator"
                    && p.parent().is_some_and(|a| a.kind() == "assert_statement")
            }) else {
                continue;
            };
            let [left, right] = children(cmp)[..] else {
                continue;
            };
            if call != left
                || right.kind() != "dictionary"
                || s.text[left.end_byte()..right.start_byte()].trim() != "=="
            {
                continue;
            }
            let mut keys = BTreeSet::new();
            for pair in children(right) {
                if !keys.insert(public_name(dictionary_key(&s, pair)?)?.to_owned()) {
                    return Err("repeated output key in decision example".into());
                }
            }
            self.shapes.insert(keys);
            self.witness
                .get_or_insert((file.path.clone(), call.start_position().row + 1));
        }
        if !seen {
            return Err("a failing check has no matching direct call".into());
        }
        Ok(())
    }
}

pub(in crate::repair) fn diagnose(
    ctx: &Context<'_>,
    checks: &Checks,
    parent: &Reading,
) -> Result<Option<Decision>> {
    let (Some((owner, name)), Some(tests)) = (summary::missing(parent), &checks.records) else {
        return Ok(None);
    };
    let mut lines = ctx.ticket.lines().map(str::trim).filter(|s| !s.is_empty());
    let Some(subject) = lines.next() else {
        return Ok(None);
    };
    let lower = subject.to_ascii_lowercase();
    let words = lower
        .split(|c: char| !c.is_ascii_alphanumeric())
        .collect::<BTreeSet<_>>();
    if !["choose", "recommend", "decide", "suggest", "classify"]
        .iter()
        .any(|w| words.contains(w))
        || [
            "don",
            "not",
            "never",
            "remove",
            "disable",
            "avoid",
            "ignore",
            "execute",
            "run",
            "authorize",
        ]
        .iter()
        .any(|w| words.contains(w))
    {
        return Ok(None);
    }
    public_name(owner)?;
    public_name(name)?;
    if parent.passed.is_empty() {
        return Err("include passing controls for the status reader".into());
    }
    let mut calls = Calls::default();
    for check in &parent.failed {
        let Some((file, method)) = check.split_once("::") else {
            return Ok(None);
        };
        let Some(test) = tests.iter().find(|f| f.path == file) else {
            return Ok(None);
        };
        calls.read(
            test,
            method
                .rsplit("::")
                .next()
                .unwrap_or_default()
                .split('[')
                .next()
                .unwrap_or_default(),
            name,
        )?;
    }
    if calls.inputs.len() != 1 || calls.shapes.len() != 1 {
        return Err(
            "expected one keyword and a consistent example of the returned dictionary".into(),
        );
    }
    let (example, line) = calls.witness.ok_or("missing example of decision keys")?;
    let keys = calls.shapes.pop_first().unwrap();
    let input = calls.inputs.pop_first().unwrap();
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
        let reader = decision_reader(&s, owner, name, &input, &keys)?;
        if !parent.failed.iter().all(|check| {
            parent.traces.iter().any(|t| {
                t.check == *check && t.path == path && t.lines.contains(&reader.constructed)
            })
        }) || found.replace((path, reader)).is_some()
        {
            return Err("expected one observed constructor for all rejected method calls".into());
        }
    }
    let (path, reader) = found.ok_or("the affected class is missing from the editable scope")?;
    if !reader.output.split('_').any(|w| words.contains(w)) && !words.contains(name) {
        return Err("name the requested decision in the ticket".into());
    }
    let request = if let Some(detail) = lines.next() {
        let raw = detail
            .strip_prefix("Decision `")
            .and_then(|s| s.strip_suffix('`'))
            .filter(|s| !s.contains('`') && lines.next().is_none())
            .ok_or("supply a single Decision `{...}` answer")?;
        Some(Request {
            instructions: reader.instruction(owner, name, raw)?,
            sources: vec![Snapshot {
                path: path.into(),
                text: ctx.files[path].into(),
            }],
        })
    } else {
        None
    };
    Ok(Some(Decision {
        path: path.into(),
        owner: owner.into(),
        method: name.into(),
        reader,
        request,
        example,
        line,
    }))
}
