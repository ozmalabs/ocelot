//! Follow one named pub use through a child module. Only files in the
//! supplied snapshots can participate. Every intermediate route is read
//! and checked again, including the module path and build conditions.
use super::*;
use tree_sitter::Node;

pub(super) fn offers(s: &Source<'_>, n: Node<'_>, name: &str) -> bool {
    n.kind() == "use_declaration"
        && items::visible(s, n)
        && items::conflict(s, n, name)
        && field(n, "argument")
            .and_then(|arg| group::members(s, arg))
            .is_ok_and(|names| names.iter().any(|x| x == name))
}

#[derive(PartialEq, Eq)]
struct Route {
    module: String,
    line: usize,
    filename: Option<String>,
    guard: Guard,
}

fn route(s: &Source<'_>, name: &str, scope: &Guard) -> Result<Option<Route>> {
    let items = children(s.root());
    let mut declarations = items
        .iter()
        .copied()
        .filter(|&n| items::conflict(s, n, name));
    let Some(n) = declarations.find(|&n| offers(s, n, name)) else {
        return Ok(None);
    };
    if items
        .iter()
        .any(|&other| other != n && items::conflict(s, other, name))
    {
        return Err(format!("ambiguous provider for {name}"));
    }
    let path = s.get(field(field(n, "argument")?, "path")?);
    // crate:: refers to the root, not to a child of this file.
    let module = items::plain(path.strip_prefix("self::").unwrap_or(path))?;
    let (module_guard, filename) = items::module_attributes(s, module)?;
    let guard = items::explicit(s)?.route(module_guard, items::guard(s, n)?)?;
    scope.covers(std::slice::from_ref(&guard))?;
    Ok(Some(Route {
        module: module.to_owned(),
        line: n.start_position().row + 1,
        filename,
        guard,
    }))
}

#[derive(Default)]
pub(super) struct Origins {
    direct: BTreeSet<String>,
    routes: BTreeMap<String, BTreeMap<String, Route>>,
}

impl Origins {
    pub fn resolve(
        files: &Files<'_>,
        provider: &str,
        names: &BTreeSet<String>,
        scope: &Guard,
    ) -> Result<Self> {
        let mut origins = Self::default();
        let s = Source::snapshot(provider, files[provider])?;
        for name in names {
            if let Some(route) = route(&s, name, scope)? {
                let leaf = if let Some(filename) = &route.filename {
                    let dir = &provider[..provider.rfind('/').map_or(0, |i| i + 1)];
                    let path = format!("{dir}{filename}");
                    if !files.contains_key(path.as_str()) {
                        return Err(format!("supply the module {path} to check {name}"));
                    }
                    path
                } else {
                    child(files, provider, &route.module)?.to_string()
                };
                if provider == leaf || is_library(&leaf) {
                    return Err("cyclic module path".into());
                }
                origins
                    .routes
                    .entry(leaf)
                    .or_default()
                    .insert(name.clone(), route);
            } else {
                origins.direct.insert(name.clone());
            }
        }
        Ok(origins)
    }

    pub fn files(&self) -> impl Iterator<Item = &str> {
        self.routes.keys().map(String::as_str)
    }

    pub fn check_leaf(
        &self,
        s: &Source<'_>,
        path: &str,
        scope: &Guard,
        g: &mut Evidence,
    ) -> Result<()> {
        let names = self
            .routes
            .get(path)
            .ok_or("unexpected provider")?
            .keys()
            .cloned()
            .collect();
        items::public(s, &names, path, scope, g)
    }

    pub fn check_provider(
        &self,
        s: &Source<'_>,
        provider: &str,
        scope: &Guard,
        g: &mut Evidence,
    ) -> Result<()> {
        items::public(s, &self.direct, provider, scope, g)?;
        for (path, routes) in &self.routes {
            for (name, origin) in routes {
                if route(s, name, scope)?.as_ref() != Some(origin) {
                    return Err("the intermediate export changed".into());
                }
                let binding = g.reexport(path, &origin.module, name, origin.line, true)?;
                let item = g.public_item(
                    provider,
                    name,
                    "use_declaration",
                    &scope.to_string(),
                    &[(origin.line, origin.guard.to_string())],
                )?;
                g.forwarded_item(item, binding)?;
            }
        }
        Ok(())
    }
}
