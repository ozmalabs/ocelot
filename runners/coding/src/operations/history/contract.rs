//! Bind a specification without importing or executing any example.
use super::*;
use crate::operations::{decision::literal, dictionary_key, file_limit::member_import};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

#[derive(serde::Serialize, Eq, PartialEq)]
pub(super) struct Contract {
    pub module: String,
    pub class: String,
    pub bound: String,
    pub writer: String,
    pub member: String,
    pub reader: String,
    pub active: String,
    pub visible: String,
    pub from: String,
    pub to: String,
    pub time: String,
    pub label: String,
    pub event: String,
}

fn access<'n>(call: Node<'n>) -> Option<(Node<'n>, Node<'n>)> {
    let f = call.child_by_field_name("function")?;
    let obj = f.child_by_field_name("object")?;
    (obj.kind() == "attribute").then_some((obj, f))
}

fn getter(s: &Source<'_>, n: Node<'_>, goal: &Goal) -> bool {
    let Some((obj, _)) = access(n) else {
        return false;
    };
    let Some(receiver) = obj.child_by_field_name("object") else {
        return false;
    };
    if receiver.kind() != "identifier"
        || !n.parent().is_some_and(|p| p.kind() == "return_statement")
    {
        return false;
    }
    nodes(n, "keyword_argument").any(|v| s.is(v, "name", &goal.actor))
        && nodes(n, "keyword_argument").any(|v| {
            v.child_by_field_name("value").is_some_and(|v| {
                s.is(v, "object", s.get(receiver)) && s.is(v, "attribute", &goal.field)
            })
        })
}

// A literal equality must describe the sole record unpacked from the
// selected reader in this test. An unrelated dictionary is not an example.
fn exemplar<'n>(
    s: &Source<'_>,
    root: Node<'n>,
    name: &str,
    receiver: &str,
    g: &mut Evidence,
) -> Result<(Node<'n>, Node<'n>)> {
    let mut rows = Vec::new();
    for assertion in nodes(root, "assert_statement") {
        let Some(cmp) = assertion.named_child(0) else {
            continue;
        };
        if cmp.kind() != "comparison_operator"
            || cmp.child_count() != 3
            || cmp.child(1).is_none_or(|op| op.kind() != "==")
        {
            continue;
        }
        let (Some(row), Some(dict)) = (cmp.named_child(0), cmp.named_child(1)) else {
            continue;
        };
        if row.kind() != "identifier" || dict.kind() != "dictionary" {
            continue;
        }
        let Some(body) = assertion.parent() else {
            continue;
        };
        let mut found = false;
        for line in statements(body)
            .into_iter()
            .take_while(|v| v.start_byte() < assertion.start_byte())
        {
            let Some(binding) = line.named_child(0).filter(|v| v.kind() == "assignment") else {
                continue;
            };
            let lhs = field(binding, "left")?;
            let rhs = field(binding, "right")?;
            if !nodes(lhs, "identifier").any(|id| s.get(id) == s.get(row)) {
                continue;
            }
            if found {
                return Err("history example reassigns its record".into());
            }
            found = matches!(lhs.kind(), "pattern_list" | "tuple_pattern")
                && lhs.named_child_count() == 1
                && lhs.named_child(0).is_some_and(|id| s.get(id) == s.get(row))
                && rhs.kind() == "call"
                && s.is(rhs, "function", name)
                && field(rhs, "arguments")?
                    .named_child(0)
                    .is_some_and(|n| s.get(n) == receiver);
        }
        if found {
            rows.push(dict);
        }
    }
    let dict = g.one("unpacked history record", rows)?;
    let row = dict
        .parent()
        .and_then(|p| p.named_child(0))
        .ok_or("missing record name")?;
    Ok((row, dict))
}

fn string<'s>(s: &Source<'s>, node: Node<'_>) -> Result<&'s str> {
    let value = s.get(node);
    let body = value
        .strip_prefix('"')
        .and_then(|v| v.strip_suffix('"'))
        .or_else(|| value.strip_prefix('\'').and_then(|v| v.strip_suffix('\'')))
        .filter(|v| {
            node.kind() == "string"
                && !v.is_empty()
                && v.len() <= 128
                && v.bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b"_.:-".contains(&b))
        });
    body.ok_or_else(|| "history examples need literal labels".into())
}

