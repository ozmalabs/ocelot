//! Two observations can distinguish a non-indexable scalar from a short
//! sequence. Neither determines precedence. Require an explicit decision.
use super::*;
use examples::expression;

const FIRST: &str =
    "Skip falsy inputs. Merge dictionaries or indexed pairs in order. Apply keywords first.";
const LAST: &str =
    "Skip falsy inputs. Merge dictionaries or indexed pairs in order. Apply keywords last.";

#[derive(Clone, Copy)]
pub(super) enum Order {
    Unknown,
    First,
    Last,
}

pub(super) fn requested(ticket: &str) -> Option<Order> {
    let mut lines = ticket.lines().map(str::trim).filter(|l| !l.is_empty());
    let first = lines.next()?.to_ascii_lowercase();
    let start = match first.split_once(". fixes #") {
        Some((subject, issue)) if issue.parse::<u64>().is_ok() => subject,
        _ => first.trim_end_matches('.'),
    };
    let words = start.split_whitespace().collect::<Vec<_>>();
    if !matches!(
        words.as_slice(),
        [
            "init" | "__init__" | "constructor",
            "now",
            "takes" | "accepts",
            "args",
            "and",
            "kwargs"
        ] | [
            "init" | "__init__" | "constructor",
            "takes" | "accepts",
            "args",
            "and",
            "kwargs"
        ] | [
            "support",
            "positional",
            "and",
            "keyword",
            "arguments",
            "in",
            "__init__"
        ]
    ) {
        return None;
    }
    Some(match (lines.next(), lines.next()) {
        (Some(FIRST), None) => Order::First,
        (Some(LAST), None) => Order::Last,
        _ => Order::Unknown,
    })
}

pub(super) fn ask(graph: &mut crate::evidence::Evidence, plan: &Plan) -> Result<Option<Change>> {
    graph.record(
        "asks_constructor_policy",
        "CodeConstructorQuestion",
        &[
            ("path", &plan.path),
            ("owner", &plan.proof.owner),
            ("assertions_sha256", &plan.proof.digest),
            ("first", FIRST),
            ("last", LAST),
        ],
    )?;
    Err(format!("Should keywords override positional entries in {}? To skip falsy inputs and use entries 0 and 1 of each non-dictionary pair, answer with --detail \"{LAST}\" or --detail \"{FIRST}\".",plan.proof.owner))
}

pub(super) fn diagnostic(reading: &Reading, proof: &Proof) -> bool {
    reading.failed.iter().all(|k| {
        reading.diagnostics.get(k).is_some_and(|message| {
            (message.starts_with("AssertionError: TypeError not raised by ")
                || matches!(
                    message.as_str(),
                    "AssertionError: TypeError not raised"
                        | "AssertionError: IndexError not raised"
                        | "Failed: DID NOT RAISE <class 'TypeError'>"
                        | "Failed: DID NOT RAISE <class 'IndexError'>"
                )
                || message.starts_with("AssertionError: IndexError not raised by "))
                && proof.facts.iter().any(|f| f.test == *k && !f.passed)
        })
    })
}

struct Case {
    class: String,
    path: String,
    facts: Vec<Fact>,
}

fn single<'n, 's>(s: &Source<'s>, value: Node<'n>) -> Option<(&'s str, Node<'n>)> {
    let [argument] = children(value.child_by_field_name("arguments")?)[..] else {
        return None;
    };
    Some((id(s, value.child_by_field_name("function")?)?, argument))
}

// Relate the error to a direct one-argument call. No helper with other
// effects, calls via a lambda or unrelated exception handler qualifies.
fn rejects<'s>(s: &Source<'s>, test: Node<'_>, step: Node<'_>) -> Option<(&'s str, &'s str)> {
    let (exception, call) = if step.kind() == "with_statement" {
        let item = one(nodes(step, "with_item"))?.named_child(0)?;
        if !s.is(item, "function", "self.assertRaises") && !s.is(item, "function", "pytest.raises")
        {
            return None;
        }
        let [exception] = children(item.child_by_field_name("arguments")?)[..] else {
            return None;
        };
        let [attempt] = code(step.child_by_field_name("body")?)[..] else {
            return None;
        };
        (exception, expression(attempt, "call")?)
    } else {
        let assertion = expression(step, "call")?;
        if !s.is(assertion, "function", "self.assertRaises") {
            return None;
        }
        let [exception, action] = children(assertion.child_by_field_name("arguments")?)[..] else {
            return None;
        };
        let name = id(s, action)?;
        let f = one(children(test)
            .into_iter()
            .filter(|&item| s.is(item, "name", name)))?;
        if f.kind() != "function_definition"
            || f.end_byte() > step.start_byte()
            || !s.is(f, "parameters", "()")
        {
            return None;
        }
        let [attempt] = code(f.child_by_field_name("body")?)[..] else {
            return None;
        };
        (exception, expression(attempt, "call")?)
    };
    let (class, argument) = single(s, call)?;
    let kind = id(s, exception)?;
    if !unbound(s, kind) {
        return None;
    }
    let valid = match (kind, argument.kind()) {
        ("TypeError", "integer") => s.get(argument).parse::<u32>().ok()? > 0,
        ("IndexError", "string") => s.get(argument).chars().count() == 3,
        ("IndexError", "list" | "tuple") => argument.named_child_count() == 1,
        _ => false,
    };
    valid.then_some((class, kind))
}

