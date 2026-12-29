//! Project a bounded query and its existing completeness checks. Treat
//! the full source selection and any returned result as separate inputs.
use super::*;
use read::{on_self, Reader};
mod rows;

pub(super) struct Relation {
    snapshot: String,
    key: String,
    collection: String,
    version: String,
    generation: String,
}

pub(super) struct Query {
    pub relation: Relation,
    pub setup: Vec<String>,
    pub test: String,
}

fn sub<'s>(s: &Source<'s>, n: Node<'_>) -> Option<&'s str> {
    if n.kind() != "subscript" || n.named_child_count() != 2 {
        return None;
    }
    literal(s, n.child_by_field_name("subscript")?).ok()
}

fn unique<'s>(mut names: BTreeSet<&'s str>, what: &str) -> Result<&'s str> {
    if names.len() != 1 {
        return Err(format!("expected one {what}"));
    }
    Ok(names.pop_first().unwrap())
}

fn equal_field<'s>(
    s: &Source<'s>,
    root: Node<'_>,
    target: &str,
    label: &str,
    op: &str,
) -> Result<&'s str> {
    let names = nodes(root, "comparison_operator")
        .filter(|&n| !enclosing(n, "function_definition").is_some_and(|f| s.is(f, "name", target)))
        .filter_map(|n| {
            let [left, right] = children(n)[..] else {
                return None;
            };
            (literal(s, right).ok() == Some(label)
                && s.text[left.end_byte()..right.start_byte()].trim() == op)
                .then(|| sub(s, left))?
        })
        .collect();
    unique(names, &format!("field compared with {label}"))
}

fn keyset<'s>(s: &Source<'s>, f: Node<'_>, view: &str) -> Result<(&'s str, &'s str, &'s str)> {
    let mut pairs = BTreeSet::new();
    for comp in nodes(f, "dictionary_comprehension") {
        let [pair, sequence] = children(comp)[..] else {
            continue;
        };
        let source = field(sequence, "right")?;
        let item = field(sequence, "left")?;
        let key = field(pair, "key")?;
        if s.is(source, "value", view)
            && s.is(pair, "value", s.get(item))
            && s.is(key, "value", s.get(item))
        {
            if let (Some(rows), Some(id)) = (sub(s, source), sub(s, key)) {
                let stmt = comp
                    .parent()
                    .and_then(|n| n.parent())
                    .ok_or("missing index assignment")?;
                let (local, rhs) =
                    tail::assignment(stmt).ok_or("expected an assigned item index")?;
                if stmt.parent() != f.child_by_field_name("body") || rhs != comp {
                    return Err("expected an unconditional item index".into());
                }
                s.check_reachable(stmt)?;
                pairs.insert((rows, id, s.get(local)));
            }
        }
    }
    if pairs.len() != 1 {
        return Err("expected one dictionary indexed by a field of each item".into());
    }
    Ok(pairs.pop_first().unwrap())
}

fn member<'s>(s: &Source<'s>, class: Node<'_>, target: &str, key: &str) -> Result<&'s str> {
    let mut collections = BTreeSet::new();
    for cmp in nodes(class, "comparison_operator") {
        if enclosing(cmp, "function_definition").is_some_and(|f| s.is(f, "name", target)) {
            continue;
        }
        let [left, right] = children(cmp)[..] else {
            continue;
        };
        if sub(s, left) == Some(key)
            && matches!(
                s.text[left.end_byte()..right.start_byte()].trim(),
                "in" | "not in"
            )
        {
            if let Ok(name) = on_self(s, right) {
                collections.insert(name);
            }
        }
    }
    unique(
        collections,
        "instance membership check for the item identifier",
    )
}

fn split<'n>(s: &Source<'_>, value: Node<'n>, out: &mut Vec<Node<'n>>) -> Result<()> {
    let n = ungroup(value);
    if n.kind() == "boolean_operator" && s.is(n, "operator", "or") {
        split(s, field(n, "left")?, out)?;
        split(s, field(n, "right")?, out)?;
    } else {
        out.push(n);
    }
    Ok(())
}

