//! Bind an explicit interface and a closed list of builtin exclusions.
//! An iterable probe alone cannot distinguish a string from a list.
use super::*;

const MODULE: &str = "collections.abc";

pub(in crate::repair::invariants) struct Request<'t> {
    ticket: &'t str,
    interface: &'t str,
    exclude: Vec<&'t str>,
}

pub(in crate::repair::invariants) fn parse(ticket: &str) -> Option<Request<'_>> {
    let lower = ticket.to_ascii_lowercase();
    if ticket.matches("collections.abc.").count() != 1
        || [
            "do not change",
            "don't change",
            "never change",
            "must not change",
            "avoid changing",
            "unchanged",
            "without changing",
            "do not use",
            "do not exclude",
        ]
        .iter()
        .any(|p| lower.contains(p))
    {
        return None;
    }
    let sentence = ticket
        .lines()
        .map(str::trim)
        .find(|s| s.contains("collections.abc."))?;
    let policy = sentence
        .strip_prefix("Use ")
        .or_else(|| sentence.strip_prefix("use "))?;
    let (interface, raw) = policy
        .strip_prefix("collections.abc.")?
        .split_once(" and exclude ")?;
    if !matches!(
        interface,
        "Sequence" | "MutableSequence" | "Iterable" | "Collection" | "Mapping" | "Set" | "Iterator"
    ) {
        return None;
    }
    let mut exclude = vec![];
    for ty in raw
        .strip_suffix('.')
        .unwrap_or(raw)
        .split([',', '/'])
        .map(str::trim)
    {
        if !matches!(
            ty,
            "str"
                | "bytes"
                | "bytearray"
                | "memoryview"
                | "list"
                | "tuple"
                | "set"
                | "dict"
                | "frozenset"
                | "range"
        ) || exclude.contains(&ty)
            || exclude.len() == 6
        {
            return None;
        }
        exclude.push(ty);
    }
    Some(Request {
        ticket,
        interface,
        exclude,
    })
}

impl Request<'_> {
    fn import(&self, s: &Source<'_>, f: Node<'_>) -> Option<(usize, Option<Edit>)> {
        let import =
            unique(children(s.root()).into_iter().filter(|&n| {
                n.kind() == "import_from_statement" && s.is(n, "module_name", MODULE)
            }))?;
        let names = children(import);
        if import.start_byte() >= f.start_byte()
            || names.len() < 2
            || !names.iter().all(|n| n.kind() == "dotted_name")
            || nodes(s.root(), "wildcard_import").next().is_some()
        {
            return None;
        }
        if let Some(&item) = names[1..].iter().find(|&&n| s.get(n) == self.interface) {
            return imported(s, item.named_child(0)?, MODULE, self.interface)
                .then_some((line(import), None));
        }
        let end = import.end_byte();
        simple(s, import)?;
        if names.last()?.end_byte() != end
            || nodes(s.root(), "identifier").any(|n| s.get(n) == self.interface)
        {
            return None;
        }
        Some((
            line(import),
            Some(Edit {
                range: end..end,
                value: format!(", {}", self.interface),
            }),
        ))
    }

    pub(in crate::repair::invariants) fn derive(
        &self,
        s: &Source<'_>,
        ret: Node<'_>,
    ) -> Option<Rewrite> {
        if ret.kind() != "return_statement" {
            return None;
        }
        let f = enclosing(ret, "function_definition")?;
        let name = s.get(f.child_by_field_name("name")?);
        if f.parent() != Some(s.root())
            || !self
                .ticket
                .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
                .any(|w| w == name)
            || statements(f)? != [ret]
            || !plain_scope(s, f)
            || children(f.child_by_field_name("parameters")?).len() != 1
            || exceptions::declaration(s, s.root(), name)? != f
        {
            return None;
        }
        let input = stable_parameter(s, f, 0)?;
        let current = ret.named_child(0)?;
        simple(s, ret)?;
        let [value, ty] = children(current.child_by_field_name("arguments")?)[..] else {
            return None;
        };
        if s.get(value) != input
            || current.kind() != "call"
            || !(s.is(current, "function", "hasattr")
                && matches!(s.get(ty), "'__iter__'" | "\"__iter__\"")
                || s.is(current, "function", "isinstance")
                    && ty.kind() == "identifier"
                    && matches!(s.get(ty), "Iterable" | "Collection" | "Sequence")
                    && imported(s, ty, MODULE, s.get(ty)))
        {
            return None;
        }
        for symbol in ["isinstance", "hasattr"]
            .into_iter()
            .chain(self.exclude.iter().copied())
        {
            if !stable(s, s.root(), symbol)
                || nodes(s.root(), "delete_statement")
                    .any(|n| nodes(n, "identifier").any(|id| s.get(id) == symbol))
            {
                return None;
            }
        }
        let (at, extension) = self.import(s, f)?;
        let mut supports = vec![
            ("collection interfaces", at),
            ("existing predicate", line(ret)),
        ];
        for call in nodes(s.root(), "call").filter(|&n| s.is(n, "function", name)) {
            let parent = call.parent()?;
            if one_arg(call).is_some()
                && (parent.kind() == "boolean_operator"
                    && s.is(parent, "operator", "and")
                    && parent.child_by_field_name("left") == Some(call)
                    || parent.kind() == "if_statement"
                        && parent.child_by_field_name("condition") == Some(call))
            {
                supports.push(("guarded consumer", line(call)));
            }
            if supports.len() > 34 {
                return None;
            }
        }
        if supports.len() < 3 {
            return None;
        }
        let except = if self.exclude.len() == 1 {
            self.exclude[0].to_owned()
        } else {
            format!("({})", self.exclude.join(", "))
        };
        let test = format!(
            "isinstance({input}, {}) and not isinstance({input}, {except})",
            self.interface
        );
        let mut edits = vec![Edit::replace(current, test)];
        edits.extend(extension);
        Some(Rewrite {
            rule: "check_collection_interface",
            value: format!("{name} using {}", self.interface),
            line: line(ret),
            supports,
            edits,
        })
    }
}
