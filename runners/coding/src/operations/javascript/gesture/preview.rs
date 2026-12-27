//! Infer a reversible display mapping from a literal for-of loop. The
//! preview and its inverse must use the same keys, lookup and formatter.
use super::{click, comment, member, stable};
use crate::{evidence::Evidence, source::*};
use std::collections::BTreeSet;
use tree_sitter::Node;

pub(super) struct Form<'a> {
    pub keys: &'a str,
    pub format: &'a str,
    pub lookup: &'a str,
    initial_keys: String,
    initial_lookup: String,
    index: &'a str,
    draw: &'a str,
    indent: &'a str,
    apply: Node<'a>,
}

pub(super) struct Rollback {
    pub original: String,
    pub pristine: bool,
    pub capture: String,
    pub body: String,
}

fn expression(stmt: Node<'_>) -> Result<Node<'_>> {
    if stmt.kind() != "expression_statement" || stmt.named_child_count() != 1 {
        return Err("expected one expression".into());
    }
    stmt.named_child(0).ok_or("missing expression".into())
}

fn assign<'a>(src: &Source<'_>, stmt: Node<'a>, path: &str) -> Result<Node<'a>> {
    let call = expression(stmt)?;
    if call.kind() == "call_expression" && src.is(call, "function", "Object.assign") {
        if let [target, value] = children(field(call, "arguments")?).as_slice() {
            if src.get(*target) == path {
                return Ok(*value);
            }
        }
    }
    Err(format!("expected an assignment to {path}"))
}

fn coordinate_keys<'a>(src: &Source<'a>, array: Node<'_>) -> Result<&'a str> {
    let items = children(array);
    let mut seen = BTreeSet::new();
    if array.kind() != "array"
        || !(1..=16).contains(&items.len())
        || array.child_count() != items.len() * 2 + 1
    {
        return Err("need a small, dense list of field names".into());
    }
    for item in items {
        let word = src.get(item);
        if item.kind() != "string" || word.len() < 3 || word.len() > 66 {
            return Err("expected a literal field name".into());
        }
        let key = identifier(&word[1..word.len() - 1])?;
        if !seen.insert(key.to_ascii_uppercase()) {
            return Err("field names overlap".into());
        }
    }
    Ok(src.get(array))
}

fn formatter<'a>(src: &Source<'a>, value: Node<'_>, model: &str, index: &str) -> Result<&'a str> {
    let method = field(value, "function")?;
    let subscript = field(method, "object")?;
    let precision = field(value, "arguments")?;
    if value.kind() != "call_expression"
        || method.kind() != "member_expression"
        || !src.is(method, "property", "toFixed")
        || subscript.kind() != "subscript_expression"
        || !src.is(subscript, "object", model)
        || !src.is(subscript, "index", index)
        || !matches!(children(precision).as_slice(),[n] if n.kind()=="number" && src.get(*n).parse::<u8>().is_ok_and(|v|v<=100))
    {
        return Err("expected a fixed-precision preview of the indexed value".into());
    }
    Ok(&src.text[subscript.end_byte()..value.end_byte()])
}

fn display<'a>(
    src: &Source<'a>,
    g: &mut Evidence,
    context: Node<'_>,
    target: Node<'_>,
    index: &str,
) -> Result<(&'a str, String, bool)> {
    let lookup = field(target, "object")?;
    if target.kind() != "member_expression"
        || !src.is(target, "property", "value")
        || lookup.kind() != "call_expression"
    {
        return Err("expected a write to an input value".into());
    }
    click::lookup(src, g, context, lookup)?;
    let arguments = children(field(lookup, "arguments")?);
    let [id] = arguments.as_slice() else {
        return Err("expected one element id".into());
    };
    if id.kind() != "binary_expression"
        || !src.is(*id, "operator", "+")
        || field(*id, "left")?.kind() != "string"
    {
        return Err("expected a literal prefix plus the field name".into());
    }
    let key = field(*id, "right")?;
    let upper = src.get(key) == format!("{index}.toUpperCase()");
    if !upper && src.get(key) != index {
        return Err("unsupported field name conversion".into());
    }
    let initial = format!(
        "{}{}{}",
        &src.text[lookup.start_byte()..key.start_byte()],
        index,
        &src.text[key.end_byte()..lookup.end_byte()]
    );
    Ok((src.get(lookup), initial, upper))
}

