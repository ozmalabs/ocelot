//! Transfer a change between corresponding statement sequences. Both
//! sides of the example are syntax trees. A repeated input has to resolve
//! to the same identifier throughout, including the postcondition.
use super::examples::{self, enclosing, local, owns_scope};
use crate::{evidence::Evidence, source::*};
use serde::Deserialize;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Pair {
    before: String,
    after: String,
}

#[derive(Clone, Copy, Default, Deserialize, Eq, PartialEq)]
#[serde(rename_all = "snake_case")]
enum Scope {
    #[default]
    Any,
    TopLevel,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Lesson {
    language: String,
    before: String,
    after: String,
    #[serde(default)]
    scope: Scope,
    #[serde(default)]
    vary: Vec<String>,
    #[serde(default)]
    carry: BTreeMap<String, String>,
    #[serde(default)]
    inputs: BTreeMap<String, String>,
    #[serde(default)]
    guards: BTreeMap<String, super::guards::Guard>,
    #[serde(default)]
    also: Option<Pair>,
    #[serde(default)]
    exclude: Vec<String>,
}

type Bindings = BTreeMap<String, String>;

fn parse_lesson(data: &str) -> Result<Lesson> {
    let lesson: Lesson =
        serde_json::from_str(data).map_err(|err| format!("invalid block example: {err}"))?;
    for reference in lesson.inputs.values() {
        let (producer, exported) = reference
            .split_once('.')
            .ok_or("expected a lesson.slot or function.parameter reference")?;
        identifier(producer)?;
        identifier(exported)?;
    }
    Ok(lesson)
}

pub(crate) fn requested_identifiers(data: &str) -> Result<Vec<String>> {
    Ok(parse_lesson(data)?.inputs.into_values().collect())
}

fn snippet(text: &str, lang: Language) -> Result<String> {
    if text.is_empty()
        || text.trim() != text
        || text.contains(['\0', '\r'])
        || text.lines().count() > 48
    {
        return Err(
            "supply up to 48 lines of unindented code without surrounding whitespace".into(),
        );
    }
    Ok(match lang {
        Language::Rust => format!("fn sample() {{\n{text}\n}}"),
        _ => text.to_owned(),
    })
}

fn language(name: &str) -> Result<(&'static str, Language, &'static str)> {
    match name {
        "python" => Ok(("sample.py", Language::Python, "function_definition")),
        "javascript" => Ok(("sample.js", Language::JavaScript, "function_declaration")),
        "rust" => Ok(("sample.rs", Language::Rust, "function_item")),
        _ => Err("block examples support python, javascript or rust".into()),
    }
}

fn statements<'s>(source: &'s Source<'_>, read_only: bool) -> Result<Vec<Node<'s>>> {
    let root = if source.language == Language::Rust {
        let nodes = children(source.root());
        let [function] = nodes.as_slice() else {
            return Err("expected a single Rust block".into());
        };
        field(*function, "body")?
    } else {
        source.root()
    };
    let items = children(root);
    if !(1..=16).contains(&items.len())
        || ["comment", "line_comment", "block_comment"]
            .iter()
            .any(|k| nodes(root, k).next().is_some())
        || [
            "string",
            "template_string",
            "string_literal",
            "raw_string_literal",
        ]
        .iter()
        .any(|k| {
            nodes(root, k).any(|n| {
                let value = source.get(n);
                value.contains('\n')
                    && !(read_only
                        && source.language == Language::Python
                        && (value.starts_with("'''") || value.starts_with("\"\"\"")))
            })
        })
    {
        return Err("use 1–16 statements without comments or multiline string literals".into());
    }
    Ok(items)
}

fn slot(node: Node<'_>) -> bool {
    examples::slot(node)
        || (node.kind() == "identifier"
            && node.parent().is_some_and(|p| {
                p.kind() == "variable_declarator" && p.child_by_field_name("name") == Some(node)
            }))
}

fn symbols<'a>(s: &'a Source<'a>, items: &[Node<'a>]) -> BTreeSet<&'a str> {
    items
        .iter()
        .flat_map(|n| nodes(*n, "identifier"))
        .filter(|n| slot(*n))
        .map(|n| s.get(n))
        .collect()
}

