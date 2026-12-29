//! Source-bound programming through Ocelot. Input is an instruction and an
//! explicit set of text snapshots. No repository, network or execution access.
pub mod assessment;
pub mod discovery;
mod evidence;
pub mod example;
mod operations;
pub mod repair;
mod source;

use evidence::Evidence;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use similar::TextDiff;
use source::{Result, Source};
use std::collections::BTreeMap;
use substrate_rs::graph::NodeID;

// A creation has no parent blob. Never conflate it with a tracked empty file.
const ABSENT: &str = "absent";

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Request {
    pub instructions: String,
    pub sources: Vec<Snapshot>,
}

#[derive(Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Snapshot {
    pub path: String,
    pub text: String,
}

impl Snapshot {
    fn normalized(&self) -> Result<(String, bool)> {
        check_path(&self.path)?;
        if self.text.contains('\0') {
            return Err("binary source".into());
        }
        let crlf = self.text.contains("\r\n");
        let text = self.text.replace("\r\n", "\n");
        if text.contains('\r') || crlf && text.replace('\n', "\r\n") != self.text {
            return Err(format!("mixed line endings in {}", self.path));
        }
        Ok((text, crlf))
    }
}

#[derive(Serialize, PartialEq, Eq)]
pub struct Revision {
    pub path: String,
    pub before: String,
    pub after: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub updated: Option<String>,
}

#[derive(Serialize)]
pub struct Proposal {
    pub engine: &'static str,
    pub status: &'static str,
    pub reason: Option<String>,
    pub patch: String,
    pub revisions: Vec<Revision>,
    pub native_graph: serde_json::Value,
}

fn sha(text: &str) -> String {
    format!("{:x}", Sha256::digest(text.as_bytes()))
}

fn check_path(path: &str) -> Result<()> {
    if path.len() > 512
        || path.split('/').any(|c| {
            c.is_empty()
                || c == "."
                || c == ".."
                || c.eq_ignore_ascii_case(".git")
                || c.eq_ignore_ascii_case(".ozagia")
        })
        || !path
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || "_-./+".contains(c))
    {
        return Err(format!("expected a relative source path, got {path:?}"));
    }
    Ok(())
}

// Quoted phrases are data. Terminal punctuation outside a quote belongs to
// the instruction. No shell, expression or template evaluation takes place.
fn words(line: &str) -> Result<Vec<String>> {
    let mut words = Vec::new();
    let mut rest = line.trim_end_matches(['.', ':']).trim();
    while !rest.is_empty() {
        if rest.starts_with(['"', '`']) {
            let q = &rest[..1];
            let (phrase, tail) = rest[1..].split_once(q).ok_or("missing closing quote")?;
            if phrase.is_empty() || (!tail.is_empty() && !tail.starts_with(char::is_whitespace)) {
                return Err("expected a nonempty quoted phrase surrounded by spaces".into());
            }
            words.push(phrase.to_owned());
            rest = tail.trim_start();
        } else {
            let first = rest.split_whitespace().next().ok_or("empty instruction")?;
            words.push(first.to_owned());
            rest = rest[first.len()..].trim_start();
        }
    }
    if let Some(first) = words.first_mut() {
        first.make_ascii_lowercase();
    }
    Ok(words)
}

pub fn propose(request: &Request) -> Proposal {
    propose_with(request, Evidence::new(&request.instructions))
}

fn propose_with(request: &Request, mut graph: Evidence) -> Proposal {
    let mut result = Proposal {
        engine: "ocelot:code/1",
        status: "needs_clarification",
        reason: None,
        patch: String::new(),
        revisions: vec![],
        native_graph: serde_json::Value::Null,
    };
    match plan(request, &mut graph) {
        Ok((patch, revisions)) => {
            result.status = if patch.is_empty() {
                "already_satisfied"
            } else {
                "proposed"
            };
            result.patch = patch;
            result.revisions = revisions;
        }
        Err(err) => {
            result.reason = Some(graph.clarify(&err).err().unwrap_or(err));
        }
    }
    result.native_graph = graph.export();
    result
}

fn plan(request: &Request, graph: &mut Evidence) -> Result<(String, Vec<Revision>)> {
    let (patch, revisions) = stage(request, graph)?;
    graph.release(&request.instructions, &patch, &revisions)?;
    Ok((patch, revisions))
}