pub(super) fn infer<'a>(
    src: &'a Source<'a>,
    g: &mut Evidence,
    movement: Node<'a>,
    path: &str,
) -> Result<Form<'a>> {
    let (state, _) = member(path)?;
    let head = movement.named_child(0).ok_or("missing move handler")?;
    if head.kind() != "if_statement"
        || head.child_by_field_name("alternative").is_some()
        || (src.get(ungroup(field(head, "condition")?)) != format!("!{state}")
            && !super::pointer::guarded(src, movement, state))
        || src.get(field(head, "consequence")?) != "return;"
    {
        return Err("the move handler must stop when the interaction is absent".into());
    }
    let branch = g.one(
        "move branch for the selected object",
        children(movement).into_iter().filter(|&n| {
            n.kind() == "if_statement"
                && n.child_by_field_name("condition")
                    .is_some_and(|test| src.get(ungroup(test)) == path)
        }),
    )?;
    let body = field(branch, "consequence")?;
    let statements = children(body);
    let [.., apply, fields, draw, exit] = statements.as_slice() else {
        return Err("expected a preview, field updates, redraw and return".into());
    };
    if branch.child_by_field_name("alternative").is_some()
        || body.kind() != "statement_block"
        || src.get(*exit) != "return;"
        || fields.kind() != "for_in_statement"
        || !src.is(*fields, "kind", "const")
        || !src.is(*fields, "operator", "of")
    {
        return Err("expected a direct preview followed by a field loop".into());
    }
    let drawing = expression(*draw)?;
    if drawing.kind() != "call_expression"
        || !src.is(drawing, "arguments", "()")
        || field(drawing, "function")?.kind() != "identifier"
        || !src.get(*draw).ends_with(';')
    {
        return Err("expected a simple redraw".into());
    }
    let model = identifier(src.get(assign(src, *apply, path)?))?;
    let decl = g.one(
        "local preview value",
        nodes(body, "variable_declarator").filter(|&n| src.is(n, "name", model)),
    )?;
    if !decl
        .parent()
        .is_some_and(|n| n.parent() == Some(body) && src.is(n, "kind", "const"))
        || decl.end_byte() >= apply.start_byte()
    {
        return Err("expected a prior local preview value".into());
    }
    stable(src, body, field(decl, "name")?)?;
    let index = identifier(src.get(field(*fields, "left")?))?;
    let keys = coordinate_keys(src, field(*fields, "right")?)?;
    let write = expression(field(*fields, "body")?)?;
    if write.kind() != "assignment_expression" || index == model {
        return Err("expected a simple field assignment".into());
    }
    let format = formatter(src, field(write, "right")?, model, index)?;
    let context = movement
        .parent()
        .and_then(|a| a.parent())
        .ok_or("missing pointer target")?;
    let (lookup, initial_lookup, upper) = display(src, g, context, field(write, "left")?, index)?;
    let indent = src.indent(branch)?;
    if indent.is_empty()
        || src.indent(*apply)? != indent.repeat(2)
        || nodes(*fields, "comment").next().is_some()
    {
        return Err("need a plain field loop and consistent indentation".into());
    }
    Ok(Form {
        keys,
        format,
        lookup,
        initial_keys: if upper {
            keys.to_ascii_uppercase()
        } else {
            keys.into()
        },
        initial_lookup,
        index,
        draw: src.get(*draw),
        indent,
        apply: *apply,
    })
}

impl Form<'_> {
    pub fn capture(&self, text: String) -> Edit {
        Edit::insert(
            self.apply.start_byte(),
            format!("{text}\n{}", self.indent.repeat(2)),
        )
    }

    pub fn captured(&self, src: &Source<'_>, text: &str) -> bool {
        self.apply
            .prev_named_sibling()
            .is_some_and(|s| src.get(s) == text)
    }

    pub fn rollback(
        &self,
        src: &Source<'_>,
        cancel: Node<'_>,
        path: &str,
        storage: &str,
        note: &[&str],
    ) -> Result<Rollback> {
        let (state, item) = member(path)?;
        let (_, slot) = member(storage)?;
        let statements = children(cancel);
        let guarded = super::pointer::guarded(src, cancel, state);
        let [branch, reset] = &statements[usize::from(guarded)..] else {
            return Err("expected one cancellation branch then cleanup".into());
        };
        if branch.kind() != "if_statement"
            || branch.child_by_field_name("alternative").is_some()
            || src.get(*reset) != format!("{state}=undefined;")
        {
            return Err("unrecognized cancellation cleanup".into());
        }
        let body = field(*branch, "consequence")?;
        let statements = children(body);
        let [.., copy, draw] = statements.as_slice() else {
            return Err("expected cancellation to restore and redraw".into());
        };
        let original = src.get(assign(src, *copy, path)?);
        if body.kind() != "statement_block"
            || member(original)?.0 != state
            || original == storage
            || original == path
            || src.get(*draw) != self.draw
            || !src.get(*copy).ends_with(';')
        {
            return Err(
                "need the same redraw and a separate backup on the same interaction".into(),
            );
        }
        let pristine = statements.len() == 2
            && nodes(cancel, "comment").next().is_none()
            && src.get(ungroup(field(*branch, "condition")?)) == format!("{state}?.{item}");
        let (one, two, three) = (self.indent, self.indent.repeat(2), self.indent.repeat(3));
        let note = comment(note, &two)?;
        let (keys, index, lookup, format) = (self.keys, self.index, self.lookup, self.format);
        let local = |base: &str| {
            let mut name = base.to_owned();
            while name == state || name == index || lookup.starts_with(&format!("{name}(")) {
                name.push('_');
            }
            name
        };
        let (position, input) = (local("i"), local("field"));
        let capture = format!(
            "{storage}??={}.map({index}=>{}.value);",
            self.initial_keys, self.initial_lookup
        );
        let prefix = if guarded {
            format!("{one}{}\n", src.get(cancel.named_child(0).unwrap()))
        } else {
            String::new()
        };
        let body = format!(
            "{{\n{prefix}\
            {one}if({state}?.{slot}){{\n\
            {two}{note}for(const [{position},{index}] of {keys}.entries()){{\n\
            {three}const {input}={lookup};\n\
            {three}if({input}.value==={path}[{index}]{format}){input}.value={storage}[{position}];\n\
            {two}}}\n\
            {two}{}{}\n\
            {one}}}\n\
            {one}{}\n}}",
            src.get(*copy),
            self.draw,
            src.get(*reset)
        );
        Ok(Rollback {
            original: original.into(),
            pristine,
            capture,
            body,
        })
    }
}
