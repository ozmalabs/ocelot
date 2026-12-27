//! Adapt a local setup to test the boundary between a rejected operation
//! and the surrounding transaction. Catch at both levels so a failure in
//! setup, a sibling write or cleanup cannot pass as the intended error.
mod api;
mod fixture;

use super::{literal, public, BTreeMap, Deserialize, Evidence, Node, Value};
use crate::{operations::tail, sha, source::*, Contents};
use fixture::{Setup, SHAPE};
use std::collections::BTreeSet;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Spec {
    from: String,
    #[serde(default)]
    seed: BTreeMap<String, Value>,
    stage: Vec<Value>,
    reject: String,
    #[serde(default)]
    args: Vec<Value>,
    #[serde(default)]
    kwargs: BTreeMap<String, Value>,
    using: Option<String>,
    raises: [String; 2],
    pending: String,
    reopen: String,
    verify: Option<String>,
    sqlite: Option<Sqlite>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Sqlite {
    connection: String,
    table: String,
    key: String,
    args: Vec<Value>,
}

fn arguments(args: &[Value]) -> Result<String> {
    if args.len() > 8 {
        return Err("at most eight literal arguments".into());
    }
    Ok(args
        .iter()
        .map(|arg| literal(arg, 0))
        .collect::<Result<Vec<_>>>()?
        .join(", "))
}

fn keywords(options: &BTreeMap<String, Value>) -> Result<String> {
    if options.len() > 8 {
        return Err("at most eight keyword arguments".into());
    }
    let mut text = String::new();
    for (key, value) in options {
        text.push_str(&format!(", {}={}", public(key)?, literal(value, 0)?));
    }
    Ok(text)
}

impl Spec {
    fn validate(&self, s: &Source<'_>, class: Node<'_>) -> Result<()> {
        let [error, message] = &self.raises;
        if !matches!(
            error.as_str(),
            "ValueError" | "RuntimeError" | "LookupError" | "OSError"
        ) || message.is_empty()
            || message.len() > 256
            || message.chars().any(char::is_control)
            || self.stage.is_empty()
        {
            return Err(
                "supply a sibling write and a specific, ordinary exception and message".into(),
            );
        }
        for name in [&self.pending, &self.reopen, &self.reject]
            .into_iter()
            .chain(&self.verify)
        {
            public(name)?;
        }
        if let Some(db) = &self.sqlite {
            public(&db.connection)?;
            public(&db.table)?;
            identifier(&db.key)?;
            if db.key.starts_with("__") {
                return Err("expected a named record helper".into());
            }
        }
        let names = ["set", "dict", "len", "str", "tuple", error];
        if nodes(s.root(), "wildcard_import").next().is_some()
            || nodes(s.root(), "identifier").any(|n| names.contains(&s.get(n)) && tail::declares(n))
            || nodes(class, "identifier").any(|n| {
                matches!(s.get(n), "assertEqual" | "assertIs" | "assertRaises") && tail::declares(n)
            })
        {
            return Err("a binding shadows a builtin or an assertion used by the test".into());
        }
        Ok(())
    }

    pub(super) fn render(
        &self,
        s: &Source<'_>,
        g: &mut Evidence,
        class: Node<'_>,
        name: &str,
        files: &Contents<'_>,
    ) -> Result<String> {
        self.validate(s, class)?;
        let setup = self.setup(s, g, class)?;
        let api = self.validate_api(s, g, class, &setup, files)?;
        let Setup {
            prefix,
            indent,
            factory,
            store,
            writer,
            insert,
            expected,
            version,
            revision,
            key,
            seed,
            begin,
            ..
        } = setup;
        let [error, message] = &self.raises;
        let message = literal(&Value::String(message.clone()), 0)?;
        let mut text = format!("def {name}(self):\n{prefix}");
        let mut line = |depth: usize, body: String| {
            text.push_str(&format!("\n{indent}{}{body}", "    ".repeat(depth)));
        };
        let write = seed
            .strip_suffix(')')
            .ok_or(SHAPE)?
            .trim_end()
            .trim_end_matches(',');
        line(1, format!("with {begin} as {writer}:"));
        line(2, format!("{revision} = {write}{})", keywords(&self.seed)?));
        line(1, format!("_rollback_version = {store}.{version}"));
        if let Some(db) = &self.sqlite {
            line(
                1,
                format!(
                    "_rollback_before = tuple({store}.{}.iterdump())",
                    db.connection
                ),
            );
            line(
                1,
                format!("_rollback_query = 'SELECT * FROM \"{}\"'", db.table),
            );
        }
        line(1, "_rollback_error = None".into());
        line(
            1,
            format!("with self.assertRaises({error}) as _rollback_failure:"),
        );
        line(2, format!("with {begin} as {writer}:"));
        line(3, format!("{writer}.{insert}({})", arguments(&self.stage)?));
        line(
            3,
            format!("_rollback_staged = dict({writer}.{})", self.pending),
        );
        line(3, "self.assertEqual(len(_rollback_staged), 1)".into());
        if let Some(db) = &self.sqlite {
            line(
                3,
                format!(
                    "_rollback_rows = set({store}.{}.execute(_rollback_query))",
                    db.connection
                ),
            );
        }
        let mut args = key.to_owned();
        if !self.args.is_empty() {
            args.push_str(&format!(", {}", arguments(&self.args)?));
        }
        let mut options = format!("{expected}={revision}{}", keywords(&self.kwargs)?);
        if let Some(attr) = &self.using {
            options.push_str(&format!(", **self.{attr}"));
        }
        line(3, "try:".into());
        line(4, format!("{writer}.{}(", self.reject));
        line(5, format!("{args}, {options}"));
        line(4, ")".into());
        line(3, format!("except {error} as _rollback_exc:"));
        line(4, "_rollback_error = _rollback_exc".into());
        line(
            4,
            format!(
                "self.assertEqual({writer}.{}, _rollback_staged)",
                self.pending
            ),
        );
        if let Some(db) = &self.sqlite {
            line(
                4,
                format!(
                    "_rollback_added = set({store}.{}.execute(_rollback_query)) - _rollback_rows",
                    db.connection
                ),
            );
            line(4, "self.assertEqual(len(_rollback_added), 1)".into());
            line(
                4,
                format!("_rollback_key = {}({})[0]", db.key, arguments(&db.args)?),
            );
            line(
                4,
                "self.assertEqual({row[0] for row in _rollback_added}, {_rollback_key})".into(),
            );
        }
        line(4, "raise".into());
        line(
            1,
            "self.assertIs(_rollback_failure.exception, _rollback_error)".into(),
        );
        line(
            1,
            format!("self.assertEqual(str(_rollback_error), {message})"),
        );
        line(
            0,
            format!("with {factory}.{}(_rollback_path) as {store}:", self.reopen),
        );
        line(
            1,
            format!("self.assertEqual({store}.{version}, _rollback_version)"),
        );
        if let Some(db) = &self.sqlite {
            line(
                1,
                format!(
                    "self.assertEqual(tuple({store}.{}.iterdump()), _rollback_before)",
                    db.connection
                ),
            );
        }
        if let Some(check) = &self.verify {
            line(1, format!("{store}.{check}({expected}=_rollback_version)"));
        }
        g.operands(&sha(&format!("{api}\0{text}")), None)?;
        g.observe(
            "CodeRollbackTest",
            &[
                ("test", name),
                ("from", &self.from),
                ("error", error),
                ("version", version),
                ("pending", &self.pending),
                ("reopen", &self.reopen),
                ("table", self.sqlite.as_ref().map_or("", |db| &db.table)),
            ],
        )?;
        Ok(text)
    }
}
