//! Bind the state that appears when hashing a tuple to its lazy cache.
//! Keep user attributes, and require evidence for both branches before
//! touching a private separator that participates in tuple equality.
use super::*;
use examples::{equal, expression, imported, module_import};

pub(super) fn requested(summary: &str) -> bool {
    let lower = summary.trim_end_matches('.').to_ascii_lowercase();
    let text = lower
        .strip_prefix("fix #")
        .and_then(|s| s.split_once(": "))
        .filter(|(n, _)| !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit()))
        .map_or(lower.as_str(), |(_, s)| s);
    let Some((verb, what)) = text.split_once(' ') else {
        return false;
    };
    if !matches!(verb, "fix" | "repair" | "support" | "implement") {
        return false;
    }
    let (operation, object) = what.split_once(" of ").unwrap_or((what, ""));
    matches!(
        operation,
        "pickling" | "pickling/unpickling" | "pickle round trips" | "pickle round trip"
    ) && matches!(object, "" | "keys" | "cache keys" | "tuples" | "tuple keys")
}

pub(super) fn diagnostic(reading: &Reading) -> bool {
    reading.failed.iter().all(|name| {
        reading.diagnostics.get(name).is_some_and(|text| {
            matches!(
                text.as_str(),
                "AssertionError: 1 != 0" | "AssertionError: 0 != 1"
            ) || text.starts_with("AssertionError: assert 1 == 0")
        })
    })
}

struct Case {
    path: String,
    build: String,
    keywords: bool,
    fact: Fact,
}

fn value(s: &Source<'_>, node: Node<'_>, builder: &str) -> Option<bool> {
    if node.kind() != "call" || !s.is(node, "function", builder) {
        return None;
    }
    let mut keywords = false;
    for arg in children(node.child_by_field_name("arguments")?) {
        let literal = if arg.kind() == "keyword_argument" {
            keywords = true;
            arg.child_by_field_name("value")?
        } else {
            arg
        };
        if !matches!(
            literal.kind(),
            "string" | "integer" | "none" | "true" | "false"
        ) || nodes(literal, "interpolation").next().is_some()
        {
            return None;
        }
    }
    Some(keywords)
}

fn matches_pair(s: &Source<'_>, stmt: Node<'_>, left: &str, right: &str) -> bool {
    equal(s, stmt).is_some_and(|(a, b)| {
        let (a, b) = (s.get(a), s.get(b));
        (a == left && b == right) || (a == right && b == left)
    })
}

fn measured<'s>(s: &Source<'s>, stmt: Node<'_>, read: &str) -> Option<&'s str> {
    let set = expression(stmt, "assignment")?;
    if !s.is(set, "right", read) {
        return None;
    }
    id(s, set.child_by_field_name("left")?)
}

fn cycle<'n>(s: &Source<'_>, body: Node<'n>, build: &str) -> Option<(Node<'n>, bool)> {
    let statements = code(body);
    let step = match statements.as_slice() {
        [import, step]
            if s.get(*import) == "import pickle"
                && one(nodes(s.root(), "identifier")
                    .filter(|&n| s.get(n) == "pickle" && python_declaration(n)))
                .and_then(|n| n.parent()?.parent())
                    == Some(*import) =>
        {
            *step
        }
        [step] if module_import(s, "pickle") => *step,
        _ => return None,
    };
    let item = id(s, step.child_by_field_name("left")?)?;
    let inputs = step.child_by_field_name("right")?;
    if step.kind() != "for_statement"
        || step.child_by_field_name("alternative").is_some()
        || !matches!(inputs.kind(), "tuple" | "list")
        || item == build
    {
        return None;
    }
    let kinds = children(inputs)
        .into_iter()
        .map(|arg| value(s, arg, build))
        .collect::<Option<BTreeSet<_>>>()?;
    if !kinds.contains(&false) {
        return None;
    }
    let [fresh, calc, cached, load, cleared, same, again] =
        code(step.child_by_field_name("body")?)[..]
    else {
        return None;
    };
    let original = measured(s, calc, &format!("hash({item})"))?;
    let copy = measured(s, load, &format!("pickle.loads(pickle.dumps({item}))"))?;
    let count = |n, x, v| {
        matches_pair(s, n, &format!("len({x}.__dict__)"), v)
            || (unbound(s, "vars") && matches_pair(s, n, &format!("len(vars({x}))"), v))
    };
    if [item, original, copy, build, "pickle"]
        .into_iter()
        .collect::<BTreeSet<_>>()
        .len()
        != 5
        || !count(fresh, item, "0")
        || !count(cached, item, "1")
        || !count(cleared, copy, "0")
        || !matches_pair(s, same, item, copy)
        || !matches_pair(s, again, original, &format!("hash({copy})"))
    {
        return None;
    }
    Some((cleared, kinds.contains(&true)))
}

