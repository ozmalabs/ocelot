//! Learn how this class charges a branch read from another local reader.
//! A read with a zero level is different: its existing size is known
//! before fetching the bytes, so charge that amount before the call.
use super::{identifier, method, parameters, Evidence, Node, Result, Source, Spec};
use crate::{
    sha,
    source::{children, enclosing, field, nodes},
};

pub(super) struct Model<'a> {
    pub check: &'a str,
    pub source: &'a str,
    pub counter: &'a str,
    pub guard: &'a str,
    pub arity: usize,
    pub preamble: String,
}

fn simple(s: &Source<'_>, n: Node<'_>, expected: &str) -> Result<()> {
    if s.get(n) != expected {
        return Err(format!("expected the reader to use {expected}"));
    }
    Ok(())
}

pub(super) fn learn<'a>(
    s: &'a Source<'a>,
    g: &mut Evidence,
    class: Node<'a>,
    spec: &Spec,
) -> Result<Model<'a>> {
    let example = &spec.read;
    let (owner, name) = example
        .like
        .split_once('.')
        .ok_or("name an example method and its local reader")?;
    identifier(name)?;
    let outer = method(s, g, class, owner)?;
    let reader = g.one(
        "example branch reader",
        nodes(outer, "function_definition").filter(|n| s.is(*n, "name", name)),
    )?;
    let container = reader.parent().ok_or("missing reader scope")?;
    let branch = container.parent().ok_or("missing reader condition")?;
    if branch.kind() != "if_statement"
        || branch.child_by_field_name("consequence") != Some(container)
        || branch.parent() != Some(field(outer, "body")?)
        || branch.child_by_field_name("alternative").is_some()
        || !s.get(reader).starts_with("def ")
    {
        return Err("expected a local reader in a direct conditional".into());
    }
    s.check_reachable(reader)?;
    let parts = children(container);
    let [import, init, function] = parts.as_slice() else {
        return Err("expected an import, counter and reader".into());
    };
    if *function != reader
        || import.kind() != "import_from_statement"
        || import.named_child_count() != 2
    {
        return Err("expected a single imported branch guard".into());
    }
    let guard = identifier(s.get(field(*import, "name")?))?;
    let params = parameters(s, reader)?;
    if !(2..=8).contains(&params.len())
        || children(field(reader, "parameters")?)
            .iter()
            .any(|n| n.kind() != "identifier")
    {
        return Err("expected ordinary positional arguments for branch reads".into());
    }
    let size = example.argument(&params, example.size)?;
    let height = example.argument(&params, example.height)?;
    let statements = children(field(reader, "body")?);
    let [shared, test, fetch, debit, result] = statements.as_slice() else {
        return Err("expected a checked, charged and returned branch read".into());
    };
    let counter = identifier(
        s.get(*shared)
            .strip_prefix("nonlocal ")
            .ok_or("missing nonlocal budget")?,
    )?;
    let allowance = super::plain_assignment(s, *init, counter)?;
    let budget = identifier(s.get(allowance))?;
    if !parameters(s, outer)?.contains(&budget) {
        return Err("the example counter must start from a method parameter".into());
    }
    simple(
        s,
        field(branch, "condition")?,
        &format!("{budget} is not None"),
    )?;
    let check_call = test
        .named_child(0)
        .filter(|n| n.kind() == "call")
        .ok_or("missing budget check")?;
    let check = identifier(s.get(field(check_call, "function")?))?;
    let check_args = children(field(check_call, "arguments")?);
    let [positive, message] = check_args.as_slice() else {
        return Err("expected an edge check with a message".into());
    };
    simple(s, *positive, &format!("{counter} > 0"))?;
    if message.kind() != "string" || nodes(*message, "interpolation").next().is_some() {
        return Err("expected a literal refusal message".into());
    }
    let output = identifier(
        s.get(*result)
            .strip_prefix("return ")
            .ok_or("missing branch result")?,
    )?;
    let call = super::plain_assignment(s, *fetch, output)?;
    let source = s.get(field(call, "function")?);
    if call.kind() != "call" || !source.starts_with("self.") {
        return Err("expected a call on this instance".into());
    }
    super::super::methods::reference(source)?;
    let alias = branch
        .prev_named_sibling()
        .ok_or("missing reader default")?;
    simple(s, super::plain_assignment(s, alias, name)?, source)?;
    if nodes(outer, "identifier").any(|n| [check, "len"].contains(&s.get(n)) && super::declares(n))
    {
        return Err("the example rebinds a required check or builtin".into());
    }
    let args = children(field(call, "arguments")?);
    let Some((keyword, positional)) = args.split_last() else {
        return Err("missing guarded arguments".into());
    };
    if keyword.kind() != "keyword_argument"
        || positional
            .iter()
            .map(|&n| s.get(n))
            .ne(params.iter().copied())
    {
        return Err("guarded read must forward each argument in order".into());
    }
    let option = identifier(s.get(field(*keyword, "name")?))?;
    let callback = field(*keyword, "value")?;
    let raw = identifier(s.get(field(callback, "parameters")?))?;
    if callback.kind() != "lambda" {
        return Err("expected a branch guard callback".into());
    }
    simple(
        s,
        field(callback, "body")?,
        &format!("{guard}({raw}, {counter}, {})", s.get(*message)),
    )?;
    simple(s, *debit, &format!("{counter} -= len({output})"))?;
    let names = [
        counter,
        guard,
        check,
        output,
        "self",
        "len",
        &spec.leaf_bytes,
        &spec.edges,
        "read_source",
    ];
    let mut unique = std::collections::BTreeSet::new();
    if params
        .iter()
        .copied()
        .chain(names)
        .any(|name| !unique.insert(name))
        || [guard, counter].contains(&raw)
    {
        return Err("the learned reader would shadow a budget or guard".into());
    }
    let (edges, bytes) = (&spec.edges, &spec.leaf_bytes);
    let (edge_error, leaf_error) = (&example.edge_error, &example.leaf_error);
    let parameters = params.join(", ");
    let preamble = format!(
        "read_source = {source}\n\
         {i}if {edges} is not None:\n\
         {j}{import}\n\
         {j}{counter} = {edges}\n\n\
         {j}def read_source({parameters}):\n\
         {k}nonlocal {counter}, {bytes}\n\
         {k}if not {height}:\n\
         {k}    {check}({size} <= {bytes}, '{leaf_error}')\n\
         {k}    {bytes} -= {size}\n\
         {k}    return {source}({parameters})\n\
         {k}{check}({counter} > 0, '{edge_error}')\n\
         {k}{output} = {source}({parameters}, {option}=lambda {raw}:\n\
         {k}    {guard}({raw}, {counter}, '{edge_error}'))\n\
         {k}{counter} -= len({output})\n\
         {k}return {output}\n\n{i}",
        i = " ".repeat(8),
        j = " ".repeat(12),
        k = " ".repeat(16),
        import = s.get(*import)
    );
    g.observe(
        "CodeMeteredRead",
        &[
            ("example", &example.like),
            ("example_sha256", &sha(s.get(reader))),
            ("source", source),
            ("guard", guard),
            ("callback", option),
            ("counter", counter),
            ("size", size),
            ("level", height),
        ],
    )?;
    Ok(Model {
        check,
        source,
        counter,
        guard,
        arity: params.len(),
        preamble,
    })
}

