//! Local Python expression edits. Replacement data comes from the source
//! or the grammar, never from an exception message or an expected answer.
use super::{
    trace::{Site, Vocabulary},
    Change, Result,
};
use crate::source::{children, enclosing, nodes, Source};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn walk(root: Node<'_>, mut visit: impl FnMut(Node<'_>)) {
    let mut cursor = root.walk();
    loop {
        visit(cursor.node());
        if cursor.goto_first_child() {
            continue;
        }
        while !cursor.goto_next_sibling() {
            if !cursor.goto_parent() {
                return;
            }
        }
    }
}

fn layout<'a>(src: &Source<'a>, filter: Option<(usize, usize)>) -> Vec<(&'static str, &'a str)> {
    let mut structure = vec![];
    walk(src.root(), |node| {
        let kind = node.kind();
        let anchor = match kind {
            // The known mapping wrapper introduces two clauses scoped
            // to its comprehension. Still check every original clause.
            "for_in_clause" | "if_clause"
                if filter.is_some()
                    && node.parent().is_some_and(|p| {
                        p.kind() == "dictionary_comprehension"
                            && Some((p.start_byte(), p.end_byte())) == filter
                    }) =>
            {
                return
            }
            "function_definition" | "class_definition" => node.child_by_field_name("name"),
            "except_clause" => node.named_child(0).filter(|n| n.kind() != "block"),
            "assignment" | "augmented_assignment" | "for_statement" | "for_in_clause" => {
                node.child_by_field_name("left")
            }
            "comment"
            | "import_statement"
            | "import_from_statement"
            | "assert_statement"
            | "raise_statement"
            | "decorator"
            | "parameters" => Some(node),
            "block" => None,
            k if k.ends_with("_statement") || k.ends_with("_clause") => None,
            _ => return,
        };
        structure.push((kind, anchor.map_or("", |n| src.get(n))));
    });
    structure
}

pub(super) fn check_shape(
    before: &Source<'_>,
    after: &Source<'_>,
    edit: &Change,
    ctx: Option<&super::Context<'_>>,
) -> Result<()> {
    let records = ctx.and_then(|c| c.records.as_ref());
    if before.text.contains('\r') && before.text.replace("\r\n", "").contains(['\r', '\n']) {
        return Err("mixed line endings".into());
    }
    if edit.operation == "parameter_default" {
        return super::semantics::check_default(before, after, edit);
    }
    if let Some(super::Binding::MeasuredRows(proof)) = edit.binding.as_deref() {
        super::rows::validate(before, edit, proof)?;
    }
    if let Some(super::Binding::Summary(proof)) = edit.binding.as_deref() {
        return super::records::summary::validate(
            records.ok_or("missing record examples")?,
            before,
            after,
            edit,
            proof,
        );
    }
    if let Some(super::Binding::Linked(link)) = edit.binding.as_deref() {
        return super::records::validate(
            records.ok_or("missing examples")?,
            before,
            after,
            edit,
            link,
        );
    }
    if matches!(
        edit.binding.as_deref(),
        Some(super::Binding::Invariant { .. })
    ) {
        return super::invariants::validate(before, after, edit, ctx);
    }
    if let Some(super::Binding::Hook(proof)) = edit.binding.as_deref() {
        super::hook::validate(
            before,
            after,
            edit,
            ctx.ok_or("missing batch sources")?,
            proof,
        )?;
    }
    let filter = (edit.operation == "omit_missing_entries"
        && edit.replacement == super::mapping::filter(&before.text[edit.start..edit.end]))
    .then_some((edit.start, edit.start + edit.replacement.len()));
    if edit.replacement.contains(['\n', '\r', '\0'])
        || before.text[edit.start..edit.end].contains(['\n', '\r'])
        || layout(before, None) != layout(after, filter)
    {
        return Err("a repair must preserve statement structure, bindings and declarations".into());
    }
    if nodes(after.root(), "comparison_operator").any(|cmp| {
        if cmp.end_byte() <= edit.start
            || cmp.start_byte() >= edit.start + edit.replacement.len()
            || cmp.child_count() != 3
            || !cmp
                .child(1)
                .is_some_and(|op| matches!(after.get(op), "is" | "is not"))
        {
            return false;
        }
        let parts = children(cmp);
        parts.iter().any(|part| part.kind() == "none")
            && parts.iter().any(|part| {
                let part = crate::source::ungroup(*part);
                part.kind() == "call"
                    && part.child_by_field_name("function").is_some_and(|f| {
                        matches!(
                            after.get(f),
                            "isinstance"
                                | "issubclass"
                                | "hasattr"
                                | "callable"
                                | "all"
                                | "any"
                                | "bool"
                        ) && builtin(after, after.get(f))
                    })
            })
    }) {
        return Err("a Boolean builtin cannot return None".into());
    }
    for (src, end) in [
        (before, edit.end),
        (after, edit.start + edit.replacement.len()),
    ] {
        let mut node = src
            .root()
            .named_descendant_for_byte_range(edit.start, end)
            .ok_or("missing expression")?;
        loop {
            match node.kind() {
                "comment" | "string_content" | "string"
                    if node.start_byte() < edit.start || node.end_byte() > end =>
                {
                    return Err("partial text in a literal".into())
                }
                "expression_statement"
                    if node.named_child(0).is_some_and(|n| n.kind() == "string") =>
                {
                    return Err("standalone string".into())
                }
                "expression_statement"
                | "return_statement"
                | "if_statement"
                | "elif_clause"
                | "while_statement"
                | "for_statement"
                | "with_statement" => break,
                _ => {
                    node = node
                        .parent()
                        .ok_or("edit outside an executable statement")?
                }
            }
        }
    }
    Ok(())
}