fn working<'n>(s: &Source<'_>, body: Node<'n>, build: &str) -> Option<(Node<'n>, bool)> {
    // Prefer a comparison exercising the extra keyword branch, if present.
    code(body)
        .into_iter()
        .filter_map(|stmt| {
            let (a, b) = equal(s, stmt)?;
            if s.get(a) != s.get(b) || !s.is(a, "function", "hash") {
                return None;
            }
            let [input] = children(a.child_by_field_name("arguments")?)[..] else {
                return None;
            };
            Some((stmt, value(s, input, build)?))
        })
        .max_by_key(|(_, keywords)| *keywords)
}

fn witness(ctx: &Context<'_>, suite: &Suite, e: &Example<'_>) -> Option<Case> {
    let s = e.src;
    if !unbound(s, "hash") || !unbound(s, "len") {
        return None;
    }
    let f = e.body.parent()?;
    let params = children(f.child_by_field_name("parameters")?);
    let (build, module, export) = match params.as_slice() {
        [_, param] | [param] if param.kind() == "default_parameter" => {
            let name = id(s, param.child_by_field_name("name")?)?;
            let target = s.get(param.child_by_field_name("value")?);
            let (module, export) = target.rsplit_once('.')?;
            if !module_import(s, module) {
                return None;
            }
            (name, module, export)
        }
        [] | [_] => {
            let direct = one(nodes(e.body, "call")
                .filter_map(|c| {
                    let name = id(s, c.child_by_field_name("function")?)?;
                    Some((name, imported(s, name)?))
                })
                .collect::<BTreeSet<_>>()
                .into_iter())?;
            (direct.0, direct.1, direct.0)
        }
        _ => return None,
    };
    if nodes(e.body, "identifier").any(|n| s.get(n) == build && python_declaration(n)) {
        return None;
    }
    let path = suite.library(ctx, module)?;
    let (at, keywords, relation) = if e.passed {
        let (at, keywords) = working(s, e.body, build)?;
        (
            at,
            keywords,
            "equal hashes from matching construction arguments",
        )
    } else {
        let (at, keywords) = cycle(s, e.body, build)?;
        (
            at,
            keywords,
            "an empty restored cache with equal contents and recomputed hash",
        )
    };
    Some(Case {
        path: path.into(),
        build: identifier(export).ok()?.into(),
        keywords,
        fact: e.fact(at, relation, 0),
    })
}

// object() has no stable identity after reconstruction. A private,
// importable type is itself a stable identity, including across processes.
fn separator(s: &Source<'_>, marker: &str) -> Option<Edit> {
    if !marker.starts_with('_')
        || marker.trim_matches('_').is_empty()
        || !unbound(s, "object")
        || nodes(s.root(), "identifier")
            .filter(|&n| s.get(n) == marker)
            .count()
            != 2
    {
        return None;
    }
    let name = format!("{marker}_separator");
    if nodes(s.root(), "identifier").any(|n| s.get(n) == name) {
        return None;
    }
    let assignment = one(children(s.root()).into_iter().filter_map(|stmt| {
        let set = expression(stmt, "assignment")?;
        (s.is(set, "left", marker) && s.is(set, "right", "(object(),)")).then_some(set)
    }))?;
    s.check_reachable(assignment).ok()?;
    Some(Edit::replace(
        assignment,
        format!("class {name}:\n    pass\n\n\n{marker} = ({name},)").replace('\n', newline(s)),
    ))
}

fn production<'s>(
    s: &Source<'s>,
    name: &str,
    keywords: bool,
) -> Option<(&'s str, usize, Option<Edit>)> {
    let f = one(children(s.root())
        .into_iter()
        .filter(|&n| s.is(n, "name", name)))?;
    if f.kind() != "function_definition"
        || !s.get(f).starts_with("def ")
        || nodes(s.root(), "identifier")
            .any(|n| s.get(n) == name && python_declaration(n) && n.parent() != Some(f))
    {
        return None;
    }
    s.check_reachable(f).ok()?;
    let params = children(f.child_by_field_name("parameters")?);
    let args = identifier(s.get(*params.first()?).strip_prefix('*')?).ok()?;
    let [statement] = code(f.child_by_field_name("body")?)[..] else {
        return None;
    };
    let (base, named) = match params.as_slice() {
        [_] if !keywords => (statement, None),
        [_, kw] if keywords && statement.kind() == "if_statement" => {
            let kw = identifier(s.get(*kw).strip_prefix("**")?).ok()?;
            if !s.is(statement, "condition", kw) {
                return None;
            }
            let alternate = statement.child_by_field_name("alternative")?;
            if alternate.kind() != "else_clause" {
                return None;
            }
            let [plain] = code(alternate.child_by_field_name("body")?)[..] else {
                return None;
            };
            let [special] = code(statement.child_by_field_name("consequence")?)[..] else {
                return None;
            };
            (plain, Some((kw, special)))
        }
        _ => return None,
    };
    let call = base.named_child(0)?;
    let owner = id(s, call.child_by_field_name("function")?)?;
    if s.get(base) != format!("return {owner}({args})") {
        return None;
    }
    let Some((kw, special)) = named else {
        return Some((owner, base.start_position().row + 1, None));
    };
    if !unbound(s, "sum") || !unbound(s, "sorted") {
        return None;
    }
    let start = format!("return {owner}({args} + sum(sorted({kw}.items()), ");
    let marker = identifier(s.get(special).strip_prefix(&start)?.strip_suffix("))")?).ok()?;
    Some((
        owner,
        special.start_position().row + 1,
        Some(separator(s, marker)?),
    ))
}

