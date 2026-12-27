//! Sequence operations at a covered use. Keep the direction of a range,
//! the end consumed by a recursive step and the origin of a local list.
use super::{
    edits,
    trace::{Site, Vocabulary},
    Binding, Change,
};
use crate::{
    operations::binds_name,
    source::{children, enclosing, nodes, Source},
};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn range_stop<'a>(src: &Source<'_>, call: Node<'a>) -> Option<(Node<'a>, bool)> {
    if !src.is(call, "function", "range") {
        return None;
    }
    let args = call.child_by_field_name("arguments")?;
    if args.kind() != "argument_list" || args.child_count() > 8 {
        return None;
    }
    let slots = children(args);
    if slots.iter().any(|a| {
        matches!(
            a.kind(),
            "list_splat" | "dictionary_splat" | "keyword_argument" | "comment"
        )
    }) {
        return None;
    }
    match slots.as_slice() {
        [stop] | [_, stop] => Some((*stop, false)),
        [_, stop, step] => match src.get(*step) {
            "1" => Some((*stop, false)),
            "-1" => Some((*stop, true)),
            _ => None,
        },
        _ => None,
    }
}

/// An explicitly requested endpoint only adjusts a named bound. Never
/// offset a computed stop twice or assume the sign of a variable stride.
pub(super) fn endpoint<'a>(
    src: &Source<'_>,
    call: Node<'a>,
    include: bool,
) -> Option<(Node<'a>, String)> {
    let (stop, descending) = range_stop(src, call)?;
    let sign = if descending { "-" } else { "+" };
    if include && stop.kind() == "identifier" {
        return Some((stop, format!("{} {sign} 1", src.get(stop))));
    }
    if !include
        && stop.kind() == "binary_operator"
        && src.is(stop, "operator", sign)
        && src.is(stop, "right", "1")
    {
        let left = stop.child_by_field_name("left")?;
        if left.kind() == "identifier" {
            return Some((stop, src.get(left).into()));
        }
    }
    None
}

struct Search<'a, 's> {
    src: &'a Source<'s>,
    path: &'a str,
    words: &'a Vocabulary,
    sites: BTreeMap<usize, &'a Site>,
    changes: Vec<Change>,
}

impl Search<'_, '_> {
    fn add(
        &mut self,
        target: Node<'_>,
        replacement: String,
        operation: &'static str,
        rank: i32,
        proof: Node<'_>,
        role: &'static str,
    ) {
        let line = target.start_position().row + 1;
        let Some(site) = self.sites.get(&line) else {
            return;
        };
        if target.end_position().row + 1 != line
            || replacement.len() > 512
            || replacement.contains(['\n', '\r'])
            || self.src.get(proof).len() > 384
            || self.changes.len() >= 1024
            || !edits::replaceable(target)
            || self.src.get(target) == replacement
        {
            return;
        }
        self.changes.push(Change {
            path: self.path.into(),
            line,
            start: target.start_byte(),
            end: target.end_byte(),
            operation,
            priority: site.priority + rank,
            replacement,
            binding: Some(Box::new(Binding::Sequence {
                role,
                source: self.src.get(proof).into(),
                line: proof.start_position().row + 1,
            })),
        });
    }

    fn bounds(&mut self, bound: Node<'_>, owner: Node<'_>, role: &'static str, length: bool) {
        let value = self.src.get(bound);
        if bound.kind() == "identifier"
            || (length
                && bound.kind() == "call"
                && self.src.is(bound, "function", "len")
                && edits::unary(bound))
        {
            let rank = if role == "range_stop" && self.words.observed("IndexError") {
                57
            } else {
                32
            };
            for op in ["+", "-"] {
                self.add(
                    bound,
                    format!("{value} {op} 1"),
                    "sequence_boundary",
                    rank,
                    owner,
                    role,
                );
            }
        }
    }

    fn slices(&mut self, length: bool) {
        for slice in nodes(self.src.root(), "slice") {
            let Some(index) = slice.parent() else {
                continue;
            };
            if index.kind() != "subscript"
                || index.named_child_count() != 2
                || slice.child_count() > 3
                || !self.sites.contains_key(&(slice.start_position().row + 1))
            {
                continue;
            }
            let mut role = "slice_start";
            if (0..slice.child_count())
                .filter(|&i| slice.child(i).is_some_and(|n| n.kind() == ":"))
                .count()
                != 1
            {
                continue;
            }
            for part in slice.children(&mut slice.walk()) {
                if part.kind() == ":" {
                    role = "slice_stop";
                } else {
                    self.bounds(part, index, role, length);
                }
            }
        }
    }

