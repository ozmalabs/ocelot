//! Learn that a missing child behaves as a left identity only from a
//! positive equality and two independent controls on nonempty values.
use super::*;
use examples::{equal, expression, field_path, fresh};

#[derive(Clone, Copy)]
pub(super) struct Operator {
    member: &'static str,
    assign: &'static str,
    in_place: &'static str,
}

pub(super) fn requested(text: &str) -> Option<Operator> {
    let words = text
        .trim_end_matches('.')
        .split_whitespace()
        .collect::<Vec<_>>();
    let ["Define" | "define" | "Implement" | "implement" | "Add" | "add", member] =
        words.as_slice()
    else {
        return None;
    };
    let (member, assign, in_place) = match *member {
        "__add__" => ("__add__", "+=", "__iadd__"),
        "__mul__" => ("__mul__", "*=", "__imul__"),
        "__xor__" => ("__xor__", "^=", "__ixor__"),
        _ => return None,
    };
    Some(Operator {
        member,
        assign,
        in_place,
    })
}

impl Operator {
    pub(super) fn diagnostic(self, reading: &Reading, proof: &Proof) -> bool {
        let expected = format!(
            "TypeError: unsupported operand type(s) for {}: '{}' and 'int'",
            self.assign, proof.owner
        );
        reading
            .failed
            .iter()
            .all(|k| reading.diagnostics.get(k) == Some(&expected))
    }

    fn result(self, a: u32, b: u32) -> Option<u32> {
        match self.assign {
            "+=" => a.checked_add(b),
            "*=" => a.checked_mul(b),
            "^=" => Some(a ^ b),
            _ => None,
        }
    }
}

#[derive(PartialEq, Eq)]
enum Kind {
    Empty,
    Populated,
    Existing,
}

fn natural(s: &Source<'_>, n: Node<'_>) -> Option<u32> {
    (n.kind() == "integer").then(|| s.get(n).parse().ok())?
}

struct Case {
    kind: Kind,
    path: String,
    class: String,
    fact: Fact,
}

fn witness(ctx: &Context<'_>, suite: &Suite, example: &Example<'_>, op: Operator) -> Option<Case> {
    let s = example.src;
    let statements = code(example.body);
    let [start, tail @ ..] = statements.as_slice() else {
        return None;
    };
    let (root, class) = fresh(s, *start)?;
    let (kind, prior, step, last) = match tail {
        [step, expect] if !example.passed => (Kind::Empty, None, *step, Some(*expect)),
        [setup, step, expect] if example.passed => {
            (Kind::Existing, Some(*setup), *step, Some(*expect))
        }
        [setup, guard] if example.passed && guard.kind() == "with_statement" => {
            let cm = one(nodes(*guard, "with_item"))?;
            if !matches!(
                s.get(cm),
                "self.assertRaises(TypeError)" | "pytest.raises(TypeError)"
            ) || !unbound(s, "TypeError")
            {
                return None;
            }
            let [step] = code(guard.child_by_field_name("body")?)[..] else {
                return None;
            };
            (Kind::Populated, Some(*setup), step, None)
        }
        _ => return None,
    };
    let update = expression(step, "augmented_assignment")?;
    if !s.is(update, "operator", op.assign) {
        return None;
    }
    let target = field_path(s, update.child_by_field_name("left")?, root)?;
    let operand = natural(s, update.child_by_field_name("right")?)?;
    let mut expected = operand;
    if let Some(stmt) = prior {
        let setup = expression(stmt, "assignment")?;
        let path = field_path(s, setup.child_by_field_name("left")?, root)?;
        let value = setup.child_by_field_name("right")?;
        if kind == Kind::Populated {
            if path.len() <= target.len()
                || !path.starts_with(&target)
                || !matches!(value.kind(), "string" | "integer")
            {
                return None;
            }
        } else {
            if path != target {
                return None;
            }
            expected = op.result(natural(s, value)?, operand)?;
            if expected == operand {
                return None;
            }
        }
    }
    if let Some(stmt) = last {
        let (subject, value) = equal(s, stmt)?;
        if field_path(s, subject, root)? != target || natural(s, value)? != expected {
            return None;
        }
    }
    let reason = match kind {
        Kind::Empty => "the operand on a missing path",
        Kind::Populated => "a type error for an occupied subtree",
        Kind::Existing => "ordinary arithmetic on an existing number",
    };
    let path = suite.source(ctx, s, class)?.into();
    Some(Case {
        kind,
        path,
        class: class.into(),
        fact: example.fact(last.unwrap_or(step), reason, 0),
    })
}

pub(super) fn derive(
    op: Operator,
    ctx: &Context<'_>,
    suite: &Suite,
    tests: &[(String, bool)],
) -> Option<Plan> {
    let mut examples = suite.collect(tests, |e| witness(ctx, suite, e, op))?;
    let first = examples.first()?;
    if examples.len() > 24
        || examples
            .iter()
            .any(|e| e.path != first.path || e.class != first.class)
        || [Kind::Empty, Kind::Populated, Kind::Existing]
            .iter()
            .any(|k| !examples.iter().any(|e| e.kind == *k))
    {
        return None;
    }
    let path = first.path.clone();
    let name = first.class.clone();
    let s = Source::snapshot(&path, ctx.files[path.as_str()]).ok()?;
    let cls = mapping(&s, &name, &[op.member, op.in_place])?;
    if !unbound(&s, "NotImplemented") {
        return None;
    }
    let pattern = lookup(&s, cls, &name)?;
    if pattern.via_setter {
        return None;
    }
    for e in &mut examples {
        e.fact.reached = if e.kind == Kind::Empty {
            pattern.allocate
        } else {
            pattern.forward
        };
    }
    let text = format!(
        "    def {}(self, other):\n        if not self:\n            return other\n        return NotImplemented",
        op.member
    );
    let method = insert_method(&s, cls, &text)?;
    let proof = Proof {
        owner: name,
        member: op.member,
        rule: "use an empty mapping as a left identity and defer other operands",
        digest: suite.digest.clone(),
        facts: examples.into_iter().map(|e| e.fact).collect(),
    };
    Some(Plan {
        path,
        proof,
        operation: "infer_empty_identity",
        edits: vec![method],
    })
}
