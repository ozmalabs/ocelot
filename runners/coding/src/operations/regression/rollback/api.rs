//! Check new calls against the same set of selected live revisions as
//! the test. Never search for a file outside the user's edit scope.
use super::*;
use crate::operations::tail;

pub(super) fn imported<'s>(
    s: &Source<'s>,
    g: &mut Evidence,
    name: &str,
    before: usize,
) -> Result<&'s str> {
    identifier(name)?;
    let id = g.one(
        &format!("import of {name}"),
        nodes(s.root(), "identifier").filter(|n| s.get(*n) == name && tail::declares(*n)),
    )?;
    let module = id
        .parent()
        .and_then(|n| n.parent())
        .filter(|n| {
            n.kind() == "import_from_statement"
                && n.parent() == Some(s.root())
                && n.end_byte() < before
                && id.parent().is_some_and(|m| s.get(m) == name)
        })
        .ok_or("import the factory and helpers directly")?;
    let path = s.get(field(module, "module_name")?);
    if !path.split('.').all(|part| identifier(part).is_ok()) {
        return Err("use absolute imports".into());
    }
    Ok(path)
}

fn decorated<'a>(
    s: &Source<'_>,
    g: &mut Evidence,
    class: Node<'a>,
    name: &str,
    decorator: &str,
) -> Result<Node<'a>> {
    let body = field(class, "body")?;
    let f = g.one(
        &format!("declared method {name}"),
        nodes(body, "function_definition")
            .filter(|n| s.is(*n, "name", name) && enclosing(*n, "class_definition") == Some(class)),
    )?;
    let parent = f.parent().ok_or("expected a method")?;
    if parent.kind() != "decorated_definition"
        || parent.parent() != Some(body)
        || parent.named_child_count() != 2
        || !s.get(f).starts_with("def ")
        || parent.named_child(0).is_none_or(|n| s.get(n) != decorator)
    {
        return Err(format!("expected a method {name} with {decorator}"));
    }
    Ok(f)
}

fn bind(
    s: &Source<'_>,
    f: Node<'_>,
    receiver: Option<&str>,
    mut positional: usize,
    keys: &[&str],
) -> Result<()> {
    let fail = || {
        format!(
            "arguments do not bind to {}",
            f.child_by_field_name("name")
                .map_or("the call", |n| s.get(n))
        )
    };
    let mut kwargs = keys.iter().copied().collect::<BTreeSet<_>>();
    if kwargs.len() != keys.len() {
        return Err(fail());
    }
    let mut params = children(field(f, "parameters")?).into_iter();
    if let Some(first) = receiver {
        if params.next().is_none_or(|n| s.get(n) != first) {
            return Err(fail());
        }
    }
    let mut named = false;
    for p in params {
        let name = match p.kind() {
            "keyword_separator" => {
                named = true;
                continue;
            }
            "identifier" => s.get(p),
            "default_parameter" => s.get(field(p, "name")?),
            _ => return Err(fail()),
        };
        if !named && positional != 0 {
            positional -= 1;
        } else if !kwargs.remove(name) && p.kind() != "default_parameter" {
            return Err(fail());
        }
    }
    if !kwargs.is_empty() || positional != 0 {
        return Err(fail());
    }
    Ok(())
}

impl Setup<'_> {
    pub(in crate::operations::regression) fn locate<'a>(
        &self,
        tests: &Source<'_>,
        g: &mut Evidence,
        class: Node<'_>,
        files: impl Iterator<Item = (&'a str, &'a str)>,
        budget: &mut usize,
    ) -> Result<(&'a str, Source<'a>)> {
        let module = imported(tests, g, self.factory, class.start_byte())?.replace('.', "/");
        let suffix = format!("/{module}");
        let mut candidate = None;
        for (path, text) in files {
            let Some(stem) = path.strip_suffix(".py") else {
                continue;
            };
            if !text.contains(self.factory)
                || !(stem == module
                    || stem.ends_with(&suffix)
                    || stem
                        .rsplit_once('/')
                        .is_some_and(|(dir, _)| dir == module || dir.ends_with(&suffix)))
            {
                continue;
            }
            *budget = budget
                .checked_sub(1)
                .ok_or("narrow the search for the transaction API")?;
            let s = Source::snapshot(path, text)?;
            if nodes(s.root(), "class_definition").any(|n| s.is(n, "name", self.factory)) {
                if candidate.is_some() {
                    return Err("ambiguous transaction API".into());
                }
                candidate = Some((path, s));
            }
        }
        candidate.ok_or_else(|| "include the Python module that declares the imported store".into())
    }
}

