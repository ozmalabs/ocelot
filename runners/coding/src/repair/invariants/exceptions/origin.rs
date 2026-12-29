//! Resolve a direct declaration or one explicit re-export. A package
//! wildcard must lead to a literal __all__ that includes this symbol.
use super::*;
use crate::repair::forward::import_path;

pub(super) struct Origin<'a> {
    pub path: &'a str,
    pub source: Source<'a>,
    pub exports: Vec<Dependency>,
}

fn receipt(
    path: &str,
    s: &Source<'_>,
    symbol: &str,
    at: Node<'_>,
    kind: &'static str,
) -> Dependency {
    Dependency {
        path: path.into(),
        sha256: crate::sha(s.text),
        symbol: symbol.into(),
        line: line(at),
        kind,
        supports: vec![],
    }
}

fn names(s: &Source<'_>, symbol: &str) -> Option<usize> {
    let id = unique(nodes(s.root(), "identifier").filter(|&n| s.get(n) == "__all__"))?;
    let assign = id.parent()?;
    let list = assign.child_by_field_name("right")?;
    if assign.kind() != "assignment"
        || assign.child_by_field_name("left") != Some(id)
        || assign.parent()?.parent() != Some(s.root())
        || !matches!(list.kind(), "list" | "tuple")
    {
        return None;
    }
    let mut hits = vec![];
    for item in children(list) {
        if item.kind() == "comment" {
            continue;
        }
        if item.kind() != "string" {
            return None;
        }
        if s.get(item) == format!("'{symbol}'") || s.get(item) == format!("\"{symbol}\"") {
            hits.push(line(item));
        }
    }
    unique(hits.into_iter())
}

pub(in crate::repair::invariants) fn declaration<'a>(
    s: &Source<'_>,
    root: Node<'a>,
    symbol: &str,
) -> Option<Node<'a>> {
    let name = unique(nodes(root, "identifier").filter(|&n| {
        s.get(n) == symbol && (python_declaration(n) || enclosing(n, "delete_statement").is_some())
    }))?;
    let def = name.parent()?;
    (matches!(def.kind(), "class_definition" | "function_definition")
        && def.parent() == Some(root)
        && def.child_by_field_name("name") == Some(name))
    .then_some(def)
}

impl<'a> Origin<'a> {
    fn read(ctx: &'a Context<'_>, path: &'a str) -> Option<Self> {
        let text = *ctx.files.get(path)?;
        if text.len() > 512 * 1024 {
            return None;
        }
        let source = Source::snapshot(path, text).ok()?;
        Some(Self {
            path,
            source,
            exports: vec![],
        })
    }

    pub fn locate(ctx: &'a Context<'_>, path: &str, module: &str, symbol: &str) -> Option<Self> {
        let imported = import_path(ctx, path, module)?;
        if imported == path {
            return None;
        }
        let outer = Self::read(ctx, imported)?;
        let s = &outer.source;
        if declaration(s, s.root(), symbol).is_some() {
            if nodes(s.root(), "wildcard_import").next().is_some() {
                return None;
            }
            return Some(outer);
        }
        let mut matches = vec![];
        let mut forwards = 0;
        for stmt in children(s.root())
            .into_iter()
            .filter(|n| n.kind() == "import_from_statement")
        {
            let from = s.get(stmt.child_by_field_name("module_name")?);
            let star = nodes(stmt, "wildcard_import").next().is_some();
            if !star
                && !children(stmt).into_iter().any(|n| {
                    n.kind() == "dotted_name"
                        && stmt.child_by_field_name("module_name") != Some(n)
                        && s.get(n) == symbol
                })
            {
                continue;
            }
            forwards += 1;
            if forwards > 32 {
                return None;
            }
            let through = import_path(ctx, imported, from)?;
            if [path, imported].contains(&through) {
                return None;
            }
            let other = ctx.files.get(through)?;
            if !other.contains(symbol) && star {
                continue;
            }
            let mut inner = Self::read(ctx, through)?;
            let actual = &inner.source;
            if declaration(actual, actual.root(), symbol).is_none() {
                if !star
                    || nodes(actual.root(), "identifier")
                        .any(|n| actual.get(n) == symbol && python_declaration(n))
                {
                    return None;
                }
                continue;
            }
            let mut export = receipt(imported, s, symbol, stmt, "export");
            export.supports.push(("public import", line(stmt)));
            inner.exports.push(export);
            if star {
                let at = names(actual, symbol)?;
                inner.exports.push(Dependency {
                    path: through.into(),
                    sha256: crate::sha(other),
                    symbol: symbol.into(),
                    kind: "export",
                    line: at,
                    supports: vec![("explicit wildcard export", at)],
                });
            }
            matches.push((stmt, inner));
        }
        let (stmt, inner) = unique(matches.into_iter())?;
        if nodes(s.root(), "identifier").any(|id| {
            s.get(id) == symbol
                && (python_declaration(id) || enclosing(id, "delete_statement").is_some())
                && enclosing(id, "import_from_statement") != Some(stmt)
        }) {
            return None;
        }
        Some(inner)
    }

    pub fn definition(&self, symbol: &str) -> Option<Node<'_>> {
        declaration(&self.source, self.source.root(), symbol)
    }

    pub fn proof(
        &self,
        symbol: &str,
        kind: &'static str,
        facts: Vec<(&'static str, usize)>,
    ) -> Option<Vec<Dependency>> {
        let mut proof = receipt(
            self.path,
            &self.source,
            symbol,
            self.definition(symbol)?,
            kind,
        );
        proof.supports = facts;
        let mut routes = vec![proof];
        routes.extend(self.exports.clone());
        Some(routes)
    }
}
