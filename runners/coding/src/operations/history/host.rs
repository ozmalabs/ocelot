//! Bind both state mutations to one guarded registry. No lock lifetime,
//! existing effect, exception handler or suspension point is moved.
use super::*;
use tree_sitter::Node;

fn attribute(s: &Source<'_>, n: Node<'_>, name: &str) -> bool {
    n.kind() == "attribute" && s.is(n, "object", "self") && s.is(n, "attribute", name)
}

fn method<'n>(s: &Source<'_>, g: &mut Evidence, class: Node<'n>, name: &str) -> Result<Node<'n>> {
    let f = g.one(
        &format!("async method {name}"),
        nodes(class, "function_definition").filter(|f| s.is(*f, "name", name)),
    )?;
    if f.parent() != Some(field(class, "body")?)
        || !s.get(f).starts_with("async def ")
        || tail::parameters(s, f)?.first() != Some(&"self")
        || nodes(class, "identifier")
            .any(|n| s.get(n) == name && tail::declares(n) && n.parent() != Some(f))
        || nodes(class, "attribute").any(|n| attribute(s, n, name) && writes(n))
    {
        return Err("expected a unique asynchronous instance method".into());
    }
    s.check_reachable(f)?;
    Ok(f)
}

fn writes(mut n: Node<'_>) -> bool {
    while let Some(p) = n.parent() {
        match p.kind() {
            "delete_statement" | "as_pattern_target" => return true,
            "assignment" | "augmented_assignment" | "for_in_clause" | "for_statement" => {
                return p.child_by_field_name("left") == Some(n)
            }
            "pattern_list"
            | "tuple_pattern"
            | "list_pattern"
            | "list_splat_pattern"
            | "parenthesized_expression" => n = p,
            _ => return false,
        }
    }
    false
}

fn statement(n: Node<'_>) -> Result<Node<'_>> {
    n.parent()
        .filter(|p| p.kind() == "expression_statement" && p.named_child_count() == 1)
        .ok_or_else(|| "use a direct state assignment on its own line".into())
}

fn lock<'n, 's>(s: &Source<'s>, f: Node<'n>) -> Result<(&'s str, Vec<Node<'n>>)> {
    let body = statements(field(f, "body")?);
    let Some(&block) = body
        .first()
        .filter(|n| n.kind() == "with_statement" && s.get(**n).starts_with("async with "))
    else {
        return Err("begin the state change under a single async lock".into());
    };
    let item = block
        .named_child(0)
        .filter(|n| n.named_child_count() == 1)
        .and_then(|n| n.named_child(0))
        .ok_or("expected one lock")?;
    let access = field(item, "value")?;
    if !s.is(access, "object", "self") {
        return Err("use the state instance lock".into());
    }
    Ok((s.get(access), statements(field(block, "body")?)))
}

fn branch<'n>(n: Node<'n>, op: &str) -> Result<(Node<'n>, Node<'n>, Node<'n>)> {
    let invalid = "expected a single guard with one consequence";
    if n.kind() != "if_statement" || statements(n).len() != 2 {
        return Err(invalid.into());
    }
    let cmp = field(n, "condition")?;
    let body = statements(field(n, "consequence")?);
    if cmp.kind() != "comparison_operator"
        || cmp.child_count() != 3
        || cmp.child(1).is_none_or(|k| k.kind() != op)
        || body.len() != 1
    {
        return Err(invalid.into());
    }
    Ok((
        cmp.named_child(0).ok_or(invalid)?,
        cmp.named_child(1).ok_or(invalid)?,
        body[0],
    ))
}

fn before(s: &Source<'_>, n: Node<'_>, line: &str) -> Result<Edit> {
    Ok(Edit::insert(
        n.start_byte(),
        format!("{line}\n{}", s.indent(n)?),
    ))
}
fn after(s: &Source<'_>, n: Node<'_>, line: &str) -> Result<Edit> {
    s.line(n)?;
    Ok(Edit::insert(
        n.end_byte(),
        format!("\n{}{line}", s.indent(n)?),
    ))
}

