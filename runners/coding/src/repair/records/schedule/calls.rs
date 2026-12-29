//! Gather only a test's import, argument roles and row schema. Expected
//! answers, assertion predicates and diagnostics are never program text.
use super::super::quoted;
use super::*;
use crate::operations::python_declaration;

#[derive(Debug, Clone, PartialEq, Eq, Ord, PartialOrd)]
enum Shape {
    Group,
    Flag(bool),
    Label(String),
}

#[derive(Debug, Clone, PartialEq, Eq, Ord, PartialOrd)]
struct Usage {
    name: String,
    input: String,
    keywords: BTreeSet<String>,
    fields: BTreeMap<String, Shape>,
    source: String,
}

#[derive(Default)]
pub(super) struct Observed {
    ready: BTreeSet<String>,
    arguments: BTreeSet<[String; 3]>,
    limits: BTreeSet<String>,
    ranked: BTreeSet<Usage>,
}

fn definition<'n>(s: &Source<'_>, test: Node<'n>, id: Node<'n>) -> Result<Node<'n>> {
    if id.kind() != "identifier" {
        return Err("expected a local example input".into());
    }
    let mut names =
        nodes(test, "identifier").filter(|n| s.get(*n) == s.get(id) && python_declaration(*n));
    let first = names
        .next()
        .filter(|n| names.next().is_none() && n.end_byte() < id.start_byte())
        .ok_or("ambiguous scheduling example input")?;
    let assign = first.parent().ok_or("missing scheduling assignment")?;
    if assign.kind() != "assignment"
        || assign.child_by_field_name("left") != Some(first)
        || assign.parent().and_then(|n| n.parent()) != test.child_by_field_name("body")
    {
        return Err("expected a direct example assignment".into());
    }
    field(assign, "right")
}

