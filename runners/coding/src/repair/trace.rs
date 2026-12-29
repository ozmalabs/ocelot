//! Join statement coverage to syntax sites before generating any edits.
//! Ordinarily require execution. A preloaded row constant must instead
//! agree with the full vector of lengths in a named failing assertion.
use super::{edits, Change, Context, Lead, Reading, Result};
use crate::source::{enclosing, Source};
use std::collections::{BTreeMap, BTreeSet};

pub(super) struct Vocabulary {
    weights: BTreeMap<String, i32>,
    failures: BTreeSet<String>,
    pub omit_missing: bool,
}

fn tokens(s: &str) -> impl Iterator<Item = &str> {
    s.split(|c: char| !c.is_alphanumeric() && c != '_')
        .filter(|s| (2..=100).contains(&s.len()))
}
impl Vocabulary {
    fn new(ctx: &Context<'_>, reading: &Reading) -> Self {
        let mut weights = BTreeMap::new();
        let mut add = |word: &str, weight: i32| {
            let item = weights.entry(word.to_ascii_lowercase()).or_insert(0);
            *item = weight.max(*item);
        };
        for (s, boost) in std::iter::once((ctx.ticket, 1))
            .chain(reading.diagnostics.values().map(|s| (s.as_str(), 2)))
            .chain(reading.failed.iter().map(|s| (s.as_str(), 2)))
        {
            for word in tokens(s) {
                if matches!(
                    word,
                    "self"
                        | "return"
                        | "None"
                        | "True"
                        | "False"
                        | "the"
                        | "and"
                        | "with"
                        | "that"
                        | "this"
                        | "but"
                        | "not"
                        | "or"
                        | "in"
                        | "is"
                        | "to"
                        | "as"
                        | "it"
                        | "if"
                        | "for"
                        | "from"
                        | "of"
                        | "def"
                        | "class"
                ) {
                    continue;
                }
                let specific = word.contains('_') || word.chars().any(char::is_uppercase);
                add(
                    word,
                    boost
                        * if specific {
                            6
                        } else if word.len() >= 5 {
                            3
                        } else {
                            1
                        },
                );
                for part in word.split('_').filter(|p| p.len() >= 4) {
                    add(part, boost);
                }
            }
        }
        let failures = reading
            .diagnostics
            .values()
            .filter_map(|msg| msg.split_once(": "))
            .map(|(kind, _)| kind.to_owned())
            .collect();
        Self {
            weights,
            failures,
            omit_missing: super::mapping::observed(&reading.diagnostics),
        }
    }

    pub(super) fn observed(&self, kind: &str) -> bool {
        self.failures.contains(kind)
    }

    pub(super) fn mentions(&self, word: &str) -> bool {
        self.weights.contains_key(word)
    }

    pub(super) fn relevance(&self, text: &str) -> i32 {
        tokens(text)
            .take(96)
            .collect::<BTreeSet<_>>()
            .into_iter()
            .map(|t| {
                self.weights
                    .get(&t.to_ascii_lowercase())
                    .copied()
                    .unwrap_or(0)
            })
            .sum::<i32>()
            .min(48)
    }
}

#[derive(Default)]
struct Hits {
    fail: i32,
    pass: i32,
    stack: i32,
    faults: Faults,
}

#[derive(Clone, Copy, Default)]
pub(super) struct Faults {
    pub recursion: bool,
    pub exhausted: bool,
    pub type_error: bool,
    pub no_length: bool,
    pub duration: bool,
    pub slice_limit: bool,
    pub assertion: bool,
}

#[derive(Clone)]
pub(super) struct Site {
    pub line: usize,
    pub offset: usize,
    pub priority: i32,
    pub faults: Faults,
}

