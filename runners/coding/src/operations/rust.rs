use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

/// Replace an optional scalar extraction with a structured reading. Keep the
/// existing success flag conditional on an actual value (zero is a value).
pub(super) struct Reading<'a> {
    pub target: &'a str,
    pub constructor: &'a str,
    pub arg: &'a str,
    pub binding: &'a str,
    pub value: &'a str,
    pub evidence: &'a str,
    pub owner: &'a str,
}

fn assignments(block: Node<'_>) -> Result<Vec<Node<'_>>> {
    children(block)
        .into_iter()
        .map(|stmt| {
            stmt.named_child(0)
                .filter(|n| {
                    n.kind() == "assignment_expression" && stmt.kind() == "expression_statement"
                })
                .ok_or_else(|| "expected only assignments on success".into())
        })
        .collect()
}

impl Reading<'_> {
    pub fn plan(&self, s: &Source<'_>, g: &mut Evidence) -> Result<Vec<Edit>> {
        let Self {
            target,
            constructor,
            arg,
            binding,
            value,
            evidence,
            owner,
        } = *self;
        let (receiver, member) = target.split_once('.').ok_or("expected a field target")?;
        for name in [receiver, member, arg, binding, value, evidence, owner]
            .into_iter()
            .chain(constructor.split("::"))
        {
            identifier(name)?;
        }
        if binding == value || member == evidence || [binding, value].contains(&receiver) {
            return Err("reading must have distinct bindings and fields".into());
        }
        let function = g.one(
            &format!("Rust function {owner}"),
            nodes(s.root(), "function_item").filter(|n| s.is(*n, "name", owner)),
        )?;
        let parameters = field(function, "parameters")?;
        g.one(
            &format!("argument {arg}"),
            nodes(parameters, "parameter").filter(|n| s.is(*n, "pattern", arg)),
        )?;
        let body = field(function, "body")?;
        let update = g.one(
            &format!("assignment to {target}"),
            nodes(body, "assignment_expression").filter(|n| {
                s.is(*n, "left", target) && enclosing(*n, "function_item") == Some(function)
            }),
        )?;
        let block = enclosing(update, "block").ok_or("missing update block")?;
        let writes = assignments(block)?;
        let tail = match writes.as_slice() {
            [one] if *one == update => String::new(),
            [one, flag]
                if *one == update
                    && s.is(*flag, "right", "true")
                    && field(*flag, "left")?.kind() == "identifier" =>
            {
                s.get(*flag).to_owned()
            }
            _ => return Err("expected one value assignment and an optional success flag".into()),
        };
        let guard = enclosing(block, "if_expression").ok_or("no conditional update")?;
        let mut outer = guard;
        let condition = field(guard, "condition")?;
        if condition.kind() != "let_condition" {
            outer = enclosing(guard, "if_expression").ok_or("missing optional extraction")?;
            if children(field(outer, "consequence")?).len() != 1 {
                return Err("cannot replace additional conditional work".into());
            }
        }
        if [outer, guard]
            .iter()
            .any(|n| n.child_by_field_name("alternative").is_some())
            || enclosing(outer, "block") != Some(body)
            || nodes(outer, "line_comment").next().is_some()
            || nodes(outer, "block_comment").next().is_some()
        {
            return Err(
                "expected a top-level optional extraction without alternatives or comments".into(),
            );
        }
        let optional = field(outer, "condition")?;
        let pattern = field(optional, "pattern")?;
        let parts = children(pattern);
        let [kind, variable] = parts.as_slice() else {
            return Err("expected Some(binding)".into());
        };
        if s.get(*kind) != "Some" || variable.kind() != "identifier" {
            return Err("expected a simple Some binding".into());
        }
        let old = s.get(*variable);
        let indent = s.indent(outer)?;
        let mut statements=format!("let {binding} = {constructor}({arg});\n{indent}if let Some({value}) = {binding}.{value} {{\n{indent}    {target} = {value};\n");
        if !tail.is_empty() {
            statements.push_str(&format!("{indent}    {tail};\n"));
        }
        statements.push_str(&format!(
            "{indent}}}\n{indent}{receiver}.{evidence} = Some({binding});"
        ));
        let previous = field(optional, "value")?;
        if s.get(previous) == format!("{binding}.{value}") {
            let stmt = outer.parent().ok_or("missing conditional statement")?;
            let begin = stmt
                .prev_named_sibling()
                .ok_or("missing reading declaration")?;
            let end = stmt
                .next_named_sibling()
                .ok_or("missing evidence assignment")?;
            if s.text[begin.start_byte()..end.end_byte()] == statements {
                return Ok(vec![]);
            }
            return Err("partially applied reading change".into());
        }
        let mut base = previous;
        while base.kind() == "call_expression" {
            let f = field(base, "function")?;
            if f.kind() != "field_expression" {
                break;
            }
            base = field(f, "value")?;
        }
        if s.get(base) != arg || previous == base {
            return Err(format!("the extraction does not operate on {arg}"));
        }
        if outer != guard && s.get(condition) != format!("{old}.is_finite()") {
            return Err("unrecognized filter on the optional value".into());
        }
        let rhs = field(update, "right")?;
        if s.get(rhs) != old && !(rhs.kind() == "type_cast_expression" && s.is(rhs, "value", old)) {
            return Err("the scalar assignment has other computations".into());
        }
        if nodes(function, "identifier")
            .any(|n| [binding, value].contains(&s.get(n)) && s.get(n) != old)
            || nodes(body, "assignment_expression")
                .any(|n| s.is(n, "left", &format!("{receiver}.{evidence}")))
        {
            return Err("reading variable or evidence destination is already used".into());
        }
        Ok(vec![Edit::replace(outer, statements)])
    }
}
