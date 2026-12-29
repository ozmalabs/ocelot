//! Syntax locations are byte ranges in one particular revision of a file.
use std::ops::Range;
use tree_sitter::{Node, Parser, Tree};

// The requirements grammar requires a closing newline and can absorb the
// space before a trailing comment into an environment marker. Keep the
// original byte coordinates, including on lines after a UTF-8 comment.
fn requirements_tree(parser: &mut Parser, text: &str) -> Result<Tree> {
    use tree_sitter::{Point, Range};
    let terminated;
    let input = if text.ends_with('\n') {
        text
    } else {
        terminated = format!("{text}\n");
        &terminated
    };
    let mut ranges = vec![];
    let mut offset = 0;
    let mut start_byte = 0;
    let mut start_point = Point::new(0, 0);
    for (row, line) in input.split_terminator('\n').enumerate() {
        let comment = line
            .as_bytes()
            .windows(2)
            .position(|p| p[0].is_ascii_whitespace() && p[1] == b'#');
        let end = line[..comment.unwrap_or(line.len())]
            .trim_end_matches([' ', '\t'])
            .len();
        if end < line.len() {
            if start_byte < offset + end {
                ranges.push(Range {
                    start_byte,
                    start_point,
                    end_byte: offset + end,
                    end_point: Point::new(row, end),
                });
            }
            start_byte = offset + line.len();
            start_point = Point::new(row, line.len());
        }
        offset += line.len() + 1;
    }
    ranges.push(Range {
        start_byte,
        start_point,
        end_byte: input.len(),
        end_point: Point::new(input.lines().count(), 0),
    });
    parser
        .set_included_ranges(&ranges)
        .map_err(|e| e.to_string())?;
    parser
        .parse(input, None)
        .ok_or_else(|| "could not parse requirements".into())
}

pub(crate) type Result<T> = std::result::Result<T, String>;

pub(crate) struct Source<'s> {
    pub text: &'s str,
    pub language: Language,
    tree: Tree,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Language {
    Python,
    JavaScript,
    Html,
    Rust,
    Yaml,
    Requirements,
}

/// Walk without recursion, preserving sibling order. Limit every search to
/// the selected subtree, including searches whose root has a next sibling.
pub(crate) fn nodes<'a>(root: Node<'a>, kind: &'a str) -> impl Iterator<Item = Node<'a>> {
    let mut cursor = root.walk();
    let mut done = false;
    std::iter::from_fn(move || {
        while !done {
            let n = cursor.node();
            if !cursor.goto_first_child() {
                while !cursor.goto_next_sibling() {
                    if !cursor.goto_parent() {
                        done = true;
                        break;
                    }
                }
            }
            if n.kind() == kind {
                return Some(n);
            }
        }
        None
    })
}

pub(crate) fn children(node: Node<'_>) -> Vec<Node<'_>> {
    node.named_children(&mut node.walk()).collect()
}

// The Python grammar can recover an extra indent without an ERROR node.
// Statements in one suite must agree on indentation. Skip inline suites
// and separators on the same physical line. This is a local syntax check,
// not an attempt to interpret or execute the file.
fn check_suites(text: &str, root: Node<'_>) -> Result<()> {
    for suite in std::iter::once(root).chain(nodes(root, "block")) {
        let mut expected = (suite == root).then_some((0, 0));
        let mut end = None;
        for item in suite
            .named_children(&mut suite.walk())
            .filter(|n| !n.is_extra())
        {
            let point = item.start_position();
            let inline = end == Some(point.row);
            end = Some(item.end_position().row);
            if inline {
                continue;
            }
            let start = item.start_byte();
            let prefix = &text[start - point.column..start];
            let prefix = if point.row == 0 {
                prefix.trim_start_matches('\u{feff}')
            } else {
                prefix
            };
            if !prefix.bytes().all(|b| matches!(b, b' ' | b'\t' | 12)) {
                continue;
            }
            let spaces = prefix.rsplit('\x0c').next().unwrap_or("");
            let width = spaces
                .bytes()
                .fold(0, |n, b| if b == b'\t' { n + 8 - n % 8 } else { n + 1 });
            let indent = (width, spaces.len());
            if *expected.get_or_insert(indent) != indent {
                return Err(format!(
                    "inconsistent indentation on line {}",
                    point.row + 1
                ));
            }
        }
    }
    Ok(())
}

pub(crate) fn field<'a>(n: Node<'a>, key: &str) -> Result<Node<'a>> {
    n.child_by_field_name(key)
        .ok_or_else(|| format!("expected {} to have {key}", n.kind()))
}

pub(crate) fn enclosing<'a>(node: Node<'a>, kind: &str) -> Option<Node<'a>> {
    std::iter::successors(node.parent(), |n| n.parent()).find(|n| n.kind() == kind)
}