struct Guard<'s> {
    identity: &'s str,
    version: &'s str,
    generation: &'s str,
    partial: &'s str,
}

fn guard<'s>(s: &Source<'s>, test: Node<'_>, view: &str, subject: &str) -> Result<Guard<'s>> {
    let mut parts = Vec::new();
    split(s, test, &mut parts)?;
    if parts.len() != 3 {
        return Err("expected identity, revision and completeness checks".into());
    }
    let (mut identity, mut version, mut partial) = (None, None, None);
    for cmp in parts {
        let [left, right] = children(cmp)[..] else {
            return Err("expected a comparison".into());
        };
        if cmp.kind() != "comparison_operator" || !s.is(left, "value", view) {
            return Err("expected field checks on the returned query".into());
        }
        let key = sub(s, left).ok_or("expected a lookup with a literal key")?;
        let op = s.text[left.end_byte()..right.start_byte()].trim();
        match (op, s.get(right)) {
            ("!=", id) if id == subject => identity = Some(key),
            ("!=", id) => version = Some((key, public(id)?)),
            ("is not", "False") => partial = Some(key),
            _ => {
                return Err("expected exact identity, version and completeness comparisons".into())
            }
        }
    }
    let (version, generation) = version.ok_or("missing version comparison")?;
    let identity = identity.ok_or("missing identity check")?;
    let partial = partial.ok_or("missing completeness check")?;
    if BTreeSet::from([identity, version, partial]).len() != 3 {
        return Err("repeated query field".into());
    }
    Ok(Guard {
        identity,
        version,
        generation,
        partial,
    })
}

