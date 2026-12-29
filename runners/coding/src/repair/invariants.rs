//! A small set of whole, re-derivable changes to related uses in one
//! statement list. Every edit is generated from a typed role in this AST.
//! Diagnostics enable a rule. They cannot supply source text or operands.
//! A requested affix must be independently read again from the ticket.
mod exceptions;
mod flow;
mod keys;
mod snapshot;

use super::{
    edits,
    semantics::imported,
    trace::{Site, Vocabulary},
    Binding, Change, Context, Result,
};
use crate::source::{children, enclosing, nodes, Edit, Source};
use tree_sitter::Node;

/// File and declaration used to reconstruct a consumer's edit. The
/// dependency remains read-only, even when called by several modules.
#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct Dependency {
    pub kind: &'static str,
    pub path: String,
    pub sha256: String,
    pub symbol: String,
    pub line: usize,
    pub supports: Vec<(&'static str, usize)>,
}

struct Rewrite {
    supports: Vec<(&'static str, usize)>,
    rule: &'static str,
    value: String,
    line: usize,
    edits: Vec<Edit>,
}

fn offer(
    src: &Source<'_>,
    anchor: Node<'_>,
    rule: Rewrite,
    path: &str,
    priority: i32,
) -> Option<Change> {
    scoped_offer(src, anchor, rule, path, priority, None)
}

fn scoped_offer(
    src: &Source<'_>,
    anchor: Node<'_>,
    mut rule: Rewrite,
    path: &str,
    priority: i32,
    ctx: Option<&Context<'_>>,
) -> Option<Change> {
    let owner = enclosing(anchor, "function_definition")?;
    if src.check_reachable(anchor).is_err() || rule.edits.is_empty() || rule.edits.len() > 9 {
        return None;
    }
    rule.edits.sort_by_key(|e| e.range.start);
    // Related methods contribute exact expression replacements. Keep
    // unchanged declarations and comments out of the imported snippet.
    let mut related_methods = Vec::new();
    if matches!(
        rule.rule,
        "read_nullable_entry" | "include_operation_options"
    ) {
        let class = owner.parent()?.parent()?;
        if class.kind() != "class_definition" {
            return None;
        }
        let (local, related): (Vec<_>, Vec<_>) = rule
            .edits
            .into_iter()
            .partition(|e| owner.start_byte() <= e.range.start && e.range.end <= owner.end_byte());
        if local.len() != 1 || related.is_empty() {
            return None;
        }
        let kind = if rule.rule == "read_nullable_entry" {
            "comparison_operator"
        } else {
            "tuple"
        };
        for e in local.iter().chain(&related) {
            let target = src
                .root()
                .named_descendant_for_byte_range(e.range.start, e.range.end)?;
            if target.byte_range() != e.range
                || target.kind() != kind
                || enclosing(target, "function_definition")?.parent() != owner.parent()
                || e.value.contains(['\n', '\r'])
                || e.value.len() > 512
                || src.check_reachable(target).is_err()
            {
                return None;
            }
        }
        rule.edits = local;
        related_methods = related;
    }
    let import_edit = match rule.rule {
        "bound_parallel_items" => ctx
            .and_then(|ctx| flow::parallel::unused_import(src, anchor, path, ctx))
            .map(|range| Edit {
                range,
                value: String::new(),
            }),
        "check_collection_interface" if rule.edits.len() == 2 => {
            let addition = rule.edits.remove(0);
            if !addition.range.is_empty() || addition.range.start >= owner.start_byte() {
                return None;
            }
            Some(addition)
        }
        _ => None,
    };
    let start = rule.edits.first()?.range.start;
    let end = rule.edits.last()?.range.end;
    if start < owner.start_byte() || end > owner.end_byte() || end - start > 4096 {
        return None;
    }
    let mut sites: Vec<_> = related_methods.iter().map(|e| e.range.start).collect();
    if let Some(import) = &import_edit {
        sites.push(import.range.start);
        rule.supports.push((
            if import.value.is_empty() {
                "exclusive import"
            } else {
                "extend existing import"
            },
            src.text[..import.range.start].matches('\n').count() + 1,
        ));
    }
    let mut replacement = String::new();
    let mut last = start;
    for e in rule.edits {
        replacement.push_str(src.text.get(last..e.range.start)?);
        replacement.push_str(&e.value);
        last = e.range.end;
        sites.push(e.range.start);
    }
    if replacement == src.text[start..end] || replacement.len() > 4608 {
        return None;
    }
    Some(Change {
        path: path.to_owned(),
        line: rule.line,
        start,
        end,
        replacement,
        operation: rule.rule,
        priority,
        binding: Some(Box::new(Binding::Invariant {
            dependencies: vec![],
            import_edit,
            related_methods,
            anchor: anchor.start_byte(),
            anchor_end: anchor.end_byte(),
            syntax: anchor.kind(),
            supports: rule.supports,
            value: rule.value,
            sites,
        })),
    })
}

fn newline(src: &Source<'_>) -> &'static str {
    if src.text.contains("\r\n") {
        "\r\n"
    } else {
        "\n"
    }
}

fn fresh(src: &Source<'_>, anchor: Node<'_>, name: &str) -> Option<()> {
    let owner = enclosing(anchor, "function_definition")?;
    (!nodes(owner, "identifier").any(|n| src.get(n) == name)
        && nodes(owner, "global_statement").next().is_none()
        && nodes(owner, "nonlocal_statement").next().is_none())
    .then_some(())
}

fn one_arg(call: Node<'_>) -> Option<Node<'_>> {
    let args = children(call.child_by_field_name("arguments")?);
    match args.as_slice() {
        [arg] => Some(*arg),
        _ => None,
    }
}

fn plain_assignment(stmt: Node<'_>) -> Option<(Node<'_>, Node<'_>)> {
    let assignment = stmt.named_child(0)?;
    if stmt.kind() != "expression_statement" || assignment.kind() != "assignment" {
        return None;
    }
    let name = assignment.child_by_field_name("left")?;
    (name.kind() == "identifier").then_some((name, assignment.child_by_field_name("right")?))
}

/// A Counter has consumed the source. Its total preserves repetitions and
/// remains available even for an exhausted iterator. A mapping argument
/// can use Counter's mapping semantics, so only try this on an unsized fault.
fn counted(src: &Source<'_>, call: Node<'_>) -> Option<Rewrite> {
    if !src.is(call, "function", "len") || !edits::builtin_at(src, "len", call) {
        return None;
    }
    let input = one_arg(call)?;
    if input.kind() != "identifier" {
        return None;
    }
    let statement = enclosing(call, "return_statement")?;
    let before = statement.prev_named_sibling()?;
    let (counts, constructor) = plain_assignment(before)?;
    if constructor.kind() != "call"
        || src.get(one_arg(constructor)?) != src.get(input)
        || src.get(counts) == src.get(input)
        || !imported(
            src,
            constructor.child_by_field_name("function")?,
            "collections",
            "Counter",
        )
        || !edits::builtin_at(src, "sum", call)
        || src.line(before).is_err()
    {
        return None;
    }
    let mut targets = vec![];
    for id in nodes(statement, "identifier").filter(|&n| src.get(n) == src.get(input)) {
        let consumer = id.parent()?.parent()?;
        if consumer.kind() != "call"
            || !src.is(consumer, "function", "len")
            || one_arg(consumer)? != id
            || enclosing(consumer, "lambda").is_some()
            || enclosing(consumer, "function_definition") != enclosing(call, "function_definition")
        {
            return None;
        }
        targets.push(consumer);
    }
    if targets.first() != Some(&call)
        || nodes(statement, "named_expression").next().is_some()
        || nodes(statement, "for_in_clause").next().is_some()
    {
        return None;
    }
    let mut edits = vec![];
    let total = format!("sum({}.values())", src.get(counts));
    if targets.len() == 1 {
        edits.push(Edit::replace(call, total));
    } else {
        fresh(src, call, "length")?;
        let prefix = format!(
            "{}{}length = {total}",
            newline(src),
            src.indent(before).ok()?
        );
        edits.push(Edit::insert(before.end_byte(), prefix));
        edits.extend(targets.into_iter().map(|n| Edit::replace(n, "length")));
    }
    Some(Rewrite {
        supports: vec![],
        rule: "count_consumed_input",
        value: src.get(counts).into(),
        line: call.start_position().row + 1,
        edits,
    })
}

fn signed<'a>(src: &Source<'_>, condition: Node<'a>) -> Option<(Node<'a>, Node<'a>, Node<'a>)> {
    if condition.kind() != "comparison_operator" || condition.child_count() != 3 {
        return None;
    }
    let value = condition.child(0)?;
    let op = condition.child(1)?;
    let zero = condition.child(2)?;
    (value.kind() == "identifier" && src.get(zero) == "0").then_some((value, op, zero))
}

/// Both tests must compare the same local against literal zero in opposite
/// directions. Use one zero of the tested duration's type on both branches.
fn duration(src: &Source<'_>, branch: Node<'_>) -> Option<Rewrite> {
    let (value, op, zero) = signed(src, branch.child_by_field_name("condition")?)?;
    let alternate = branch.child_by_field_name("alternative")?;
    let (other, reverse, next) = signed(src, alternate.child_by_field_name("condition")?)?;
    if alternate.kind() != "elif_clause"
        || src.get(other) != src.get(value)
        || !matches!((src.get(op), src.get(reverse)), ("<", ">") | (">", "<"))
        || !edits::builtin_at(src, "type", branch)
    {
        return None;
    }
    fresh(src, branch, "zero")?;
    let name = src.get(value);
    let statement = format!(
        "zero = type({name})(0){}{}",
        newline(src),
        src.indent(branch).ok()?
    );
    Some(Rewrite {
        supports: vec![],
        rule: "typed_zero",
        value: name.into(),
        line: value.start_position().row + 1,
        edits: vec![
            Edit::insert(branch.start_byte(), statement),
            Edit::replace(zero, "zero"),
            Edit::replace(next, "zero"),
        ],
    })
}

/// Establish that a helper sums unit weights. Its name alone says nothing
/// about whether a negative result is possible.
fn unit_count(src: &Source<'_>, call: Node<'_>) -> Option<()> {
    let name = call.child_by_field_name("function")?;
    if name.kind() != "identifier" {
        return None;
    }
    if src.get(name) == "len" {
        return edits::builtin_at(src, "len", call).then_some(());
    }
    let mut defs = nodes(src.root(), "identifier")
        .filter(|&n| src.get(n) == src.get(name) && crate::operations::binds_name(n));
    let owner = defs.next()?.parent()?;
    if defs.next().is_some()
        || owner.kind() != "function_definition"
        || owner.parent() != Some(src.root())
    {
        return None;
    }
    let returns = nodes(owner, "return_statement").collect::<Vec<_>>();
    let [statement] = returns.as_slice() else {
        return None;
    };
    let sum = statement.named_child(0)?;
    if sum.kind() != "call"
        || !src.is(sum, "function", "sum")
        || !edits::builtin_at(src, "sum", sum)
    {
        return None;
    }
    let args = sum.child_by_field_name("arguments")?;
    if args.kind() == "generator_expression" {
        return src.is(args, "body", "1").then_some(());
    }
    let filtered = one_arg(sum)?;
    if !imported(
        src,
        filtered.child_by_field_name("function")?,
        "itertools",
        "compress",
    ) {
        return None;
    }
    let items = children(filtered.child_by_field_name("arguments")?);
    let [weights, _] = items.as_slice() else {
        return None;
    };
    (imported(
        src,
        weights.child_by_field_name("function")?,
        "itertools",
        "repeat",
    ) && src.get(one_arg(*weights)?) == "1")
        .then_some(())
}

/// When a bounded iterator is used to answer "are there exactly n?",
/// a negative count is impossible. Reject it before consuming any input.
fn count_limit(src: &Source<'_>, cmp: Node<'_>) -> Option<Rewrite> {
    if cmp.child_count() != 3
        || src.get(cmp.child(1)?) != "=="
        || cmp.parent()?.kind() != "return_statement"
    {
        return None;
    }
    let left = cmp.child(0)?;
    let n = cmp.child(2)?;
    if left.kind() != "call" || n.kind() != "identifier" {
        return None;
    }
    let mut sliced = one_arg(left)?;
    if src.is(sliced, "function", "list") || src.is(sliced, "function", "tuple") {
        if !edits::builtin_at(
            src,
            src.get(sliced.child_by_field_name("function")?),
            sliced,
        ) {
            return None;
        }
        sliced = one_arg(sliced)?;
    }
    if sliced.kind() != "call"
        || !imported(
            src,
            sliced.child_by_field_name("function")?,
            "itertools",
            "islice",
        )
    {
        return None;
    }
    unit_count(src, left)?;
    let args = children(sliced.child_by_field_name("arguments")?);
    let [_, stop] = args.as_slice() else {
        return None;
    };
    let name = src.get(n);
    if stop.kind() != "binary_operator"
        || !src.is(*stop, "operator", "+")
        || !src.is(*stop, "left", name)
        || !src.is(*stop, "right", "1")
        || nodes(cmp, "named_expression").next().is_some()
    {
        return None;
    }
    Some(Rewrite {
        supports: vec![],
        rule: "nonnegative_count",
        value: name.into(),
        line: sliced.start_position().row + 1,
        edits: vec![Edit::replace(
            cmp,
            format!("{name} >= 0 and {}", src.get(cmp)),
        )],
    })
}

fn method<'a>(src: &Source<'_>, call: Node<'a>, name: &str) -> Option<Node<'a>> {
    let f = call.child_by_field_name("function")?;
    let receiver = f.child_by_field_name("object")?;
    (f.kind() == "attribute" && src.is(f, "attribute", name) && receiver.kind() == "identifier")
        .then_some(receiver)
}

/// Subtract the outgoing value before adding the incoming one. Both changes
/// must be adjacent in one loop over a local, initially empty deque. Move
/// only a single augmented assignment. Do not move comments or side effects.
fn window(src: &Source<'_>, add: Node<'_>) -> Option<Rewrite> {
    let statement = add.parent()?;
    let loop_body = statement.parent()?;
    let cycle = loop_body.parent()?;
    let total = add.child_by_field_name("left")?;
    let incoming = add.child_by_field_name("right")?;
    if !src.is(add, "operator", "+=")
        || total.kind() != "identifier"
        || incoming.kind() != "identifier"
        || cycle.kind() != "for_statement"
        || !src.is(cycle, "left", src.get(incoming))
        || cycle.child_by_field_name("body") != Some(loop_body)
    {
        return None;
    }
    let prior = statement.prev_named_sibling()?;
    let push = prior.named_child(0)?;
    let receiver = method(src, push, "append")?;
    let queue = src.get(receiver);
    if prior.kind() != "expression_statement"
        || src.get(one_arg(push)?) != src.get(incoming)
        || prior.prev_named_sibling().is_some()
    {
        return None;
    }
    let init = cycle.prev_named_sibling()?;
    let (sum_name, sum_zero) = plain_assignment(init)?;
    let (fresh_queue, ctor) = plain_assignment(init.prev_named_sibling()?)?;
    if src.get(sum_name) != src.get(total)
        || src.get(sum_zero) != "0"
        || src.get(fresh_queue) != queue
        || ctor.kind() != "call"
        || !src.is(ctor, "arguments", "()")
        || !imported(
            src,
            ctor.child_by_field_name("function")?,
            "collections",
            "deque",
        )
    {
        return None;
    }
    let guard = statement.next_named_sibling()?;
    let test = guard.child_by_field_name("condition")?;
    let size = test.child(0)?;
    if guard.kind() != "if_statement"
        || guard.child_by_field_name("alternative").is_some()
        || test.kind() != "comparison_operator"
        || test.child_count() != 3
        || src.get(test.child(1)?) != ">"
        || test.child(2)?.kind() != "identifier"
        || !src.is(size, "function", "len")
        || !edits::builtin_at(src, "len", guard)
        || src.get(one_arg(size)?) != queue
    {
        return None;
    }
    let inner = children(guard.child_by_field_name("consequence")?);
    let [only] = inner.as_slice() else {
        return None;
    };
    let sub = only.named_child(0)?;
    let removal = sub.child_by_field_name("right")?;
    if sub.kind() != "augmented_assignment"
        || !src.is(sub, "operator", "-=")
        || !src.is(sub, "left", src.get(total))
        || src.get(method(src, removal, "popleft")?) != queue
        || !src.is(removal, "arguments", "()")
        || src.line(guard).is_err()
    {
        return None;
    }
    let line = src.line(statement).ok()?;
    let target = src.line(guard).ok()?;
    if line.end != target.start || src.get(statement).contains(['\r', '\n']) {
        return None;
    }
    let end = target.end;
    let moved = format!("{}{}", &src.text[target], &src.text[line.clone()]);
    Some(Rewrite {
        supports: vec![],
        rule: "remove_before_accumulating",
        line: add.start_position().row + 1,
        value: src.get(total).into(),
        edits: vec![Edit {
            range: line.start..end,
            value: moved,
        }],
    })
}

fn derive(src: &Source<'_>, n: Node<'_>) -> Option<Rewrite> {
    match n.kind() {
        "assignment" => keys::derive(src, n).or_else(|| Some(snapshot::pattern(src, n)?.rule)),
        "attribute" | "keyword_argument" => keys::derive(src, n),
        "call" => counted(src, n),
        "if_statement" => duration(src, n),
        "comparison_operator" => count_limit(src, n),
        "augmented_assignment" => window(src, n),
        _ => None,
    }
}

pub(super) fn enumerate(
    path: &str,
    src: &Source<'_>,
    sites: &[Site],
    words: &Vocabulary,
    reading: &super::Reading,
    ctx: &Context<'_>,
    out: &mut Vec<Change>,
) {
    flow::enumerate(path, src, sites, words, reading, ctx, out);
    flow::iteration::enumerate(ctx, path, src, sites, reading, out);
    exceptions::enumerate(ctx, path, src, sites, reading, out);
    snapshot::enumerate(path, src, sites, words, reading, out);
    keys::enumerate(path, src, sites, reading, out);
    let numeric = [
        "overflow",
        "stability",
        "precision",
        "cancellation",
        "accuracy",
        "numeric",
        "numerical",
    ]
    .iter()
    .any(|s| words.mentions(s));
    let mut groups = std::collections::BTreeMap::<_, std::collections::BTreeMap<_, _>>::new();
    for site in sites {
        let fault = site.faults;
        let syntax = if fault.no_length {
            "call"
        } else if fault.duration {
            "if_statement"
        } else if fault.slice_limit && words.mentions("negative") {
            "comparison_operator"
        } else if fault.assertion && numeric {
            "augmented_assignment"
        } else {
            continue;
        };
        groups.entry(syntax).or_default().insert(site.line, site);
    }
    for (syntax, active) in groups {
        for n in nodes(src.root(), syntax)
            .filter(|n| {
                active
                    .range(n.start_position().row + 1..=n.end_position().row + 1)
                    .next()
                    .is_some()
            })
            .take(256)
        {
            if out.len() >= 16384 {
                break;
            }
            let Some(rule) = derive(src, n) else {
                continue;
            };
            if let Some(site) = active.get(&rule.line) {
                if let Some(change) = offer(src, n, rule, path, site.priority + 125) {
                    out.push(change);
                }
            }
        }
    }
}

/// Companion expressions and import changes are separate from the
/// primary expression. Validation re-derives the entire set together.
pub(super) fn edits(edit: &Change) -> Vec<Edit> {
    let mut parts = vec![Edit {
        range: edit.start..edit.end,
        value: edit.replacement.clone(),
    }];
    if let Some(Binding::Invariant {
        import_edit,
        related_methods,
        ..
    }) = edit.binding.as_deref()
    {
        parts.extend_from_slice(related_methods);
        parts.extend_from_slice(import_edit.as_slice());
    }
    parts
}

/// A grouped repair can introduce one local name or move an update. Rebuild
/// the complete edit from its original syntax instead of relaxing the shape
/// check on arbitrary instructions, snippets or user-provided diffs.
pub(super) fn validate(
    before: &Source<'_>,
    after: &Source<'_>,
    edit: &Change,
    ctx: Option<&Context<'_>>,
) -> Result<()> {
    let ticket = ctx.map_or("", |c| c.ticket);
    let Some(Binding::Invariant {
        dependencies,
        syntax,
        anchor,
        anchor_end,
        supports,
        ..
    }) = edit.binding.as_deref()
    else {
        return Err("missing invariant".into());
    };
    let expected = nodes(before.root(), syntax)
        .find(|n| n.start_byte() == *anchor && n.end_byte() == *anchor_end)
        .and_then(|n| {
            if matches!(
                edit.operation,
                "raise_named_exception" | "reuse_rejection_decorator"
            ) {
                return exceptions::derive(ctx?, &edit.path, before, n, edit.priority);
            }
            if !dependencies.is_empty() {
                return flow::iteration::derive(ctx?, &edit.path, before, n, edit.priority);
            }
            let rule = if supports.is_empty() {
                derive(before, n)?
            } else if matches!(edit.operation, "preserve_affix" | "extend_affix_case") {
                flow::affix::parse(ticket)?.derive(before, n)?
            } else if edit.operation == "extend_suffix_delimiters" {
                flow::delimiter::parse(ticket)?.derive(before, n)?
            } else if edit.operation == "include_operation_options" {
                flow::identity::parse(ticket)?.derive(before, n)?
            } else if edit.operation == "check_collection_interface" {
                flow::interface::parse(ticket)?.derive(before, n)?
            } else if edit.operation == "propagate_handled_exception" {
                flow::propagation::derive(before, n, ticket)?.rule
            } else {
                flow::derive(before, n)?
            };
            if !flow::requested(&rule, ticket) {
                return None;
            }
            scoped_offer(before, n, rule, &edit.path, edit.priority, ctx)
        })
        .ok_or("could not reconstruct grouped edit")?;
    if &expected != edit || before.rewrite(edits(&expected))? != after.text {
        return Err("unrelated changes in grouped repair".into());
    }
    Ok(())
}
