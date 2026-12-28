//! Follow a new writer created by a sibling export. Bind the optional
//! value to the state already read by its growth check and guard the
//! initialization truncate inside its existing failure handler.
use super::super::file_limit::initialization;
use super::*;
use signature::{count, function, optional, unique_name};

fn bound<'s>(s: &'s Source<'_>, class: Node<'_>, g: &mut Evidence, state: &str) -> Result<&'s str> {
    let mut guards = Vec::new();
    for f in statements(field(class, "body")?)
        .into_iter()
        .filter(|n| n.kind() == "function_definition")
    {
        let [a, b] = children(field(f, "parameters")?)[..] else {
            continue;
        };
        if s.get(a) != "self" || b.kind() != "identifier" {
            continue;
        }
        let [test] = statements(field(f, "body")?)[..] else {
            continue;
        };
        let expected = format!("{state} is not None and {} > {state}", s.get(b));
        if s.is(test, "condition", &expected) && validation::raising(s, test).is_ok() {
            guards.push(f);
        }
    }
    let f = g.one("existing stored length guard", guards)?;
    let name = s.get(field(f, "name")?);
    tail::method(s, g, class, name)?;
    if !name.starts_with('_') || name.starts_with("__") {
        return Err("expected a dedicated private guard".into());
    }
    Ok(name)
}

fn truncate<'n>(
    s: &Source<'_>,
    g: &mut Evidence,
    init: Node<'n>,
    file: &str,
    setting: &str,
) -> Result<(Node<'n>, Node<'n>)> {
    let mut bindings = 0;
    for attr in nodes(init, "attribute").filter(|&a| s.get(a) == file) {
        bindings += usize::from(initialization(s, attr)?);
    }
    if bindings == 0 {
        return Err("constructor does not bind the writer file".into());
    }
    let call = g.one(
        "creation truncate",
        nodes(init, "call").filter(|&n| s.is(n, "function", &format!("{file}.truncate"))),
    )?;
    let [size] = children(field(call, "arguments")?)[..] else {
        return Err("expected one initial size".into());
    };
    let stmt = call
        .parent()
        .filter(|p| p.kind() == "expression_statement")
        .ok_or("expected direct truncate")?;
    let branch = enclosing(stmt, "if_statement").ok_or("missing initialization condition")?;
    if !s.is(size, "object", "self")
        || stmt.parent() != Some(field(branch, "consequence")?)
        || !s.is(branch, "condition", &format!("{setting} is not None"))
    {
        return Err("expected truncate to a stored size when creating a file".into());
    }
    let protected = enclosing(branch, "try_statement").ok_or("unprotected initial truncate")?;
    if protected.parent() != Some(field(init, "body")?)
        || branch.parent() != Some(field(protected, "body")?)
    {
        return Err("constructor cleanup scope is unclear".into());
    }
    let except = g.one(
        "constructor failure cleanup",
        statements(protected)
            .into_iter()
            .filter(|n| n.kind() == "except_clause"),
    )?;
    let cleanup = g.one(
        "close and re-raise",
        statements(except)
            .into_iter()
            .filter(|n| n.kind() == "block"),
    )?;
    if !s.get(except).starts_with("except BaseException:")
        || !matches!(statements(cleanup).as_slice(),[a,b] if s.get(*a)=="self.close()" && s.get(*b)=="raise")
    {
        return Err("constructor must close the file and propagate failure".into());
    }
    s.line(stmt)?;
    Ok((stmt, size))
}

