//! Read a sibling's local fixture. Only borrow the prefix ending at
//! the seed transaction. No assertion or exception handler is copied.
use super::*;
use crate::operations::tail;

pub(in crate::operations::regression) struct Setup<'s> {
    pub prefix: String,
    pub indent: String,
    pub factory: &'s str,
    pub create: &'s str,
    pub create_options: Vec<&'s str>,
    pub store: &'s str,
    pub tx: &'s str,
    pub writer: &'s str,
    pub insert: &'s str,
    pub expected: &'s str,
    pub version: &'s str,
    pub revision: &'s str,
    pub key: &'s str,
    pub seed: &'s str,
    pub begin: &'s str,
    pub options: Vec<&'s str>,
}

pub(super) const SHAPE: &str =
    "expected a store context, a transaction with a version check and a single seed write";

fn context<'a>(node: Node<'a>) -> Result<(Node<'a>, Node<'a>)> {
    let clause = node.named_child(0).ok_or(SHAPE)?;
    let [item] = children(clause)[..] else {
        return Err(SHAPE.into());
    };
    let pair = field(item, "value")?;
    let call = pair.named_child(0).ok_or(SHAPE)?;
    if node.kind() != "with_statement"
        || clause.kind() != "with_clause"
        || pair.kind() != "as_pattern"
        || call.kind() != "call"
    {
        return Err(SHAPE.into());
    }
    Ok((call, field(pair, "alias")?))
}

fn attrs<'s>(s: &Source<'s>, call: Node<'_>) -> Result<(&'s str, &'s str)> {
    let parts = field(call, "function")?;
    if call.kind() != "call" || parts.kind() != "attribute" {
        return Err(SHAPE.into());
    }
    Ok((
        identifier(s.get(field(parts, "object")?))?,
        public(s.get(field(parts, "attribute")?))?,
    ))
}

fn options<'s>(
    s: &Source<'s>,
    g: &mut Evidence,
    class: Node<'_>,
    name: Option<&str>,
) -> Result<Vec<&'s str>> {
    let Some(name) = name else { return Ok(vec![]) };
    public(name)?;
    let body = field(class, "body")?;
    let id = g.one(
        "class options",
        nodes(body, "identifier").filter(|n| s.get(*n) == name && tail::declares(*n)),
    )?;
    let stmt = id
        .parent()
        .and_then(|p| p.parent())
        .filter(|n| n.parent() == Some(body))
        .ok_or(SHAPE)?;
    let (_, value) = tail::assignment(stmt).ok_or(SHAPE)?;
    if !s.is(value, "function", "dict") {
        return Err("expected a class dictionary of named options".into());
    }
    children(field(value, "arguments")?)
        .into_iter()
        .map(|arg| {
            if arg.kind() != "keyword_argument"
                || !matches!(
                    field(arg, "value")?.kind(),
                    "integer" | "true" | "false" | "none" | "string"
                )
            {
                return Err("use literal options in the class".into());
            }
            public(s.get(field(arg, "name")?))
        })
        .collect()
}

// A loop must run. Borrowing an arbitrary context manager here could
// make a failing assertion disappear before unittest sees it.
fn outer(s: &Source<'_>, g: &mut Evidence, class: Node<'_>, stmt: Node<'_>) -> Result<()> {
    if stmt.kind() == "for_statement" {
        let values = field(stmt, "right")?;
        if field(stmt, "left")?.kind() != "identifier"
            || !matches!(values.kind(), "tuple" | "list")
            || !(1..=12).contains(&values.named_child_count())
            || !children(values).iter().all(|n| {
                matches!(n.kind(), "integer" | "string" | "none" | "true" | "false")
                    && nodes(*n, "interpolation").next().is_none()
            })
        {
            return Err("borrow a nonempty, literal set of test parameters".into());
        }
        return Ok(());
    }
    let clause = stmt.named_child(0).ok_or(SHAPE)?;
    if clause.kind() != "with_clause" {
        return Err(SHAPE.into());
    }
    for item in children(clause) {
        let context = field(item, "value")?;
        if context.kind() == "call" && s.is(context, "function", "self.subTest") {
            continue;
        }
        if context.kind() != "as_pattern"
            || context
                .named_child(0)
                .is_none_or(|n| s.get(n) != "TemporaryDirectory()")
            || api::imported(s, g, "TemporaryDirectory", class.start_byte())? != "tempfile"
        {
            return Err("only borrow subtests and temporary directories around the setup".into());
        }
        public(s.get(field(context, "alias")?))?;
    }
    Ok(())
}

