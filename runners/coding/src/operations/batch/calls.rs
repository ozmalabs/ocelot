//! Match forwarding calls against local declarations, including a stable
//! dictionary of named options. No expressions from examples are executed.
use super::*;

#[derive(Debug, Eq, PartialEq)]
pub(super) struct Signature<'s> {
    pub positional: Vec<&'s str>,
    pub keys: Vec<&'s str>,
    pub defaults: BTreeMap<&'s str, &'s str>,
}

impl<'s> Signature<'s> {
    pub fn read(s: &Source<'s>, f: Node<'_>) -> Result<Self> {
        tail::supported(s, f)?;
        let mut positional = vec![];
        let mut keys = vec![];
        let mut defaults = BTreeMap::new();
        let mut keyword = false;
        let mut seen = BTreeSet::new();
        for n in statements(field(f, "parameters")?) {
            let name = match n.kind() {
                "identifier" => public(s.get(n))?,
                "keyword_separator" if !keyword => {
                    keyword = true;
                    continue;
                }
                "default_parameter" if keyword => {
                    let key = public(s.get(field(n, "name")?))?;
                    let value = s.get(field(n, "value")?);
                    if value
                        .parse::<u16>()
                        .ok()
                        .is_none_or(|x| x == 0 || x.to_string() != value)
                    {
                        return Err("expected a positive integer default".into());
                    }
                    defaults.insert(key, value);
                    key
                }
                _ => return Err("expected positional and named parameters".into()),
            };
            if !seen.insert(name) || seen.len() > 24 {
                return Err("too many or repeated parameters".into());
            }
            if keyword {
                keys.push(name);
            } else {
                positional.push(name);
            }
        }
        if keys.is_empty() || positional.is_empty() {
            return Err("expected a named policy interface".into());
        }
        let body = field(f, "body")?;
        if nodes(body, "identifier").any(|n| seen.contains(s.get(n)) && tail::declares(n))
            || seen.iter().any(|id| written(s, body, id, false))
        {
            return Err("a forwarded parameter may change before use".into());
        }
        Ok(Self {
            positional,
            keys,
            defaults,
        })
    }

    pub fn forwarding(&self, s: &Source<'_>, f: Node<'_>, call: Node<'_>) -> Result<()> {
        let args = arguments(s, f, call)?;
        if args.positional != self.positional
            || args.named.len() != self.keys.len()
            || self.keys.iter().any(|k| args.named.get(k) != Some(k))
        {
            return Err("the selector must receive all its original inputs by name".into());
        }
        Ok(())
    }

    pub fn extra(&self, common: &Self) -> Result<&'s str> {
        let mut remaining = self
            .keys
            .iter()
            .copied()
            .filter(|k| !common.keys.contains(k));
        let extra = remaining
            .next()
            .filter(|_| remaining.next().is_none())
            .ok_or("expected one extra required input for review")?;
        if self.defaults != common.defaults
            || self.positional != common.positional
            || self.keys.len() != common.keys.len() + 1
        {
            return Err("planning and selection use different interfaces".into());
        }
        Ok(extra)
    }
}

fn written(s: &Source<'_>, body: Node<'_>, name: &str, allow_append: bool) -> bool {
    ["assignment", "augmented_assignment"].iter().any(|kind| {
        nodes(body, kind).any(|n| {
            n.child_by_field_name("left").is_some_and(|target| {
                matches!(target.kind(), "attribute" | "subscript")
                    && nodes(target, "identifier")
                        .next()
                        .is_some_and(|id| s.get(id) == name)
            })
        })
    }) || nodes(body, "attribute").any(|n| {
        s.is(n, "object", name)
            && n.child_by_field_name("attribute").is_some_and(|a| {
                (!allow_append && s.get(a) == "append")
                    || matches!(
                        s.get(a),
                        "insert"
                            | "extend"
                            | "clear"
                            | "update"
                            | "setdefault"
                            | "remove"
                            | "pop"
                            | "popitem"
                            | "discard"
                            | "add"
                    )
            })
    })
}

