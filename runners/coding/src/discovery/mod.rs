//! Work backwards from a requested change to a small, checked edit scope.
//! Ranking suggests where to read. A unique declaration over the entire
//! supplied corpus, or the instructor's explicit scope, authorizes binding.
pub(crate) mod rank;
pub use rank::Lead;

use crate::{
    check_path,
    evidence::Evidence,
    operations, propose_with, sha,
    source::{identifier, Language, Result, Source},
    words, Proposal, Request, Snapshot,
};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Search {
    pub ticket: String,
    pub instructions: Option<String>,
    pub sources: Vec<Snapshot>,
}

#[derive(Serialize)]
pub struct Discovery {
    #[serde(flatten)]
    pub proposal: Proposal,
    pub corpus_sha256: String,
    pub files: usize,
    pub bytes: usize,
    pub leads: Vec<Lead>,
    pub instructions: Option<String>,
}

fn check_text(text: &str) -> Result<()> {
    if text.trim().is_empty()
        || text.len() > 16_384
        || text.lines().count() > 64
        || text
            .chars()
            .any(|c| c.is_control() && !"\t\r\n".contains(c))
    {
        return Err("provide a nonempty ticket or instructions up to 64 lines and 16 KiB".into());
    }
    Ok(())
}

/// Lower only complete, recognised effect statements. Never discard a
/// clause or turn an incidental word in a free-form ticket into a command.
fn effect(line: &str) -> Result<String> {
    let values = words(line)?;
    let tokens: Vec<_> = values.iter().map(String::as_str).collect();
    let quote = |s: &str| -> Result<String> {
        if s.contains('`') {
            return Err("use a phrase without backticks".into());
        }
        Ok(format!("`{s}`"))
    };
    Ok(match tokens.as_slice() {
        ["accept", "only", "explicit", "true", "for", key, "in", function] => {
            format!(
                "Require explicit true for {} in {}.",
                identifier(key)?,
                identifier(function)?
            )
        }
        ["report", value, "as", name, "alongside", anchor, "in", function] => {
            format!(
                "Expose {} as {} after {} in {}.",
                identifier(value)?,
                identifier(name)?,
                identifier(anchor)?,
                identifier(function)?
            )
        }
        ["install", package, "only", "on", platform] => {
            format!("Limit {} to {}.", quote(package)?, quote(platform)?)
        }
        ["show", message, "beside", element, "with", "class", css, "on", "HTTP", code, "in", function] =>
        {
            let n = code
                .parse::<u16>()
                .map_err(|_| "expected a numeric HTTP status")?;
            format!("On HTTP {n} in {} announce {} with class {} as notice{n} beside {} using status{n}.",
                identifier(function)?, quote(message)?, quote(css)?, identifier(element)?)
        }
        ["mention", item, "after", previous, "when", "confirming", owner] => {
            format!(
                "Include {} after {} in confirm for {}.",
                quote(item)?,
                quote(previous)?,
                identifier(owner)?
            )
        }
        _ => line.to_owned(),
    })
}

// Use only text required by the declaration or a named source operand. This is a
// lossless prefilter before parsing, never a top-k cutoff or a test of
// whether the desired rewrite would succeed in this particular file.
fn anchor<'a>(args: &[&'a str]) -> Option<&'a str> {
    match args {
        ["prepare", _, "in", _, "from", _, "through", reader, ..]
        | ["decide", _, "in", _, "from", reader, "using", _] => Some(reader),
        ["extract", "tail", .., "in", owner] | ["collect", .., "in", owner] => {
            owner.split_once('.').map(|(_, method)| method)
        }
        ["bound", function, "as", _, "in", _, "using", _]
        | ["end", _, "outside", _, "on", "entry", "to", function, ..]
        | ["set", _, "on", _, "in", function, "to", _]
        | ["revise", "comment", "above", _, "in", function, ..]
        | ["index" | "pair" | "choose", .., "in", function]
        | ["add", "parameter" | "keyword", .., "to", function]
        | ["require", "explicit", "true", "for", _, "in", function, ..]
        | ["let", _, "handle", _, "in", function, ..]
        | ["let", _, "handle", _, "after", _, "in", function, ..]
        | ["require", "one", _, "per", _, "in", function, ..]
        | ["include", .., "for", function]
        | ["expose" | "keep" | "share" | "extract" | "derive" | "forward" | "summarize", .., "in", function]
        | ["expand", _, "before", "first", "click", "on", _, "in", function, ..]
        | ["apply", _, "in", function, ..]
        | ["achieve", .., "in", function]
        | ["track", .., "in", function]
        | ["report", _, "of", "optional", .., "in", function]
        | ["fit", "return", "of", function, ..]
        | ["split", function, ..]
        | ["extend", function, ..]
        | ["show", _, "on", _, "in", function, ..]
        | ["on" | "repair", "HTTP", _, "in", function, ..]
        | ["announce", .., "in", function]
        | ["defer", "optional", _, "as", function, ..] => Some(function),
        _ => None,
    }
}

