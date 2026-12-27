//! Parameter-relative return expressions from reviewed Python repairs.
//! Store no surrounding source or arbitrary literals. Never interpolate a
//! saved expression into a program. Reconstruct only supported syntax.
use super::{trace::Site, Binding, Change, Context, Evidence, Reading, Result, Revision};
use crate::{
    assessment::digest_ok,
    sha,
    source::{children, enclosing, nodes, Source},
};
use serde::{Deserialize, Serialize};
use tree_sitter::Node;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Transfer {
    request_id: u32,
    patch_sha256: String,
    observations: Vec<Receipt>,
    pattern_sha256: String,
    pattern: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Receipt {
    comparison_sha256: String,
    executed: bool,
    status: String,
    preserved: usize,
    fixed: usize,
}

#[derive(Serialize, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
struct Pattern {
    arity: usize,
    before: Vec<String>,
    after: Vec<String>,
}

fn terminal(word: &str) -> bool {
    matches!(
        word,
        "(" | ")"
            | "+"
            | "-"
            | "*"
            | "/"
            | "//"
            | "%"
            | "=="
            | "!="
            | "<"
            | "<="
            | ">"
            | ">="
            | "and"
            | "or"
            | "not"
            | "True"
            | "False"
            | "None"
            | "0"
            | "1"
            | "2"
    )
}

fn slot(word: &str) -> Option<usize> {
    match word.as_bytes() {
        [b'$', n @ b'0'..=b'5'] => Some((n - b'0') as usize),
        _ => None,
    }
}

fn valid(words: &[String], arity: usize) -> bool {
    (1..=6).contains(&arity)
        && (1..=48).contains(&words.len())
        && words
            .iter()
            .all(|s| terminal(s) || slot(s).is_some_and(|i| i < arity))
        && (0..arity).all(|i| words.iter().any(|s| slot(s) == Some(i)))
}

/// Keep the declaration order, evaluation roles and repeated uses. A
/// local assignment or a second return would need a different proof.
fn shape<'s>(src: &Source<'s>, expr: Node<'_>) -> Option<(Vec<&'s str>, Vec<String>)> {
    let statement = expr.parent()?;
    let f = enclosing(statement, "function_definition")?;
    let suite = children(f.child_by_field_name("body")?);
    if statement.kind() != "return_statement"
        || statement.named_child_count() != 1
        || suite.as_slice() != [statement]
        || src.get(expr).len() > 512
        || expr.start_position().row != expr.end_position().row
    {
        return None;
    }
    let params = children(f.child_by_field_name("parameters")?);
    if !(1..=6).contains(&params.len()) || params.iter().any(|p| p.kind() != "identifier") {
        return None;
    }
    let names: Vec<_> = params.iter().map(|p| src.get(*p)).collect();
    if names
        .iter()
        .enumerate()
        .any(|(i, n)| names[..i].contains(n) || matches!(*n, "self" | "cls"))
    {
        return None;
    }
    let mut pending = vec![expr];
    let mut tokens = vec![];
    while let Some(n) = pending.pop() {
        match n.kind() {
            "identifier" => {
                tokens.push(format!("${}", names.iter().position(|&v| v == src.get(n))?))
            }
            "binary_operator"
            | "comparison_operator"
            | "boolean_operator"
            | "not_operator"
            | "unary_operator"
            | "parenthesized_expression" => {
                pending.extend((0..n.child_count()).rev().filter_map(|i| n.child(i)));
            }
            _ if n.child_count() == 0 && terminal(src.get(n)) => tokens.push(src.get(n).into()),
            _ => return None,
        }
    }
    valid(&tokens, names.len()).then_some((names, tokens))
}

fn returned<'a>(src: &'a Source<'_>, at: usize) -> Option<Node<'a>> {
    let leaf = src.root().descendant_for_byte_range(at, at + 1)?;
    let stmt = enclosing(leaf, "return_statement")?;
    stmt.named_child(0)
}

fn extract(ctx: &Context<'_>, change: &Change, revision: &Revision) -> Option<Pattern> {
    if change.replacement.contains(['\n', '\r']) {
        return None;
    }
    let before = Source::snapshot(&change.path, ctx.files[change.path.as_str()]).ok()?;
    let after = Source::snapshot(&change.path, revision.updated.as_deref()?).ok()?;
    let original = returned(&before, change.start)?;
    let revised = returned(&after, change.start)?;
    if before.text[..original.start_byte()] != after.text[..revised.start_byte()]
        || before.text[original.end_byte()..] != after.text[revised.end_byte()..]
    {
        return None;
    }
    let (names, a) = shape(&before, original)?;
    let (other, b) = shape(&after, revised)?;
    (names == other && a != b).then_some(Pattern {
        arity: names.len(),
        before: a,
        after: b,
    })
}

