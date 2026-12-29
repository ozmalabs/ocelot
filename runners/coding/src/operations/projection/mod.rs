//! A bounded optional row provider routed through a claim to a visible
//! item. Keep the inherited constructor and the authority read-only.
//! Every insertion must be uniquely reversible, including after restart.
mod authority;
mod clients;
mod issuer;
mod surface;
mod view;

use super::{
    coordinated::might_define,
    file_limit::{dotted, member_import, statements},
    python_declaration,
    regression::public,
};
use crate::{evidence::Evidence, sha, source::*, words, Contents, Request, Snapshot};
use std::collections::{BTreeMap, BTreeSet};
use substrate_rs::graph::NodeID;
use tree_sitter::Node;

#[derive(serde::Serialize)]
pub(crate) struct Goal {
    readers: Option<clients::Readers>,
    option: String,
    count: usize,
    width: usize,
    label: String,
    value: String,
    issuer: String,
    limits: String,
    host: String,
    entry: String,
    render: String,
    audience: String,
    eligible: String,
    owner: String,
    current: String,
    version: String,
    actor: String,
    endpoint: String,
}

pub(super) fn parse(input: &str) -> Result<Option<Goal>> {
    if !input
        .split_whitespace()
        .next()
        .is_some_and(|n| n.eq_ignore_ascii_case("offer"))
    {
        return Ok(None);
    }
    let mut parts = words(input)?;
    let readers = if let [.., "Use" | "use", "limits", "from", browser, "and", native, "with", guard] =
        parts
            .iter()
            .map(String::as_str)
            .collect::<Vec<_>>()
            .as_slice()
    {
        let readers = clients::Readers {
            browser: public(browser)?.into(),
            native: public(native)?.into(),
            permission: public(guard)?.into(),
        };
        parts.truncate(parts.len() - 8);
        if !matches!(
            parts
                .iter()
                .take(6)
                .map(String::as_str)
                .collect::<Vec<_>>()
                .as_slice(),
            ["offer", _, "of", _, "and", _]
        ) {
            return Err("provide bounds or two readers, never both".into());
        }
        Some(readers)
    } else {
        None
    };
    let terms: Vec<_> = parts.iter().map(String::as_str).collect();
    let [request @ .., "from", source, "via", broker, "to", render, "for", eligible, audience, "under", keeper, "matching", version, "and", target] =
        terms.as_slice()
    else {
        return Err("name the row bound, label length, value, producer, view, renderer, audience, authority and binding identifiers".into());
    };
    let (count, name, label, width, value) = match request {
        ["offer", count, name, "of", label, "up", "to", width, "characters", "and", value]
            if readers.is_none() =>
        {
            (*count, name, label, *width, value)
        }
        ["offer", name, "of", label, "and", value] if readers.is_some() => {
            ("0", name, label, "0", value)
        }
        _ => return Err("provide explicit row and text bounds or name the two readers".into()),
    };
    let (issuer, limits) = dotted(source)?;
    let (host, entry) = dotted(broker)?;
    let (owner, current) = dotted(keeper)?;
    let (actor, endpoint) = dotted(target)?;
    let mut names = BTreeSet::from([
        "self",
        "cls",
        "super",
        "True",
        "False",
        "Exception",
        "list",
        "tuple",
        "None",
        "dict",
        "type",
        "int",
        "str",
        "set",
        "len",
        "getattr",
        "hasattr",
    ]);
    for term in [
        *name, *label, *value, &issuer, &limits, &host, &entry, *render, *audience, &owner,
        &current, *version, &actor, &endpoint,
    ] {
        if !names.insert(public(term)?) {
            return Err("use distinct public names on the projection route".into());
        }
    }
    let bound = |s: &str, max| {
        s.parse::<usize>()
            .ok()
            .filter(|n| (1..=max).contains(n))
            .ok_or("invalid projection bound")
    };
    Ok(Some(Goal {
        readers: readers.clone(),
        option: (*name).into(),
        count: if readers.is_some() {
            0
        } else {
            bound(count, 64)?
        },
        width: if readers.is_some() {
            0
        } else {
            bound(width, 256)?
        },
        label: (*label).into(),
        value: (*value).into(),
        issuer,
        limits,
        host,
        entry,
        render: (*render).into(),
        audience: (*audience).into(),
        eligible: public(eligible)?.to_owned(),
        owner,
        current,
        version: (*version).into(),
        actor,
        endpoint,
    }))
}

