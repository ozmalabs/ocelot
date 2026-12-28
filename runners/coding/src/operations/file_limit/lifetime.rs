//! Follow the instance constructed by a local import to a pair of calls
//! bracketing a single yield. Only matching normal and failure cleanup
//! paths authorize introducing state on the writer.
use super::*;
use std::path::Path;
use tree_sitter::Node;

#[derive(PartialEq, Eq)]
pub(super) struct Route {
    pub acquire: String,
    pub release: String,
    receiver: String,
}

pub(in crate::operations) fn statements(suite: Node<'_>) -> Vec<Node<'_>> {
    children(suite)
        .into_iter()
        .filter(|s| !s.is_extra())
        .collect()
}

fn only<'n>(mut iter: impl Iterator<Item = Node<'n>>, what: &str) -> Result<Node<'n>> {
    let Some(n) = iter.next().filter(|_| iter.next().is_none()) else {
        return Err(format!("expected one {what}"));
    };
    Ok(n)
}

pub(in crate::operations) fn member_import<'n>(
    s: &'n Source<'_>,
    name: &str,
    module: &str,
) -> Result<Node<'n>> {
    let id = only(
        nodes(s.root(), "identifier").filter(|&id| s.get(id) == name && tail::declares(id)),
        name,
    )?;
    let import = enclosing(id, "import_from_statement")
        .ok_or_else(|| format!("expected import of {name}"))?;
    if !s.is(import, "module_name", module) || id.parent().and_then(|p| p.parent()) != Some(import)
    {
        return Err(format!("expected {name} from {module}"));
    }
    Ok(import)
}

struct Workspace<'n> {
    method: Node<'n>,
    opening: Node<'n>,
    args: Node<'n>,
    route: Route,
}

fn conditional<'n>(s: &'n Source<'_>, statement: Node<'n>) -> Result<(&'n str, &'n str, Node<'n>)> {
    let expected = "expected a single conditional writer call";
    if statement.kind() != "if_statement" || children(statement).len() != 2 {
        return Err(expected.into());
    }
    let receiver = field(statement, "condition")?;
    if !s.is(receiver, "object", "self") {
        return Err(expected.into());
    }
    let body = statements(field(statement, "consequence")?);
    let [expr] = body.as_slice() else {
        return Err(expected.into());
    };
    let Some(call) = expr
        .named_child(0)
        .filter(|n| n.kind() == "call" && expr.kind() == "expression_statement")
    else {
        return Err(expected.into());
    };
    let target = field(call, "function")?;
    if !s.is(target, "object", s.get(receiver)) {
        return Err(expected.into());
    }
    Ok((
        s.get(receiver),
        s.get(field(target, "attribute")?),
        field(call, "arguments")?,
    ))
}