/// Infer *only* consistently renamed identifiers, never a literal,
/// property, operator or statement shape. Check both halves of both pairs.
fn infer(
    source: &Source<'_>,
    items: &[Node<'_>],
    example: &Source<'_>,
    aliases: &mut Bindings,
) -> Result<()> {
    let other = statements(example, false)?;
    let error =
        "the second example must demonstrate the same change with consistent renamed operands";
    if items.len() != other.len() {
        return Err(error.into());
    }
    let mut pending: Vec<_> = items.iter().copied().zip(other).collect();
    while let Some((a, b)) = pending.pop() {
        if a.kind_id() != b.kind_id() || a.child_count() != b.child_count() {
            return Err(error.into());
        }
        if a.child_count() == 0 {
            let (x, y) = (source.get(a), example.get(b));
            if slot(a) && slot(b) {
                if aliases.iter().any(|(k, v)| (k == x) != (v == y)) {
                    return Err(error.into());
                }
                aliases.insert(x.into(), y.into());
            } else if x != y {
                return Err(error.into());
            }
        } else {
            if a.kind() == "string_content" && source.get(a) != example.get(b) {
                return Err(error.into());
            }
            pending.extend(a.children(&mut a.walk()).zip(b.children(&mut b.walk())));
        }
    }
    Ok(())
}

fn validate<'s>(
    lesson: &mut Lesson,
    a: &'s Source<'_>,
    b: &'s Source<'_>,
) -> Result<[Vec<Node<'s>>; 2]> {
    let input = statements(a, lesson.also.is_none())?;
    let output = statements(b, false)?;
    let (path, lang, _) = language(&lesson.language)?;
    if let Some(other) = &lesson.also {
        if !lesson.vary.is_empty() || !lesson.carry.is_empty() {
            return Err("use two examples or explicit slots, not both".into());
        }
        let mut aliases = Bindings::new();
        for (s, items, text) in [(a, &input, &other.before), (b, &output, &other.after)] {
            let text = snippet(text, lang)?;
            let source = Source::parse(path, &text)?;
            infer(s, items, &source, &mut aliases)?;
        }
        lesson.vary = aliases
            .into_iter()
            .filter_map(|(x, y)| (x != y).then_some(x))
            .collect();
        if lesson.vary.is_empty() {
            return Err("the second example does not vary any operand".into());
        }
    }
    let left = symbols(a, &input);
    let right = symbols(b, &output);
    let mut seen = BTreeSet::new();
    for key in lesson.vary.iter().chain(lesson.carry.keys()) {
        identifier(key)?;
        if !seen.insert(key) || !left.contains(key.as_str()) || !right.contains(key.as_str()) {
            return Err(format!("use distinct slots, present on both sides: {key}"));
        }
    }
    for key in lesson.inputs.keys() {
        identifier(key)?;
        if !seen.insert(key) || !right.contains(key.as_str()) {
            return Err(format!(
                "use the input {key} in the output and keep it distinct from local slots"
            ));
        }
    }
    if seen.len() > 16 || lesson.exclude.len() > 8 {
        return Err("at most 16 slots and 8 excluded examples".into());
    }
    for (key, kind) in &lesson.carry {
        if !matches!(
            kind.as_str(),
            "dictionary"
                | "object"
                | "call"
                | "call_expression"
                | "list"
                | "array"
                | "array_expression"
                | "tuple"
                | "attribute"
                | "member_expression"
                | "block"
                | "statement_block"
        ) {
            return Err(
                "carry a named dictionary, list, tuple, call, field access or statement block"
                    .into(),
            );
        }
        for (s, items) in [(a, &input), (b, &output)] {
            if items
                .iter()
                .flat_map(|n| nodes(*n, "identifier"))
                .filter(|n| slot(*n) && s.get(*n) == key)
                .count()
                != 1
            {
                return Err("carry a subtree exactly once on each side".into());
            }
        }
    }
    Ok([input, output])
}

