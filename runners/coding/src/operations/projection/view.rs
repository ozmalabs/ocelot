//! Mirror the renderer's existing per-item key. Fetch the data only
//! inside the branch that actually emits a control on this surface.
use super::*;

pub(super) fn render(s: &Source<'_>, plan: &Plan, installed: bool) -> Result<Piece> {
    let g = &plan.goal;
    let func = top(s, "function_definition", &g.render)?;
    let channel = &plan.channel.keyword;
    let option = &g.option;
    let callback = g.callback();
    let local = format!("_rows_{option}");
    let params = field(func, "parameters")?;
    let param = one(
        children(params)
            .into_iter()
            .filter(|&p| s.is(p, "name", channel) && s.is(p, "value", "None")),
        "optional input map",
    )?;
    if !children(params)
        .iter()
        .any(|p| p.kind() == "keyword_separator" && p.start_byte() < param.start_byte())
        || !installed
            && nodes(func, "identifier").any(|v| s.get(v) == callback || s.get(v) == local)
        || nodes(func, "string").any(|n| !installed && s.get(n).trim_matches(['\'', '"']) == option)
    {
        return Err("need a free keyword-only callback and output".into());
    }
    let assign = one(
        nodes(func, "assignment").filter(|&n| {
            n.child_by_field_name("left").is_some_and(|l| {
                l.kind() == "subscript"
                    && l.child_by_field_name("value").is_some_and(|call| {
                        call.child_by_field_name("function")
                            .is_some_and(|f| s.is(f, "attribute", "setdefault"))
                            && call
                                .child_by_field_name("arguments")
                                .and_then(|v| v.named_child(0))
                                .is_some_and(|k| {
                                    k.kind() == "string"
                                        && s.get(k).trim_matches(['\'', '"']) == channel
                                })
                    })
            })
        }),
        "numbered display data",
    )?;
    let left = field(assign, "left")?;
    let key = field(left, "subscript")?;
    if !s.is(key, "function", "str") || field(key, "arguments")?.named_child_count() != 1 {
        return Err("expected a stringified item number".into());
    }
    let number = name(
        s,
        field(key, "arguments")?
            .named_child(0)
            .ok_or("missing control number")?,
    )?;
    let target = name(
        s,
        field(field(field(left, "value")?, "function")?, "object")?,
    )?;
    let hint = name(s, field(assign, "right")?)?;
    let branch = enclosing(assign, "if_statement").ok_or("expected a visible-item branch")?;
    let input = name(s, field(branch, "condition")?)?;
    let emitted = field(branch, "consequence")?;
    if !assign
        .parent()
        .is_some_and(|v| v.kind() == "expression_statement" && v.parent() == Some(emitted))
        || !nodes(emitted, "assignment").any(|n| {
            s.is(n, "left", hint)
                && s.is(n, "right", &format!("dict({input})"))
                && n.end_byte() < assign.start_byte()
        })
    {
        return Err("expected a per-item copy before display".into());
    }
    let walk = enclosing(branch, "for_statement").ok_or("missing display loop")?;
    let read = one(
        nodes(walk, "assignment").filter(|&n| s.is(n, "left", input)),
        "indexed adjustment read",
    )?;
    let value = field(read, "right")?;
    let get = field(value, "function")?;
    let source = ungroup(field(get, "object")?);
    let [slot] = children(field(value, "arguments")?)[..] else {
        return Err("expected one lookup key".into());
    };
    let ids = children(slot);
    let index = nodes(field(walk, "left")?, "identifier")
        .map(|v| s.get(v))
        .collect::<Vec<_>>();
    if !s.is(get, "attribute", "get")
        || !s.is(source, "operator", "or")
        || !s.is(source, "left", channel)
        || !s.is(source, "right", "{}")
        || slot.kind() != "tuple"
        || ids.len() != 2
        || ids.iter().any(|id| id.kind() != "identifier")
        || read.end_byte() >= branch.start_byte()
        || index.len() != 3
        || index[2] != number
        || index[1] != s.get(ids[1])
    {
        return Err("expected a two-part slot and the control number from the same loop".into());
    }
    let key_name = s.get(ids[0]);
    if index[0] != key_name
        && !nodes(walk, "if_statement").any(|n| {
            n.end_byte() < read.start_byte()
                && n.child_by_field_name("condition").is_some_and(|test| {
                    test.kind() == "comparison_operator"
                        && test.child_count() == 3
                        && test.child(0).is_some_and(|v| s.get(v) == index[0])
                        && test.child(1).is_some_and(|v| s.get(v) == "!=")
                        && test.child(2).is_some_and(|v| s.get(v) == key_name)
                })
                && n.child_by_field_name("consequence").is_some_and(
                    |b| matches!(statements(b).as_slice(),[n]if n.kind()=="continue_statement"),
                )
        })
    {
        return Err("missing slot alignment in the rendering loop".into());
    }
    s.check_reachable(assign)?;
    let indent = s.indent(assign)?;
    if !indent.bytes().all(|b| b == b' ') || s.line(assign).is_err() {
        return Err("place the display assignment on a separate line".into());
    }
    let pair = s.get(slot);
    let extra=format!("\n{indent}if {callback} is not None:\n{indent}    {local} = {callback}({pair})\n{indent}    if {local} is not None:\n{indent}        {target}.setdefault('{option}', {{}})[str({number})] = {local}");
    Ok(Piece::at(
        assign,
        vec![
            Fragment::before(param.start_byte(), format!("{callback}=None, ")),
            Fragment::after(assign.end_byte(), extra),
        ],
    ))
}
