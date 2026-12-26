//! Small layout operations on an existing Tk view. Require the widget's own
//! selection binding, public display API, toolkit and geometry as evidence.
use super::methods::{reference, statement};
use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

fn class_named<'a>(s: &'a Source<'_>, g: &mut Evidence, name: &str) -> Result<Node<'a>> {
    identifier(name)?;
    g.one(
        &format!("class {name}"),
        nodes(s.root(), "class_definition").filter(|n| s.is(*n, "name", name)),
    )
}

fn arguments(call: Node<'_>) -> Result<Vec<Node<'_>>> {
    Ok(children(field(call, "arguments")?))
}

fn named<'a>(s: &Source<'_>, call: Node<'a>, key: &str) -> Option<Node<'a>> {
    let args = arguments(call).ok()?;
    let mut values = args.iter().filter(|n| s.is(**n, "name", key));
    let value = values.next()?.child_by_field_name("value")?;
    values.next().is_none().then_some(value)
}

pub(super) fn reveal(
    s: &Source<'_>,
    g: &mut Evidence,
    widget: &str,
    handler: &str,
    class: &str,
) -> Result<Vec<Edit>> {
    reference(widget)?;
    identifier(handler)?;
    let view = class_named(s, g, class)?;
    let bind = format!("{widget}.bind");
    let bindings = nodes(view, "call")
        .filter(|n| s.is(*n, "function", &bind) && enclosing(*n, "class_definition") == Some(view))
        .collect::<Vec<_>>();
    let event = |n: Node<'_>, event: &str| {
        arguments(n).is_ok_and(|args| {
            args.len() >= 2
                && matches!(args[0].kind(), "string")
                && s.get(args[0]).trim_matches(['\'', '"']) == event
        })
    };
    let selection = g.one(
        "list selection binding",
        bindings
            .iter()
            .copied()
            .filter(|n| event(*n, "<<ListboxSelect>>")),
    )?;
    let callback = arguments(selection)?[1];
    if !s.is(callback, "object", "self") {
        return Err("expected a bound selection method".into());
    }
    let method = s.get(field(callback, "attribute")?);
    let methods = children(field(view, "body")?);
    let reference = g.one(
        &format!("method {method}"),
        methods
            .iter()
            .copied()
            .filter(|n| n.kind() == "function_definition" && s.is(*n, "name", method)),
    )?;
    g.one(
        "existing selection read",
        nodes(reference, "call")
            .filter(|n| s.is(*n, "function", &format!("{widget}.curselection"))),
    )?;
    g.one(
        "existing scroll method",
        nodes(view, "call").filter(|n| {
            s.is(*n, "function", &format!("{widget}.see"))
                && enclosing(*n, "function_definition").is_some_and(|f| !s.is(f, "name", handler))
        }),
    )?;
    let binding = format!("{bind}(\"<Configure>\", self.{handler})");
    let head = s.indent(reference)?;
    let first = field(reference, "body")?
        .named_child(0)
        .ok_or("missing callback body")?;
    let line = s.indent(first)?;
    let unit = line.strip_prefix(head).ok_or("inconsistent indentation")?;
    let event_type = if s.get(field(reference, "parameters")?).contains(": Any") {
        ": Any"
    } else {
        ""
    };
    let def=format!("def {handler}(self, _event{event_type}) -> None:\n{line}selection = {widget}.curselection()\n{line}if selection:\n{line}{unit}{widget}.see(selection[0])");
    let configure = bindings
        .iter()
        .filter(|n| event(**n, "<Configure>"))
        .collect::<Vec<_>>();
    let existing = nodes(view, "function_definition")
        .filter(|n| s.is(*n, "name", handler))
        .collect::<Vec<_>>();
    if matches!(configure.as_slice(),[c] if s.get(**c)==binding)
        && matches!(existing.as_slice(),[m] if s.get(*m)==def)
    {
        return Ok(vec![]);
    }
    if !configure.is_empty()
        || !existing.is_empty()
        || nodes(view, "identifier").any(|n| s.get(n) == handler)
    {
        return Err("resize already bound or method name occupied".into());
    }
    s.line(selection)?;
    s.line(reference)?;
    Ok(vec![
        Edit::insert(
            selection.end_byte(),
            format!("\n{}{binding}", s.indent(selection)?),
        ),
        Edit::insert(reference.end_byte(), format!("\n\n{head}{def}")),
    ])
}