struct Pattern<'a> {
    source: &'a Source<'a>,
    items: Vec<Node<'a>>,
    lesson: &'a Lesson,
    // Keyed by source position for deterministic rendering. A marker for a
    // suite stands for the whole block, including braces in JS and Rust.
    markers: BTreeMap<usize, (Node<'a>, &'a str)>,
}

impl<'a> Pattern<'a> {
    fn new(source: &'a Source<'a>, lesson: &'a Lesson, items: Vec<Node<'a>>) -> Result<Self> {
        let mut markers = BTreeMap::new();
        for n in items
            .iter()
            .flat_map(|n| nodes(*n, "identifier"))
            .filter(|n| slot(*n))
        {
            let key = source.get(n);
            let marker = match lesson.carry.get(key).map(String::as_str) {
                Some(kind @ ("block" | "statement_block")) => n
                    .parent()
                    .filter(|p| p.kind() == "expression_statement" && p.named_child_count() == 1)
                    .and_then(|p| p.parent())
                    .filter(|p| p.kind() == kind && p.named_child_count() == 1)
                    .ok_or("a carried block needs a single identifier statement as its body")?,
                Some(_) => n,
                None if lesson.vary.iter().any(|v| v == key) || lesson.inputs.contains_key(key) => {
                    n
                }
                None => continue,
            };
            markers.insert(marker.start_byte(), (marker, key));
        }
        Ok(Self {
            source,
            items,
            lesson,
            markers,
        })
    }