fn operators(op: &str) -> &'static [&'static str] {
    match op {
        "<" => &["<=", ">", "=="],
        ">" => &[">=", "<", "=="],
        "<=" => &["<", ">=", "=="],
        ">=" => &[">", "<=", "=="],
        "==" => &["!=", "<=", ">=", "<", ">"],
        "!=" => &["==", ">", "<"],
        "is" => &["is not"],
        "is not" => &["is"],
        "in" => &["not in"],
        "not in" => &["in"],
        "and" => &["or"],
        "or" => &["and"],
        "+" => &["-", "*"],
        "-" => &["+", "*"],
        "*" => &["+", "//", "/", "**"],
        "/" => &["//", "*"],
        "//" => &["/", "%", "*"],
        "%" => &["//"],
        "+=" => &["-=", "*="],
        "-=" => &["+="],
        "*=" => &["+="],
        "<<" => &[">>"],
        ">>" => &["<<"],
        "&" => &["|"],
        "|" => &["&"],
        _ => &[],
    }
}

fn local(n: Node<'_>) -> bool {
    if n.kind() != "identifier" {
        return false;
    }
    let Some(p) = n.parent() else { return false };
    !matches!(p.kind(), "attribute" | "keyword_argument")
        || p.child_by_field_name("object") == Some(n)
        || p.child_by_field_name("value") == Some(n)
}

/// Only introduce a Boolean test inside a logical expression consumed
/// as a condition. In a return statement "a and b" can return a itself.
fn compound_condition(mut n: Node<'_>) -> bool {
    let mut compound = false;
    while let Some(parent) = n.parent() {
        match parent.kind() {
            "boolean_operator" => compound = true,
            "parenthesized_expression" => {}
            "if_statement" | "elif_clause" | "while_statement" => {
                return compound && parent.child_by_field_name("condition") == Some(n)
            }
            _ => return false,
        }
        n = parent;
    }
    false
}

/// Require an unshadowed builtin in this module. Accept calls and simple
/// argument reads (e.g. isinstance(value, str)). Conservatively decline
/// dynamic imports and unfamiliar binding forms.
pub(super) fn builtin(src: &Source<'_>, name: &str) -> bool {
    builtin_in(src, name, None)
}

/// A local in a disjoint function cannot shadow this use. Global and
/// nonlocal declarations and function names still need a module check.
pub(super) fn builtin_at(src: &Source<'_>, name: &str, site: Node<'_>) -> bool {
    builtin_in(src, name, Some(site))
}

fn builtin_in(src: &Source<'_>, name: &str, site: Option<Node<'_>>) -> bool {
    nodes(src.root(), "wildcard_import").next().is_none()
        && nodes(src.root(), "identifier")
            .filter(|&id| src.get(id) == name)
            .all(|id| {
                id.parent().is_some_and(|p| match p.kind() {
                    "call" => p.child_by_field_name("function") == Some(id),
                    "attribute" => p.child_by_field_name("attribute") == Some(id),
                    "argument_list" | "keyword_argument" => true,
                    // A tuple of types on the right of a module constant
                    // reads a builtin. Never accept a destructuring target.
                    "tuple"
                        if p.parent().is_some_and(|assign| {
                            assign.kind() == "assignment"
                                && assign.child_by_field_name("right") == Some(p)
                        }) =>
                    {
                        true
                    }
                    "global_statement" | "nonlocal_statement" => false,
                    _ => site.is_some_and(|use_at| {
                        enclosing(id, "function_definition").is_some_and(|owner| {
                            owner.child_by_field_name("name") != Some(id)
                                && (owner.end_byte() <= use_at.start_byte()
                                    || owner.start_byte() >= use_at.end_byte())
                        })
                    }),
                })
            })
}