fn workspace<'n>(
    owner: &str,
    entry: &str,
    option: &str,
    s: &'n Source<'_>,
) -> Result<Workspace<'n>> {
    let c = only(
        nodes(s.root(), "class_definition").filter(|&n| s.is(n, "name", owner)),
        "wrapper class",
    )?;
    let method = only(
        nodes(c, "function_definition").filter(|&n| s.is(n, "name", entry)),
        "workspace",
    )?;
    let Some(decorated) = method.parent().filter(|d| {
        d.kind() == "decorated_definition"
            && d.parent() == c.child_by_field_name("body")
            && d.named_child_count() == 2
            && d.named_child(0)
                .is_some_and(|v| s.get(v) == "@contextmanager")
    }) else {
        return Err("expected a contextmanager instance method".into());
    };
    let import = member_import(s, "contextmanager", "contextlib")?;
    if import.parent() != Some(s.root())
        || import.start_byte() > decorated.start_byte()
        || !s.get(method).starts_with("def ")
        || field(method, "parameters")?
            .named_child(0)
            .is_none_or(|n| s.get(n) != "self")
    {
        return Err("contextmanager or self is not bound".into());
    }
    let body = statements(field(method, "body")?);
    let [.., opening, protected] = body.as_slice() else {
        return Err("missing workspace lifetime".into());
    };
    if protected.kind() != "try_statement" {
        return Err("expected a protected workspace".into());
    }
    let yielded = only(
        nodes(method, "yield").filter(|n| n.is_named()),
        "workspace yield",
    )?;
    if yielded.parent().and_then(|v| v.parent()) != Some(field(*protected, "body")?) {
        return Err("expected a direct workspace yield".into());
    }
    let cleanup = only(
        children(*protected)
            .into_iter()
            .filter(|n| n.kind() == "finally_clause"),
        "workspace finally",
    )?;
    let block = only(
        children(cleanup)
            .into_iter()
            .filter(|n| n.kind() == "block"),
        "cleanup suite",
    )?;
    let closing = statements(block);
    let Some((last, preceding)) = closing.split_last() else {
        return Err("missing writer cleanup".into());
    };
    if preceding.iter().any(|&stmt| {
        stmt.named_child(0).is_none_or(|n| {
            n.kind() != "assignment"
                || !s.is(n, "right", "None")
                || !n
                    .child_by_field_name("left")
                    .is_some_and(|lhs| s.is(lhs, "object", "self"))
        })
    }) {
        return Err("unresolved effects before writer cleanup".into());
    }
    let (receiver, acquire, args) = conditional(s, *opening)?;
    let (other, release, close_args) = conditional(s, *last)?;
    if receiver != other
        || acquire == release
        || s.get(close_args) != "()"
        || !(s.get(args) == "()" || s.get(args) == format!("({option})"))
        || nodes(method, "attribute")
            .filter(|&n| {
                s.is(n, "object", receiver)
                    && (s.is(n, "attribute", acquire) || s.is(n, "attribute", release))
            })
            .count()
            != 2
    {
        return Err("expected matched entry and cleanup calls on one writer".into());
    }
    s.check_reachable(yielded)?;
    Ok(Workspace {
        method,
        opening: *opening,
        args,
        route: Route {
            receiver: receiver.into(),
            acquire: acquire.into(),
            release: release.into(),
        },
    })
}

pub(in crate::operations) fn checked_workspace<'n>(
    s: &'n Source<'_>,
    owner: &str,
    entry: &str,
    option: &str,
) -> Result<(Node<'n>, Node<'n>, String)> {
    let w = workspace(owner, entry, option, s)?;
    if s.get(w.args) == "()" {
        return Err("the workspace does not forward its option".into());
    }
    Ok((w.method, w.opening, w.route.receiver))
}

pub(super) fn bind(limit: &Limit, s: &Source<'_>, caller: &str, delegate: &str) -> Result<Route> {
    let left = Path::new(caller);
    let right = Path::new(delegate);
    if left.parent() != right.parent() {
        return Err("expected a sibling writer module".into());
    }
    let module = right
        .file_stem()
        .and_then(|x| x.to_str())
        .ok_or("missing writer module")?;
    let workspace = workspace(&limit.wrapper, &limit.method, &limit.parameter, s)?;
    let class = enclosing(workspace.method, "class_definition").ok_or("missing owner")?;
    writer_origin(
        s,
        class,
        &workspace.route.receiver,
        &limit.writer,
        &format!(".{}", identifier(module)?),
        &limit.file,
    )?;
    Ok(workspace.route)
}