impl Spec {
    pub(in crate::operations::regression) fn setup<'s>(
        &self,
        s: &Source<'s>,
        g: &mut Evidence,
        class: Node<'_>,
    ) -> Result<Setup<'s>> {
        let source = tail::method(s, g, class, public(&self.from)?)?;
        if !self.from.starts_with("test_")
            || !s.is(source, "parameters", "(self)")
            || s.indent(source)? != "    "
            || source.byte_range().len() > 16_384
        {
            return Err("borrow a small sibling test with standard indentation".into());
        }
        let mut block = field(source, "body")?;
        let start = s.line(source)?.start;
        let mut indent = "        ".to_owned();
        // Optional finite parameter loop and local context managers.
        // These must enclose the setup, not run before it as extra actions.
        let (store_stmt, create, client) = loop {
            let stmt = block.named_child(0).ok_or(SHAPE)?;
            if indent.len() > 24
                || s.indent(stmt)? != indent
                || !(s.get(stmt).starts_with("with ") || s.get(stmt).starts_with("for "))
            {
                return Err(SHAPE.into());
            }
            if let Ok((call, as_name)) = context(stmt) {
                if attrs(s, call).is_ok() {
                    break (stmt, call, as_name);
                }
            }
            outer(s, g, class, stmt)?;
            if stmt.child_by_field_name("alternative").is_some() {
                return Err(SHAPE.into());
            }
            block = field(stmt, "body")?;
            indent.push_str("    ");
        };
        let (factory, create_method) = attrs(s, create)?;
        let store = public(s.get(client))?;
        let parameters = children(field(create, "arguments")?);
        let [path, rest @ ..] = parameters.as_slice() else {
            return Err(SHAPE.into());
        };
        if path.kind() == "keyword_argument"
            || path.kind().ends_with("splat")
            || rest.iter().any(|p| p.kind() != "keyword_argument")
        {
            return Err(SHAPE.into());
        }
        let create_options = rest
            .iter()
            .map(|n| public(s.get(field(*n, "name")?)))
            .collect::<Result<_>>()?;
        let inside = field(store_stmt, "body")?;
        let seed_tx = inside.named_child(0).ok_or(SHAPE)?;
        let (begin, handle) = context(seed_tx)?;
        let (owner, tx) = attrs(s, begin)?;
        let writer = public(s.get(handle))?;
        let [check] = children(field(begin, "arguments")?)[..] else {
            return Err(SHAPE.into());
        };
        let expected = public(s.get(field(check, "name")?))?;
        let state = field(check, "value")?;
        let version = public(s.get(field(state, "attribute")?))?;
        let [write] = children(field(seed_tx, "body")?)[..] else {
            return Err(SHAPE.into());
        };
        let (target, seed) = tail::assignment(write).ok_or(SHAPE)?;
        let revision = public(s.get(target))?;
        let (batch, insert) = attrs(s, seed)?;
        let [key, data] = children(field(seed, "arguments")?)[..] else {
            return Err(SHAPE.into());
        };
        let prefix = &s.text[start..s.line(store_stmt)?.start];
        if owner != store
            || !s.is(state, "object", store)
            || writer != batch
            || check.kind() != "keyword_argument"
            || [store, writer, revision, "self"]
                .into_iter()
                .collect::<BTreeSet<_>>()
                .len()
                != 4
            || ![key, data].iter().all(|n| {
                matches!(n.kind(), "string" | "integer")
                    && nodes(*n, "interpolation").next().is_none()
            })
            || !s.get(seed).ends_with(')')
            || s.get(seed).contains('\n')
            || seed_tx.start_position().row != store_stmt.start_position().row + 1
            || write.start_position().row != seed_tx.start_position().row + 1
            || s.indent(seed_tx)? != format!("{indent}    ")
            || s.indent(write)? != format!("{indent}        ")
            || prefix.contains('#')
            || nodes(source, "identifier").any(|n| {
                let id = s.get(n);
                id.starts_with("_rollback_")
                    || id == "self"
                        && n.start_byte() >= start
                        && n.parent().is_none_or(|p| p.kind() != "parameters")
                        && tail::declares(n)
            })
        {
            return Err(SHAPE.into());
        }
        let headers = prefix.split_once('\n').ok_or(SHAPE)?.1;
        let suffix = &s.text[path.end_byte()..create.end_byte()];
        let prefix = format!("{headers}{indent}_rollback_path = {}\n{indent}with {factory}.{create_method}(_rollback_path{suffix} as {store}:",s.get(*path));
        Ok(Setup {
            prefix,
            indent,
            factory,
            create: create_method,
            create_options,
            store,
            tx,
            writer,
            insert,
            expected,
            version,
            revision,
            key: s.get(key),
            seed: s.get(seed),
            begin: s.get(begin),
            options: options(s, g, class, self.using.as_deref())?,
        })
    }
}