pub(crate) fn ungroup(mut node: Node<'_>) -> Node<'_> {
    while node.kind() == "parenthesized_expression" && node.named_child_count() == 1 {
        node = node.named_child(0).unwrap();
    }
    node
}

fn unconditional_exit(statement: Node<'_>) -> bool {
    let expr = if statement.kind() == "expression_statement" {
        statement.named_child(0).unwrap_or(statement)
    } else {
        statement
    };
    matches!(
        expr.kind(),
        "return_statement"
            | "raise_statement"
            | "throw_statement"
            | "continue_statement"
            | "break_statement"
            | "return_expression"
            | "continue_expression"
            | "break_expression"
    )
}

// A demonstration can be a fragment such as "return value". Only the
// real file can establish which function or loop would receive control.
fn has_destination(source: &Source<'_>, statement: Node<'_>, path: &str) -> bool {
    let kind = statement.kind();
    let label = statement
        .child_by_field_name("label")
        .map(|n| source.get(n));
    let iteration = |node: Node<'_>| {
        matches!(
            node.kind(),
            "for_statement" | "while_statement" | "for_in_statement" | "do_statement"
        )
    };
    let mut child = statement;
    while let Some(parent) = child.parent() {
        match parent.kind() {
            "function_definition"
            | "function_declaration"
            | "function_expression"
            | "arrow_function"
            | "generator_function"
            | "generator_function_declaration"
            | "method_definition" => return kind == "return_statement",
            "class_definition" | "class_static_block" => return false,
            _ if iteration(parent)
                && label.is_none()
                && kind != "return_statement"
                && parent.child_by_field_name("body") == Some(child) =>
            {
                return true;
            }
            "switch_statement" if label.is_none() && kind == "break_statement" => return true,
            "labeled_statement" if label.is_some_and(|name| source.is(parent, "label", name)) => {
                // A labelled break can exit any statement. A labelled
                // continue must refer to a loop, possibly with more labels.
                let mut target = child;
                while target.kind() == "labeled_statement" {
                    let Some(body) = target.child_by_field_name("body") else {
                        return false;
                    };
                    target = body;
                }
                return kind == "break_statement" || iteration(target);
            }
            _ => {}
        }
        child = parent;
    }
    // Node wraps a CommonJS module in a function.
    kind == "return_statement" && path.ends_with(".cjs")
}

impl Language {
    pub fn of(path: &str) -> Result<Self> {
        Ok(match path.rsplit_once('.').map(|(_, ext)| ext) {
            Some("py") => Self::Python,
            Some("js" | "mjs" | "cjs") => Self::JavaScript,
            Some("html") => Self::Html,
            Some("rs") => Self::Rust,
            Some("yml" | "yaml") => Self::Yaml,
            Some("txt") if path.rsplit('/').next() == Some("requirements.txt") => {
                Self::Requirements
            }
            _ => return Err(format!("unsupported source language in {path}")),
        })
    }
}

impl<'s> Source<'s> {
    pub fn snapshot(path: &str, text: &'s str) -> Result<Self> {
        let source = Self::parse(path, text)?;
        if matches!(source.language, Language::Python | Language::JavaScript) {
            for kind in ["return_statement", "break_statement", "continue_statement"] {
                if let Some(item) =
                    nodes(source.root(), kind).find(|n| !has_destination(&source, *n, path))
                {
                    return Err(format!(
                        "{path}: {} has no enclosing target on line {}",
                        kind.trim_end_matches("_statement"),
                        item.start_position().row + 1
                    ));
                }
            }
        }
        Ok(source)
    }

    pub fn parse(path: &str, text: &'s str) -> Result<Self> {
        let language = Language::of(path)?;
        let grammar = match language {
            Language::Python => tree_sitter_python::LANGUAGE,
            Language::JavaScript => tree_sitter_javascript::LANGUAGE,
            Language::Html => tree_sitter_html::LANGUAGE,
            Language::Rust => tree_sitter_rust::LANGUAGE,
            Language::Yaml => tree_sitter_yaml::LANGUAGE,
            Language::Requirements => tree_sitter_requirements::LANGUAGE,
        };
        let mut parser = Parser::new();
        parser
            .set_language(&grammar.into())
            .map_err(|e| e.to_string())?;
        let tree = if language == Language::Requirements {
            requirements_tree(&mut parser, text)?
        } else {
            parser
                .parse(text, None)
                .ok_or("source could not be parsed")?
        };
        if tree.root_node().has_error()
            || language == Language::Html
                && nodes(tree.root_node(), "erroneous_end_tag")
                    .next()
                    .is_some()
        {
            return Err(format!("syntax error in {path}"));
        }
        if language == Language::Python {
            check_suites(text, tree.root_node()).map_err(|message| format!("{path}: {message}"))?;
        }
        Ok(Self {
            text,
            tree,
            language,
        })
    }

