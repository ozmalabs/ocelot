//! Prove that a local call wrapper invokes its first parameter on a
//! prefix of the remaining arguments. Never replace a direct unary call
//! with three unconditional arguments.
use super::*;

pub(super) fn prefix(s: &Source<'_>, symbol: &str, keyword: &str) -> Option<usize> {
    let f = declared(s, symbol)?;
    let [callback, args, kwargs] = children(f.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    if callback.kind() != "identifier"
        || args.kind() != "list_splat_pattern"
        || kwargs.kind() != "dictionary_splat_pattern"
    {
        return None;
    }
    let data = s.get(args.named_child(0)?);
    let options = s.get(kwargs.named_child(0)?);
    let [bound, count, limit, tail] = body(f)?[..] else {
        return None;
    };
    let (size, len) = plain_assignment(bound)?;
    let (arity, read) = plain_assignment(count)?;
    let (stop, clamp) = plain_assignment(limit)?;
    if !s.is(len, "function", "len")
        || s.get(one_arg(len)?) != data
        || !edits::builtin_at(s, "len", len)
        || read.kind() != "conditional_expression"
        || !edits::builtin_at(s, "min", clamp)
        || s.get(clamp) != format!("min([{}, {}])", s.get(size), s.get(arity))
        || tail.kind() != "return_statement"
    {
        return None;
    }
    let [hit, test, _] = children(read)[..] else {
        return None;
    };
    let key = s.get(hit.child_by_field_name("subscript")?);
    if ![format!("'{keyword}'"), format!("\"{keyword}\"")].contains(&key.to_string())
        || !s.is(hit, "value", options)
        || s.get(test) != format!("{key} in {options}")
        || s.get(tail.named_child(0)?) != format!("{}(*{data}[:{}])", s.get(callback), s.get(stop))
    {
        return None;
    }
    let names = [
        s.get(callback),
        data,
        options,
        s.get(size),
        s.get(arity),
        s.get(stop),
    ];
    names
        .iter()
        .enumerate()
        .all(|(i, v)| !names[..i].contains(v))
        .then(|| line(tail))
}