pub(super) fn unary(call: Node<'_>) -> bool {
    call.child_by_field_name("arguments")
        .filter(|args| args.kind() == "argument_list")
        .is_some_and(|args| {
            matches!(children(args).as_slice(), [a] if !matches!(a.kind(),
            "list_splat" | "dictionary_splat" | "keyword_argument" | "comment"))
        })
}

fn qualified_name(
    src: &Source<'_>,
    function: Node<'_>,
    attr: Node<'_>,
    words: &Vocabulary,
) -> bool {
    let Some(value) = attr.child_by_field_name("object") else {
        return false;
    };
    if !matches!(value.kind(), "identifier" | "attribute")
        || !["inner", "nested", "qualified", "__qualname__"]
            .iter()
            .any(|word| words.mentions(word))
    {
        return false;
    }
    nodes(function, "attribute").any(|usage| {
        enclosing(usage, "function_definition") == Some(function)
            && src.is(usage, "object", src.get(value))
            && src.is(usage, "attribute", "__module__")
    })
}

#[derive(Default)]
struct Scope<'a> {
    names: BTreeMap<&'a str, usize>,
    properties: BTreeMap<&'a str, BTreeSet<&'a str>>,
    assigned: BTreeSet<&'a str>,
    optional: BTreeSet<&'a str>,
    fallbacks: BTreeSet<&'a str>,
    reads: BTreeMap<&'a str, usize>,
}

fn bindings<'a>(src: &Source<'a>, scope: Node<'_>) -> Scope<'a> {
    let mut result = Scope::default();
    walk(scope, |node| {
        if node.kind() == "identifier" {
            if enclosing(node, "function_definition") != Some(scope)
                || enclosing(node, "lambda")
                    .is_some_and(|lambda| scope.start_byte() < lambda.start_byte())
            {
                return;
            }
            let Some(parent) = node.parent() else { return };
            if parent.kind() == "attribute" && parent.child_by_field_name("attribute") == Some(node)
            {
                if let Some(owner) = parent
                    .child_by_field_name("object")
                    .filter(|n| n.kind() == "identifier")
                {
                    result
                        .properties
                        .entry(src.get(owner))
                        .or_default()
                        .insert(src.get(node));
                }
            }
            if matches!(
                parent.kind(),
                "parameters"
                    | "typed_parameter"
                    | "list_splat_pattern"
                    | "dictionary_splat_pattern"
            ) || matches!(parent.kind(), "assignment" | "for_statement")
                && parent.child_by_field_name("left") == Some(node)
                || matches!(
                    parent.kind(),
                    "default_parameter" | "typed_default_parameter"
                ) && parent.child_by_field_name("name") == Some(node)
            {
                result.names.entry(src.get(node)).or_insert(node.end_byte());
                if parent.kind() == "assignment" {
                    result.assigned.insert(src.get(node));
                } else if matches!(
                    parent.kind(),
                    "default_parameter" | "typed_default_parameter"
                ) {
                    result.optional.insert(src.get(node));
                }
            } else if local(node) && replaceable(node) {
                *result.reads.entry(src.get(node)).or_default() += 1;
                if result.optional.contains(src.get(node))
                    && (parent.kind() == "return_statement"
                        || enclosing(node, "except_clause")
                            .is_some_and(|c| c.start_byte() > scope.start_byte()))
                {
                    result.fallbacks.insert(src.get(node));
                }
            }
        }
    });
    result
}