pub(super) fn available(
    s: &Source<'_>,
    g: &mut Evidence,
    class: Node<'_>,
    target: &str,
    r: &Reader,
    owner: &str,
    category: &str,
) -> Result<Query> {
    let f = python::function(s, g, owner)?;
    if f.parent() != Some(s.root()) || !s.get(f).starts_with("def ") {
        return Err("expected a local top-level query example".into());
    }
    let params = tail::parameters(s, f)?;
    let body = statements(field(f, "body")?);
    let site = g.one(
        "bounded read of the same resource",
        body.iter().copied().filter(|&stmt| {
            let Some((_, call)) = tail::assignment(stmt) else {
                return false;
            };
            call.child_by_field_name("function")
                .is_some_and(|func| s.is(func, "object", &r.store))
                && call
                    .child_by_field_name("arguments")
                    .and_then(|args| args.named_child(0))
                    .is_some_and(|a| s.get(a) == r.subject)
        }),
    )?;
    let (view, call) = tail::assignment(site).ok_or("missing bounded read")?;
    let method = public(s.get(field(field(call, "function")?, "attribute")?))?;
    let [_, opt] = statements(field(call, "arguments")?)[..] else {
        return Err("expected a single bounded read".into());
    };
    let bound = public(s.get(field(opt, "name")?))?;
    let value = s
        .get(field(opt, "value")?)
        .parse::<u16>()
        .ok()
        .filter(|v| *v > 0)
        .ok_or("expected a small positive read bound")?;
    let check = site
        .next_named_sibling()
        .ok_or("no check on bounded query")?;
    if check.kind() != "if_statement"
        || check.child_by_field_name("alternative").is_some()
        || !matches!(statements(field(check,"consequence")?).as_slice(),[n] if n.kind()=="raise_statement")
    {
        return Err("the read must be followed by an unconditional rejection guard".into());
    }
    let view = s.get(view);
    let Guard {
        identity,
        version,
        generation,
        partial,
    } = guard(s, field(check, "condition")?, view, &r.subject)?;
    for param in [r.store.as_str(), r.subject.as_str(), generation] {
        if !params.contains(&param)
            || nodes(field(f, "body")?, "identifier")
                .any(|n| s.get(n) == param && tail::declares(n))
        {
            return Err("the query must use stable parameters".into());
        }
    }
    if !nodes(class, "call").any(|n| {
        s.is(n, "function", &format!("self.{}.{method}", r.store))
            && n.child_by_field_name("arguments")
                .and_then(|args| args.named_child(0))
                .is_some_and(|v| s.get(v) == format!("self.{}", r.subject))
            && enclosing(n, "function_definition").is_some_and(|f| !s.is(f, "name", target))
    }) {
        return Err("the resource has no matching read within the class".into());
    }
    s.check_reachable(site)?;
    let (items, key, index) = keyset(s, f, view)?;
    let kind = equal_field(s, f, target, category, "!=")?;
    rows::guarded(s, f, index, (kind, category), (version, generation))?;
    let collection = member(s, class, target, key)?;
    if !nodes(class, "attribute").any(|a| {
        on_self(s, a) == Ok(generation)
            && enclosing(a, "function_definition").is_some_and(|f| !s.is(f, "name", target))
    }) {
        return Err("missing instance revision".into());
    }
    g.observe(
        "CodeBoundedRead",
        &[
            ("example", owner),
            ("method", method),
            ("version", version),
            ("identity", identity),
            ("partial", partial),
            ("key", key),
            ("kind", kind),
            ("collection", collection),
            ("line", &(site.start_position().row + 1).to_string()),
        ],
    )?;
    let setup=vec![
        format!("available = self.{}.{method}(self.{}, {bound}={value})",r.store,r.subject),
        format!("if (available.get('{identity}') != self.{} or available.get('{version}') != self.{generation}",r.subject),
        format!("        or available.get('{partial}') is not False"),
        format!("        or any(item.get('{version}') != self.{generation} for item in available['{items}'])):"),
    ];
    let relation = Relation {
        snapshot: r.snapshot.clone(),
        key: key.into(),
        version: version.into(),
        generation: generation.into(),
        collection: collection.into(),
    };
    let test=format!("any(item['{kind}'] == '{category}' and item['{key}'] in self.{collection} for item in available['{items}'])");
    Ok(Query {
        relation,
        setup,
        test,
    })
}

impl Relation {
    pub fn coverage(
        &self,
        s: &Source<'_>,
        class: Node<'_>,
        target: &str,
        rows: &str,
        done: &str,
        extra: &str,
    ) -> Result<(String, String)> {
        let Relation {
            snapshot,
            key,
            collection,
            version,
            generation,
        } = self;
        let state = equal_field(s, class, target, done, "==")?;
        let mut owners = BTreeSet::new();
        let mut seen = false;
        for n in nodes(class, "subscript") {
            let Some(f) = enclosing(n, "function_definition") else {
                continue;
            };
            if s.is(f, "name", target) {
                continue;
            }
            if sub(s, n) == Some(rows)
                && rows::checked(s, n, key, state, done)?
                && statements(field(f, "body")?).into_iter().any(|stmt| {
                    tail::assignment(stmt).is_some_and(|(id, rhs)| {
                        s.get(rhs) == snapshot
                            && s.is(n, "value", s.get(id))
                            && stmt.end_byte() < n.start_byte()
                    })
                })
            {
                seen = true;
            }
            if sub(s, n) == Some(extra) {
                if let Ok(owner) = on_self(s, field(n, "value")?) {
                    owners.insert(owner);
                }
            }
        }
        if !seen {
            return Err(format!("no existing access to the {rows} records"));
        }
        let policy = unique(owners, "source of the additional required item")?;
        let prepared=format!("covered = {{row['{key}'] for row in snapshot['{rows}']\n           if row['{state}'] == '{done}' and row['{version}'] == self.{generation}}}");
        let condition=format!("self.{collection} and set(self.{collection}) <= covered and self.{policy}.get('{extra}') in covered");
        Ok((prepared, condition))
    }
}