fn one<T>(mut options: impl Iterator<Item = T>, label: &str) -> Result<T> {
    options
        .next()
        .filter(|_| options.next().is_none())
        .ok_or_else(|| format!("expected one {label}"))
}

fn top<'n>(s: &'n Source<'_>, kind: &'static str, name: &str) -> Result<Node<'n>> {
    let def = one(
        nodes(s.root(), kind).filter(|&n| s.is(n, "name", name)),
        name,
    )?;
    if def.parent() != Some(s.root())
        || nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "identifier")
            .any(|n| s.get(n) == name && python_declaration(n) && n.parent() != Some(def))
    {
        return Err(format!("ambiguous top-level {name}"));
    }
    s.check_reachable(def)?;
    Ok(def)
}

fn method<'n>(s: &'n Source<'_>, owner: Node<'n>, name: &str) -> Result<Node<'n>> {
    let func = one(
        nodes(owner, "function_definition").filter(|&n| s.is(n, "name", name)),
        name,
    )?;
    if func.parent() != owner.child_by_field_name("body")
        || !s.get(func).starts_with("def ")
        || field(func, "parameters")?
            .named_child(0)
            .is_none_or(|p| s.get(p) != "self")
        || nodes(field(func, "body")?, "identifier")
            .any(|id| s.get(id) == "self" && python_declaration(id))
        || nodes(owner, "assignment").any(|n| s.is(n, "left", name))
    {
        return Err(format!("expected one plain instance method {name}"));
    }
    s.check_reachable(func)?;
    Ok(func)
}

fn stable(s: &Source<'_>, root: Node<'_>, names: &[&str]) -> Result<()> {
    if nodes(root, "identifier").any(|id| names.contains(&s.get(id)) && python_declaration(id)) {
        return Err("a projection name would shadow an existing binding".into());
    }
    Ok(())
}

fn name<'s>(s: &Source<'s>, node: Node<'_>) -> Result<&'s str> {
    if node.kind() != "identifier" {
        return Err("expected a simple name".into());
    }
    identifier(s.get(node))
}

fn module(path: &str) -> Result<String> {
    let stem = path
        .rsplit('/')
        .next()
        .and_then(|f| f.strip_suffix(".py"))
        .ok_or("expected a Python module")?;
    Ok(format!(".{}", identifier(stem)?))
}

fn directory(path: &str) -> &str {
    path.rsplit_once('/').map_or("", |(p, _)| p)
}

#[derive(serde::Serialize)]
struct Scope {
    parent: String,
    owner: String,
    issuer: String,
    host: String,
    view: String,
    base: String,
    clients: Vec<String>,
}
impl Scope {
    fn paths(&self) -> Vec<&str> {
        let mut paths: Vec<&str> = vec![
            &self.parent,
            &self.owner,
            &self.issuer,
            &self.host,
            &self.view,
        ];
        paths.extend(self.clients.iter().map(String::as_str));
        paths
    }
}