    /// A function's name belongs to its enclosing scope. Its parameters
    /// and locals are private to it. A nested Rust block also owns its
    /// locals. Stop at the parent of the example, including the synthetic
    /// Rust function body used to parse a statement sequence.
    fn inner_scope(&self, n: Node<'a>) -> Option<Node<'a>> {
        std::iter::successors(n.parent(), |p| p.parent())
            .take_while(|p| Some(*p) != self.items[0].parent())
            .find(|p| {
                (owns_scope(*p) && p.child_by_field_name("name") != Some(n))
                    || (self.source.language == Language::Rust && p.kind() == "block")
            })
    }

    /// Only export declarations visible outside the demonstration. During
    /// a collision check, also protect carried code and renamed identifiers
    /// that could be shadowed by a new declaration inside the example.
    fn declarations(&self, site: Option<&Bindings>) -> BTreeSet<String> {
        self.items
            .iter()
            .flat_map(|n| nodes(*n, "identifier"))
            .filter(|n| binds(*n))
            .filter(|n| {
                let Some(local) = self.inner_scope(*n) else {
                    return true;
                };
                let Some(values) = site else { return false };
                let key = self.source.get(*n);
                let name = values.get(key).map_or(key, String::as_str);
                self.markers.range(local.byte_range()).any(|(_, (_, arg))| {
                    self.lesson.carry.contains_key(*arg)
                        || (*arg != key && values.get(*arg).is_some_and(|value| value == name))
                })
            })
            .map(|n| self.source.get(n).to_owned())
            .collect()
    }

    fn captures(
        &self,
        src: &Source<'_>,
        candidates: &[Node<'_>],
        example: bool,
    ) -> Option<Bindings> {
        if candidates.len() != self.items.len() {
            return None;
        }
        let mut bindings: Bindings = self
            .lesson
            .inputs
            .iter()
            .map(|(key, name)| (key.to_owned(), if example { key } else { name }.to_owned()))
            .collect();
        let mut pending: Vec<_> = self
            .items
            .iter()
            .copied()
            .zip(candidates.iter().copied())
            .collect();
        while let Some((a, b)) = pending.pop() {
            if let Some(&(_, key)) = self.markers.get(&a.start_byte()).filter(|(n, _)| *n == a) {
                if let Some(kind) = self.lesson.carry.get(key) {
                    if example {
                        if a.kind_id() != b.kind_id() || self.source.get(a) != src.get(b) {
                            return None;
                        }
                    } else {
                        if b.kind() != kind {
                            return None;
                        }
                        if src.language == Language::Python && kind == "block" {
                            let expected = format!(
                                "{}{}",
                                src.indent(candidates[0]).ok()?,
                                self.source.indent(a).ok()?
                            );
                            if src.indent(b).ok()? != expected {
                                return None;
                            }
                        }
                    }
                    bindings.insert(key.into(), src.get(b).into());
                    continue;
                } else {
                    if !slot(b) {
                        return None;
                    }
                    let value = src.get(b);
                    if identifier(value).is_err()
                        || bindings.iter().any(|(k, v)| (k == key) != (v == value))
                    {
                        return None;
                    }
                    bindings.insert(key.into(), value.into());
                    continue;
                }
            }
            if a.kind_id() != b.kind_id() || a.child_count() != b.child_count() {
                return None;
            }
            // The Python grammar may expose escapes as children and omit
            // the surrounding text from its leaves. Whitespace and content
            // inside a literal are data, including on continuation lines.
            if a.kind() == "string_content" && self.source.get(a) != src.get(b) {
                return None;
            }
            if a.child_count() == 0 {
                if self.source.get(a) != src.get(b) {
                    return None;
                }
            } else {
                pending.extend(a.children(&mut a.walk()).zip(b.children(&mut b.walk())));
            }
        }
        Some(bindings)
    }

    /// Reindent only demonstrated text. Captured source retains its own
    /// spacing, comments, line continuation and literal contents verbatim.
    fn render(&self, values: &Bindings, indent: &str) -> String {
        let start = self.items[0].start_byte();
        let end = self.items.last().unwrap().end_byte();
        let mut output = String::new();
        let mut pos = start;
        // Only indent the following line when there is code on it. A
        // marker may be the very next token after a newline. A carried
        // value itself must never be trimmed or reindented.
        let literal = |out: &mut String, mut text: &str| {
            while let Some((line, rest)) = text.split_once('\n') {
                out.push_str(line);
                out.push('\n');
                if !rest.starts_with('\n') {
                    out.push_str(indent);
                }
                text = rest;
            }
            out.push_str(text);
        };
        for &(n, key) in self.markers.values() {
            let value = &values[key];
            literal(&mut output, &self.source.text[pos..n.start_byte()]);
            output.push_str(value);
            pos = n.end_byte();
        }
        literal(&mut output, &self.source.text[pos..end]);
        output
    }
}

pub(crate) fn binds(n: Node<'_>) -> bool {
    n.parent().is_some_and(|p| match p.kind() {
        // Python imports bind the alias, the first component of an
        // unaliased import, or the imported member of a from statement.
        // The package in 'from package import member' is not bound.
        "aliased_import" => p.child_by_field_name("alias") == Some(n),
        "dotted_name" => {
            p.named_child(0) == Some(n)
                && p.parent().is_some_and(|stmt| match stmt.kind() {
                    "import_statement" => true,
                    "import_from_statement" => stmt.child_by_field_name("module_name") != Some(p),
                    _ => false,
                })
        }
        "assignment" | "named_expression" | "for_statement" => {
            p.child_by_field_name("left") == Some(n)
        }
        "variable_declarator"
        | "function_definition"
        | "function_declaration"
        | "function_item"
        | "class_definition"
        | "class_declaration" => p.child_by_field_name("name") == Some(n),
        "let_declaration" => p.child_by_field_name("pattern") == Some(n),
        "parameters" | "formal_parameters" | "typed_parameter" | "default_parameter"
        | "parameter" => true,
        _ => false,
    })
}

pub(super) fn python_label(n: Node<'_>) -> bool {
    n.parent().is_some_and(|p| {
        (p.kind() == "keyword_argument" && p.child_by_field_name("name") == Some(n))
            || (p.kind() == "attribute" && p.child_by_field_name("attribute") == Some(n))
    })
}

struct Site<'a> {
    first: Node<'a>,
    last: Node<'a>,
    values: Bindings,
    complete: bool,
}

impl Site<'_> {
    fn contains(&self, other: &Self) -> bool {
        self.first.start_byte() <= other.first.start_byte()
            && self.last.end_byte() >= other.last.end_byte()
    }

