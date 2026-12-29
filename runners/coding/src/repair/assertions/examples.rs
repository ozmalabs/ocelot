//! Resolve a direct pytest or unittest function, and import the exercised
//! name from exactly one supplied module. Never execute an example here.
use super::*;

pub(super) struct Example<'n> {
    pub src: &'n Source<'n>,
    pub body: Node<'n>,
    pub passed: bool,
    test: &'n str,
    path: &'n str,
}

impl Example<'_> {
    pub(super) fn fact(&self, n: Node<'_>, relation: &'static str, reached: usize) -> Fact {
        Fact {
            test: self.test.into(),
            file: self.path.into(),
            line: n.start_position().row + 1,
            relation,
            passed: self.passed,
            reached,
        }
    }
}

pub(super) fn module_import(s: &Source<'_>, name: &str) -> bool {
    let root = name.split('.').next().unwrap_or(name);
    let Some(binding) =
        one(nodes(s.root(), "identifier").filter(|&n| s.get(n) == root && python_declaration(n)))
    else {
        return false;
    };
    nodes(s.root(), "wildcard_import").next().is_none()
        && binding
            .parent()
            .and_then(|n| n.parent())
            .is_some_and(|n| n.parent() == Some(s.root()) && s.get(n) == format!("import {name}"))
}

// An arbitrary method named assertEqual cannot establish a comparison.
// Require a direct unittest class with no local assertion implementations.
fn framework(s: &Source<'_>, class: Node<'_>) -> bool {
    let direct = s.is(class, "superclasses", "(unittest.TestCase)") && module_import(s, "unittest");
    let imported_base =
        s.is(class, "superclasses", "(TestCase)") && imported(s, "TestCase") == Some("unittest");
    (direct || imported_base)
        && class.parent() == Some(s.root())
        && !nodes(class, "identifier").any(|id| {
            let key = s.get(id);
            (key.starts_with("assert") || matches!(key, "__getattr__" | "__getattribute__"))
                && (python_declaration(id)
                    || id.parent().is_some_and(|p| {
                        p.kind() == "attribute"
                            && p.parent()
                                .is_some_and(|n| n.child_by_field_name("left") == Some(p))
                    }))
        })
}

fn function<'n>(s: &'n Source<'_>, class: Option<&str>, name: &str) -> Option<Node<'n>> {
    if !name.starts_with("test") {
        return None;
    }
    let owner = if let Some(cls) = class {
        let cls = hierarchy::class(s, s.root(), cls)?;
        if !framework(s, cls) {
            return None;
        }
        cls.child_by_field_name("body")?
    } else {
        s.root()
    };
    let f = one(children(owner)
        .into_iter()
        .filter(|&f| s.is(f, "name", name)))?;
    if f.kind() != "function_definition" || !s.get(f).starts_with("def ") {
        return None;
    }
    if class.is_some() {
        if f.child_by_field_name("parameters")?
            .named_child(0)
            .is_none_or(|n| s.get(n) != "self")
            || nodes(f.child_by_field_name("body")?, "identifier").any(|n| {
                s.get(n) == "self"
                    && python_declaration(n)
                    && enclosing(n, "function_definition") == Some(f)
            })
        {
            return None;
        }
    } else if nodes(f, "identifier").any(|n| s.get(n) == "self") {
        return None;
    }
    if nodes(f, "call").any(|n| s.is(n, "function", "pytest.raises")) && !module_import(s, "pytest")
    {
        return None;
    }
    s.check_reachable(f).ok()?;
    f.child_by_field_name("body")
}

fn resolve<'n>(s: &'n Source<'_>, file: &str, check: &str) -> Option<Node<'n>> {
    let module = file.strip_suffix(".py")?;
    if let Some((path, qualified)) = check.split_once("::") {
        if path != file {
            return None;
        }
        let (owner, member) = qualified
            .split_once("::")
            .map_or((None, qualified), |(c, m)| (Some(c), m));
        return function(s, owner, member);
    }
    let (name, qualified) = check.split_once('.')?;
    let (class, member) = qualified.split_once('.')?;
    if name != module {
        return None;
    }
    function(s, Some(class), member)
}