/// Move two existing labels into a shared horizontal frame, keeping the
/// original left label's grid position. The second label is moved as a node.
pub(super) fn share(
    s: &Source<'_>,
    g: &mut Evidence,
    primary: &str,
    variable: &str,
    frame: &str,
    class: &str,
) -> Result<Vec<Edit>> {
    reference(primary)?;
    reference(variable)?;
    identifier(frame)?;
    let view = class_named(s, g, class)?;
    let assignment = g.one(
        &format!("assignment to {primary}"),
        nodes(view, "assignment").filter(|n| {
            s.is(*n, "left", primary) && enclosing(*n, "class_definition") == Some(view)
        }),
    )?;
    let left = field(assignment, "right")?;
    let factory = field(left, "function")?;
    if !s.is(factory, "attribute", "Label") {
        return Err("expected a toolkit label".into());
    }
    let toolkit = identifier(s.get(field(factory, "object")?))?;
    let parent = *arguments(left)?.first().ok_or("missing parent")?;
    let container = identifier(s.get(parent))?;
    let scope = statement(assignment)?
        .parent()
        .ok_or("no enclosing block")?;
    let local = |n: Node<'_>| enclosing(n, "block") == Some(scope);
    let position = g.one(
        "left grid placement",
        nodes(scope, "call")
            .filter(|n| local(*n) && s.is(*n, "function", &format!("{primary}.grid"))),
    )?;
    let right = g.one(
        &format!("second label for {variable}"),
        nodes(scope, "call").filter(|n| {
            local(*n)
                && s.is(*n, "function", s.get(factory))
                && named(s, *n, "textvariable").is_some_and(|v| s.get(v) == variable)
        }),
    )?;
    let right_parent = *arguments(right)?.first().ok_or("missing second parent")?;
    let right_grid = right
        .parent()
        .filter(|n| s.is(*n, "attribute", "grid"))
        .and_then(|n| n.parent())
        .ok_or("expected an inline grid call")?;
    statement(position)?;
    statement(right_grid)?;
    if left == right
        || s.get(right_parent) != container
        || assignment.end_byte() > position.start_byte()
        || arguments(position)?.len() != 3
        || arguments(right_grid)?.len() != 3
    {
        return Err(
            "expected two independent labels with simple grid options in one parent".into(),
        );
    }
    let layout = |call: Node<'_>, key: &str| {
        named(s, call, key)
            .map(|n| s.get(n).trim_matches(['"', '\'']))
            .unwrap_or("")
    };
    let row = layout(position, "row");
    let col = layout(position, "column");
    if row.parse::<u16>().is_err()
        || col.parse::<u16>().is_err()
        || layout(position, "sticky") != "w"
    {
        return Err("expected a numeric, left-aligned grid cell".into());
    }
    let indent = s.indent(assignment)?;
    let grid = format!("{frame}.grid(row={row}, column={col}, sticky=\"ew\")");
    let weight = format!("{frame}.columnconfigure(0, weight=1)");
    if container == frame {
        let existing = g.one(
            &format!("frame {frame}"),
            nodes(scope, "assignment").filter(|n| local(*n) && s.is(*n, "left", frame)),
        )?;
        let make = field(existing, "right")?;
        if s.is(make, "function", &format!("{toolkit}.Frame"))
            && row == "0"
            && col == "0"
            && layout(right_grid, "row") == "0"
            && layout(right_grid, "column") == "1"
            && layout(right_grid, "sticky") == "e"
            && nodes(scope, "call").any(|n| local(n) && s.get(n) == weight)
            && nodes(scope, "call").any(|n| {
                local(n)
                    && s.is(n, "function", &format!("{frame}.grid"))
                    && layout(n, "sticky") == "ew"
            })
        {
            return Ok(vec![]);
        }
        return Err("partial grid layout".into());
    }
    if nodes(scope, "identifier").any(|n| s.get(n) == frame)
        || layout(right_grid, "column") != col
        || layout(right_grid, "row").parse::<u16>().is_err()
        || layout(right_grid, "row") == row
        || layout(right_grid, "sticky") != "w"
        || right_grid.start_byte() < position.end_byte()
        || nodes(right_grid, "comment").next().is_some()
    {
        return Err("conflicting frame or grid layout".into());
    }
    let declaration = format!(
        "{frame} = {toolkit}.Frame({container})\n{indent}{grid}\n{indent}{weight}\n{indent}"
    );
    let moved = format!(
        "{}{frame}{}.grid(row=0, column=1, sticky=\"e\")",
        &s.text[right.start_byte()..right_parent.start_byte()],
        &s.text[right_parent.end_byte()..right.end_byte()],
    );
    s.line(position)?;
    let mut edits = vec![
        Edit::insert(assignment.start_byte(), declaration),
        Edit::replace(parent, frame),
        Edit::insert(position.end_byte(), format!("\n{indent}{moved}")),
        Edit {
            range: s.line(right_grid)?,
            value: String::new(),
        },
    ];
    for k in ["row", "column"] {
        edits.push(Edit::replace(
            named(s, position, k).ok_or("missing cell")?,
            "0",
        ));
    }
    Ok(edits)
}