fn coverage<'a>(
    ctx: &Context<'_>,
    reading: &'a Reading,
) -> Result<BTreeMap<&'a str, BTreeMap<usize, Hits>>> {
    let failed = reading.failed.iter().collect::<BTreeSet<_>>();
    let passed = reading.passed.iter().collect::<BTreeSet<_>>();
    if reading
        .diagnostics
        .iter()
        .any(|(id, msg)| !failed.contains(id) || msg.len() > 4096)
    {
        return Err("diagnostics must name a failing public check and fit in 4096 bytes".into());
    }
    let mut seen = BTreeSet::new();
    let mut hits = BTreeMap::<&str, BTreeMap<usize, Hits>>::new();
    let mut size = 0;
    for trace in &reading.traces {
        let bad = failed.contains(&trace.check);
        if (!bad && !passed.contains(&trace.check))
            || !ctx.files.contains_key(trace.path.as_str())
            || !seen.insert((&trace.path, &trace.check))
        {
            return Err("each trace must name a supplied source and check exactly once".into());
        }
        size += trace.lines.len() + trace.frames.len();
        if size > 250_000 {
            return Err("coverage exceeds 250000 lines".into());
        }
        let file = hits.entry(&trace.path).or_default();
        for line in trace.lines.iter().copied().collect::<BTreeSet<_>>() {
            let spot = file.entry(line).or_default();
            if bad {
                spot.fail += 1;
                spot.faults.assertion |= reading
                    .diagnostics
                    .get(&trace.check)
                    .is_some_and(|msg| msg.starts_with("AssertionError:"));
            } else {
                spot.pass += 1;
            }
        }
        if bad {
            let diagnostic = reading.diagnostics.get(&trace.check);
            let recursion = diagnostic.is_some_and(|msg| msg.starts_with("RecursionError:"));
            let mut recursive_frames = BTreeSet::new();
            for (depth, line) in trace.frames.iter().rev().enumerate() {
                let spot = file.entry(*line).or_default();
                spot.stack = spot.stack.max(20 - depth.min(16) as i32);
                // CPython can stop at entry to the next frame, before
                // the callee executes a single statement.
                spot.faults.recursion |= recursion && !recursive_frames.insert(*line);
                if depth == 0 {
                    if let Some(msg) = diagnostic {
                        spot.faults.exhausted |= msg.starts_with("StopIteration:")
                            || msg.starts_with("RuntimeError: generator raised StopIteration");
                        spot.faults.type_error |= msg.starts_with("TypeError:");
                        spot.faults.no_length |= msg.starts_with("TypeError: object of type ")
                            && msg.ends_with("has no len()");
                        spot.faults.duration |= msg.starts_with("TypeError:")
                            && msg.contains(
                                "not supported between instances of 'datetime.timedelta' and 'int'",
                            );
                        spot.faults.slice_limit |=
                            msg.starts_with("ValueError: Indices for islice()");
                    }
                }
            }
        }
    }
    for (&path, lines) in &hits {
        if lines.contains_key(&0)
            || lines
                .keys()
                .next_back()
                .is_some_and(|&n| n > ctx.files[path].lines().count())
        {
            return Err("coverage line outside the source snapshot".into());
        }
    }
    Ok(hits)
}

pub(super) fn validate(ctx: &Context<'_>, reading: &Reading) -> Result<()> {
    coverage(ctx, reading).map(|_| ())
}