impl Goal {
    fn reader(&self) -> String {
        if self.readers.is_some() {
            self.option.clone()
        } else {
            format!("_read_{}", self.option)
        }
    }
    fn callback(&self) -> String {
        format!("_prepare_{}", self.option)
    }
    fn scope<'a>(&self, files: impl Iterator<Item = &'a Snapshot>) -> Result<Scope> {
        let requested = [
            (&self.owner, "class"),
            (&self.issuer, "class"),
            (&self.host, "class"),
            (&self.render, "def"),
        ];
        let mut paths = BTreeMap::new();
        let mut found = BTreeMap::new();
        let mut clients = BTreeMap::new();
        let mut budget = 512usize;
        for file in files {
            if let Some(readers) = &self.readers {
                readers.find(file, &mut clients, &mut budget)?;
            }
            if !file.path.ends_with(".py")
                || file.path.split('/').any(|p| {
                    matches!(p, "test" | "tests" | "vendor" | "fixtures")
                        || p.starts_with("test_")
                        || p.ends_with("_test.py")
                })
            {
                continue;
            }
            paths.insert(file.path.as_str(), file.text.as_str());
            if !requested
                .iter()
                .any(|(n, kind)| might_define(&file.text, kind, n))
            {
                continue;
            }
            budget = budget
                .checked_sub(1)
                .ok_or("narrow the projection workspace")?;
            let s = Source::snapshot(&file.path, &file.text)?;
            for (n, kind) in requested {
                let kind = if kind == "def" {
                    "function_definition"
                } else {
                    "class_definition"
                };
                for item in nodes(s.root(), kind)
                    .filter(|&v| s.is(v, "name", n) && v.parent() == Some(s.root()))
                {
                    s.check_reachable(item)?;
                    if found.insert(n.as_str(), file.path.as_str()).is_some() {
                        return Err(format!("ambiguous projection declaration {n}"));
                    }
                }
            }
        }
        let file = |n: &str| {
            found
                .get(n)
                .copied()
                .ok_or_else(|| format!("missing projection declaration {n}"))
        };
        let issuer = file(&self.issuer)?;
        let s = Source::snapshot(issuer, paths[issuer])?;
        let cls = top(&s, "class_definition", &self.issuer)?;
        let [base] = children(field(cls, "superclasses")?)[..] else {
            return Err("the provider must have one known base".into());
        };
        let base = public(name(&s, base)?)?;
        let import = one(
            nodes(s.root(), "import_from_statement")
                .filter(|&n| children(n).into_iter().any(|p| s.get(p) == base)),
            "imported base",
        )?;
        let source = s.get(field(import, "module_name")?);
        let sibling = identifier(
            source
                .strip_prefix('.')
                .ok_or("use a direct relative base import")?,
        )?;
        member_import(&s, base, source)?;
        let package = directory(issuer);
        let parent = if package.is_empty() {
            format!("{sibling}.py")
        } else {
            format!("{package}/{sibling}.py")
        };
        let scope = Scope {
            issuer: issuer.into(),
            owner: file(&self.owner)?.into(),
            host: file(&self.host)?.into(),
            view: file(&self.render)?.into(),
            parent,
            base: base.into(),
            clients: if let Some(pair) = &self.readers {
                pair.paths(clients)?
            } else {
                vec![]
            },
        };
        let roles = scope.paths();
        if package.is_empty()
            || !paths.contains_key(scope.parent.as_str())
            || roles[..5].iter().any(|p| directory(p) != package)
            || roles.iter().collect::<BTreeSet<_>>().len() != roles.len()
        {
            return Err("supply separate provider, base, owner, caller and renderer modules in the same package".into());
        }
        Ok(scope)
    }

    pub(super) fn request(&self, input: &str, sources: &[Snapshot]) -> Result<Request> {
        let scope = self.scope(sources.iter())?;
        Ok(Request {
            instructions: input.into(),
            sources: sources
                .iter()
                .filter(|f| scope.paths().contains(&f.path.as_str()))
                .cloned()
                .collect(),
        })
    }
}

struct Fragment {
    at: usize,
    text: String,
    before: bool,
}

impl Fragment {
    fn before(at: usize, text: String) -> Self {
        Self {
            at,
            text,
            before: true,
        }
    }
    fn after(at: usize, text: String) -> Self {
        Self {
            at,
            text,
            before: false,
        }
    }
    fn removal(&self, s: &Source<'_>) -> Result<Edit> {
        let error = "partial or changed projection";
        let start = if self.before {
            self.at.checked_sub(self.text.len()).ok_or(error)?
        } else {
            self.at
        };
        let range = start..start + self.text.len();
        if s.text.get(range.clone()) != Some(self.text.as_str()) {
            return Err(error.into());
        }
        Ok(Edit {
            range,
            value: String::new(),
        })
    }
}

struct Piece {
    line: usize,
    insertions: Vec<Fragment>,
}
impl Piece {
    fn at(anchor: Node<'_>, insertions: Vec<Fragment>) -> Self {
        Self {
            line: anchor.start_position().row + 1,
            insertions,
        }
    }
    fn edits(self) -> Vec<Edit> {
        self.insertions
            .into_iter()
            .map(|f| Edit::insert(f.at, f.text))
            .collect()
    }
}

pub(crate) struct Plan {
    goal: Goal,
    scope: Scope,
    digest: String,
    installed: bool,
    constructor: issuer::Constructor,
    lease: authority::Lease,
    channel: surface::Channel,
}