fn values<'n>(s: &Source<'_>, items: &[Node<'n>]) -> Result<BTreeMap<String, Node<'n>>> {
    let mut fields = BTreeMap::new();
    for &arg in items {
        if arg.kind() != "keyword_argument" {
            return Err("expected simple scheduling keywords".into());
        }
        let key = public(s.get(field(arg, "name")?))?;
        if fields.insert(key.into(), field(arg, "value")?).is_some() {
            return Err("repeated scheduling options".into());
        }
    }
    Ok(fields)
}

fn literal<'n>(s: &Source<'_>, n: Node<'n>) -> Result<BTreeMap<String, Node<'n>>> {
    if n.kind() != "call" || !s.is(n, "function", "dict") {
        return Err("supply a direct dict example of the scheduling fields".into());
    }
    values(s, &children(field(n, "arguments")?))
}

fn usage(
    s: &Source<'_>,
    test: Node<'_>,
    api: &str,
    input: Node<'_>,
    opts: &[Node<'_>],
) -> Result<Usage> {
    if nodes(s.root(), "wildcard_import").next().is_some()
        || nodes(s.root(), "identifier").any(|id| {
            s.get(id) == "dict"
                && (python_declaration(id) || enclosing(id, "delete_statement").is_some())
        })
    {
        return Err("use the ordinary dict constructor in the row example".into());
    }
    let mut keywords = BTreeSet::new();
    for &opt in opts {
        let keys = match opt.kind() {
            "keyword_argument" => values(s, &[opt])?,
            "dictionary_splat" => literal(
                s,
                definition(s, test, opt.named_child(0).ok_or("missing options")?)?,
            )?,
            _ => return Err("expected explicitly named selection options".into()),
        };
        for (key, value) in keys {
            if value.kind() == "identifier" && s.get(value) != key {
                return Err("bind dependency inputs directly under their own names".into());
            }
            if !keywords.insert(key) {
                return Err("duplicate selection option".into());
            }
        }
    }
    let build = definition(s, test, input)?;
    let parts = children(build);
    let [record, clause] = parts.as_slice() else {
        return Err("use one example row per key".into());
    };
    if build.kind() != "list_comprehension"
        || clause.kind() != "for_in_clause"
        || field(*clause, "right")?.kind() != "identifier"
        || field(*clause, "left")?.kind() != "identifier"
    {
        return Err("identify the original row collection".into());
    }
    let key = s.get(field(*clause, "left")?);
    let source = public(s.get(field(*clause, "right")?))?;
    let mut fields = BTreeMap::new();
    for (name, value) in literal(s, *record)? {
        let shape = match value.kind() {
            "identifier" if s.get(value) == key => Shape::Group,
            "true" | "false" => Shape::Flag(value.kind() == "true"),
            "string" => Shape::Label(quoted(s, value).ok_or("expected a plain row label")?.into()),
            _ => return Err("use an example with one group key and literal fields".into()),
        };
        fields.insert(name, shape);
    }
    Ok(Usage {
        name: api.into(),
        input: public(s.get(input))?.into(),
        keywords,
        fields,
        source: source.into(),
    })
}

impl Observed {
    pub fn collect(
        &mut self,
        s: &Source<'_>,
        test: Node<'_>,
        import: Node<'_>,
        api: &str,
    ) -> Result<usize> {
        let mut first = None;
        for id in nodes(test, "identifier")
            .filter(|n| s.get(*n) == api && n.start_byte() >= import.end_byte())
        {
            if python_declaration(id) {
                return Err("a failing test rebinds the missing selector".into());
            }
            let Some(call) = id
                .parent()
                .filter(|n| n.kind() == "call" && n.child_by_field_name("function") == Some(id))
            else {
                continue;
            };
            if enclosing(call, "function_definition") != Some(test)
                || enclosing(call, "lambda").is_some()
            {
                continue;
            }
            s.check_reachable(call)?;
            first.get_or_insert(call.start_position().row + 1);
            // Negative tests may intentionally violate the calling
            // convention. Use them for verification, never inference.
            if enclosing(call, "with_statement").is_some() {
                continue;
            }
            let args = children(field(call, "arguments")?);
            match args.as_slice() {
                [a, b, c, rest @ ..]
                    if [a, b, c].iter().all(|n| {
                        !matches!(
                            n.kind(),
                            "keyword_argument" | "dictionary_splat" | "list_splat"
                        )
                    }) =>
                {
                    self.ready.insert(api.into());
                    if [a, b, c].iter().all(|n| n.kind() == "identifier") {
                        self.arguments.insert([
                            public(s.get(*a))?.into(),
                            public(s.get(*b))?.into(),
                            public(s.get(*c))?.into(),
                        ]);
                    }
                    self.limits.extend(values(s, rest)?.into_keys());
                }
                [rows, opts @ ..] if rows.kind() == "identifier" && !opts.is_empty() => {
                    self.ranked.insert(usage(s, test, api, *rows, opts)?);
                }
                _ => return Err("inconsistent call to a missing scheduling function".into()),
            }
        }
        first.ok_or_else(|| "a failing import has no matching call".into())
    }

    pub fn resolve(
        mut self,
        owner: &str,
        policy: Option<&Policy>,
    ) -> Result<(Interface, Vec<String>)> {
        if self.ready.len() != 1
            || self.arguments.len() != 1
            || self.limits.len() != 1
            || self.ranked.len() != 1
        {
            return Err(
                "show a unique three-input readiness call, keyword limit and ranked row call"
                    .into(),
            );
        }
        let [heads, requirements, verified] = self.arguments.pop_first().unwrap();
        let slots = self.limits.pop_first().unwrap();
        let rows = self.ranked.pop_first().unwrap();
        if rows.source != heads
            || rows.keywords
                != BTreeSet::from([
                    heads.clone(),
                    requirements.clone(),
                    verified.clone(),
                    slots.clone(),
                ])
        {
            return Err("the selectors use different dependency inputs".into());
        }
        if rows.fields.len() != 8
            || rows.fields.values().filter(|v| **v == Shape::Group).count() != 1
            || ![true, false]
                .into_iter()
                .all(|flag| rows.fields.values().any(|v| *v == Shape::Flag(flag)))
        {
            return Err(
                "expected a row with eight fields including one key and both eligibility flags"
                    .into(),
            );
        }
        if let Some(p) = policy {
            let label = |name: &str| match rows.fields.get(name) {
                Some(Shape::Label(text)) => Some(text.as_str()),
                _ => None,
            };
            if !p.keys().iter().all(|&key| rows.fields.contains_key(key))
                || rows.fields.get(&p.group) != Some(&Shape::Group)
                || rows.fields.get(&p.allowed) != Some(&Shape::Flag(true))
                || rows.fields.get(&p.blocked) != Some(&Shape::Flag(false))
                || label(&p.kind) != Some(&p.category)
                || label(&p.status) != Some(&p.pending)
                || !label(&p.priority)
                    .is_some_and(|name| p.labels.iter().any(|value| value == name))
            {
                return Err("the ranking policy must use the demonstrated fields, eligible labels and flags".into());
            }
        }
        Ok((
            Interface {
                owner: owner.into(),
                ready: self.ready.pop_first().unwrap(),
                rank: rows.name,
                heads,
                requirements,
                verified,
                slots,
                rows: rows.input,
            },
            rows.fields.into_keys().collect(),
        ))
    }
}
