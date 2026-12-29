//! Add one keyword to a concrete child. Preserve the base call and
//! derive validation bounds from an existing slot-specific range check.
use super::*;

#[derive(serde::Serialize, Eq, PartialEq)]
pub(super) struct Constructor {
    pub line: usize,
    parameters: String,
    arguments: String,
}

pub(super) fn constructor(s: &Source<'_>, scope: &Scope, goal: &Goal) -> Result<Constructor> {
    let cls = top(s, "class_definition", &scope.base)?;
    let init = method(s, cls, "__init__")?;
    if let Some(readers) = &goal.readers {
        let gate = method(s, cls, &readers.permission)?;
        if children(field(gate, "parameters")?).len() != 2
            || nodes(gate, "return_statement").next().is_none()
        {
            return Err("expected an inherited eligibility check on one actor".into());
        }
    }
    let params = field(init, "parameters")?;
    let mut keyword = false;
    let mut passed = vec![];
    for param in children(params).into_iter().skip(1) {
        if param.kind() == "keyword_separator" && !keyword {
            keyword = true;
            continue;
        }
        let item = public(name(s, param)?)?;
        if item == goal.option || item == "super" {
            return Err("conflicting inherited parameter".into());
        }
        passed.push(if keyword {
            format!("{item}={item}")
        } else {
            item.to_string()
        });
    }
    for node in nodes(cls, "identifier") {
        if [
            goal.option.as_str(),
            &format!("_{}", goal.option),
            &goal.reader(),
        ]
        .contains(&s.get(node))
        {
            return Err("the inherited class already mentions this option".into());
        }
    }
    let text = s
        .get(params)
        .strip_suffix(')')
        .ok_or("unexpected constructor parameters")?;
    if !keyword || passed.is_empty() || text.contains(['\n', '#']) || text.ends_with(',') {
        return Err("expected a plain signature with keyword-only parameters".into());
    }
    Ok(Constructor {
        line: init.start_position().row + 1,
        parameters: format!("{text}, {}=None)", goal.option),
        arguments: passed.join(", "),
    })
}

fn bounds<'s>(s: &Source<'s>, method: Node<'_>) -> Result<&'s str> {
    let params = children(field(method, "parameters")?);
    let slot = name(s, *params.get(1).ok_or("no slot parameter")?)?;
    let read = one(
        nodes(method, "assignment").filter(|&n| {
            n.child_by_field_name("right")
                .is_some_and(|a| a.kind() == "subscript" && s.is(a, "subscript", slot))
        }),
        "range assignment",
    )?;
    let table = name(s, field(field(read, "right")?, "value")?)?;
    let [lo, hi] = children(field(read, "left")?)[..] else {
        return Err("expected paired bounds".into());
    };
    let guarded = nodes(method, "comparison_operator").any(|n| {
        n.child_count() == 3
            && n.child(0).is_some_and(|id| s.get(id) == slot)
            && n.child(1).is_some_and(|id| s.get(id) == "not in")
            && n.child(2).is_some_and(|id| s.get(id) == table)
            && n.end_byte() < read.start_byte()
    });
    let checked = nodes(method, "comparison_operator").any(|n| {
        n.start_byte() > read.end_byte()
            && n.child_count() == 5
            && n.child(0).is_some_and(|id| s.get(id) == s.get(lo))
            && n.child(4).is_some_and(|id| s.get(id) == s.get(hi))
            && [1, 3]
                .iter()
                .all(|&i| n.child(i).is_some_and(|id| s.get(id) == "<="))
    });
    if !guarded || !checked {
        return Err("missing inclusive bounds for declared slots".into());
    }
    let origin = one(
        nodes(s.root(), "identifier").filter(|&n| s.get(n) == table && python_declaration(n)),
        "range table",
    )?;
    let assignment = origin.parent().ok_or("missing range definition")?;
    if assignment.kind() != "assignment"
        || assignment.parent().and_then(|n| n.parent()) != Some(s.root())
        || assignment.end_byte() >= method.start_byte()
    {
        return Err("the range table must be a preceding module literal".into());
    }
    let rows = field(assignment, "right")?;
    if rows.kind() != "dictionary" || !(1..=128).contains(&rows.named_child_count()) {
        return Err("expected a bounded range table".into());
    }
    let mut keys = BTreeSet::new();
    for pair in children(rows) {
        let key = field(pair, "key")?;
        let range = field(pair, "value")?;
        let [a, b] = children(range)[..] else {
            return Err("missing range endpoints".into());
        };
        let number = |n| {
            s.get(n)
                .parse::<i64>()
                .map_err(|_| "expected integer limits")
        };
        if key.kind() != "tuple"
            || key.named_child_count() != 2
            || children(key).iter().any(|n| n.kind() != "string")
            || !keys.insert(s.get(key))
            || range.kind() != "tuple"
            || number(a)? > number(b)?
        {
            return Err("expected unique slot keys with ordered numeric limits".into());
        }
    }
    Ok(table)
}