impl Goal {
    pub(super) fn bind(
        mut self,
        graph: &mut Evidence,
        files: &Contents<'_>,
        instruction: &str,
    ) -> Result<Plan> {
        let scope = self.scope(files.values().map(|(f, _, _)| *f))?;
        let ids = scope
            .paths()
            .into_iter()
            .map(|path| {
                files
                    .iter()
                    .find(|(_, (f, _, _))| f.path == path)
                    .map(|(&id, _)| NodeID(id))
                    .ok_or("missing projection file")
            })
            .collect::<std::result::Result<Vec<_>, _>>()?;
        let get = |i: usize| {
            let (f, text, _) = &files[&ids[i].0];
            Source::snapshot(&f.path, text)
        };
        let constructor = issuer::constructor(&get(0)?, &scope, &self)?;
        let lease = authority::inspect(&get(1)?, &self, &scope)?;
        if let Some(pair) = &self.readers {
            let client = clients::inspect(&get(5)?, &self, pair)?;
            let native = clients::inspect(&get(6)?, &self, pair)?;
            let (count, width) = graph.agree_limits(&pair.browser, client, &pair.native, native)?;
            self.count = count;
            self.width = width;
        }
        let provider = get(2)?;
        let installed = nodes(provider.root(), "function_definition")
            .any(|f| provider.is(f, "name", &self.reader()));
        let channel = surface::inspect(&get(3)?, &self, &scope)?;
        let digest = sha(
            &serde_json::to_string(&(&self, &scope, &constructor, &lease, &channel))
                .map_err(|e| e.to_string())?,
        );
        graph.projection(
            &ids,
            instruction,
            &[
                ("option", &self.option),
                ("producer", &self.issuer),
                ("owner", &self.owner),
                ("current", &self.current),
                ("caller", &self.host),
                ("output", &self.render),
                ("audience", &self.eligible),
                ("count", &self.count.to_string()),
                ("width", &self.width.to_string()),
                ("label", &self.label),
                ("value", &self.value),
                ("term", &self.version),
                ("actor", &self.actor),
                ("endpoint", &self.endpoint),
                ("sha256", &digest),
            ],
        )?;
        Ok(Plan {
            goal: self,
            scope,
            digest,
            installed,
            constructor,
            lease,
            channel,
        })
    }
}

impl Plan {
    fn piece(&self, s: &Source<'_>, path: &str, installed: bool) -> Result<Piece> {
        if self.scope.clients.iter().any(|p| p == path) {
            let client = clients::inspect(
                s,
                &self.goal,
                self.goal
                    .readers
                    .as_ref()
                    .ok_or("missing client contract")?,
            )?;
            if (client.0, client.1) != (self.goal.count, self.goal.width) {
                return Err("client limits changed".into());
            }
            return Ok(Piece {
                line: client.2,
                insertions: vec![],
            });
        }
        if path == self.scope.parent {
            let c = issuer::constructor(s, &self.scope, &self.goal)?;
            if c != self.constructor {
                return Err("the inherited signature changed".into());
            }
            return Ok(Piece {
                line: c.line,
                insertions: vec![],
            });
        }
        if path == self.scope.owner {
            let a = authority::inspect(s, &self.goal, &self.scope)?;
            if a != self.lease {
                return Err("the current binding changed".into());
            }
            return Ok(Piece {
                line: a.line,
                insertions: vec![],
            });
        }
        if path == self.scope.issuer {
            issuer::provide(s, self, installed)
        } else if path == self.scope.host {
            surface::route(s, self, installed)
        } else if path == self.scope.view {
            view::render(s, self, installed)
        } else {
            Err("unexpected projection input".into())
        }
    }

    pub(super) fn edits(&self, s: &Source<'_>, path: &str, g: &mut Evidence) -> Result<Vec<Edit>> {
        let installed = self.installed || g.rechecking();
        let piece = self.piece(s, path, installed)?;
        g.projection_site(&self.digest, piece.line)?;
        if !installed || piece.insertions.is_empty() {
            g.operands(&sha(s.text), None)?;
            return Ok(piece.edits());
        }
        let undo = piece
            .insertions
            .iter()
            .map(|f| f.removal(s))
            .collect::<Result<Vec<_>>>()?;
        let original = s.rewrite(undo)?;
        let parsed = Source::snapshot(path, &original)?;
        let expected = self.piece(&parsed, path, false)?;
        if parsed.rewrite(expected.edits())? != s.text {
            return Err("projection did not round-trip".into());
        }
        g.operands(&sha(&original), None)?;
        Ok(vec![])
    }
}