pub(in crate::operations) fn writer_origin(
    s: &Source<'_>,
    class: Node<'_>,
    owner: &str,
    writer: &str,
    module: &str,
    file: &str,
) -> Result<()> {
    let init = only(
        nodes(class, "function_definition").filter(|&m| s.is(m, "name", "__init__")),
        "owner constructor",
    )?;
    let import = member_import(s, writer, module)?;
    if import.parent() != Some(s.root()) && import.parent() != Some(field(init, "body")?) {
        return Err("select an unconditional relative writer import".into());
    }
    let mut constructed = false;
    for attr in nodes(class, "attribute").filter(|&a| s.get(a) == owner) {
        let parent = attr.parent().ok_or("missing attribute use")?;
        if parent.kind() == "assignment" && parent.child_by_field_name("left") == Some(attr) {
            if enclosing(attr, "function_definition") != Some(init) {
                return Err("writer changes after initialization".into());
            }
            let rhs = field(parent, "right")?;
            if s.get(rhs) == "None" {
                continue;
            }
            if rhs.kind() != "call"
                || !s.is(rhs, "function", writer)
                || import.start_byte() >= rhs.start_byte()
            {
                return Err("writer has an unknown origin".into());
            }
            constructed = true;
        } else if matches!(
            parent.kind(),
            "delete_statement"
                | "pattern_list"
                | "tuple_pattern"
                | "list_pattern"
                | "augmented_assignment"
                | "for_statement"
        ) || s.is(parent, "attribute", file)
        {
            return Err("untracked writer or raw file use in the owner".into());
        }
    }
    if !constructed {
        return Err("could not trace the writer constructor".into());
    }
    Ok(())
}

pub(super) fn caller(steps: &mut Placements<'_, '_>, limit: &Limit, route: &Route) -> Result<()> {
    let s = steps.src;
    let class = tail::owner(s, steps.graph, &limit.wrapper)?;
    tail::method(s, steps.graph, class, "__init__")?;
    let Workspace {
        method,
        opening,
        args,
        ..
    } = workspace(&limit.wrapper, &limit.method, &limit.parameter, s)?;
    let params = field(method, "parameters")?;
    let signature = s.get(params);
    let arguments = children(params);
    if signature.contains(['\n', '#'])
        || signature.ends_with(",)")
        || arguments.iter().any(|p| {
            !matches!(
                p.kind(),
                "identifier" | "default_parameter" | "keyword_separator" | "list_splat_pattern"
            )
        })
    {
        return Err("expected a simple one-line signature without **kwargs".into());
    }
    let key = &limit.parameter;
    let intro = format!(", *, {key}=None");
    let has_keyword_only = arguments
        .iter()
        .any(|p| matches!(p.kind(), "keyword_separator" | "list_splat_pattern"));
    let added = if !has_keyword_only || signature.ends_with(&format!("{intro})")) {
        intro
    } else {
        format!(", {key}=None")
    };
    steps.preceding(params.end_byte() - 1, added);
    let Policy {
        bits,
        invalid,
        unavailable,
        ..
    } = &limit.policy;
    let receiver = &route.receiver;
    steps.before(opening,&format!("if {key} is not None:\n    if type({key}) is not int or not 0 <= {key} < 2**{bits}:\n        raise ValueError('{invalid}')\n    if {receiver} is None:\n        raise ValueError('{unavailable}')"))?;
    steps.preceding(args.end_byte() - 1, key.clone());
    steps.record(args, "forward", receiver)
}

fn acquire<'n>(s: &Source<'_>, route: &Route, start: Node<'n>, file: &str) -> Result<Node<'n>> {
    let body = statements(field(start, "body")?);
    let [.., locked, protected] = body.as_slice() else {
        return Err("expected a protected acquisition".into());
    };
    if protected.kind() != "try_statement"
        || !matches!(
            s.get(*locked)
                .strip_prefix(&format!("fcntl.flock({file}, ")),
            Some("fcntl.LOCK_EX)" | "fcntl.LOCK_EX | fcntl.LOCK_NB)")
        )
    {
        return Err("expected exclusive acquisition followed by try".into());
    }
    let except = only(
        children(*protected)
            .into_iter()
            .filter(|n| n.kind() == "except_clause"),
        "failure handler",
    )?;
    let cleanup = only(
        children(except).into_iter().filter(|n| n.kind() == "block"),
        "failure cleanup",
    )?;
    let expected = format!("self.{}()", route.release);
    if !s.get(except).starts_with("except BaseException:")
        || !matches!(statements(cleanup).as_slice(),
        [close,raise] if s.get(*close)==expected && s.get(*raise)=="raise")
        || nodes(*protected, "finally_clause").next().is_some()
    {
        return Err("acquisition must release and re-raise on failure".into());
    }
    let truncate = only(
        statements(field(*protected, "body")?)
            .into_iter()
            .filter(|n| {
                n.named_child(0).is_some_and(|c| {
                    c.kind() == "call" && s.is(c, "function", &format!("{file}.truncate"))
                })
            }),
        "protected truncate",
    )?;
    let args = field(
        truncate.named_child(0).ok_or("missing truncate")?,
        "arguments",
    )?;
    if !matches!(children(args).as_slice(),[v] if s.is(*v,"object","self")) {
        return Err("expected truncate to a stored offset".into());
    }
    Ok(truncate)
}