    fn walk_calls(&mut self) {
        let src = self.src;
        let length = edits::builtin(src, "len");
        let range = edits::builtin(src, "range");
        let next = edits::builtin(src, "next");
        self.slices(length);
        for call in nodes(src.root(), "call") {
            let line = call.start_position().row + 1;
            let Some(site) = self.sites.get(&line) else {
                continue;
            };
            let faults = site.faults;
            if src.get(call).len() > 384
                || call.end_position().row + 1 != line
                || !edits::replaceable(call)
            {
                continue;
            }
            if range && src.is(call, "function", "range") {
                if let Some((stop, _)) = range_stop(src, call) {
                    self.bounds(stop, call, "range_stop", length);
                    if let Some((at, value)) = endpoint(src, call, false) {
                        self.add(at, value, "sequence_boundary", 35, call, "range_stop");
                    }
                    if length {
                        self.previous_item(call, stop);
                    }
                }
                continue;
            }
            if faults.recursion {
                self.recursive_argument(call);
            }
            if (faults.exhausted || faults.type_error)
                && next
                && src.is(call, "function", "next")
                && edits::unary(call)
            {
                self.next_item(call, faults);
            }
            if src.get(call).contains(".append") || src.get(call).contains(".extend") {
                self.collect(call, faults.type_error);
            }
        }
    }

    /// A window reads i-1 and i from the same sequence. The first
    /// iteration otherwise reads the last element by negative indexing.
    fn previous_item(&mut self, call: Node<'_>, stop: Node<'_>) -> Option<()> {
        let src = self.src;
        let parent = call.parent()?;
        if parent.kind() != "for_statement"
            || parent.child_by_field_name("right") != Some(call)
            || !edits::unary(call)
            || !src.is(stop, "function", "len")
            || !edits::unary(stop)
        {
            return None;
        }
        let var = parent.child_by_field_name("left")?;
        let data = stop.child_by_field_name("arguments")?.named_child(0)?;
        if var.kind() != "identifier" || data.kind() != "identifier" {
            return None;
        }
        let body = parent.child_by_field_name("body")?;
        if nodes(body, "identifier").any(|id| {
            [src.get(data), src.get(var)].contains(&src.get(id))
                && (binds_name(id) || !edits::replaceable(id))
        }) {
            return None;
        }
        let mut previous = None;
        let mut current = false;
        for sub in nodes(body, "subscript").filter(|&n| {
            src.is(n, "value", src.get(data))
                && enclosing(n, "for_statement") == Some(parent)
                && enclosing(n, "block") == Some(body)
                && enclosing(n, "conditional_expression").is_none()
                && enclosing(n, "boolean_operator").is_none()
                && enclosing(n, "lambda").is_none()
                && enclosing(n, "function_definition") == enclosing(call, "function_definition")
        }) {
            let index = sub.child_by_field_name("subscript")?;
            if src.get(index) == src.get(var) {
                current = true;
            }
            if index.kind() == "binary_operator"
                && src.is(index, "left", src.get(var))
                && src.is(index, "operator", "-")
                && src.is(index, "right", "1")
            {
                previous = Some(sub);
            }
        }
        if current {
            self.add(
                stop,
                format!("1, {}", src.get(stop)),
                "window_start",
                69,
                previous?,
                "previous_index",
            );
        }
        Some(())
    }

    /// The recursive call passes its sole argument through unchanged
    /// while that return expression consumes one end of the same sequence.
    fn recursive_argument(&mut self, call: Node<'_>) -> Option<()> {
        let src = self.src;
        let owner = enclosing(call, "function_definition")?;
        let name = owner.child_by_field_name("name")?;
        if owner.parent()?.kind() != "module"
            || !src.is(call, "function", src.get(name))
            || !edits::unary(call)
        {
            return None;
        }
        let params = owner.child_by_field_name("parameters")?;
        let argument = call.child_by_field_name("arguments")?.named_child(0)?;
        if params.named_child_count() != 1
            || argument.kind() != "identifier"
            || src.get(params.named_child(0)?) != src.get(argument)
            || enclosing(call, "lambda").is_some()
        {
            return None;
        }
        let body = owner.child_by_field_name("body")?;
        if nodes(body, "identifier")
            .any(|n| binds_name(n) && [src.get(argument), src.get(name)].contains(&src.get(n)))
        {
            return None;
        }
        let returned = enclosing(call, "return_statement")?;
        let mut indices = BTreeSet::new();
        let mut proof = None;
        for sub in nodes(returned, "subscript").filter(|&n| src.is(n, "value", src.get(argument))) {
            if enclosing(sub, "lambda").is_some() {
                return None;
            }
            indices.insert(src.get(sub.child_by_field_name("subscript")?));
            proof = Some(sub);
        }
        if indices.len() != 1 {
            return None;
        }
        let (slice, role) = match *indices.first()? {
            "0" => ("1:", "consumed_first"),
            "-1" => (":-1", "consumed_last"),
            _ => return None,
        };
        self.add(
            argument,
            format!("{}[{slice}]", src.get(argument)),
            "recursive_remainder",
            112,
            proof?,
            role,
        );
        Some(())
    }