fn locate<'a>(sources: &'a [Snapshot], args: &[&str], budget: &mut usize) -> Result<&'a str> {
    let context = match args {
        ["in", "file", "declaring", names @ ..] => Some(names),
        _ => None,
    };
    let scoped_goal = matches!(args, ["achieve", .., "in", _]);
    if operations::language(args).is_none()
        && args.first() != Some(&"apply")
        && !scoped_goal
        && context.is_none()
    {
        return Err("describe one supported change or supply a before/after expression and the function to change".into());
    }
    let mut found = None;
    let required = anchor(args);
    let class = match args {
        ["schedule", _, "and", _, "before", owner, ..] => Some(*owner),
        ["prepare", _, "in", name, "from", _, "through", _, ..]
        | ["decide", _, "in", name, "from", _, "using", _] => Some(*name),
        ["add", "regression" | "transition", _, "in", name, "using", _]
        | ["bound", _, "as", _, "in", name, "using", _] => Some(*name),
        ["extract", "tail", .., "in", owner] => owner.split_once('.').map(|(class, _)| class),
        ["track", "first" | "last", .., "on", class, "in", _] => Some(*class),
        ["track", .., "in", name] | ["report", _, "of", "optional", .., "in", name] => Some(*name),
        _ => None,
    };
    // A dictionary in a test double can have the same key and method
    // name. The source binding must be present even after the edit.
    let operand = match args {
        ["set", _, "on", callee, "in", _, "to", _]
        | ["revise", "comment", "above", callee, "in", ..] => Some(*callee),
        ["bind", _, "on", value, "to", "the", "first", "pointer", ..]
        | ["restore", "preview", "fields", "for", _, "on", value, ..]
        | ["expose", value, "as", _, "after", _, "in", _]
        | ["expand", _, "before", "first", "click", "on", value, "in", ..]
        | ["include", _, "after", value, "in", _, "for", _] => Some(*value),
        ["on", "HTTP", _, "in", _, .., "beside", element, "using", _] => Some(*element),
        _ => None,
    };
    for file in sources {
        let lang = Language::of(&file.path)?;
        if operations::language(args).is_some_and(|wanted| wanted != lang)
            || required.is_some_and(|s| !file.text.contains(s))
            // An import or call alone cannot declare a Python class. Keep
            // possible continuations for parsing, including malformed ones.
            || class.is_some_and(|name| !file.text.match_indices("class").any(|(pos, token)| {
                let tail = file.text[pos + token.len()..].trim_start();
                tail.starts_with(name) || tail.starts_with('\\')
            }))
            || operand.is_some_and(|s| !file.text.contains(s))
            || context.is_some_and(|names| names.iter().step_by(2).any(|n| !file.text.contains(n)))
            || (context.is_some() || args.first() == Some(&"apply") || scoped_goal)
                && matches!(lang, Language::Yaml | Language::Requirements | Language::Html)
        {
            continue;
        }
        *budget = budget
            .checked_sub(1)
            .ok_or("too many possible declarations. Narrow the file scope")?;
        let src = Source::parse(&file.path, &file.text)?;
        if operations::declares(&src, args)? {
            if let Some(first) = found {
                return Err(format!(
                    "ambiguous source: {first}, {}. Specify In <path>",
                    file.path
                ));
            }
            found = Some(file.path.as_str());
        }
    }
    found.ok_or_else(|| {
        "no source declares that context. Check the declaration or supply In <path>".into()
    })
}

// A saved question keeps the original file and both lines. Accept a
// short answer only when it can refer to exactly one unqualified example.
// Keep search.instructions intact as evidence of what was supplied.
fn scoped_example(input: &str) -> Result<Option<String>> {
    let mut lines = input.lines().map(str::trim);
    let (Some(scope), Some(file), Some(example), None) =
        (lines.next(), lines.next(), lines.next(), lines.next())
    else {
        return Ok(None);
    };
    let Some(suffix) = crate::example::scope(scope) else {
        return Ok(None);
    };
    let target = words(file)?;
    let edit = words(example)?;
    if !matches!(target.as_slice(), [keyword, _] if keyword == "in")
        || !matches!(edit.as_slice(), [verb, unit, _, from, _, to, _]
           if verb == "repeat" && unit == "line" && from == "from" && to == "to")
    {
        return Err(
            "supply one file and a single unqualified line example before choosing a scope".into(),
        );
    }
    Ok(Some(format!(
        "{file}\n{} {suffix}.",
        example.trim_end_matches(['.', ':'])
    )))
}