fn digest(patch: &str, pattern: &str) -> String {
    sha(&format!("ocelot.return.v1\n{patch}\n{pattern}"))
}

pub(super) fn record(
    ctx: &Context<'_>,
    change: &Change,
    revision: &Revision,
    patch: &str,
    g: &mut Evidence,
) -> Result<()> {
    let Some(pattern) = extract(ctx, change, revision) else {
        return Ok(());
    };
    let data = serde_json::to_string(&pattern).map_err(|e| e.to_string())?;
    let patch = sha(patch);
    g.record(
        "illustrates",
        "CodeRepairPattern",
        &[
            ("patch_sha256", &patch),
            ("pattern", &data),
            ("pattern_sha256", &digest(&patch, &data)),
        ],
    )
}

fn render(tokens: &[String], names: &[&str]) -> Option<String> {
    let mut text = String::new();
    for token in tokens {
        let word = if let Some(index) = slot(token) {
            *names.get(index)?
        } else {
            token.as_str()
        };
        if !text.is_empty() && !text.ends_with('(') && word != ")" {
            text.push(' ');
        }
        text.push_str(word);
    }
    Some(text)
}

impl Transfer {
    fn verified(&self) -> Result<&str> {
        if self.observations.len() > 64 {
            return Err("too many prior assessments".into());
        }
        let mut verified = None;
        for o in &self.observations {
            if !digest_ok(&o.comparison_sha256)
                || !matches!(o.status.as_str(), "preservation_only" | "improved")
            {
                return Err("prior repair has conflicting or incomplete observations".into());
            }
            if o.executed && o.status == "improved" && o.preserved > 0 && o.fixed > 0 {
                verified = Some(o.comparison_sha256.as_str());
            }
        }
        verified.ok_or_else(|| {
            "verify the reviewed repair with a failing case and passing control first".into()
        })
    }

    fn pattern(&self) -> Result<Pattern> {
        serde_json::from_str(&self.pattern).map_err(|_| "invalid saved expression".into())
    }

    pub(super) fn validate(&self) -> Result<()> {
        self.verified()?;
        if !digest_ok(&self.patch_sha256)
            || self.pattern.len() > 2048
            || digest(&self.patch_sha256, &self.pattern) != self.pattern_sha256
        {
            return Err("invalid prior repair provenance".into());
        }
        let pattern = self.pattern()?;
        if !valid(&pattern.before, pattern.arity)
            || !valid(&pattern.after, pattern.arity)
            || pattern.before == pattern.after
        {
            return Err("unsupported repair pattern".into());
        }
        Ok(())
    }

    pub(super) fn offer(
        &self,
        path: &str,
        src: &Source<'_>,
        sites: &[Site],
        parent: &Reading,
        out: &mut Vec<Change>,
    ) -> Result<()> {
        let wanted = self.pattern()?;
        for statement in nodes(src.root(), "return_statement") {
            let line = statement.start_position().row + 1;
            let Some(site) = sites.iter().find(|s| s.line == line) else {
                continue;
            };
            if !parent.traces.iter().any(|t| {
                t.path == path && t.lines.contains(&line) && parent.passed.contains(&t.check)
            }) {
                continue;
            }
            let Some(expr) = statement.named_child(0) else {
                continue;
            };
            let Some((names, actual)) = shape(src, expr) else {
                continue;
            };
            if actual != wanted.before || names.len() != wanted.arity {
                continue;
            }
            let Some(text) = render(&wanted.after, &names) else {
                continue;
            };
            // An allowed token sequence can still form a call or tuple.
            // Reparse the realized expression in isolation before offering it.
            let sample = format!("def check({}):\n    return {text}\n", names.join(", "));
            let Ok(example) = Source::snapshot("example.py", &sample) else {
                continue;
            };
            let Some(value) = nodes(example.root(), "return_statement")
                .next()
                .and_then(|n| n.named_child(0))
            else {
                continue;
            };
            if example.get(value) != text
                || shape(&example, value).is_none_or(|(_, v)| v != wanted.after)
            {
                continue;
            }
            out.push(Change {
                path: path.into(),
                line,
                start: expr.start_byte(),
                end: expr.end_byte(),
                replacement: text,
                operation: "verified_expression",
                priority: site.priority + 128,
                binding: Some(Box::new(Binding::Transfer {
                    origin: self.request_id,
                    pattern: self.pattern_sha256.clone(),
                    comparison: self.verified()?.into(),
                })),
            });
        }
        Ok(())
    }
}