    fn check(&self, src: &Source<'_>, input: &Pattern<'_>, output: &Pattern<'_>) -> Result<()> {
        src.check_reachable(self.first)?;
        src.check_reachable(self.last)?;
        let owner = enclosing(self.first).unwrap_or_else(|| src.root());
        let old = input.declarations(Some(&self.values));
        let new = output.declarations(Some(&self.values));
        let outside = |n: Node<'_>| {
            n.start_byte() < self.first.start_byte() || n.end_byte() > self.last.end_byte()
        };
        if src.language == Language::Python && input.lesson.scope == Scope::TopLevel {
            for removed in old.difference(&new) {
                let name = self.values.get(removed).unwrap_or(removed);
                if nodes(owner, "identifier")
                    .any(|n| outside(n) && src.get(n) == name && !python_label(n))
                {
                    return Err(format!(
                        "removed binding {name} occurs outside the selected statements"
                    ));
                }
            }
        }
        for introduced in new.difference(&old) {
            let name = self.values.get(introduced).unwrap_or(introduced);
            // A reference supplied by a producer outside this function
            // need not occur in its original source yet.
            let aliases_input = self
                .values
                .iter()
                .any(|(arg, value)| arg != introduced && value == name);
            if aliases_input
                || nodes(owner, "identifier").any(|n| {
                    src.get(n) == name
                        && !(src.language == Language::Python && python_label(n))
                        && (!self.complete || binds(n) && outside(n))
                })
            {
                return Err(format!(
                    "new binding {name} conflicts with the surrounding scope"
                ));
            }
        }
        Ok(())
    }
}

fn find<'s>(
    src: &'s Source<'_>,
    owner: Option<Node<'s>>,
    scope: Scope,
    before: &Pattern<'_>,
    after: &Pattern<'_>,
) -> Result<Vec<Site<'s>>> {
    if scope == Scope::TopLevel && owner.is_some() {
        return Err("a top-level lesson cannot target a function".into());
    }
    let body = if let Some(n) = owner {
        field(n, "body")?
    } else {
        src.root()
    };
    let block = if src.language == Language::JavaScript {
        "statement_block"
    } else {
        "block"
    };
    let mut sites = Vec::new();
    let mut budget = 100_000usize;
    let mut bytes = 4_194_304usize;
    // Restrict the search before counting sites. A completed nested
    // example is no evidence that the module itself has been updated.
    let nested = (scope == Scope::Any)
        .then(|| nodes(body, block))
        .into_iter()
        .flatten()
        .filter(|n| *n != body);
    for parent in std::iter::once(body).chain(nested) {
        let siblings = children(parent);
        for (pattern, complete) in [(after, true), (before, false)] {
            for group in siblings.windows(pattern.items.len()) {
                let first = group[0];
                if first.kind_id() != pattern.items[0].kind_id()
                    || owner.is_some_and(|o| !local(first, o))
                {
                    continue;
                }
                budget = budget
                    .checked_sub(1)
                    .ok_or("too many statement candidates. Narrow the scope")?;
                if let Some(values) = pattern.captures(src, group, false) {
                    bytes = bytes
                        .checked_sub(values.values().map(String::len).sum())
                        .ok_or("block captures exceed 4 MiB")?;
                    sites.push(Site {
                        first,
                        last: *group.last().unwrap(),
                        values,
                        complete,
                    });
                    if sites.len() > 256 {
                        return Err("too many block matches. Narrow the scope".into());
                    }
                }
            }
        }
    }
    // An insertion often retains the original statement. Prefer the
    // enclosing postcondition for that same site, never an unrelated one.
    sites.sort_by_key(|s| s.first.start_byte());
    let mut keep = Vec::new();
    for (i, candidate) in sites.iter().enumerate() {
        if !candidate.complete && sites.iter().any(|s| s.complete && s.contains(candidate)) {
            continue;
        }
        keep.push(i);
    }
    Ok(sites
        .into_iter()
        .enumerate()
        .filter_map(|(i, s)| keep.contains(&i).then_some(s))
        .collect())
}