fn cache(s: &Source<'_>, cls: Node<'_>, name: &str) -> Option<(String, usize)> {
    if !s.is(cls, "superclasses", "(tuple)")
        || !unbound(s, "tuple")
        || !unbound(s, "vars")
        || nodes(s.root(), "identifier")
            .any(|n| s.get(n) == name && python_declaration(n) && n.parent() != Some(cls))
    {
        return None;
    }
    let hash = method(s, cls, "__hash__")?;
    let read = match children(hash.child_by_field_name("parameters")?).as_slice() {
        [_] => "tuple.__hash__",
        [_, param] if s.is(*param, "value", "tuple.__hash__") => {
            id(s, param.child_by_field_name("name")?)?
        }
        _ => return None,
    };
    let [first, guard, finish] = code(hash.child_by_field_name("body")?)[..] else {
        return None;
    };
    let get = expression(first, "assignment")?;
    let local = id(s, get.child_by_field_name("left")?)?;
    let field = identifier(
        s.get(get.child_by_field_name("right")?)
            .strip_prefix("self.")?,
    )
    .ok()?;
    if field.ends_with("__")
        || guard.kind() != "if_statement"
        || !s.is(guard, "condition", &format!("{local} is None"))
        || guard.child_by_field_name("alternative").is_some()
        || s.get(finish) != format!("return {local}")
    {
        return None;
    }
    let [write] = code(guard.child_by_field_name("consequence")?)[..] else {
        return None;
    };
    let store = expression(write, "assignment")?;
    if !s.is(store, "left", &format!("self.{field}"))
        || !s.is(store, "right", &format!("{local} = {read}(self)"))
    {
        return None;
    }
    let body = code(cls.child_by_field_name("body")?);
    let init = one(body.iter().filter_map(|&stmt| {
        let set = expression(stmt, "assignment")?;
        (s.is(set, "left", field) && s.is(set, "right", "None")).then_some(stmt)
    }))?;
    if body.iter().any(|&stmt| {
        stmt != hash
            && stmt != init
            && !(stmt.kind() == "function_definition"
                && (s.is(stmt, "name", "__add__") || s.is(stmt, "name", "__radd__"))
                && nodes(stmt, "assignment").next().is_none())
    }) {
        return None;
    }
    let stem = name.trim_start_matches('_');
    let key = if field.starts_with("__") && !stem.is_empty() {
        format!("_{stem}{field}")
    } else {
        field.to_string()
    };
    Some((key, write.start_position().row + 1))
}

pub(super) fn derive(ctx: &Context<'_>, suite: &Suite, tests: &[(String, bool)]) -> Option<Plan> {
    let examples = suite.collect(tests, |e| witness(ctx, suite, e))?;
    let failed = examples.iter().find(|c| !c.fact.passed)?;
    let path = failed.path.clone();
    let matches = |case: &Case| {
        case.path == path && case.build == failed.build && case.keywords == failed.keywords
    };
    if examples.iter().any(|c| !c.fact.passed && !matches(c)) {
        return None;
    }
    let mut control = examples
        .iter()
        .find(|c| c.fact.passed && matches(c))?
        .fact
        .clone();
    let s = Source::snapshot(&path, ctx.files[path.as_str()]).ok()?;
    let (name, reached, separator) = production(&s, &failed.build, failed.keywords)?;
    let owner = hierarchy::class(&s, s.root(), name)?;
    let (key, write) = cache(&s, owner, name)?;
    let method=insert_method(&s,owner,&format!("    def __getstate__(self):\n        state = vars(self).copy()\n        state.pop('{key}', None)\n        return state"))?;
    let mut facts = examples
        .iter()
        .filter(|c| !c.fact.passed)
        .map(|c| {
            let mut fact = c.fact.clone();
            fact.reached = write;
            fact
        })
        .collect::<Vec<_>>();
    control.reached = reached;
    facts.push(control);
    let mut edits = vec![method];
    let rule = if let Some(marker) = separator {
        for c in examples.iter().filter(|c| !c.fact.passed) {
            let mut fact = c.fact.clone();
            fact.relation = "the restored tuple must include the same keyword separator";
            fact.reached = reached;
            facts.push(fact);
        }
        edits.push(marker);
        "omit the derived tuple cache and preserve separator identity"
    } else {
        "omit the derived tuple cache while retaining other state"
    };
    let proof = Proof {
        owner: name.into(),
        member: "__getstate__",
        rule,
        digest: suite.digest.clone(),
        facts,
    };
    Some(Plan {
        path,
        proof,
        operation: "infer_transient_tuple_state",
        edits,
    })
}