// Rebuild a verified program on the live graph before attaching measured
// repair receipts. Only the caller can release it as a proposal.
fn stage(request: &Request, graph: &mut Evidence) -> Result<(String, Vec<Revision>)> {
    if request.instructions.len() > 16_384
        || request.instructions.lines().count() > 64
        || request
            .instructions
            .chars()
            .any(|c| c.is_control() && !"\t\r\n".contains(c))
        || request.sources.is_empty()
        || request.sources.len() > 16
        || request.sources.iter().map(|s| s.text.len()).sum::<usize>() > 4_194_304
    {
        return Err(
            "provide up to 16 files (4 MiB total) and 64 lines (16 KiB) of instructions".into(),
        );
    }
    let mut paths = BTreeMap::new();
    let mut files = BTreeMap::new();
    for source in &request.sources {
        let (text, crlf) = source.normalized()?;
        let id = graph.source(&source.path, &sha(&source.text))?;
        if paths.insert(source.path.as_str(), id).is_some() {
            return Err("duplicate source path".into());
        }
        files.insert(id.0, (source, text, crlf));
    }

    let goal = operations::coordinated::parse(&request.instructions)?;
    let created = goal
        .as_ref()
        .and_then(|g| g.output())
        .filter(|name| !paths.contains_key(name))
        .map(|path| Snapshot {
            path: path.into(),
            text: String::new(),
        });
    let mut creation = None;
    if let Some(source) = &created {
        check_path(&source.path)?;
        if paths.len() >= 16
            || paths.keys().any(|p| {
                source.path.starts_with(&format!("{p}/"))
                    || p.starts_with(&format!("{}/", source.path))
            })
        {
            return Err("provide a free output path within the 16-file limit".into());
        }
        let id = graph.source(&source.path, ABSENT)?;
        paths.insert(&source.path, id);
        files.insert(id.0, (source, String::new(), false));
        creation = Some(id);
    }
    let coordinated = goal
        .map(|goal| goal.bind(graph, &files, &request.instructions))
        .transpose()?;
    let mut selected = if paths.len() == 1 {
        paths.values().next().copied()
    } else {
        None
    };
    let mut awaiting = false;
    let mut automatic = false;
    let mut context = None;
    let mut extracted = operations::Extracted::default();
    let mut located = Vec::new();
    let mut catalog = None;
    let mut commands = Vec::new();
    for line in request
        .instructions
        .lines()
        .map(str::trim)
        .filter(|s| coordinated.is_none() && !s.is_empty())
    {
        let tokens = words(line)?;
        if let [verb, name, ..] = tokens.as_slice() {
            if verb == "teach" {
                source::identifier(name)?;
                let inputs = match tokens.as_slice() {
                    [_, _, form, data] if form == "block" => {
                        operations::requested_identifiers(data)?
                    }
                    _ => Vec::new(),
                };
                graph.teach(name, line, &inputs)?;
                continue;
            }
        }
        commands.push((line, tokens));
    }
    // Declaration order is irrelevant. A goal can name a lesson before
    // the examples that supply its inputs, but never a future edit.
    for (line, tokens) in commands {
        let declarations = matches!(tokens.as_slice(), [k,f,d,..] if k=="in" && f=="file" && d=="declaring")
            || matches!(tokens.as_slice(), [k,w,n,_] if k=="in" && w=="workflow" && n=="named");
        if declarations
            || matches!(tokens.as_slice(), [k,m,f] if k=="in" && m=="matching" && f=="file")
        {
            if awaiting {
                return Err("file scope has no instruction".into());
            }
            automatic = true;
            context = declarations.then_some(line);
            extracted = operations::Extracted::default();
            selected = None;
            awaiting = true;
            continue;
        }
        if let [keyword, path] = tokens.as_slice() {
            if keyword == "in" {
                if awaiting {
                    return Err("file scope has no instruction".into());
                }
                automatic = false;
                context = None;
                selected = Some(
                    *paths
                        .get(path.as_str())
                        .ok_or_else(|| format!("no supplied source for {path}"))?,
                );
                awaiting = true;
                continue;
            }
        }
        let (source, binding) = if automatic {
            if catalog.is_none() {
                catalog = Some(operations::Catalog::parse(&files)?);
            }
            let args: Vec<_> = tokens.iter().map(String::as_str).collect();
            let lookup = context.or_else(|| extracted.resolve(&args)).unwrap_or(line);
            if context.is_none() {
                extracted.record(&args, lookup)?;
            }
            let (source, selector) = catalog
                .as_ref()
                .ok_or("missing catalog")?
                .locate(graph, lookup, false)?;
            (source, Some((selector, lookup)))
        } else {
            let source = selected.ok_or("specify the file with In <path> or In matching file")?;
            (source, None)
        };
        let steps = if tokens.first().is_some_and(|word| word == "achieve") {
            let args = tokens[1..].iter().map(String::as_str).collect::<Vec<_>>();
            graph.achieve(source, line, &args)?
        } else {
            vec![graph.obligation(source, line)?]
        };
        if let Some((selector, lookup)) = binding {
            for step in steps {
                graph.bind_selection(step, selector)?;
                located.push((step, lookup));
            }
        }
        awaiting = false;
    }
    if awaiting {
        return Err("file scope has no instruction".into());
    }

    drop(catalog);
    let prepared = graph.has("seeks").then(|| graph.clone());
    if let Err(reason) = compose(graph, &mut files, &located, coordinated.as_ref(), creation) {
        let Some(mut retry) = prepared else {
            return Err(reason);
        };
        if !retry.reschedule(graph)? {
            return Err(reason);
        }
        // Recompute once from the untouched inputs. An order change can
        // repair the evidence, never authorise a different program.
        *graph = retry;
        let mut original = files
            .iter()
            .map(|(&id, &(source, _, crlf))| {
                (id, (source, source.text.replace("\r\n", "\n"), crlf))
            })
            .collect();
        compose(
            graph,
            &mut original,
            &located,
            coordinated.as_ref(),
            creation,
        )?;
        if files
            .iter()
            .any(|(id, (_, text, _))| original[id].1 != *text)
        {
            return Err("reordering the goal would change its proposed source".into());
        }
    }

    let mut patch = String::new();
    let mut revisions = Vec::new();
    for (path, id) in paths {
        let (file, text, crlf) = files.remove(&id.0).ok_or("missing revision")?;
        let next = if crlf {
            text.replace('\n', "\r\n")
        } else {
            text
        };
        let new = Some(id) == creation;
        if new && next.is_empty() {
            return Err("new file has no contents".into());
        }
        revisions.push(Revision {
            path: path.to_owned(),
            before: if new { ABSENT.into() } else { sha(&file.text) },
            after: sha(&next),
            updated: (next != file.text).then(|| next.clone()),
        });
        if next == file.text {
            continue;
        }
        let diff = TextDiff::from_lines(&file.text, &next);
        let left = if new {
            "/dev/null".into()
        } else {
            format!("a/{path}")
        };
        patch.push_str(
            &diff
                .unified_diff()
                .header(&left, &format!("b/{path}"))
                .to_string(),
        );
    }
    Ok((patch, revisions))
}