impl Model<'_> {
    pub fn apply(
        &self,
        s: &Source<'_>,
        g: &mut Evidence,
        tail: Node<'_>,
        body: Node<'_>,
        spec: &Spec,
        done: bool,
    ) -> Result<String> {
        let full = s.get(body);
        let rest = if done {
            full.strip_prefix(&self.preamble)
                .ok_or("the guarded reader changed")?
        } else {
            full
        };
        let start = body.end_byte() - rest.len();
        let mut edited = String::new();
        let mut at = start;
        let mut reads = 0;
        let target = if done { "read_source" } else { self.source };
        for n in nodes(tail, "identifier")
            .filter(|n| n.start_byte() >= start || n.end_byte() <= body.start_byte())
        {
            let local = s.get(n);
            if local == self.counter
                || local == self.guard
                || n.start_byte() >= start
                    && [spec.edges.as_str(), &spec.leaf_bytes].contains(&local)
                || local == "read_source"
                    && !(done
                        && n.parent().is_some_and(|parent| {
                            parent.kind() == "call"
                                && parent.child_by_field_name("function") == Some(n)
                        }))
            {
                return Err("a local name conflicts with the guarded reader".into());
            }
        }
        for kind in [
            "function_definition",
            "class_definition",
            "lambda",
            "nonlocal_statement",
            "global_statement",
            "named_expression",
            "yield",
        ] {
            if nodes(body, kind).any(|n| n.start_byte() >= start) {
                return Err("the tail reader must stay in the method scope".into());
            }
        }
        let (receiver, member) = self
            .source
            .rsplit_once('.')
            .ok_or("missing source receiver")?;
        for n in nodes(body, "attribute").filter(|n| n.start_byte() >= start) {
            if s.get(n) == receiver && !n.parent().is_some_and(|p| s.get(p) == self.source) {
                return Err("the tail may use another alias for the reader".into());
            }
            if !s.is(n, "attribute", member) {
                continue;
            }
            if done
                || s.get(n) != self.source
                || !n.parent().is_some_and(|parent| {
                    parent.kind() == "call" && parent.child_by_field_name("function") == Some(n)
                })
            {
                return Err("found an indirect or unguarded source read".into());
            }
        }
        for call in
            nodes(body, "call").filter(|n| n.start_byte() >= start && s.is(*n, "function", target))
        {
            let args = children(field(call, "arguments")?);
            if enclosing(call, "function_definition") != Some(tail)
                || args.len() != self.arity
                || args.iter().any(|n| n.kind() != "identifier")
            {
                return Err("expected direct source reads with plain positional arguments".into());
            }
            s.check_reachable(call)?;
            let function = field(call, "function")?;
            edited.push_str(&s.text[at..function.start_byte()]);
            edited.push_str("read_source");
            at = function.end_byte();
            reads += 1;
        }
        if reads == 0 {
            return Err("no source read in the tail method".into());
        }
        edited.push_str(&s.text[at..body.end_byte()]);
        g.observe(
            "CodeReadBudget",
            &[("reads", &reads.to_string()), ("source", self.source)],
        )?;
        Ok(format!("{}{edited}", self.preamble))
    }
}
