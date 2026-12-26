//! Collect cheap, explainable search leads. These are never edit authority.
use crate::{source::Result, Snapshot};
use aho_corasick::AhoCorasick;
use serde::Serialize;
use std::collections::BTreeSet;

#[derive(Serialize)]
pub struct Lead {
    pub path: String,
    pub score: u32,
    pub line: Option<usize>,
    pub terms: Vec<String>,
}

fn vocabulary(query: &str) -> Vec<String> {
    let mut words = BTreeSet::new();
    for word in query.split(|c: char| !c.is_ascii_alphanumeric() && c != '_') {
        let mut add = |w: &str| {
            let w = w.to_ascii_lowercase();
            if (2..=100).contains(&w.len())
                && !matches!(
                    w.as_str(),
                    "an" | "after"
                        | "and"
                        | "are"
                        | "as"
                        | "at"
                        | "be"
                        | "by"
                        | "can"
                        | "for"
                        | "from"
                        | "has"
                        | "have"
                        | "if"
                        | "in"
                        | "is"
                        | "it"
                        | "must"
                        | "of"
                        | "on"
                        | "or"
                        | "should"
                        | "that"
                        | "the"
                        | "this"
                        | "to"
                        | "when"
                        | "with"
                        | "without"
                )
                && words.len() < 64
            {
                words.insert(w);
            }
        };
        add(word);
        for part in word.split('_') {
            let mut start = 0;
            for (i, pair) in part.as_bytes().windows(2).enumerate() {
                if pair[0].is_ascii_lowercase() && pair[1].is_ascii_uppercase() {
                    add(&part[start..=i]);
                    start = i + 1;
                }
            }
            add(&part[start..]);
        }
    }
    words.into_iter().collect()
}

fn boundary(text: &[u8], i: usize) -> bool {
    i == 0
        || i == text.len()
        || !text[i - 1].is_ascii_alphanumeric()
        || !text[i].is_ascii_alphanumeric()
        || text[i - 1].is_ascii_lowercase() && text[i].is_ascii_uppercase()
}

#[derive(Clone, Copy, Default)]
struct Hit {
    name: bool,
    weight: u32,
    offset: usize,
}

fn hits(index: &AhoCorasick, src: &Snapshot) -> Vec<Hit> {
    let mut hits = vec![Hit::default(); index.patterns_len()];
    for (text, path) in [(&src.path, true), (&src.text, false)] {
        let data = text.as_bytes();
        for m in index.find_overlapping_iter(data) {
            let i = m.start();
            if !boundary(data, i) || !boundary(data, m.end()) {
                continue;
            }
            let hit = &mut hits[m.pattern().as_usize()];
            if path {
                hit.name = true;
                continue;
            }
            // Approximate declaration signal for ranking. A syntax check is
            // separately required before any binding can enter the plan.
            let before = &data[i.saturating_sub(12)..i];
            let declaration = [
                "def ",
                "fn ",
                "function ",
                "class ",
                "struct ",
                "const ",
                "enum ",
            ]
            .iter()
            .any(|w| before.ends_with(w.as_bytes()));
            let weight = if declaration { 4 } else { 1 };
            if weight > hit.weight {
                hit.weight = weight;
                hit.offset = i;
            }
        }
    }
    hits
}

/// A term counts at most once per file in each of path and body. Use
/// integer inverse document frequency so ties are portable across targets.
pub(super) fn rank(sources: &[Snapshot], query: &str) -> Result<Vec<Lead>> {
    let terms = vocabulary(query);
    if terms.is_empty() {
        return Ok(Vec::new());
    }
    let index = AhoCorasick::builder()
        .ascii_case_insensitive(true)
        .build(&terms)
        .map_err(|e| e.to_string())?;
    let rows: Vec<_> = sources.iter().map(|src| hits(&index, src)).collect();
    let mut freq = vec![0; terms.len()];
    for row in &rows {
        for (n, hit) in freq.iter_mut().zip(row) {
            *n += usize::from(hit.name || hit.weight > 0);
        }
    }
    let mut leads = Vec::new();
    for (file, row) in sources.iter().zip(rows) {
        let mut found = Vec::new();
        let mut score = 0;
        let mut best = 0;
        let mut offset = None;
        for (i, hit) in row.iter().enumerate() {
            if !hit.name && hit.weight == 0 {
                continue;
            }
            let rarity = 1 + (sources.len() / freq[i]).ilog2();
            found.push(terms[i].clone());
            score += (hit.weight + 3 * u32::from(hit.name)) * rarity;
            if hit.weight * rarity > best {
                best = hit.weight * rarity;
                offset = Some(hit.offset);
            }
        }
        if score > 0 {
            leads.push((file, score, offset, found));
        }
    }
    leads.sort_unstable_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.path.cmp(&b.0.path)));
    Ok(leads
        .into_iter()
        .take(10)
        .map(|(file, score, offset, terms)| Lead {
            path: file.path.clone(),
            score,
            line: offset.map(|i| 1 + file.text[..i].bytes().filter(|b| *b == b'\n').count()),
            terms,
        })
        .collect())
}