/// Do not use an error result as the input to the success path. In
/// particular an exception in the new operand might accidentally select
/// another algorithm that happens to satisfy the example. Preserve the
/// receiver of a runtime capability check together with the guarded use.
fn operand_role(
    src: &Source<'_>,
    node: Node<'_>,
    parent: Node<'_>,
    scope: &Scope<'_>,
    name: &str,
) -> bool {
    if scope.fallbacks.contains(name) || scope.fallbacks.contains(src.get(node)) {
        return false;
    }
    if parent.kind() == "argument_list"
        && parent.named_child(0) == Some(node)
        && parent
            .parent()
            .and_then(|p| p.child_by_field_name("function"))
            .is_some_and(|f| {
                matches!(
                    src.get(f),
                    "hasattr" | "getattr" | "isinstance" | "issubclass"
                )
            })
    {
        return false;
    }
    if (parent.kind() == "attribute" && parent.child_by_field_name("object") == Some(node)
        || parent.kind() == "subscript" && parent.child_by_field_name("value") == Some(node))
        && scope.optional.contains(name) != scope.optional.contains(src.get(node))
    {
        return false;
    }
    true
}

pub(super) fn replaceable(n: Node<'_>) -> bool {
    let mut node = n;
    while let Some(parent) = node.parent() {
        match parent.kind() {
            "comment"
            | "parameters"
            | "assert_statement"
            | "raise_statement"
            | "delete_statement"
            | "string"
            | "decorator"
            | "import_statement"
            | "import_from_statement" => return false,
            "assignment" | "augmented_assignment" | "for_statement" | "for_in_clause"
                if parent.child_by_field_name("left") == Some(node) =>
            {
                return false
            }
            "block" | "module" => return true,
            _ => {}
        }
        node = parent;
    }
    false
}

/// A field assigned on the same instance is a possible operand even if
/// the current method never otherwise reads it. Do not import fields from
/// neighbouring or nested classes.
fn instance_fields<'a>(src: &Source<'a>, class: Node<'_>) -> BTreeSet<&'a str> {
    nodes(class, "assignment")
        .filter(|&a| enclosing(a, "class_definition") == Some(class))
        .filter_map(|a| a.child_by_field_name("left"))
        .filter(|&lhs| lhs.kind() == "attribute" && src.is(lhs, "object", "self"))
        .filter_map(|a| a.child_by_field_name("attribute"))
        .map(|name| src.get(name))
        .filter(|s| !s.starts_with("__"))
        .collect()
}