    pub fn root(&self) -> Node<'_> {
        self.tree.root_node()
    }

    pub fn get(&self, node: Node<'_>) -> &'s str {
        &self.text[node.byte_range()]
    }

    pub fn is(&self, node: Node<'_>, key: &str, value: &str) -> bool {
        node.child_by_field_name(key)
            .is_some_and(|v| self.get(v) == value)
    }

    /// Rule out simple, syntactically unreachable edits. Passing this check
    /// says nothing about which paths are actually taken at runtime.
    pub fn check_reachable(&self, site: Node<'_>) -> Result<()> {
        let mut child = site;
        while let Some(parent) = child.parent() {
            let unreachable = match parent.kind() {
                // A declaration's body has its own execution context.
                // Keep standalone function previews independent of the
                // module's startup sequence, including import-time guards.
                "module" | "program" | "source_file"
                    if child != site
                        && matches!(
                            child.kind(),
                            "function_definition"
                                | "function_declaration"
                                | "function_item"
                                | "decorated_definition"
                                | "generator_function_declaration"
                        ) =>
                {
                    false
                }
                "statement_block" | "block" | "module" | "program" | "source_file" => parent
                    .named_children(&mut parent.walk())
                    .take_while(|n| n.start_byte() < child.start_byte())
                    .any(unconditional_exit),
                "if_statement" | "if_expression" | "while_statement" | "while_expression"
                | "ternary_expression" => {
                    let literal = parent.child_by_field_name("condition").map(ungroup);
                    let alternate = parent.child_by_field_name("alternative") == Some(child);
                    let consequent = parent.child_by_field_name("consequence") == Some(child)
                        || parent.child_by_field_name("body") == Some(child);
                    match literal.map(|n| n.kind()) {
                        Some("false") => consequent,
                        Some("true") => alternate,
                        Some("boolean_literal") => {
                            if self.get(literal.unwrap()) == "true" {
                                alternate
                            } else {
                                consequent
                            }
                        }
                        _ => false,
                    }
                }
                _ => false,
            };
            if unreachable {
                return Err(format!(
                    "unreachable target on line {}",
                    site.start_position().row + 1
                ));
            }
            child = parent;
        }
        Ok(())
    }

    pub fn indent(&self, node: Node<'_>) -> Result<&'s str> {
        let prefix = self.text[..node.start_byte()]
            .rsplit('\n')
            .next()
            .unwrap_or("");
        if !prefix.trim().is_empty() {
            return Err(format!("expected {} on its own line", node.kind()));
        }
        Ok(prefix)
    }

    pub fn line(&self, node: Node<'_>) -> Result<Range<usize>> {
        let start = node.start_byte() - self.indent(node)?.len();
        let tail = self.text[node.end_byte()..]
            .split_inclusive('\n')
            .next()
            .unwrap_or("");
        if !tail.trim().is_empty() {
            return Err("line contains other code or a comment".into());
        }
        Ok(start..node.end_byte() + tail.len())
    }

    pub fn rewrite(&self, mut edits: Vec<Edit>) -> Result<String> {
        edits.sort_by_key(|e| (e.range.start, e.range.end));
        let mut out = String::new();
        let mut offset = 0;
        for edit in edits {
            if !edit.range.is_empty() {
                if let Some(site) = self
                    .root()
                    .named_descendant_for_byte_range(edit.range.start, edit.range.end)
                {
                    self.check_reachable(site)?;
                }
            }
            out.push_str(
                self.text
                    .get(offset..edit.range.start)
                    .ok_or("overlapping edits")?,
            );
            if self.text.get(edit.range.clone()).is_none() {
                return Err("edit crosses a source boundary".into());
            }
            out.push_str(&edit.value);
            offset = edit.range.end;
        }
        out.push_str(&self.text[offset..]);
        Ok(out)
    }
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Edit {
    pub range: Range<usize>,
    pub value: String,
}
impl Edit {
    pub fn replace(node: Node<'_>, text: impl Into<String>) -> Self {
        Self {
            range: node.byte_range(),
            value: text.into(),
        }
    }
    pub fn insert(at: usize, text: impl Into<String>) -> Self {
        Self {
            range: at..at,
            value: text.into(),
        }
    }
}

pub(crate) fn identifier(name: &str) -> Result<&str> {
    if !name.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_') {
        return Err(format!("expected an identifier, got {name:?}"));
    }
    if name
        .chars()
        .all(|ch| ch.is_ascii_alphanumeric() || ch == '_')
    {
        Ok(name)
    } else {
        Err(format!("expected an identifier, got {name:?}"))
    }
}