pub(super) struct Arguments<'s> {
    pub positional: Vec<&'s str>,
    pub named: BTreeMap<&'s str, &'s str>,
}

pub(super) fn assignments(f: Node<'_>) -> Result<Vec<(Node<'_>, Node<'_>)>> {
    Ok(statements(field(f, "body")?)
        .into_iter()
        .filter_map(tail::assignment)
        .collect())
}

pub(super) fn assigned<'n>(
    s: &Source<'_>,
    f: Node<'n>,
    at: Node<'n>,
    id: &str,
) -> Result<Node<'n>> {
    let mut matched = assignments(f)?
        .into_iter()
        .filter(|(name, _)| s.get(*name) == id);
    let (name, value) = matched
        .next()
        .filter(|(_, v)| v.end_byte() < at.start_byte() && matched.next().is_none())
        .ok_or_else(|| format!("expected one earlier assignment to {id}"))?;
    if nodes(f, "identifier").any(|n| n != name && s.get(n) == id && tail::declares(n))
        || written(s, f, id, s.get(value) == "[]")
    {
        return Err(format!("rebound input {id}"));
    }
    s.check_reachable(value)?;
    Ok(value)
}

pub(super) fn arguments<'s>(s: &Source<'s>, f: Node<'_>, call: Node<'_>) -> Result<Arguments<'s>> {
    let mut positional = vec![];
    let mut named = BTreeMap::new();
    let mut include = |n: Node<'_>| -> Result<()> {
        let key = public(s.get(field(n, "name")?))?;
        if n.kind() != "keyword_argument" || named.insert(key, s.get(field(n, "value")?)).is_some()
        {
            return Err("use distinct keyword arguments".into());
        }
        Ok(())
    };
    for n in statements(field(call, "arguments")?) {
        match n.kind() {
            "identifier" | "attribute" => positional.push(s.get(n)),
            "keyword_argument" => include(n)?,
            "dictionary_splat" => {
                let id = public(
                    s.get(n)
                        .strip_prefix("**")
                        .ok_or("expected named options")?,
                )?;
                let options = assigned(s, f, call, id)?;
                if !s.is(options, "function", "dict")
                    || nodes(f, "identifier").any(|x| {
                        s.get(x) == id
                            && x.start_byte() > options.end_byte()
                            && x.start_byte() < n.start_byte()
                            && !x.parent().is_some_and(|p| p.kind() == "dictionary_splat")
                    })
                {
                    return Err("expected an unchanged dictionary of keyword arguments".into());
                }
                for entry in statements(field(options, "arguments")?) {
                    include(entry)?;
                }
            }
            _ => return Err("unsupported positional argument in reviewed call".into()),
        }
    }
    Ok(Arguments { positional, named })
}

pub(super) fn returned<'n>(s: &Source<'_>, f: Node<'n>) -> Result<Node<'n>> {
    let body = field(f, "body")?;
    let mut returns =
        nodes(body, "return_statement").filter(|&n| enclosing(n, "function_definition") == Some(f));
    let result = returns
        .next()
        .filter(|n| {
            n.parent() == Some(body) && n.named_child_count() == 1 && returns.next().is_none()
        })
        .ok_or("expected one direct result")?;
    s.check_reachable(result)?;
    Ok(result.named_child(0).unwrap())
}

pub(super) fn local<'n>(s: &'n Source<'_>, g: &mut Evidence, name: &str) -> Result<Node<'n>> {
    let f = python::function(s, g, public(name)?)?;
    if f.parent() != Some(s.root())
        || !s.get(f).starts_with("def ")
        || nodes(s.root(), "identifier").any(|id| {
            s.get(id) == name
                && tail::declares(id)
                && id.parent() != Some(f)
                && enclosing(id, "function_definition").is_none()
        })
    {
        return Err(format!("expected a direct top-level function {name}"));
    }
    Ok(f)
}