impl Contract {
    pub(super) fn infer(goal: &Goal, host: &str, s: &Source<'_>, g: &mut Evidence) -> Result<Self> {
        let root = s.root();
        let source = member_import(s, &goal.class, stem(host)?)?;
        let module = stem(&goal.output)?;
        let import = g.one(
            "history bound import",
            nodes(root, "import_from_statement").filter(|n| s.is(*n, "module_name", module)),
        )?;
        if source.parent() != Some(root)
            || import.parent() != Some(root)
            || import.named_child_count() != 2
        {
            return Err("import the state and a single history bound at module level".into());
        }
        let bound = public(s.get(field(import, "name")?))?;
        if bound.to_ascii_uppercase() != bound || member_import(s, bound, module)? != import {
            return Err("import one unaliased upper-case history bound".into());
        }
        let class = module
            .split('_')
            .filter(|x| !x.is_empty())
            .map(|v| v[..1].to_ascii_uppercase() + &v[1..])
            .collect::<String>();
        public(&class)?;
        if class == goal.class
            || class == bound
            || matches!(class.as_str(), "Callable" | "Iterator" | "Any")
        {
            return Err("history class name is already in use".into());
        }
        let query = g.one(
            "history reader",
            nodes(root, "call").filter(|n| getter(s, *n, goal)),
        )?;
        let helper = enclosing(query, "function_definition").ok_or("missing example reader")?;
        let name = public(s.get(field(helper, "name")?))?;
        let (receiver, func) = access(query).ok_or("history needs an instance receiver")?;
        let obj = s.get(field(receiver, "object")?);
        let constructor = g.one(
            "state under test",
            nodes(root, "call").filter(|&n| s.is(n, "function", &goal.class)),
        )?;
        let binding = constructor
            .parent()
            .filter(|p| {
                p.kind() == "assignment" && p.child_by_field_name("right") == Some(constructor)
            })
            .ok_or("bind the constructed state under test")?;
        let local = identifier(s.get(field(binding, "left")?))?;
        let factory = enclosing(constructor, "function_definition")
            .ok_or("construct state in a fixture or test")?;
        if local != obj
            && !(s.is(factory, "name", obj)
                && nodes(factory, "return_statement")
                    .any(|n| n.named_child(0).is_some_and(|v| s.get(v) == local)))
        {
            return Err("bind the example reader to the constructed state".into());
        }
        let member = public(s.get(field(receiver, "attribute")?))?;
        let reader = public(s.get(field(func, "attribute")?))?;
        if helper.parent() != Some(root)
            || tail::parameters(s, helper)?.first() != Some(&obj)
            || member == goal.field
            || matches!(reader, "begin" | "discard")
        {
            return Err("use one top-level reader of a separate history member".into());
        }
        let mut keywords = BTreeMap::new();
        for arg in statements(field(query, "arguments")?) {
            let k = public(s.get(field(arg, "name")?))?;
            if arg.kind() != "keyword_argument"
                || keywords.insert(k, field(arg, "value")?).is_some()
            {
                return Err("expected distinct history keywords".into());
            }
        }
        let params = tail::parameters(s, helper)?;
        if keywords.len() != 3 || !keywords.contains_key(goal.actor.as_str()) {
            return Err("supply the owner, visibility and active item as keywords".into());
        }
        let active = keywords
            .iter()
            .find(|(_, v)| s.is(**v, "attribute", &goal.field) && s.is(**v, "object", obj))
            .map(|(k, _)| *k)
            .ok_or("missing active item")?;
        let visible = keywords
            .keys()
            .find(|&&key| key != active && key != goal.actor)
            .copied()
            .ok_or("missing visible items")?;
        let arguments = [goal.actor.as_str(), active, visible];
        if arguments.iter().copied().collect::<BTreeSet<_>>().len() != 3
            || arguments.iter().any(|k| {
                [
                    "self",
                    "type",
                    "str",
                    "set",
                    "frozenset",
                    "reversed",
                    "list",
                    "zip",
                    "out",
                    "entry",
                    "previous",
                    "later",
                    "stamp",
                    "items",
                ]
                .contains(k)
            })
            || [goal.actor.as_str(), visible]
                .into_iter()
                .any(|k| !params.contains(&s.get(keywords[k])))
            || s.get(keywords[visible]) == s.get(keywords[goal.actor.as_str()])
        {
            return Err("bind distinct reader arguments without shadowing".into());
        }
        let writer=g.one("awaited change with owner",nodes(root,"call").filter(|&n|{
            let Some(f)=n.child_by_field_name("function") else {return false};
            n.parent().is_some_and(|p|p.kind()=="await") && s.is(f,"object",obj)
                && n.child_by_field_name("arguments").is_some_and(|args| matches!(statements(args).as_slice(), [_,k] if s.is(*k,"name",&goal.actor)))
        }))?;
        let writer = public(s.get(field(field(writer, "function")?, "attribute")?))?;
        let (row, record) = exemplar(s, root, name, obj, g)?;
        let mut keys = BTreeSet::new();
        let (mut from, mut to, mut time, mut event) = (None, None, None, None);
        for pair in statements(record) {
            let key = public(dictionary_key(s, pair)?)?;
            if !keys.insert(key) {
                return Err("duplicate history column".into());
            }
            let value = field(pair, "value")?;
            if key.starts_with("from_") {
                from = Some((key, string(s, value)?));
            } else if key.starts_with("to_") {
                to = Some((key, string(s, value)?));
            } else if value.kind() == "subscript"
                && s.is(value, "value", s.get(row))
                && literal(s, field(value, "subscript")?)? == key
            {
                time = Some(key);
            } else {
                event = Some((key, string(s, value)?));
            }
        }
        let (Some((from, left)), Some((to, right)), Some(time), Some((label, event))) =
            (from, to, time, event)
        else {
            return Err("give a record with from/to items, a time and an event label".into());
        };
        if keys.len() != 4
            || left == right
            || from[5..] != to[3..]
            || from.len() == 5
            || !nodes(root, "assert_statement").any(|a| {
                nodes(a, "identifier").any(|id| s.get(id) == bound)
                    && nodes(a, "call").any(|c| s.is(c, "function", name))
            })
        {
            return Err(
                "expected a bounded reader and one consistent change between distinct items".into(),
            );
        }
        g.observe(
            "CodeVisitExample",
            &[
                ("from", from),
                ("to", to),
                ("time", time),
                ("label", label),
                ("event", event),
                ("bound", bound),
            ],
        )?;
        Ok(Self {
            module: module.into(),
            class,
            bound: bound.into(),
            writer: writer.into(),
            member: member.into(),
            reader: reader.into(),
            active: active.into(),
            visible: visible.into(),
            from: from.into(),
            to: to.into(),
            time: time.into(),
            label: label.into(),
            event: event.into(),
        })
    }
}