    fn next_item(&mut self, call: Node<'_>, faults: super::trace::Faults) -> Option<()> {
        let src = self.src;
        let args = call.child_by_field_name("arguments")?;
        let item = args.named_child(0)?;
        if item.kind() != "identifier" {
            return None;
        }
        let consumer = call.parent()?;
        if faults.type_error
            && consumer.kind() == "return_statement"
            && edits::builtin(src, "iter")
            && enclosing(call, "for_statement").is_none()
            && enclosing(call, "while_statement").is_none()
        {
            self.add(
                item,
                format!("iter({})", src.get(item)),
                "iterator_input",
                76,
                call,
                "first_item",
            );
        }
        if !faults.exhausted
            || consumer.kind() != "assignment"
            || consumer.child_by_field_name("right") != Some(call)
        {
            return None;
        }
        let lhs = consumer.child_by_field_name("left")?;
        let following = consumer.parent()?.next_named_sibling()?;
        if lhs.kind() != "identifier" || following.kind() != "if_statement" {
            return None;
        }
        let guard = following.child_by_field_name("condition")?;
        if guard.kind() == "comparison_operator"
            && guard.child_count() == 3
            && src.get(guard.child(0)?) == src.get(lhs)
            && matches!(src.get(guard.child(1)?), "is" | "is not")
            && guard.child(2)?.kind() == "none"
        {
            self.add(
                args,
                format!("({}, None)", src.get(item)),
                "iterator_default",
                104,
                guard,
                "checked_sentinel",
            );
        }
        Some(())
    }

    /// Only list-method pairs with a local list constructor. An arbitrary
    /// object can have methods with these spellings and different semantics.
    fn collect(&mut self, call: Node<'_>, failure: bool) -> Option<()> {
        let src = self.src;
        let member = call.child_by_field_name("function")?;
        if member.kind() != "attribute"
            || !edits::unary(call)
            || call.parent()?.kind() != "expression_statement"
        {
            return None;
        }
        let target = member.child_by_field_name("attribute")?;
        let receiver = member.child_by_field_name("object")?;
        if receiver.kind() != "identifier" {
            return None;
        }
        let func = enclosing(call, "function_definition")?;
        let list = src.get(receiver);
        let mut definitions = nodes(func, "identifier").filter(|&id| {
            src.get(id) == list
                && binds_name(id)
                && enclosing(id, "function_definition") == Some(func)
        });
        let origin = definitions.next()?.parent()?;
        if definitions.next().is_some()
            || origin.kind() != "assignment"
            || !src.is(origin, "left", list)
            || origin.child_by_field_name("right")?.kind() != "list"
            || origin.end_byte() >= call.start_byte()
            || nodes(func, "identifier").any(|id| {
                src.get(id) == list
                    && id.start_byte() > origin.end_byte()
                    && id.start_byte() < receiver.start_byte()
                    && !edits::replaceable(id)
            })
            || !std::iter::successors(call.parent(), |n| n.parent())
                .any(|n| Some(n) == enclosing(origin, "block"))
        {
            return None;
        }
        let (replacement, rank) = match src.get(target) {
            "extend" if failure => ("append", 93),
            "append"
                if self.words.mentions("flatten")
                    || self.words.mentions("nested")
                    || self.words.mentions("extend")
                    || self.words.mentions("flat") =>
            {
                ("extend", 72)
            }
            _ => return None,
        };
        self.add(
            target,
            replacement.into(),
            "list_accumulation",
            rank,
            origin,
            "local_list",
        );
        Some(())
    }
}

pub(super) fn enumerate(
    path: &str,
    src: &Source<'_>,
    sites: &[Site],
    words: &Vocabulary,
    out: &mut Vec<Change>,
) {
    let mut search = Search {
        path,
        src,
        words,
        sites: sites.iter().map(|s| (s.line, s)).collect(),
        changes: vec![],
    };
    search.walk_calls();
    out.extend(search.changes);
}