fn constructor(
    steps: &mut Steps<'_, '_>,
    class: Node<'_>,
    file: &str,
    setting: &str,
    label: &str,
) -> Result<()> {
    let s = steps.s;
    let key = &steps.goal.option;
    let init = tail::method(s, steps.graph, class, "__init__")?;
    let state = format!("self._{key}");
    let checker = bound(s, class, steps.graph, &state)?;
    steps.receive(init, label, "self")?;
    optional(s, init, setting, "None")?;
    signature::stable(s, init, setting)?;
    let set = steps.graph.one(
        "initial state",
        nodes(init, "attribute").filter(|&n| s.get(n) == state),
    )?;
    let assignment = set
        .parent()
        .filter(|a| a.kind() == "assignment" && a.child_by_field_name("left") == Some(set))
        .ok_or("missing writer state initialization")?;
    let value = field(assignment, "right")?;
    if assignment.parent().and_then(|n| n.parent()) != Some(field(init, "body")?)
        || s.get(value) != if steps.installed { key } else { "None" }
    {
        return Err("writer state must be assigned exactly once".into());
    }
    let (create, size) = truncate(s, steps.graph, init, file, setting)?;
    if set.end_byte() >= create.start_byte()
        || !nodes(
            create.parent().ok_or("missing creation block")?,
            "assignment",
        )
        .any(|a| a.end_byte() < create.start_byte() && s.is(a, "left", s.get(size)))
    {
        return Err("missing initial size or preexisting limit state".into());
    }
    let predicate = format!("self.{checker}");
    let mut used = false;
    for n in nodes(class, "function_definition").filter(|&f| f != init) {
        if !nodes(n, "attribute").any(|v| s.get(v) == file) {
            continue;
        }
        let checks = nodes(n, "call")
            .filter(|&v| s.is(v, "function", &predicate))
            .collect::<Vec<_>>();
        for call in nodes(n, "call") {
            let func = s.get(field(call, "function")?);
            if func == format!("{file}.write") || func == "os.pwrite" && s.get(call).contains(file)
            {
                if !checks.iter().any(|v| v.end_byte() < call.start_byte()) {
                    return Err("the writer lacks an existing growth check".into());
                }
                used = true;
            }
        }
    }
    if !used {
        return Err("no guarded file growth in the writer".into());
    }
    if !steps.installed {
        steps.edits.push(Edit::replace(value, key));
    }
    count(s, init, checker, usize::from(steps.installed))?;
    let end = s.get(size);
    steps.before(create, &format!("{predicate}({end})"))?;
    steps.graph.option_use(
        key,
        label,
        "bound",
        &format!("{file}.truncate({end}) via {predicate}"),
        create,
    )?;
    steps.accounted(init, 2)
}

pub(super) fn route(
    steps: &mut Steps<'_, '_>,
    writer: &str,
    file: &str,
    export: &str,
) -> Result<()> {
    let s = steps.s;
    let class = tail::owner(s, steps.graph, writer)?;
    unique_name(s, class)?;
    let f = function(s, steps.graph, export)?;
    let params = tail::parameters(s, f)?;
    let [receiver, _, setting, ..] = params.as_slice() else {
        return Err("expected source, destination and setting".into());
    };
    if params.len() != 3 + usize::from(steps.installed) {
        return Err("unexpected export signature".into());
    }
    steps.receive(f, export, receiver)?;
    signature::stable(s, f, setting)?;
    let entry = member_import(s, "closing", "contextlib")?;
    let call = steps.graph.one(
        "new managed writer",
        nodes(f, "call").filter(|&n| s.is(n, "function", writer)),
    )?;
    let args = field(call, "arguments")?;
    let owned = call.parent().ok_or("missing closing arguments")?;
    let closing = owned.parent().ok_or("missing closing call")?;
    if entry.parent() != Some(s.root())
        || statements(owned) != [call]
        || !s.is(closing, "function", "closing")
        || enclosing(caller::managed(closing)?, "function_definition") != Some(f)
        || class.start_byte() > f.start_byte()
    {
        return Err("expected construction under contextlib.closing in the export".into());
    }
    let arg = steps.graph.one(
        "named initialization",
        children(args)
            .into_iter()
            .filter(|&n| n.kind() == "keyword_argument" && s.is(n, "value", setting)),
    )?;
    let parameter = s.get(field(arg, "name")?);
    let label = format!("{writer}.__init__");
    steps.forward(call, export, &label)?;
    steps.accounted(f, 3)?;
    constructor(steps, class, &format!("self.{file}"), parameter, &label)
}