#[derive(Clone, Copy)]
pub(super) enum Selection<'a> {
    File,
    Function(&'a str),
    Where(&'a str, &'a str),
}

// Give the instructor concrete operands which would isolate a site. A
// candidate is advisory. Selecting it needs a separate explicit request.
fn choices(
    graph: &mut Evidence,
    name: &str,
    sites: &[Site<'_>],
    slots: &[String],
) -> Result<Vec<String>> {
    let mut suggestions = vec![];
    for site in sites {
        for key in slots {
            let value = &site.values[key];
            if sites.iter().filter(|s| s.values[key] == *value).count() != 1 {
                continue;
            }
            let request = format!("Adapt {name} where {key} is {value}.");
            graph.observe(
                "BlockChoice",
                &[
                    ("line", &(site.first.start_position().row + 1).to_string()),
                    ("instruction", &request),
                ],
            )?;
            suggestions.push(request);
            break;
        }
        if suggestions.len() == 8 {
            break;
        }
    }
    Ok(suggestions)
}

pub(super) fn apply(
    src: &Source<'_>,
    graph: &mut Evidence,
    name: &str,
    selection: Selection<'_>,
    count: usize,
    data: &str,
) -> Result<Vec<Edit>> {
    identifier(name)?;
    let mut lesson = parse_lesson(data)?;
    let (path, lang, kind) = language(&lesson.language)?;
    if lang != src.language {
        return Err("block example language does not match the source".into());
    }
    let old = snippet(&lesson.before, lang)?;
    let new = snippet(&lesson.after, lang)?;
    let a = Source::parse(path, &old)?;
    let mut guard_operands = Vec::new();
    let new = if lesson.guards.is_empty() {
        new
    } else {
        if lang != Language::Python || lesson.also.is_some() {
            return Err("use guards in a Python block with explicit slots".into());
        }
        for key in lesson.guards.keys() {
            if lesson.vary.contains(key)
                || lesson.carry.contains_key(key)
                || lesson.inputs.contains_key(key)
                || nodes(a.root(), "identifier").any(|n| a.get(n) == key)
            {
                return Err(format!(
                    "guard marker {key} must be new and distinct from slots"
                ));
            }
        }
        let (rendered, operands) = super::guards::fill(graph, &new, &lesson.guards)?;
        if operands
            .iter()
            .flatten()
            .any(|arg| lesson.carry.contains_key(arg))
        {
            return Err("a guard cannot use a carried subtree".into());
        }
        guard_operands = operands;
        rendered
    };
    let b = Source::parse(path, &new)?;
    let [before, after] = validate(&mut lesson, &a, &b)?;
    for reference in lesson.inputs.values_mut() {
        *reference = graph.identifier_from(reference)?;
    }
    let input = Pattern::new(&a, &lesson, before)?;
    let output = Pattern::new(&b, &lesson, after)?;
    if lang == Language::Python {
        for &(n, key) in input.markers.values().filter(|(n, _)| n.kind() == "block") {
            let (other, _) = output
                .markers
                .values()
                .find(|(_, k)| *k == key)
                .ok_or("missing output block")?;
            if a.indent(n)? != b.indent(*other)? {
                return Err("carried Python blocks must keep their indentation".into());
            }
        }
    }
    if input.captures(&b, &output.items, true).is_some()
        || output.captures(&a, &input.items, true).is_some()
    {
        return Err("the examples cannot distinguish before from after".into());
    }

    for negative in &lesson.exclude {
        let text = snippet(negative, lang)?;
        let sample = Source::parse(path, &text)?;
        if find(&sample, None, lesson.scope, &input, &output)?
            .iter()
            .any(|s| !s.complete)
        {
            return Err("block rule would change an excluded example".into());
        }
    }
    graph.observe(
        "BlockRule",
        &[
            ("name", name),
            (
                "scope",
                match lesson.scope {
                    Scope::Any => "any",
                    Scope::TopLevel => "top_level",
                },
            ),
            ("vary", &lesson.vary.join(",")),
            (
                "carry",
                &lesson.carry.keys().cloned().collect::<Vec<_>>().join(","),
            ),
            (
                "inferred",
                if lesson.also.is_some() {
                    "true"
                } else {
                    "false"
                },
            ),
            ("exclusions", &lesson.exclude.len().to_string()),
        ],
    )?;
    let owner = match selection {
        Selection::Function(function) => Some(graph.one(
            &format!("function {function}"),
            nodes(src.root(), kind).filter(|n| src.is(*n, "name", function)),
        )?),
        _ => None,
    };
    let mut sites = find(src, owner, lesson.scope, &input, &output)?;
    if let Selection::Where(key, value) = selection {
        identifier(value)?;
        if !lesson.vary.iter().any(|v| v == key) {
            return Err(format!("select a varying identifier, not {key}"));
        }
        sites.retain(|s| s.values[key] == value);
    }
    let result = graph.exact(
        &format!("statement sequence for {name}"),
        sites.iter().map(|site| site.first),
        count,
    );
    if let Err(reason) = result {
        if sites.len() > 1 && count == 1 && matches!(selection, Selection::File) {
            let choices = choices(graph, name, &sites, &lesson.vary)?;
            if !choices.is_empty() {
                return Err(format!("{reason}. Choose a binding such as {}", choices[0]));
            }
        }
        return Err(reason);
    }
    let operands = sites.iter().map(|site| &site.values).collect::<Vec<_>>();
    let serialized = serde_json::to_string(&operands).map_err(|e| e.to_string())?;
    // A change inside a carried suite can expose a missing ordering
    // constraint. A changed identifier, expression or dictionary cannot.
    let body = |key: &str| {
        matches!(
            lesson.carry.get(key).map(String::as_str),
            Some("block" | "statement_block")
        )
    };
    let outside = if graph.has("seeks") && lesson.carry.keys().any(|key| body(key)) {
        let stable = operands
            .iter()
            .map(|values| {
                values
                    .iter()
                    .filter(|(k, _)| !body(k))
                    .collect::<BTreeMap<_, _>>()
            })
            .collect::<Vec<_>>();
        Some(crate::sha(
            &serde_json::to_string(&stable).map_err(|e| e.to_string())?,
        ))
    } else {
        None
    };
    graph.operands(&crate::sha(&serialized), outside.as_deref())?;
    if let [site] = sites.as_slice() {
        // A reference to a lesson with multiple sites has no unique producer.
        // Export renamed operands and declarations, never a carried subtree.
        let mut exported = output.declarations(None);
        exported.extend(lesson.vary.iter().cloned());
        exported.extend(lesson.inputs.keys().cloned());
        for key in exported {
            if !lesson.carry.contains_key(&key) {
                let resolved = site.values.get(&key).unwrap_or(&key);
                if identifier(resolved).is_ok() {
                    graph.publish(name, &key, resolved)?;
                }
            }
        }
    }
    let mut edits = Vec::new();
    for site in sites {
        site.check(src, &input, &output)?;
        for args in &guard_operands {
            let resolved: BTreeSet<_> = args
                .iter()
                .map(|key| site.values.get(key).unwrap_or(key))
                .collect();
            if resolved.len() != args.len() {
                return Err("distinct guard inputs resolve to the same name".into());
            }
        }
        if !site.complete {
            let indent = src.indent(site.first)?;
            let end = site.last.end_byte();
            if !src.text[end..]
                .split('\n')
                .next()
                .unwrap_or("")
                .trim()
                .is_empty()
            {
                return Err("the block ends in a line containing other code or a comment".into());
            }
            edits.push(Edit {
                range: site.first.start_byte()..end,
                value: output.render(&site.values, indent),
            });
        }
    }
    Ok(edits)
}