// The live revisions selected for this plan. A test may need to check
// an API on a second source, including earlier steps in this same pass.
type Contents<'a> = BTreeMap<u32, (&'a Snapshot, String, bool)>;

fn compose(
    graph: &mut Evidence,
    files: &mut Contents<'_>,
    located: &[(NodeID, &str)],
    coordinated: Option<&operations::coordinated::Plan>,
    creation: Option<NodeID>,
) -> Result<()> {
    // Compose changes in memory, then re-run every constraint on the final
    // snapshot. A later edit cannot silently invalidate an earlier request.
    for verifying in [false, true] {
        if verifying && !located.is_empty() {
            let catalog = operations::Catalog::parse(files)?;
            for &(step, line) in located {
                let (_, selector) = catalog.locate(graph, line, true)?;
                graph.bind_selection(step, selector)?;
            }
        }
        for (step, id, instruction) in graph.program()? {
            let (file, text, crlf) = files.get(&id.0).ok_or("missing source")?;
            let digest = if creation == Some(id) && !verifying {
                ABSENT.into()
            } else if *crlf {
                sha(&text.replace('\n', "\r\n"))
            } else {
                sha(text)
            };
            graph.focus(step, &digest, verifying)?;
            let source = Source::snapshot(&file.path, text)?;
            let tokens = words(&instruction)?;
            let words = tokens.iter().map(String::as_str).collect::<Vec<_>>();
            if matches!(words.as_slice(), ["add", "regression", ..]) {
                let name = file.path.rsplit('/').next().unwrap_or_default();
                if !(name.starts_with("test_") || name.ends_with("_test.py") || name == "tests.py")
                {
                    return Err("select a Python test module for this regression".into());
                }
            }
            let edits = if let Some(plan) = coordinated {
                plan.edits(&source, &file.path, graph)
            } else {
                operations::resolve(&source, graph, &words, files)
            }
            .map_err(|why| format!("{}: {why}", file.path))?;
            if verifying {
                if !edits.is_empty() {
                    return Err(format!(
                        "{}: an instruction did not hold after editing",
                        file.path
                    ));
                }
                graph.satisfy(step)?;
            } else if !edits.is_empty() {
                let revised = source.rewrite(edits)?;
                if revised.len() > file.text.len() + 131072 {
                    return Err("change exceeds file growth budget".into());
                }
                graph.edited(id)?;
                files.get_mut(&id.0).ok_or("missing source")?.1 = revised;
            }
        }
    }

    Ok(())
}
