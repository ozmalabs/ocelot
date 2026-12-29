//! Preserve the connection between a callback's inputs and the tuple
//! used to distinguish instances of that operation.
use super::*;
use crate::source::ungroup;

pub(in crate::repair::invariants) struct Request<'s> {
    words: Vec<&'s str>,
}

pub(in crate::repair::invariants) fn parse(ticket: &str) -> Option<Request<'_>> {
    let heading = ticket.lines().next()?;
    let words: Vec<_> = heading
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .filter(|w| !w.is_empty())
        .collect();
    let mentions = |choices: &[&str]| {
        words
            .iter()
            .any(|w| choices.iter().any(|c| c.eq_ignore_ascii_case(w)))
    };
    (mentions(&["include", "use", "add", "incorporate"])
        && mentions(&["key", "keys", "hash", "identity", "identities"])
        && !mentions(&[
            "exclude",
            "only",
            "never",
            "not",
            "except",
            "skip",
            "keep",
            "don",
            "avoid",
            "or",
            "without",
            "ignore",
            "unchanged",
            "remove",
            "drop",
            "omit",
        ]))
    .then_some(Request { words })
}

struct Operation<'s, 'n> {
    name: &'s str,
    factory: &'s str,
    field: &'s str,
    option: &'s str,
    default: &'s str,
    result: Node<'n>,
    key: Node<'n>,
    use_line: usize,
}