pub(super) fn provide(s: &Source<'_>, plan: &Plan, installed: bool) -> Result<Piece> {
    let g = &plan.goal;
    let cls = top(s, "class_definition", &g.issuer)?;
    let func = method(s, cls, &g.limits)?;
    let base = member_import(s, &plan.scope.base, &module(&plan.scope.parent)?)?;
    if base.parent() != Some(s.root())
        || base.end_byte() >= cls.start_byte()
        || s.indent(func)? != "    "
    {
        return Err("expected an imported base and one direct provider method".into());
    }
    stable(
        s,
        s.root(),
        &[
            "set",
            "type",
            "int",
            "str",
            "len",
            "list",
            "dict",
            "super",
            "Exception",
            "any",
            "callable",
            "ValueError",
            "LookupError",
            "OSError",
        ],
    )?;
    let table = bounds(s, func)?;
    let reader = g.reader();
    let field = format!("_{}", g.option);
    if !installed
        && nodes(cls, "identifier").any(|n| {
            [
                reader.as_str(),
                &field,
                "__init__",
                "__getattribute__",
                "__setattr__",
                "__getattr__",
            ]
            .contains(&s.get(n))
        })
    {
        return Err(
            "the provider already defines a constructor, option or dynamic attribute hook".into(),
        );
    }
    let args = &plan.constructor.arguments;
    let params = &plan.constructor.parameters;
    let option = &g.option;
    let label = &g.label;
    let value = &g.value;
    let count = g.count;
    let width = g.width;
    let mut validation = String::new();
    let mut check = String::new();
    let mut failures = "Exception";
    let mut unique = String::new();
    if let Some(readers) = &g.readers {
        validation=format!("        if {option} is not None and not callable({option}):\n            raise ValueError('Expected a callable provider')\n");
        check = format!(
            "        if self.{}(actor) is not True:\n            return []\n",
            readers.permission
        );
        failures = "(LookupError, OSError, ValueError)";
        unique =
            format!("\n                    or any(item['{label}'] == text for item in result)");
    }

    let text = format!(
        r#"    def __init__{params}:
        super().__init__({args})
{validation}        self.{field} = {option}

    def {reader}(self, actor, slot):
        if self.{field} is None or slot not in {table}:
            return None
{check}        low, high = {table}[slot]
        try:
            rows = self.{field}(actor, slot)
        except {failures}:
            return []
        if type(rows) is not list or len(rows) > {count}:
            return []
        result = []
        seen = set()
        for row in rows:
            if (type(row) is not dict or len(row) != 2 or any(type(k) is not str for k in row)
                    or set(row) != {{'{label}', '{value}'}}):
                return []
            text, number = row['{label}'], row['{value}']
            if (type(text) is not str or not 1 <= len(text) <= {width}
                    or not text.isprintable() or text.strip() != text{unique}
                    or type(number) is not int or not low <= number <= high or number in seen):
                return []
            seen.add(number)
            result.append({{'{label}': text, '{value}': number}})
        return result

"#
    );
    let at = s.line(func)?.start;
    Ok(Piece::at(func, vec![Fragment::before(at, text)]))
}