// Under an explicit serialization policy, move the fallthrough expressions
// one suite level. Keep comments and continuation lines. Never reindent
// across a string literal or move a direct await on another state method.
fn shift(s: &Source<'_>, assignment: Node<'_>, last: Node<'_>, inward: bool) -> Result<Edit> {
    let lock = enclosing(assignment, "with_statement").ok_or("missing history lock")?;
    let depth = s
        .indent(assignment)?
        .strip_prefix(s.indent(lock)?)
        .filter(|w| !w.is_empty() && w.bytes().all(|c| c == b' '))
        .ok_or("use spaces in a serialized state change")?;
    let range = s.line(assignment)?.end..last.end_byte();
    let text = s
        .text
        .get(range.clone())
        .ok_or("invalid completion boundary")?;
    let mut value = String::new();
    for line in text.split_inclusive('\n') {
        if line.trim().is_empty() {
            value.push_str(line);
        } else if inward {
            value.push_str(depth);
            value.push_str(line);
        } else {
            value.push_str(
                line.strip_prefix(depth)
                    .ok_or("inconsistent serialized indentation")?,
            );
        }
    }
    Ok(Edit { range, value })
}

struct Install {
    import: String,
    init: String,
    pending: String,
    discard: String,
    param: String,
    serialize: bool,
}

impl Install {
    fn new(goal: &Goal, c: &Contract) -> Self {
        Self {
            import: format!("from {} import {}", c.module, c.class),
            init: format!("self.{} = {}()", c.member, c.class),
            pending: format!("_complete_{}", c.member),
            discard: format!("self.{}.discard(", c.member),
            param: format!(", *, {}: str | None = None", goal.actor),
            serialize: goal.policy.serialize,
        }
    }

    /// Recover a possible parent from just the six syntax sites. Acceptance
    /// also requires rebinding that parent and reproducing the current text.
    fn parent(&self, c: &Contract, s: &Source<'_>, g: &mut Evidence) -> Result<String> {
        let mut edits = Vec::new();
        let import = g.one(
            "local history import",
            nodes(s.root(), "import_from_statement")
                .filter(|n| s.get(*n) == self.import && n.parent() == Some(s.root())),
        )?;
        let mut installed = vec![import];
        for (role, start) in [
            ("initialize", self.init.clone()),
            ("begin", format!("{} = ", self.pending)),
            ("complete", format!("{}()", self.pending)),
            ("discard", self.discard.clone()),
        ] {
            installed.push(g.one(
                role,
                nodes(s.root(), "expression_statement").filter(|n| s.get(*n).starts_with(&start)),
            )?);
        }
        if self.serialize {
            let completion = installed[3];
            let body = statements(completion.parent().ok_or("missing serialized suite")?);
            let [_, _, assignment, remaining @ .., end] = body.as_slice() else {
                return Err("incomplete serialized switch".into());
            };
            if *end != completion {
                return Err("expected completion at the end of the lock".into());
            }
            let last = remaining.last().ok_or("missing serialized effects")?;
            edits.push(shift(s, *assignment, *last, false)?);
        }
        for node in installed {
            let line = s.line(node)?;
            let end = node.end_byte();
            let start = line
                .start
                .checked_sub(1)
                .ok_or("unexpected history insertion")?;
            edits.push(Edit {
                range: start..end,
                value: String::new(),
            });
        }
        let f = g.one(
            "change with owner argument",
            nodes(s.root(), "function_definition").filter(|n| {
                s.is(*n, "name", &c.writer)
                    && n.child_by_field_name("parameters")
                        .is_some_and(|p| s.get(p).ends_with(&format!("{})", self.param)))
            }),
        )?;
        let end = field(f, "parameters")?.end_byte() - 1;
        edits.push(Edit {
            range: end - self.param.len()..end,
            value: String::new(),
        });
        s.rewrite(edits)
    }
}

pub(super) fn bind(
    goal: &Goal,
    c: &Contract,
    s: &Source<'_>,
    g: &mut Evidence,
    installed: bool,
) -> Result<Vec<Edit>> {
    let insert = Install::new(goal, c);
    if installed {
        let original = insert.parent(c, s, g)?;
        let parent = Source::snapshot("parent.py", &original)?;
        let revised = parent.rewrite(plan(goal, c, &insert, &parent, g)?)?;
        if revised != s.text {
            return Err("incomplete installation or reordered history effects".into());
        }
        Ok(vec![])
    } else {
        plan(goal, c, &insert, s, g)
    }
}

