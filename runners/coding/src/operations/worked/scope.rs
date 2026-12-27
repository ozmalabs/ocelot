//! Repeated surface forms need not imply the same work. Use the receiver
//! of a continued method call and the enclosing function as evidence.
use super::Line;
use crate::source::{identifier, Result, Source};
use std::collections::BTreeSet;
use tree_sitter::Node;

pub(super) fn receiver(src: &Source<'_>, dot: Node<'_>) -> Option<String> {
    let previous = dot.prev_named_sibling()?;
    let target = if matches!(previous.kind(), "call_expression" | "call") {
        previous.child_by_field_name("function")?
    } else {
        previous
    };
    let name = src.get(target);
    if name.len() > 160 {
        return None;
    }
    if !name.contains('\n') {
        return Some(name.to_owned());
    }
    // Different indentation is harmless between the segments of an
    // ordinary dotted receiver. Do not normalize arbitrary expressions.
    let parts = name
        .split('.')
        .map(|part| identifier(part.trim()))
        .collect::<Result<Vec<_>>>()
        .ok()?;
    Some(parts.join("."))
}

fn bindings<'a>(row: &Line<'a>) -> Vec<&'a str> {
    row.tokens
        .iter()
        .filter(|atom| {
            let role = &atom.role;
            if (role.parent == "let_declaration" && atom.text == "mut")
                || (matches!(role.parent, "lexical_declaration" | "variable_declaration")
                    && matches!(atom.text, "let" | "const" | "var"))
            {
                return true;
            }
            role.kind == "identifier"
                && matches!(
                    (role.parent, role.field),
                    ("let_declaration", Some("pattern"))
                        | ("assignment", Some("left"))
                        | (
                            "variable_declarator"
                                | "function_definition"
                                | "function_declaration"
                                | "function_item"
                                | "class_definition"
                                | "class_declaration",
                            Some("name")
                        )
                )
        })
        .map(|atom| atom.text)
        .collect()
}

// Identical keys can belong to unrelated tables. Numeric arguments
// (timeouts, limits, etc.) are often chosen separately at each call.
pub(super) fn confirm(old: &Line<'_>, new: &Line<'_>) -> Option<&'static str> {
    if old.tokens.first()?.role.parent == "pair" {
        return Some("a mapping key can occur in different records");
    }
    if old.tokens.len() == new.tokens.len()
        && old.tokens.iter().zip(&new.tokens).all(|(a, b)| {
            a.text == b.text
                || (a.role == b.role
                    && matches!(
                        a.role.kind,
                        "integer" | "float" | "number" | "integer_literal" | "float_literal"
                    )
                    && matches!(a.role.parent, "arguments" | "argument_list" | "token_tree"))
        })
    {
        return Some("numeric arguments can differ by call");
    }
    None
}

fn function<'t>(src: &'t Source<'_>, line: &Line<'_>) -> Option<Node<'t>> {
    let start = line.offset;
    let node = src.root().descendant_for_byte_range(start, start + 1)?;
    std::iter::successors(Some(node), |n| n.parent()).find(|n| {
        matches!(
            n.kind(),
            "function_definition"
                | "function_item"
                | "function_declaration"
                | "method_definition"
                | "arrow_function"
                | "lambda"
                | "closure_expression"
                | "function_expression"
        )
    })
}

fn enclosing_name<'s>(src: &Source<'s>, line: &Line<'_>) -> Option<&'s str> {
    Some(src.get(function(src, line)?.child_by_field_name("name")?))
}

// A repeated assertion or diagnostic can describe a different operation
// in each function. Anonymous functions also have distinct syntax nodes.
pub(super) fn text_only(old: &Line<'_>, new: &Line<'_>) -> bool {
    old.tokens.len() == new.tokens.len()
        && old.tokens.iter().zip(&new.tokens).all(|(a, b)| {
            a.text == b.text
                || (a.role == b.role
                    && matches!(
                        a.role.kind,
                        "string" | "string_literal" | "raw_string_literal" | "char_literal"
                    ))
        })
}

pub(super) fn crosses_function(src: &Source<'_>, example: &Line<'_>, row: &Line<'_>) -> bool {
    function(src, example) != function(src, row)
}

fn words(text: &str) -> impl Iterator<Item = &str> {
    text.split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|s| s.len() >= 3)
}

fn literals<'a>(row: &Line<'a>) -> BTreeSet<&'a str> {
    row.tokens
        .iter()
        .filter(|a| {
            matches!(
                a.role.kind,
                "string" | "string_literal" | "raw_string_literal"
            )
        })
        .flat_map(|a| words(a.text))
        .collect()
}

pub(super) struct Scope<'a> {
    filter: Option<&'a str>,
    cues: Vec<&'a str>,
}

impl<'a> Scope<'a> {
    pub fn new(
        src: &Source<'a>,
        example: &Line<'_>,
        old: &Line<'_>,
        new: &Line<'_>,
        filter: Option<&'a str>,
    ) -> Result<Self> {
        if bindings(old) != bindings(new) {
            return Err(
                "the example changes a declaration. Resolve its uses before repeating it".into(),
            );
        }
        let name = enclosing_name(src, example).unwrap_or_default();
        if let Some(word) = filter {
            if !words(name).any(|part| part.eq_ignore_ascii_case(word)) {
                return Err(
                    "select a whole word from the example's enclosing function name".into(),
                );
            }
        }
        let mut introduced = literals(new);
        introduced.retain(|word| !words(old.code).any(|old| old.eq_ignore_ascii_case(word)));
        let cues = words(name)
            .filter(|part| introduced.iter().any(|w| w.eq_ignore_ascii_case(part)))
            .collect();
        Ok(Self { filter, cues })
    }

    pub fn includes(&self, src: &Source<'_>, row: &Line<'_>, counted: bool) -> Result<bool> {
        if self.filter.is_none() && (counted || self.cues.is_empty()) {
            return Ok(true);
        }
        let name = enclosing_name(src, row).unwrap_or_default();
        let contains = |word: &str| words(name).any(|part| part.eq_ignore_ascii_case(word));
        if let Some(word) = self.filter {
            return Ok(contains(word));
        }
        if let Some(word) = self.cues.iter().find(|word| !contains(word)) {
            return Err(format!("only some matching functions mention {word}. Add 'in functions matching {word}' to select them, or give an explicit match count for the file"));
        }
        Ok(true)
    }
}