fn read(ctx: &Context<'_>, suite: &Suite, e: &Example<'_>) -> Option<Case> {
    let s = e.src;
    let stmts = code(e.body);
    let (class, facts) = if e.passed {
        let declaration = expression(*stmts.first()?, "assignment")?;
        let var = declaration.child_by_field_name("left")?;
        let init = declaration.child_by_field_name("right")?;
        let (class, input) = single(s, init)?;
        let name = id(s, var)?;
        if input.kind() != "dictionary" || input.named_child_count() == 0 {
            return None;
        }
        let last = *stmts.last()?;
        let compared = if let Some((lhs, _)) = examples::equal(s, last) {
            s.get(lhs) == name
        } else {
            let call = expression(last, "call")?;
            s.is(call, "function", "self.assertDictEqual")
                && s.get(call.child_by_field_name("arguments")?.named_child(0)?) == name
        };
        if !compared {
            return None;
        }
        (
            class,
            vec![e.fact(last, "the existing dictionary conversion", 0)],
        )
    } else {
        let checks = stmts
            .iter()
            .copied()
            .filter(|n| n.kind() != "function_definition")
            .collect::<Vec<_>>();
        let [a, b] = checks[..] else {
            return None;
        };
        let (first, x) = rejects(s, e.body, a)?;
        let (second, y) = rejects(s, e.body, b)?;
        if first != second || x == y {
            return None;
        }
        let label = |kind: &str| {
            if kind == "TypeError" {
                "a type error for a scalar"
            } else {
                "an index error for a short input"
            }
        };
        (first, vec![e.fact(a, label(x), 0), e.fact(b, label(y), 0)])
    };
    Some(Case {
        class: class.into(),
        path: suite.source(ctx, s, class)?.into(),
        facts,
    })
}

pub(super) fn derive(
    order: Order,
    ctx: &Context<'_>,
    suite: &Suite,
    tests: &[(String, bool)],
) -> Option<Plan> {
    let items = suite.collect(tests, |e| read(ctx, suite, e))?;
    let first = items.first()?;
    if items.len() > 16
        || items
            .iter()
            .any(|item| item.class != first.class || item.path != first.path)
    {
        return None;
    }
    let name = first.class.clone();
    let path = first.path.clone();
    let source = Source::snapshot(&path, ctx.files[path.as_str()]).ok()?;
    let s = &source;
    let cls = mapping(s, &name, &[])?;
    let init = method(s, cls, "__init__")?;
    let [_, args, kw] = children(init.child_by_field_name("parameters")?)[..] else {
        return None;
    };
    if args.kind() != "list_splat_pattern"
        || kw.kind() != "dictionary_splat_pattern"
        || !unbound(s, "isinstance")
    {
        return None;
    }
    let args = id(s, args.named_child(0)?)?;
    let kw = id(s, kw.named_child(0)?)?;
    let [gate] = code(init.child_by_field_name("body")?)[..] else {
        return None;
    };
    let [walk] = code(gate.child_by_field_name("consequence")?)[..] else {
        return None;
    };
    let [key, val] = children(walk.child_by_field_name("left")?)[..] else {
        return None;
    };
    let (key, val) = (id(s, key)?, id(s, val)?);
    let [write] = code(walk.child_by_field_name("body")?)[..] else {
        return None;
    };
    let set = expression(write, "assignment")?;
    let names = ["_entry", "self", "dict", "isinstance", args, kw, key, val];
    if names.iter().collect::<BTreeSet<_>>().len() != names.len()
        || gate.kind() != "if_statement"
        || gate.child_by_field_name("alternative").is_some()
        || !s.is(
            gate,
            "condition",
            &format!("{args} and isinstance({args}[0], dict)"),
        )
        || walk.kind() != "for_statement"
        || walk.child_by_field_name("alternative").is_some()
        || !s.is(walk, "right", &format!("{args}[0].items()"))
        || !s.is(set, "left", &format!("self[{key}]"))
        || !s.is(set, "right", val)
        || nodes(gate, "comment").next().is_some()
        || s.indent(gate).ok()? != "        "
    {
        return None;
    }
    let mut facts = vec![];
    for e in items {
        for mut f in e.facts {
            f.reached = if f.passed { write } else { gate }.start_position().row + 1;
            facts.push(f);
        }
    }
    let (rule, edits) = if matches!(order, Order::Unknown) {
        (
            "decide the order of positional entries and keywords",
            vec![],
        )
    } else {
        let positional = format!(
            r#"for _entry in {args}:
            if not _entry:
                continue
            if isinstance(_entry, dict):
                for {key}, {val} in _entry.items():
                    self[{key}] = {val}
            else:
                self[_entry[0]] = _entry[1]"#
        );
        let keywords =
            format!("for {key}, {val} in {kw}.items():\n            self[{key}] = {val}");
        let (message, lines) = match order {
            Order::First => (
                "merge keyword values before positional entries",
                [keywords, positional],
            ),
            Order::Last => (
                "merge positional entries before keyword values",
                [positional, keywords],
            ),
            Order::Unknown => return None,
        };
        (
            message,
            vec![Edit::replace(
                gate,
                lines.join("\n        ").replace('\n', newline(s)),
            )],
        )
    };
    let proof = Proof {
        owner: name,
        member: "__init__",
        rule,
        digest: suite.digest.clone(),
        facts,
    };
    Some(Plan {
        path,
        proof,
        operation: "combine_constructor_inputs",
        edits,
    })
}