pub(super) fn enumerate(
    path: &str,
    src: &Source<'_>,
    sites: &[Site],
    words: &Vocabulary,
    out: &mut Vec<Change>,
) {
    let active = sites
        .iter()
        .map(|s| (s.line, s.priority))
        .collect::<BTreeMap<_, _>>();
    let mut scopes = BTreeMap::new();
    let mut builtins = BTreeMap::new();
    let mut fields = BTreeMap::new();
    let mut local_edits = Vec::new();
    walk(src.root(), |n| {
        let line = n.start_position().row + 1;
        let Some(&priority) = active.get(&line) else {
            return;
        };
        if n.end_position().row + 1 != line
            || n.end_byte() - n.start_byte() > 384
            || n.child_count() > 96
            || local_edits.len() >= 16384
            || !replaceable(n)
        {
            return;
        }
        let old = src.get(n);
        let parent = n.parent();
        let mut add = |operation, replacement: &str, rank| {
            if replacement == old || replacement.is_empty() || replacement.len() > 512 {
                return;
            }
            local_edits.push(Change {
                binding: super::guards::conflict(src, n, operation, replacement).map(Box::new),
                path: path.to_owned(),
                line,
                start: n.start_byte(),
                end: n.end_byte(),
                replacement: replacement.to_owned(),
                operation,
                priority: priority + rank + words.relevance(replacement),
            });
        };
        if !n.is_named()
            && parent.is_some_and(|p| {
                matches!(
                    p.kind(),
                    "binary_operator"
                        | "comparison_operator"
                        | "boolean_operator"
                        | "augmented_assignment"
                )
            })
        {
            for (index, op) in operators(old).iter().enumerate() {
                let operation = match (old, *op) {
                    ("+=" | "-=" | "*=", _) => "change_accumulation",
                    ("is" | "is not" | "in" | "not in", _)
                    | ("==", "!=")
                    | ("!=", "==")
                    | ("<", ">")
                    | (">", "<")
                    | ("<=", ">=")
                    | (">=", "<=") => "reverse_operator",
                    _ => "operator",
                };
                add(operation, op.trim(), 40 - 8 * index as i32);
            }
            return;
        }
        if matches!(n.kind(), "identifier" | "attribute" | "subscript" | "call")
            && (parent.is_some_and(|p| p.child_by_field_name("condition") == Some(n))
                || compound_condition(n))
        {
            add(
                if n.kind() == "call" {
                    "call_presence"
                } else if compound_condition(n) {
                    "compound_presence"
                } else {
                    "explicit_presence"
                },
                &format!("{old} is not None"),
                42,
            );
        }
        match n.kind() {
            "call" if words.omit_missing && super::mapping::producer(src, n) => {
                add("omit_missing_entries", &super::mapping::filter(old), 135);
            }
            "integer" => {
                if let Ok(v) = old.parse::<i32>() {
                    if v.abs_diff(0) <= 4096 {
                        add("integer_boundary", &(v + 1).to_string(), 23);
                        add("integer_boundary", &(v - 1).to_string(), 23);
                    }
                }
            }
            "true" => add("boolean_literal", "False", 38),
            "false" => add("boolean_literal", "True", 38),
            "not_operator" => {
                if let Some(arg) = n.child_by_field_name("argument") {
                    if matches!(
                        arg.kind(),
                        "identifier" | "attribute" | "subscript" | "call"
                    ) {
                        add(
                            if arg.kind() == "call" {
                                "call_absence"
                            } else {
                                "explicit_absence"
                            },
                            &format!("{} is None", src.get(arg)),
                            43,
                        );
                    }
                    add("remove_negation", src.get(arg), 44);
                }
            }
            "identifier" => {
                let Some(function) = enclosing(n, "function_definition") else {
                    return;
                };
                let scope = scopes
                    .entry(function.start_byte())
                    .or_insert_with(|| bindings(src, function));
                let Some(p) = parent else { return };
                if p.kind() == "call" && p.child_by_field_name("function") == Some(n) {
                    let other = match old {
                        "min" => "max",
                        "max" => "min",
                        "all" => "any",
                        "any" => "all",
                        "list" => "set",
                        "set" => "list",
                        "repr" if unary(p) => "str",
                        "str" if unary(p) => "repr",
                        _ => "",
                    };
                    if !other.is_empty()
                        && [old, other]
                            .into_iter()
                            .all(|name| *builtins.entry(name).or_insert_with(|| builtin(src, name)))
                    {
                        let rank = if matches!(old, "str" | "repr") {
                            if [
                                "precision",
                                "representation",
                                "conversion",
                                "repr",
                                "quotes",
                            ]
                            .iter()
                            .any(|s| words.mentions(s))
                            {
                                97
                            } else {
                                22
                            }
                        } else {
                            42
                        };
                        add("paired_builtin", other, rank);
                    }
                } else if local(n) && scope.names.get(old).is_some_and(|at| *at < n.start_byte()) {
                    // A local swap must not silently discard the only
                    // consumer of a value computed in this function.
                    let discarded =
                        scope.assigned.contains(old) && scope.reads.get(old) == Some(&1);
                    for (&name, &at) in scope.names.iter().take(64) {
                        if at < n.start_byte()
                            && !discarded
                            && !matches!(name, "self" | "cls" | "_")
                            && !matches!(old, "self" | "cls")
                            && operand_role(src, n, p, scope, name)
                        {
                            add("local_operand", name, 11 + 2 * words.relevance(name));
                        }
                    }
                } else if p.kind() == "attribute" && p.child_by_field_name("attribute") == Some(n) {
                    if old == "__name__" && qualified_name(src, function, p, words) {
                        add("qualified_name", "__qualname__", 112);
                    }
                    if src.is(p, "object", "self")
                        && !p
                            .parent()
                            .is_some_and(|g| g.child_by_field_name("function") == Some(p))
                    {
                        if let Some(class) = enclosing(function, "class_definition") {
                            let attrs = fields
                                .entry(class.start_byte())
                                .or_insert_with(|| instance_fields(src, class));
                            for &attr in attrs.iter().take(64) {
                                add("instance_field", attr, 26 + 2 * words.relevance(attr));
                            }
                        }
                    }
                    if let Some(attrs) = p
                        .child_by_field_name("object")
                        .and_then(|o| scope.properties.get(src.get(o)))
                    {
                        for &attr in attrs.iter().take(32) {
                            add("sibling_attribute", attr, 18 + 2 * words.relevance(attr));
                        }
                    }
                }
                if p.child_by_field_name("condition") == Some(n)
                    && matches!(p.kind(), "if_statement" | "elif_clause" | "while_statement")
                {
                    add("negate_condition", &format!("not {old}"), 36);
                }
                if p.kind() == "subscript" && p.child_by_field_name("subscript") == Some(n)
                    || p.kind() == "argument_list"
                        && p.parent()
                            .and_then(|c| c.child_by_field_name("function"))
                            .is_some_and(|f| src.get(f) == "range")
                {
                    add("index_boundary", &format!("{old} + 1"), 29);
                    add("index_boundary", &format!("{old} - 1"), 29);
                }
            }
            "boolean_operator" if src.is(n, "operator", "or") => {
                if let (Some(a), Some(b)) = (
                    n.child_by_field_name("left"),
                    n.child_by_field_name("right"),
                ) {
                    // Only repeat the read of a bare name. Calls and other
                    // expressions can have side effects on a second read.
                    if a.kind() == "identifier" {
                        let name = src.get(a);
                        let expr = format!("{name} if {name} is not None else {}", src.get(b));
                        if parent.is_some_and(|p| {
                            matches!(
                                p.kind(),
                                "return_statement" | "assignment" | "argument_list"
                            )
                        }) {
                            add("explicit_fallback", &expr, 46);
                        } else {
                            add("explicit_fallback", &format!("({expr})"), 46);
                        }
                    }
                }
            }
            "subscript" if words.observed("KeyError") => {
                if let (Some(o), Some(k)) = (
                    n.child_by_field_name("value"),
                    n.child_by_field_name("subscript"),
                ) {
                    if n.named_child_count() == 2
                        && matches!(o.kind(), "identifier" | "attribute")
                        && matches!(k.kind(), "identifier" | "string")
                    {
                        add(
                            "optional_lookup",
                            &format!("{}.get({})", src.get(o), src.get(k)),
                            48,
                        );
                    }
                }
            }
            "binary_operator" => {
                if let (Some(a), Some(op), Some(b)) = (
                    n.child_by_field_name("left"),
                    n.child_by_field_name("operator"),
                    n.child_by_field_name("right"),
                ) {
                    if matches!(src.get(op), "+" | "-") && src.get(b) == "1" {
                        add("remove_offset", src.get(a), 31);
                    }
                    if matches!(src.get(op), "-" | "/" | "//" | "%")
                        && matches!(a.kind(), "identifier" | "integer")
                        && matches!(b.kind(), "identifier" | "integer")
                    {
                        add(
                            "swap_operands",
                            &format!("{} {} {}", src.get(b), src.get(op), src.get(a)),
                            22,
                        );
                    }
                }
            }
            "argument_list" => {
                let args = children(n);
                if let [a, b] = args.as_slice() {
                    if args
                        .iter()
                        .all(|n| matches!(n.kind(), "identifier" | "integer" | "attribute"))
                    {
                        add(
                            "argument_order",
                            &format!("({}, {})", src.get(*b), src.get(*a)),
                            26,
                        );
                    }
                }
            }
            "call" | "attribute" | "subscript"
                if parent.is_some_and(|p| p.child_by_field_name("condition") == Some(n)) =>
            {
                add("negate_condition", &format!("not {old}"), 36);
            }
            _ => {}
        }
    });
    local_edits.sort_by_key(|e| std::cmp::Reverse(e.priority));
    local_edits.truncate(1024);
    out.extend(local_edits);
}

/// Check each expression in the context left by the others. Descending
/// offsets keep every bound span in its original byte coordinates.
pub(super) fn combined(
    source: &Source<'_>,
    change: &Change,
    parts: &[(super::NodeID, Change)],
) -> Result<Vec<crate::source::Edit>> {
    use crate::source::Edit;
    if !(2..=4).contains(&parts.len())
        || parts
            .windows(2)
            .any(|w| w[0].1.line >= w[1].1.line || w[0].1.end > w[1].1.start)
    {
        return Err("combine distinct lines in one file".into());
    }
    let mut text = source.text.to_owned();
    let mut result = Vec::new();
    for (_, part) in parts.iter().rev() {
        if part.path != change.path
            || part.binding.is_some()
            || text.get(part.start..part.end) != source.text.get(part.start..part.end)
        {
            return Err("incompatible repair components".into());
        }
        let make = || Edit {
            range: part.start..part.end,
            value: part.replacement.clone(),
        };
        let before = Source::snapshot(&change.path, &text)?;
        let next = before.rewrite(vec![make()])?;
        let after = Source::snapshot(&change.path, &next)?;
        check_shape(&before, &after, part, None)?;
        result.push(make());
        text = next;
    }
    Ok(result)
}