fn plan(
    goal: &Goal,
    c: &Contract,
    insert: &Install,
    s: &Source<'_>,
    g: &mut Evidence,
) -> Result<Vec<Edit>> {
    let root = s.root();
    let class = tail::owner(s, g, &goal.class)?;
    let init = tail::method(s, g, class, "__init__")?;
    let writer = method(s, g, class, &c.writer)?;
    let target = &goal.field;
    if nodes(root, "identifier").any(|id| {
        let name = s.get(id);
        name == insert.pending
            || name == c.class
            || name == c.module
            || (name == "str" && tail::declares(id))
    }) || nodes(class, "identifier").any(|id| {
        let name = s.get(id);
        name == c.member
            || matches!(
                name,
                "__dict__" | "__getstate__" | "vars" | "setattr" | "delattr"
            )
            || name == target && tail::declares(id)
    }) || nodes(root, "wildcard_import").next().is_some()
        || nodes(writer, "identifier").any(|id| s.get(id) == goal.actor)
    {
        return Err("history names collide or state access cannot be bounded".into());
    }

    let imports = statements(root)
        .into_iter()
        .take_while(|n| n.start_byte() < class.start_byte())
        .filter(|n| matches!(n.kind(), "import_statement" | "import_from_statement"));
    let import = imports
        .last()
        .ok_or("expected a local import block before the state class")?;
    let writes_to = |name: &str| {
        nodes(class, "attribute")
            .filter(|n| attribute(s, *n, name) && writes(*n))
            .collect::<Vec<_>>()
    };
    let attrs = g.exact("initial, active and removed state", writes_to(target), 3)?;
    fn assignment(n: Node<'_>) -> Result<Node<'_>> {
        n.parent()
            .filter(|n| n.kind() == "assignment")
            .ok_or_else(|| "unexpected write to active state".into())
    }
    let reset = g.one(
        "initial inactive value",
        attrs
            .iter()
            .copied()
            .filter(|&n| enclosing(n, "function_definition") == Some(init)),
    )?;
    let set = g.one(
        "active value from change",
        attrs
            .iter()
            .copied()
            .filter(|&n| enclosing(n, "function_definition") == Some(writer)),
    )?;
    let clear = attrs
        .iter()
        .copied()
        .find(|n| *n != reset && *n != set)
        .ok_or("missing active reset")?;
    let (reset, set, clear) = (assignment(reset)?, assignment(set)?, assignment(clear)?);
    if !s.is(reset, "right", "None")
        || !s.is(clear, "right", "None")
        || statement(reset)?.parent() != Some(field(init, "body")?)
    {
        return Err("expected a direct initial value and removal reset to None".into());
    }
    let assigned = field(set, "right")?;
    let item = public(s.get(assigned))?;
    let parameters = field(writer, "parameters")?;
    let params = statements(parameters);
    if assigned.kind() != "identifier"
        || tail::parameters(s, writer)? != ["self", item]
        || params.len() != 2
        || !matches!(params[1].kind(), "identifier" | "typed_parameter")
        || params[1].end_byte() != parameters.end_byte() - 1
        || params[1]
            .child_by_field_name("type")
            .is_some_and(|t| s.get(t) != "str")
        || s.get(parameters).contains('\n')
    {
        return Err("expected one required string item in the asynchronous writer".into());
    }
    let (mutex, write) = lock(s, writer)?;
    let [guard, change] = write.as_slice() else {
        return Err("expected one validation before the active change".into());
    };
    let (key, registry, rejection) = branch(*guard, "not in")?;
    if s.get(key) != item
        || !s.is(registry, "object", "self")
        || rejection.kind() != "raise_statement"
        || *change != statement(set)?
    {
        return Err("validate the item against one instance registry before assigning it".into());
    }
    let registry = s.get(field(registry, "attribute")?);
    let lock_id = mutex
        .strip_prefix("self.")
        .ok_or("expected a direct state mutex")?;
    for (name, value) in [(lock_id, "asyncio.Lock()"), (registry, "{}")] {
        let member = g.one("initialized lock or registry", writes_to(name))?;
        let alloc = assignment(member)?;
        if !s.is(alloc, "right", value) || statement(alloc)?.parent() != Some(field(init, "body")?)
        {
            return Err("expected a single initialized dictionary and asyncio lock".into());
        }
    }
    let effects = statements(field(writer, "body")?);
    if effects.len() < 2
        || effects[1..]
            .iter()
            .any(|n| n.kind() != "expression_statement")
        || [
            "yield",
            "global_statement",
            "nonlocal_statement",
            "named_expression",
        ]
        .into_iter()
        .any(|k| nodes(writer, k).next().is_some())
    {
        return Err("need a single fallthrough after the existing change effects".into());
    }
    let final_effect = *effects.last().ok_or("missing completion point")?;

    let removal = enclosing(clear, "function_definition").ok_or("missing removal method")?;
    let name = s.get(field(removal, "name")?);
    if method(s, g, class, name)? != removal {
        return Err("ambiguous removal".into());
    }
    let (other_mutex, remove) = lock(s, removal)?;
    let [pop, condition] = remove.as_slice() else {
        return Err("expected a pop and an active reset".into());
    };
    let (left, right, branch) = branch(*condition, "==")?;
    let removed = public(s.get(right))?;
    let (_, call) = tail::assignment(*pop).ok_or("expected a removed item binding")?;
    let lookup = field(call, "function")?;
    let args = statements(field(call, "arguments")?);
    if mutex != other_mutex
        || !attribute(s, left, target)
        || right.kind() != "identifier"
        || tail::parameters(s, removal)?.get(1) != Some(&removed)
        || branch != statement(clear)?
        || !s.is(lookup, "attribute", "pop")
        || !attribute(s, field(lookup, "object")?, registry)
        || !matches!(args.as_slice(),[item,none] if s.get(*item)==removed && none.kind()=="none")
    {
        return Err("bind removal and deactivation of the same item under the same lock".into());
    }
    for member in nodes(class, "attribute").filter(|n| attribute(s, *n, registry)) {
        if let Some(parent) = member.parent() {
            if parent.kind() == "attribute"
                && parent != lookup
                && matches!(
                    s.get(field(parent, "attribute")?),
                    "pop" | "popitem" | "clear" | "__delitem__"
                )
                || parent.kind() == "subscript" && enclosing(parent, "delete_statement").is_some()
            {
                return Err("unhandled removal from the active registry".into());
            }
        }
    }
    for node in [*change, *pop, final_effect, statement(reset)?] {
        s.check_reachable(node)?;
    }
    g.operands(&sha(s.text), None)?;
    g.observe(
        "CodeVisitLifecycle",
        &[
            ("writer", &c.writer),
            ("removal", name),
            ("mutex", mutex),
            ("registry", registry),
            ("item", item),
            ("effects", &(effects.len() - 1).to_string()),
            ("completion", "fallthrough"),
        ],
    )?;
    let mut edits = vec![
        after(s, import, &insert.import)?,
        after(s, statement(reset)?, &insert.init)?,
        Edit::insert(parameters.end_byte() - 1, &insert.param),
        before(
            s,
            *change,
            &format!(
                "{} = self.{}.begin(self.{target}, {item}, {})",
                insert.pending, c.member, goal.actor
            ),
        )?,
        before(
            s,
            *condition,
            &format!("{}{removed}, self.{target})", insert.discard),
        )?,
    ];
    let finish = format!("{}()", insert.pending);
    if insert.serialize {
        for &effect in &effects[1..] {
            if nodes(effect, "string").any(|n| s.get(n).contains('\n'))
                || nodes(effect, "attribute").any(|n| s.get(n) == mutex)
                || nodes(effect, "await").any(|n| {
                    nodes(n, "call").any(|call| {
                        call.child_by_field_name("function")
                            .is_some_and(|f| s.is(f, "object", "self"))
                    })
                })
            {
                return Err("cannot move a multiline string, lock access or awaited state method under the lock".into());
            }
        }
        s.line(final_effect)?;
        edits.push(shift(s, *change, final_effect, true)?);
        edits.push(Edit::insert(
            final_effect.end_byte(),
            format!("\n{}{finish}", s.indent(*change)?),
        ));
    } else {
        edits.push(after(s, final_effect, &finish)?);
    }
    Ok(edits)
}