pub(super) fn derive(
    ctx: &Context<'_>,
    reading: &Reading,
    leads: &[Lead],
    checks: &super::Checks,
    watches: &mut Vec<super::conditions::Watch>,
    graph: &mut crate::evidence::Evidence,
) -> Result<Vec<Change>> {
    let hits = coverage(ctx, reading)?;
    if let Some(change) = super::records::summary::diagnosed(ctx, reading, checks)? {
        return Ok(vec![change]);
    }
    if let Some(change) = super::assertions::diagnosed(ctx, reading, graph)? {
        return Ok(vec![change]);
    }
    let words = Vocabulary::new(ctx, reading);
    let mut sites = Vec::new();
    for (path, lines) in hits {
        let text = ctx.files[path];
        let path_hint = ctx.ticket.contains(path)
            || path
                .strip_suffix(".py")
                .is_some_and(|s| ctx.ticket.contains(&s.replace('/', ".")));
        let boost = if path_hint {
            55
        } else {
            leads
                .iter()
                .position(|l| l.path == path)
                .map_or(0, |p| 12 - p as i32)
        };
        if !ctx.editable(path)
            || (ctx.records.is_some() && !lines.values().any(|hit| hit.stack > 0))
        {
            continue;
        }
        let mut offset = 0;
        for (i, line) in text.split_inclusive('\n').enumerate() {
            let start = offset;
            offset += line.len();
            let Some(hit) = lines.get(&(i + 1)) else {
                continue;
            };
            let line = line.trim();
            if hit.fail + hit.stack == 0
                || line.len() > 1024
                || line.is_empty()
                || line.starts_with(['#', '@'])
                || ["from ", "import ", "def ", "class ", "assert "]
                    .iter()
                    .any(|s| line.starts_with(s))
            {
                continue;
            }
            let priority = boost + 5 * hit.stack + 12 * hit.fail.min(8) - 7 * hit.pass.min(5)
                + 3 * words.relevance(line);
            sites.push((
                path,
                Site {
                    line: i + 1,
                    offset: start,
                    priority,
                    faults: hit.faults,
                },
            ));
        }
    }
    // Validate all supplied coverage before admitting a scoped repair.
    // Never substitute it for a separate example or transfer experiment.
    if ctx.records.is_none() && checks.transfer.is_none() && checks.examples.is_none() {
        let paths = super::ticket::paths(ctx)?;
        if let Some(change) = super::api::requested(ctx, &paths)? {
            return Ok(vec![change]);
        }
        if let Some(change) = super::api::diagnosed(ctx, &paths, reading)? {
            return Ok(vec![change]);
        }
        if let Some(change) = super::hook::diagnosed(ctx, &paths, reading)? {
            return Ok(vec![change]);
        }
        if let Some(change) = super::relations::diagnosed(ctx, &paths, reading)? {
            return Ok(vec![change]);
        }
        if let Some(change) = super::patterns::requested(ctx, Some(reading))? {
            return Ok(vec![change]);
        }
        if let Some(change) = super::rows::diagnosed(ctx, reading)? {
            return Ok(vec![change]);
        }
    }
    if sites.is_empty() {
        return Err("no editable Python statement observed in a failing check".into());
    }
    // A ranked subset cannot demonstrate that a record match is unique.
    if ctx.records.is_some()
        && (sites.len() > 1024 || sites.iter().map(|(p, _)| p).collect::<BTreeSet<_>>().len() > 48)
    {
        return Err("narrow the failing coverage before matching example records".into());
    }
    sites.sort_by_key(|(p, s)| (std::cmp::Reverse(s.priority), *p, s.line));
    let mut by_file = BTreeMap::<_, Vec<Site>>::new();
    for (path, site) in sites.into_iter().take(1024) {
        if by_file.len() < 48 || by_file.contains_key(path) {
            by_file.entry(path).or_default().push(site);
        }
    }
    let mut changes = Vec::new();
    let cues = super::signals::Signals::new(ctx.ticket, Some(reading));
    let mut catalog = super::forward::Catalog::default();
    let mut accessors = None;
    for (path, mut sites) in by_file {
        let Ok(src) = Source::snapshot(path, ctx.files[path]) else {
            continue;
        };
        for site in &mut sites {
            let offset = site.offset
                + src.text[site.offset..]
                    .bytes()
                    .take_while(|b| matches!(b, b' ' | b'\t'))
                    .count();
            if let Some(leaf) = src.root().descendant_for_byte_range(offset, offset + 1) {
                for kind in ["function_definition", "class_definition"] {
                    if let Some(name) =
                        enclosing(leaf, kind).and_then(|n| n.child_by_field_name("name"))
                    {
                        site.priority += 3 * words.relevance(src.get(name));
                    }
                }
            }
        }
        if let Some(records) = &ctx.records {
            records.enumerate(path, &src, &sites, reading, &mut changes);
            continue;
        }
        if checks.conditions && checks.budget >= 4 {
            super::conditions::select(path, &src, &sites, reading, watches);
        }
        cues.collect(path, &src, Some(&sites), &mut changes);
        if let Some(pattern) = &checks.transfer {
            pattern.offer(path, &src, &sites, reading, &mut changes)?;
        }
        super::protocol::enumerate(ctx, path, &src, &sites, reading, &mut changes);
        super::analogy::enumerate(path, &src, &sites, &words, &mut changes);
        super::access::enumerate(
            ctx,
            path,
            &src,
            &sites,
            reading,
            &mut accessors,
            &mut changes,
        );
        super::loop_guard::enumerate(path, &src, &sites, &mut changes);
        super::sequence::enumerate(path, &src, &sites, &words, &mut changes);
        super::invariants::enumerate(path, &src, &sites, &words, reading, ctx, &mut changes);
        edits::enumerate(path, &src, &sites, &words, &mut changes);
        super::forward::enumerate(
            ctx,
            &mut catalog,
            path,
            &src,
            Some((&sites, &words)),
            &mut changes,
        )?;
    }
    rank(&mut changes, ctx.records.is_none());
    Ok(changes)
}

pub(super) fn rank(changes: &mut Vec<Change>, bounded: bool) {
    changes.sort_by(|a, b| {
        b.priority
            .cmp(&a.priority)
            .then_with(|| a.path.cmp(&b.path))
            .then(a.start.cmp(&b.start))
            .then(a.end.cmp(&b.end))
            .then(a.replacement.cmp(&b.replacement))
    });
    let mut distinct = BTreeSet::new();
    changes.retain(|c| distinct.insert((c.path.clone(), c.start, c.end, c.replacement.clone())));
    if !bounded {
        return;
    }
    // Never split the last tie across the graph's candidate limit.
    if let Some(cut) = changes.get(512).map(|x| x.priority) {
        changes.retain(|c| c.priority > cut);
    }
}