pub(super) struct Coverage {
    pub skipped: BTreeSet<String>,
    pub truncate: usize,
    pub acquiring: usize,
    pub releasing: usize,
}

pub(super) fn writer(
    steps: &mut Placements<'_, '_>,
    limit: &Limit,
    route: &Route,
    class: Node<'_>,
) -> Result<Coverage> {
    let s = steps.src;
    let init = tail::method(s, steps.graph, class, "__init__")?;
    let start = tail::method(s, steps.graph, class, &route.acquire)?;
    let end = tail::method(s, steps.graph, class, &route.release)?;
    let file = format!("self.{}", limit.file);
    let param = &limit.parameter;
    let state = &limit.state;
    let guard = &limit.guard;
    let suffix = format!(", {param}=None");
    let params = field(start, "parameters")?;
    if !(s.get(params) == "(self)" || s.get(params) == format!("(self{suffix})"))
        || s.get(field(end, "parameters")?) != "(self)"
        || statements(field(end, "body")?)
            .last()
            .is_none_or(|v| s.get(*v) != format!("fcntl.flock({file}, fcntl.LOCK_UN)"))
    {
        return Err("expected an argument-free writer lifetime ending in an unlock".into());
    }
    let truncate = acquire(s, route, start, &file)?;
    let target = field(
        truncate.named_child(0).ok_or("missing truncate")?,
        "arguments",
    )?;
    let target = s.get(target.named_child(0).ok_or("missing offset")?);
    let reset = format!("self.{state} = None");
    steps.entry(init, &reset)?;
    steps.entry(end, &reset)?;
    steps.record(field(end, "body")?, "reset", state)?;
    steps.before(start,&format!("def {guard}(self, end):\n    if self.{state} is not None and end > self.{state}:\n        raise ValueError('{}')\n",limit.policy.exceeded))?;
    steps.preceding(params.end_byte() - 1, suffix);
    let bound = format!("max(os.fstat({file}.fileno()).st_size, {target})");
    steps.before(
        truncate,
        &format!("self.{state} = {param}\nif {param} is not None:\n    self.{guard}({bound})"),
    )?;
    steps.record(truncate, "truncate", &bound)?;
    let mut skipped = BTreeSet::new();
    for (name, message) in &limit.policy.deny {
        if name == &route.acquire || name == &route.release {
            return Err("cannot disable acquisition or cleanup".into());
        }
        let method = tail::method(s, steps.graph, class, name)?;
        if !nodes(method, "attribute").any(|n| s.get(n) == file)
            || nodes(method, "yield").next().is_some()
        {
            return Err(format!("expected direct non-generator file use in {name}"));
        }
        steps.entry(
            method,
            &format!("if self.{state} is not None:\n    raise ValueError('{message}')"),
        )?;
        steps.record(field(method, "body")?, "deny", state)?;
        skipped.insert(name.clone());
    }
    Ok(Coverage {
        skipped,
        truncate: truncate.start_byte(),
        acquiring: start.start_byte(),
        releasing: end.start_byte(),
    })
}
