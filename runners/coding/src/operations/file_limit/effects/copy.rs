//! A counted stream copy is a write even though its syscall occurs
//! outside the class. Recover the contract from a simple read loop.
use super::*;

pub(super) fn bounded(s: &Source<'_>, name: &str) -> Result<()> {
    let fail = || format!("cannot establish a byte count for {name}");
    let defs: Vec<_> = nodes(s.root(), "identifier")
        .filter(|&n| s.get(n) == name && tail::declares(n))
        .collect();
    let [id] = defs.as_slice() else {
        return Err(fail());
    };
    let def = id
        .parent()
        .filter(|n| n.kind() == "function_definition" && n.parent() == Some(s.root()))
        .ok_or_else(fail)?;
    let params = children(field(def, "parameters")?);
    let [src, dst, amount] = params.as_slice() else {
        return Err(fail());
    };
    if params.iter().any(|n| n.kind() != "identifier") {
        return Err(fail());
    }
    let amount = s.get(*amount);
    let to = s.get(*dst);
    let from = s.get(*src);
    let loops = nodes(def, "while_statement").collect::<Vec<_>>();
    let [repeat] = loops.as_slice() else {
        return Err(fail());
    };
    if repeat.parent() != def.child_by_field_name("body") || !s.is(*repeat, "condition", amount) {
        return Err(fail());
    }
    let body = statements(field(*repeat, "body")?);
    let [read, middle @ .., update] = body.as_slice() else {
        return Err(fail());
    };
    let (data, rhs) = tail::assignment(*read).ok_or_else(fail)?;
    let data = s.get(data);
    if !s.is(rhs, "function", &format!("{from}.read"))
        || s.get(*update) != format!("{amount} -= len({data})")
    {
        return Err(fail());
    }
    let args = children(field(rhs, "arguments")?);
    let [length] = args.as_slice() else {
        return Err(fail());
    };
    if s.get(*length) != amount
        && !(s.is(*length, "function", "min")
            && matches!(children(field(*length,"arguments")?).as_slice(),[count,size] if s.get(*count)==amount && size.kind()=="integer" && s.get(*size)!="0"))
    {
        return Err(fail());
    }
    let mut writes = 0;
    for id in nodes(def, "identifier") {
        match s.get(id) {
            a if a == amount
                && tail::declares(id)
                && id
                    .parent()
                    .is_none_or(|v| v.kind() != "parameters" && v.parent() != Some(*update)) =>
            {
                return Err(fail())
            }
            a if a == data
                && tail::declares(id)
                && id.parent().and_then(|v| v.parent()) != Some(*read) =>
            {
                return Err(fail())
            }
            a if a == to && id != *dst => {
                let use_at = id.parent().ok_or_else(fail)?;
                if s.get(use_at) == format!("{to} is not None")
                    && use_at.parent().is_some_and(|p| p.kind() == "if_statement")
                {
                    continue;
                }
                let output = call_for(use_at).ok_or_else(fail)?;
                let stmt = statement(s, output)?;
                if s.get(output) != format!("{to}.write({data})")
                    || !middle.iter().any(|&v| {
                        v == stmt
                            || v.kind() == "if_statement"
                                && v.child_by_field_name("consequence") == stmt.parent()
                    })
                {
                    return Err(fail());
                }
                writes += 1;
            }
            _ => {}
        }
    }
    if writes != 1
        || nodes(def, "continue_statement").next().is_some()
        || nodes(def, "yield").next().is_some()
        || nodes(s.root(), "identifier")
            .any(|n| matches!(s.get(n), "min" | "len") && tail::declares(n))
    {
        return Err(fail());
    }
    Ok(())
}
