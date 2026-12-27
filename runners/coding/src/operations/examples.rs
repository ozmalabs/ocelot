//! Infer a scoped expression rewrite from a pair of examples. Only the
//! demonstrated identifier slots may vary. Operators, literals, field
//! names, repetitions and the syntax surrounding each operand are evidence.
use crate::{evidence::Evidence, source::*};
use std::collections::BTreeMap;
use tree_sitter::Node;

fn expression<'a>(s: &'a Source<'_>, example: &str) -> Result<Node<'a>> {
    let roots = children(s.root());
    let [root] = roots.as_slice() else {
        return Err("demonstrate one expression".into());
    };
    let stmt = if s.language == Language::Rust {
        let block = field(*root, "body")?;
        block
            .named_child(0)
            .filter(|_| block.named_child_count() == 1)
            .ok_or("expected one Rust expression")?
    } else {
        *root
    };
    if stmt.kind() != "expression_statement" || stmt.named_child_count() != 1 {
        return Err("expected a single expression, without statements".into());
    }
    let expr = stmt.named_child(0).ok_or("empty expression")?;
    if !matches!(
        expr.kind(),
        "comparison_operator"
            | "call"
            | "call_expression"
            | "binary_operator"
            | "boolean_operator"
            | "binary_expression"
            | "attribute"
            | "field_expression"
            | "member_expression"
            | "unary_operator"
            | "unary_expression"
            | "conditional_expression"
            | "subscript"
            | "index_expression"
    ) || s.get(expr) != example
        || ["comment", "line_comment", "block_comment"]
            .iter()
            .any(|kind| nodes(expr, kind).next().is_some())
    {
        return Err("use a call, comparison, operation or field access as the example".into());
    }
    Ok(expr)
}

pub(super) fn slot(n: Node<'_>) -> bool {
    n.kind() == "identifier"
        && !n.parent().is_some_and(|p| {
            ["attribute", "property", "field", "name"]
                .iter()
                .any(|key| p.child_by_field_name(key) == Some(n))
        })
}

pub(super) struct Pattern<'a> {
    source: &'a Source<'a>,
    root: Node<'a>,
    variables: &'a [&'a str],
}

impl<'a> Pattern<'a> {
    pub(super) fn parse(
        source: &'a Source<'a>,
        text: &str,
        variables: &'a [&'a str],
    ) -> Result<Self> {
        let root = expression(source, text)?;
        for name in variables {
            identifier(name)?;
            if !nodes(root, "identifier").any(|n| slot(n) && source.get(n) == *name) {
                return Err(format!("both examples must bind {name}"));
            }
        }
        Ok(Self {
            source,
            root,
            variables,
        })
    }

    pub(super) fn kind(&self) -> &'static str {
        self.root.kind()
    }

    pub(super) fn captures<'s>(
        &self,
        s: &Source<'s>,
        candidate: Node<'_>,
    ) -> Option<BTreeMap<&'a str, &'s str>> {
        let mut mapping = BTreeMap::new();
        let mut work = vec![(self.root, candidate)];
        while let Some((template, actual)) = work.pop() {
            if template.kind_id() != actual.kind_id()
                || template.child_count() != actual.child_count()
            {
                return None;
            }
            // Escapes can have children while the surrounding literal text
            // is absent from the leaves. It is still part of the example.
            if template.child_count() == 0 || template.kind() == "string_content" {
                let token = self.source.get(template);
                let found = s.get(actual);
                if slot(template) && self.variables.contains(&token) {
                    if mapping
                        .insert(token, found)
                        .is_some_and(|previous| previous != found)
                    {
                        return None;
                    }
                } else if token != found {
                    return None;
                }
            } else {
                let mut left = template.walk();
                let mut right = actual.walk();
                work.extend(
                    template
                        .children(&mut left)
                        .zip(actual.children(&mut right)),
                );
            }
        }
        Some(mapping)
    }

    pub(super) fn instantiate(&self, mapping: &BTreeMap<&str, &str>) -> Result<String> {
        let mut text = String::new();
        let mut pos = self.root.start_byte();
        for n in nodes(self.root, "identifier").filter(|n| slot(*n)) {
            let key = self.source.get(n);
            if self.variables.contains(&key) {
                text.push_str(&self.source.text[pos..n.start_byte()]);
                text.push_str(mapping.get(key).ok_or("unbound example slot")?);
                pos = n.end_byte();
            }
        }
        text.push_str(&self.source.text[pos..self.root.end_byte()]);
        Ok(text)
    }
}

pub(super) fn owns_scope(n: Node<'_>) -> bool {
    matches!(
        n.kind(),
        "function_definition"
            | "function_declaration"
            | "function_item"
            | "function_expression"
            | "arrow_function"
            | "lambda"
            | "method_definition"
            | "class_definition"
            | "closure_expression"
    )
}

pub(super) fn enclosing(n: Node<'_>) -> Option<Node<'_>> {
    std::iter::successors(n.parent(), |p| p.parent()).find(|v| owns_scope(*v))
}

pub(super) fn local(n: Node<'_>, owner: Node<'_>) -> bool {
    enclosing(n) == Some(owner)
}

pub(super) fn apply(
    s: &Source<'_>,
    g: &mut Evidence,
    name: &str,
    scope: &str,
    count: usize,
) -> Result<Vec<Edit>> {
    identifier(name)?;
    identifier(scope)?;
    let example = g.example(name)?;
    let tokens = crate::words(&example)?;
    let refs = tokens.iter().map(String::as_str).collect::<Vec<_>>();
    if let ["teach", _, "block", data] = refs.as_slice() {
        return super::blocks::apply(
            s,
            g,
            name,
            super::blocks::Selection::Function(scope),
            count,
            data,
        );
    }
    let ["teach", _, "from", before, "to", after, "varying", variables @ ..] = refs.as_slice()
    else {
        return Err(
            "teach using a before expression, after expression and varying identifiers".into(),
        );
    };
    let variables = super::conjunction(variables)?;
    let (file, kind, head, tail) = match s.language {
        Language::Python => ("example.py", "function_definition", "", ""),
        Language::JavaScript => ("example.js", "function_declaration", "", ""),
        Language::Rust => ("example.rs", "function_item", "fn example() { ", "; }"),
        Language::Yaml | Language::Requirements | Language::Html => {
            return Err("examples require Python, JavaScript or Rust".into())
        }
    };
    let old = format!("{head}{before}{tail}");
    let new = format!("{head}{after}{tail}");
    let a = Source::parse(file, &old)?;
    let b = Source::parse(file, &new)?;
    let input = Pattern::parse(&a, before, &variables)?;
    let output = Pattern::parse(&b, after, &variables)?;
    if input.captures(&b, output.root).is_some() || output.captures(&a, input.root).is_some() {
        return Err("the examples cannot distinguish before from after".into());
    }
    let owner = g.one(
        &format!("function {scope}"),
        nodes(s.root(), kind).filter(|n| s.is(*n, "name", scope)),
    )?;
    let body = field(owner, "body")?;
    let old = nodes(body, input.root.kind())
        .filter(|n| local(*n, owner) && input.captures(s, *n).is_some());
    let new = nodes(body, output.root.kind())
        .filter(|n| local(*n, owner) && output.captures(s, *n).is_some());
    let anchors = g.exact(
        &format!("expression for {name} in {scope}"),
        old.chain(new),
        count,
    )?;
    let mut edits = vec![];
    for n in anchors {
        s.check_reachable(n)?;
        if let Some(bindings) = input.captures(s, n) {
            edits.push(Edit::replace(n, output.instantiate(&bindings)?));
        }
    }
    Ok(edits)
}