impl Spec {
    pub(super) fn validate_api(
        &self,
        tests: &Source<'_>,
        g: &mut Evidence,
        class: Node<'_>,
        setup: &Setup<'_>,
        files: &crate::Contents<'_>,
    ) -> Result<String> {
        let before = class.start_byte();
        let (path, source) = setup.locate(
            tests,
            g,
            class,
            files
                .values()
                .map(|(f, text, _)| (f.path.as_str(), text.as_str())),
            &mut files.len(),
        )?;
        let s = &source;
        let store = g.one(
            "store type",
            nodes(s.root(), "class_definition")
                .filter(|n| s.is(*n, "name", setup.factory) && n.parent() == Some(s.root())),
        )?;
        let create = decorated(s, g, store, setup.create, "@classmethod")?;
        bind(s, create, Some("cls"), 1, &setup.create_options)?;
        let open = decorated(s, g, store, &self.reopen, "@classmethod")?;
        bind(s, open, Some("cls"), 1, &[])?;
        if let Some(check) = &self.verify {
            bind(
                s,
                tail::method(s, g, store, check)?,
                Some("self"),
                0,
                &[setup.expected],
            )?;
        }
        let tx = decorated(s, g, store, setup.tx, "@contextmanager")?;
        bind(s, tx, Some("self"), 0, &[setup.expected])?;
        let produced = g.one(
            "yielded writer",
            nodes(tx, "yield").filter(|n| n.is_named()),
        )?;
        let var = produced
            .named_child(0)
            .filter(|n| n.kind() == "identifier")
            .ok_or("yield a locally constructed transaction writer")?;
        let init = g.one(
            "transaction writer binding",
            nodes(tx, "identifier").filter(|n| s.get(*n) == s.get(var) && tail::declares(*n)),
        )?;
        let called = field(init.parent().ok_or(SHAPE)?, "right")?;
        let args = field(called, "arguments")?;
        let writer = identifier(s.get(field(called, "function")?))?;
        if called.kind() != "call"
            || called.end_byte() > produced.start_byte()
            || args.named_child(0).is_none_or(|n| s.get(n) != "self")
        {
            return Err("expected a transaction owned by this store".into());
        }
        let class = g.one(
            "transaction writer type",
            nodes(s.root(), "class_definition")
                .filter(|n| s.is(*n, "name", writer) && n.parent() == Some(s.root())),
        )?;
        let put = tail::method(s, g, class, setup.insert)?;
        bind(
            s,
            put,
            Some("self"),
            2,
            &self.seed.keys().map(String::as_str).collect::<Vec<_>>(),
        )?;
        bind(s, put, Some("self"), self.stage.len(), &[])?;
        let mut kwargs = setup.options.clone();
        kwargs.push(setup.expected);
        kwargs.extend(self.kwargs.keys().map(String::as_str));
        let reject = tail::method(s, g, class, &self.reject)?;
        bind(s, reject, Some("self"), 1 + self.args.len(), &kwargs)?;
        let init = tail::method(s, g, class, "__init__")?;
        if !nodes(init, "assignment").any(|n| s.is(n, "left", &format!("self.{}", self.pending))) {
            return Err("the writer must initialize the pending mapping".into());
        }
        if let Some(db) = &self.sqlite {
            let origin = imported(tests, g, &db.key, before)?.replace('.', "/");
            let stem = path.strip_suffix(".py").ok_or(SHAPE)?;
            if !(stem == origin || stem.ends_with(&format!("/{origin}")))
                || !nodes(store, "attribute")
                    .any(|n| s.is(n, "object", "self") && s.is(n, "attribute", &db.connection))
            {
                return Err("check the connection and key function in the store module".into());
            }
            let function = g.one(
                "key factory",
                nodes(s.root(), "function_definition")
                    .filter(|n| s.is(*n, "name", &db.key) && n.parent() == Some(s.root())),
            )?;
            bind(s, function, None, db.args.len(), &[])?;
        }
        g.observe(
            "CodeTransactionWriter",
            &[
                ("path", path),
                ("store", setup.factory),
                ("transaction", setup.tx),
                ("writer", writer),
                ("stage", setup.insert),
                ("reject", &self.reject),
                ("pending", &self.pending),
            ],
        )?;
        Ok(sha(s.text))
    }
}