fn operation<'s, 'n>(s: &Source<'s>, f: Node<'n>) -> Option<Operation<'s, 'n>> {
    let name = s.get(f.child_by_field_name("name")?);
    let [_, _, setting] = children(f.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    let default = setting.child_by_field_name("value")?;
    if !matches!(
        default.kind(),
        "integer" | "true" | "false" | "none" | "string"
    ) || nodes(default, "interpolation").next().is_some()
    {
        return None;
    }
    let input = stable_parameter(s, f, 1)?;
    let option = stable_parameter(s, f, 2)?;
    let [callback, result] = statements(f)?[..] else {
        return None;
    };
    if callback.kind() != "function_definition"
        || !scope(s, f, Some(callback))
        || !plain_scope(s, callback)
        || result.kind() != "return_statement"
        || children(callback.child_by_field_name("parameters")?).len() != 1
    {
        return None;
    }
    simple(s, result)?;
    let item = stable_parameter(s, callback, 0)?;
    let call = result.named_child(0)?;
    let factory = state::member(s, call.child_by_field_name("function")?)?;
    let [func, key] = children(call.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    if !s.is(callback, "name", s.get(func)) || key.kind() != "tuple" {
        return None;
    }
    let [tag, member, arg] = children(key)[..] else {
        return None;
    };
    let field = state::member(s, member)?;
    let mark = s.get(tag).chars().next()?;
    if !matches!(mark, '\'' | '"')
        || s.get(tag).strip_prefix(mark)?.strip_suffix(mark)? != name
        || s.get(arg) != input
        || key.child_count() != 7
    {
        return None;
    }
    // A mention of the option in a docstring, guard or a different call
    // cannot explain the behavior of this returned operation.
    let body = callback.child_by_field_name("body")?;
    let use_site = unique(nodes(body, "call").filter(|call| {
        let Some(args) = call.child_by_field_name("arguments") else {
            return false;
        };
        let args = children(args);
        args.len() == 3
            && [item, input, option]
                .iter()
                .all(|v| args.iter().any(|&a| s.get(a) == *v))
            && enclosing(*call, "return_statement").is_some()
    }))?;
    Some(Operation {
        name,
        factory,
        field,
        option,
        default: s.get(default),
        result,
        key,
        use_line: line(use_site),
    })
}

// Require the factory to forward the two independent inputs in their
// original roles. A helper may wrap the callback to prepare its input.
fn factory_return<'n>(s: &Source<'_>, f: Node<'n>) -> Option<Node<'n>> {
    let action = stable_parameter(s, f, 1)?;
    let key = stable_parameter(s, f, 2)?;
    let body = f.child_by_field_name("body")?;
    let ret = unique(
        nodes(body, "return_statement").filter(|&r| enclosing(r, "function_definition") == Some(f)),
    )?;
    if ret.parent() != Some(body) {
        return None;
    }
    let output = ret.named_child(0)?;
    let fields = match output.kind() {
        "tuple" => output,
        "call" => output.child_by_field_name("arguments")?,
        _ => return None,
    };
    let [worker, token] = children(fields)[..] else {
        return None;
    };
    let token = ungroup(token);
    if !(s.get(token) == key
        || token.kind() == "conditional_expression"
            && token.named_child_count() == 3
            && s.get(token.named_child(0)?) == key
            && token.named_child(2)?.kind() == "none")
    {
        return None;
    }
    if s.get(worker) != action {
        let wrapper = unique(
            suite(body)
                .into_iter()
                .filter(|n| n.kind() == "function_definition"),
        )?;
        let name = s.get(wrapper.child_by_field_name("name")?);
        if !plain_scope(s, wrapper)
            || !nodes(wrapper, "call")
                .any(|n| s.is(n, "function", action) && enclosing(n, "return_statement").is_some())
            || !nodes(body, "identifier")
                .all(|n| s.get(n) != name || !python_declaration(n) || n.parent() == Some(wrapper))
        {
            return None;
        }
        if s.get(worker) != name {
            let arg = worker.child_by_field_name("parameters")?;
            let call = worker.child_by_field_name("body")?;
            if worker.kind() != "lambda"
                || arg.named_child_count() != 1
                || arg.named_child(0)?.kind() != "identifier"
                || s.get(arg) == name
                || !s.is(call, "function", name)
                || s.get(one_arg(call)?) != s.get(arg)
            {
                return None;
            }
        }
    }
    Some(ret)
}

impl Request<'_> {
    pub(in crate::repair::invariants) fn derive(
        &self,
        s: &Source<'_>,
        ret: Node<'_>,
    ) -> Option<Rewrite> {
        if ret.kind() != "return_statement" {
            return None;
        }
        let owner = enclosing(ret, "function_definition")?;
        let methods = owner.parent()?;
        let class = methods.parent()?;
        if class.kind() != "class_definition"
            || class.parent()? != s.root()
            || s.get(class).len() > 65536
        {
            return None;
        }
        let primary = operation(s, owner)?;
        if primary.result != ret
            || !self.words.contains(&primary.option)
            || !self.words.contains(&primary.name)
        {
            return None;
        }
        let factory = state::method(s, methods, primary.factory)?;
        let output = factory_return(s, factory)?;
        let mut supports = vec![("factory return", line(output))];
        let mut edits = vec![];
        let mut names = vec![];
        for f in nodes(methods, "function_definition")
            .filter(|&n| enclosing(n, "function_definition").is_none())
        {
            let name = s.get(f.child_by_field_name("name")?);
            if !self.words.contains(&name) {
                continue;
            }
            if state::method(s, methods, name)? != f || names.len() == 5 {
                return None;
            }
            let op = operation(s, f)?;
            if op.factory != primary.factory
                || op.field != primary.field
                || op.option != primary.option
                || op.default != primary.default
            {
                return None;
            }
            names.push(name);
            supports.extend([
                ("callback uses option", op.use_line),
                ("operation key", line(op.key)),
            ]);
            let prefix = s.get(op.key).strip_suffix(')')?.trim_end();
            edits.push(Edit::replace(op.key, format!("{prefix}, {})", op.option)));
        }
        (edits.len() >= 2).then(|| Rewrite {
            rule: "include_operation_options",
            value: format!("{} in {}", primary.option, names.join("/")),
            line: line(ret),
            supports,
            edits,
        })
    }
}