fn bind(search: &Search) -> Result<Request> {
    let mut selected = BTreeSet::new();
    let mut lines = Vec::new();
    let mut explicit = None;
    let mut scoped = false;
    let mut budget = 512usize;
    let mut extracted = operations::Extracted::default();
    let composed = match &search.instructions {
        Some(input) => scoped_example(input)?,
        None => None,
    };
    let input = composed
        .as_ref()
        .or(search.instructions.as_ref())
        .unwrap_or(&search.ticket);
    if let Some(goal) = operations::coordinated::parse(input)? {
        return goal.request(input, &search.sources);
    }
    for line in input.lines().map(str::trim).filter(|s| !s.is_empty()) {
        let instruction = if search.instructions.is_some() {
            line.to_owned()
        } else {
            effect(line)?
        };
        let values = words(&instruction)?;
        let args: Vec<_> = values.iter().map(String::as_str).collect();
        match args.as_slice() {
            ["teach", ..] => {}
            ["in", "matching", "file"] => {
                explicit = None;
                extracted = operations::Extracted::default();
                scoped = true;
            }
            ["in", "file", "declaring", ..] | ["in", "workflow", "named", _] => {
                explicit = Some(locate(&search.sources, &args, &mut budget)?);
                scoped = true;
            }
            ["in", path] => {
                let file = search
                    .sources
                    .iter()
                    .find(|s| s.path == *path)
                    .ok_or_else(|| format!("no supplied source for {path}"))?;
                explicit = Some(file.path.as_str());
                scoped = true;
            }
            ["run" | "watch", "supplied", ..] => {
                return Err("name each input when searching a repository".into());
            }
            _ => {
                if !scoped {
                    lines.push("In matching file".to_owned());
                    scoped = true;
                }
                let target = match explicit.or_else(|| extracted.resolve(&args)) {
                    Some(path) => path,
                    None => locate(&search.sources, &args, &mut budget)?,
                };
                if explicit.is_none() {
                    extracted.record(&args, target)?;
                }
                if let ["add", "regression", _, "in", class, "using", raw] = args.as_slice() {
                    if let Some(api) = operations::supporting_api(
                        &search.sources,
                        target,
                        class,
                        raw,
                        &mut budget,
                    )? {
                        selected.insert(api);
                    }
                }
                selected.insert(target);
            }
        }
        lines.push(instruction);
    }
    if selected.is_empty() {
        return Err("specify a change and its context".into());
    }
    if selected.len() > 16 {
        return Err("narrow the request to at most 16 target files".into());
    }
    let sources = search
        .sources
        .iter()
        .filter(|s| selected.contains(s.path.as_str()))
        .cloned()
        .collect();
    Ok(Request {
        instructions: lines.join("\n"),
        sources,
    })
}

/// Discovery and repair must agree on the exact set of eligible input bytes.
pub(crate) fn index(sources: &mut [Snapshot]) -> Result<(usize, String)> {
    let bytes = sources.iter().map(|s| s.text.len()).sum::<usize>();
    let files = sources.len();
    if !(1..=8192).contains(&files) || bytes > 128 * 1024 * 1024 {
        return Err("provide 1–8192 eligible sources up to 128 MiB total".into());
    }
    sources.sort_unstable_by(|a, b| a.path.cmp(&b.path));
    let mut digest = Sha256::new();
    let mut previous = None;
    for s in sources.iter() {
        check_path(&s.path)?;
        Language::of(&s.path)?;
        if previous == Some(&s.path) || s.text.len() > 4 * 1024 * 1024 || s.text.contains('\0') {
            return Err(format!("duplicate, oversized or binary source {}", s.path));
        }
        previous = Some(&s.path);
        digest.update(s.path.as_bytes());
        digest.update([0]);
        digest.update(Sha256::digest(s.text.as_bytes()));
    }
    Ok((bytes, format!("{:x}", digest.finalize())))
}

pub fn discover(mut search: Search) -> Result<Discovery> {
    check_text(&search.ticket)?;
    if let Some(text) = &search.instructions {
        check_text(text)?;
    }
    let (bytes, corpus_sha256) = index(&mut search.sources)?;
    let files = search.sources.len();
    let leads = rank::rank(&search.sources, &search.ticket)?;
    let plan = bind(&search);
    let instructions = plan.as_ref().ok().map(|p| p.instructions.clone());
    let mut graph = Evidence::new(instructions.as_ref().unwrap_or(&search.ticket));
    graph.record(
        "investigates",
        "CodeRepositorySearch",
        &[
            ("ticket", &search.ticket),
            ("corpus_sha256", &corpus_sha256),
            ("files", &files.to_string()),
            ("bytes", &bytes.to_string()),
            ("guidance", search.instructions.as_deref().unwrap_or("")),
        ],
    )?;
    for lead in &leads {
        let index = search
            .sources
            .binary_search_by(|s| s.path.cmp(&lead.path))
            .unwrap();
        graph.record(
            "suggests",
            "CodeSearchLead",
            &[
                ("path", &lead.path),
                ("sha256", &sha(&search.sources[index].text)),
                ("score", &lead.score.to_string()),
                ("terms", &lead.terms.join(" ")),
                (
                    "line",
                    &lead.line.map(|n| n.to_string()).unwrap_or_default(),
                ),
            ],
        )?;
    }
    let proposal = match plan {
        Ok(plan) => propose_with(&plan, graph),
        Err(reason) => {
            graph.clarify(&reason)?;
            Proposal {
                engine: "ocelot:code/1",
                status: "needs_clarification",
                reason: Some(reason),
                patch: String::new(),
                revisions: vec![],
                native_graph: graph.export(),
            }
        }
    };
    Ok(Discovery {
        proposal,
        corpus_sha256,
        files,
        bytes,
        leads,
        instructions,
    })
}