impl Suite {
    pub(super) fn collect<T>(
        &self,
        tests: &[(String, bool)],
        mut read: impl FnMut(&Example<'_>) -> Option<T>,
    ) -> Option<Vec<T>> {
        let mut claims = vec![];
        let mut remaining = tests.iter().filter(|(_, passed)| !*passed).count();
        for file in &self.files {
            let s = Source::snapshot(&file.path, &file.text).ok()?;
            for (test, passed) in tests {
                let Some(body) = resolve(&s, &file.path, test) else {
                    continue;
                };
                if let Some(value) = read(&Example {
                    src: &s,
                    body,
                    passed: *passed,
                    test,
                    path: &file.path,
                }) {
                    if !passed {
                        remaining = remaining.checked_sub(1)?;
                    }
                    claims.push(value);
                }
            }
        }
        (remaining == 0 && !claims.is_empty()).then_some(claims)
    }
}

// Resolve one explicit import followed by at most one direct re-export.
// An alias, wildcard, conflicting binding or missing module rules it out.
pub(super) fn imported<'s>(s: &Source<'s>, class: &str) -> Option<&'s str> {
    let binding =
        one(nodes(s.root(), "identifier")
            .filter(|&id| s.get(id) == class && python_declaration(id)))?;
    let item = binding.parent()?;
    let import = item.parent()?;
    if item.kind() != "dotted_name"
        || import.kind() != "import_from_statement"
        || import.parent() != Some(s.root())
        || s.get(item) != class
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return None;
    }
    Some(s.get(import.child_by_field_name("module_name")?))
}

impl Suite {
    pub(super) fn library<'a>(&self, ctx: &'a Context<'_>, module: &str) -> Option<&'a str> {
        let name = self.prefix.replace('/', ".") + module;
        if module.split('.').any(|p| identifier(p).is_err()) {
            return None;
        }
        forward::import_path(ctx, "", &name)
    }

    pub(super) fn source<'a>(
        &self,
        ctx: &'a Context<'_>,
        s: &Source<'_>,
        class: &str,
    ) -> Option<&'a str> {
        let entry = self.library(ctx, imported(s, class)?)?;
        let origin = Source::snapshot(entry, ctx.files[entry]).ok()?;
        let path = if hierarchy::class(&origin, origin.root(), class).is_some() {
            entry
        } else {
            let module = imported(&origin, class)?;
            if module.starts_with('.') {
                forward::import_path(ctx, entry, module)?
            } else {
                self.library(ctx, module)?
            }
        };
        let production = Source::snapshot(path, ctx.files[path]).ok()?;
        let owner = hierarchy::class(&production, production.root(), class)?;
        if owner.parent() != Some(production.root())
            || production.check_reachable(owner).is_err()
            || nodes(production.root(), "wildcard_import").next().is_some()
            || nodes(production.root(), "identifier").any(|n| {
                production.get(n) == class && python_declaration(n) && n.parent() != Some(owner)
            })
        {
            return None;
        }
        Some(path)
    }
}

pub(super) fn expression<'n>(n: Node<'n>, kind: &str) -> Option<Node<'n>> {
    let value = n.named_child(0)?;
    (n.kind() == "expression_statement" && n.named_child_count() == 1 && value.kind() == kind)
        .then_some(value)
}

pub(super) fn equal<'n>(s: &Source<'_>, stmt: Node<'n>) -> Option<(Node<'n>, Node<'n>)> {
    let pair = if stmt.kind() == "assert_statement" && stmt.named_child_count() == 1 {
        let check = stmt.named_child(0)?;
        if check.kind() != "comparison_operator"
            || check.child_count() != 3
            || s.get(check.child(1)?) != "=="
        {
            return None;
        }
        check
    } else {
        let invoke = expression(stmt, "call")?;
        if !s.is(invoke, "function", "self.assertEqual") {
            return None;
        }
        invoke.child_by_field_name("arguments")?
    };
    let [a, b] = children(pair)[..] else {
        return None;
    };
    Some((a, b))
}

pub(super) fn fresh<'s>(s: &Source<'s>, stmt: Node<'_>) -> Option<(&'s str, &'s str)> {
    let assign = expression(stmt, "assignment")?;
    let start = assign.child_by_field_name("right")?;
    if !s.is(start, "arguments", "()") {
        return None;
    }
    Some((
        id(s, assign.child_by_field_name("left")?)?,
        id(s, start.child_by_field_name("function")?)?,
    ))
}

pub(super) fn field_path<'s>(
    s: &Source<'s>,
    mut node: Node<'_>,
    root: &str,
) -> Option<Vec<&'s str>> {
    let mut parts = vec![];
    while node.kind() == "attribute" {
        let name = id(s, node.child_by_field_name("attribute")?)?;
        if parts.len() >= 8 || name.starts_with('_') {
            return None;
        }
        parts.push(name);
        node = node.child_by_field_name("object")?;
    }
    parts.reverse();
    (!parts.is_empty() && id(s, node)? == root).then_some(parts)
}
