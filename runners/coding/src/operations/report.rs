//! Opt-in fields on a Python argparse report backed by a single SQL cursor.
//! Select a join key for internal lookups without adding it to public output.
use super::python::function;
use crate::{evidence::Evidence, source::*};
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn quoted(value: &str) -> String {
    format!("'{}'", value.replace('\\', "\\\\").replace('\'', "\\'"))
}

fn pair(path: &str) -> Result<(&str, &str)> {
    let (left, right) = path.split_once('.').ok_or("expected a qualified name")?;
    Ok((identifier(left)?, identifier(right)?))
}

struct Query<'a> {
    table: &'a str,
    columns: Vec<&'a str>,
    extra: Vec<String>,
    offset: usize,
}

impl<'a> Query<'a> {
    fn read(s: &Source<'a>, sql: Node<'_>) -> Result<Self> {
        let parts = children(sql);
        let [_, body, _] = parts.as_slice() else {
            return Err("need one literal SELECT statement".into());
        };
        if sql.kind() != "string" || body.kind() != "string_content" {
            return Err("expected a static query".into());
        }
        let query = s.get(*body);
        let (select, rest) = query
            .trim_start()
            .strip_prefix("SELECT ")
            .and_then(|v| v.split_once("FROM "))
            .ok_or("expected SELECT columns FROM table")?;
        if !select.ends_with(char::is_whitespace)
            || query.contains([';', '\\'])
            || query.matches("SELECT ").count() != 1
            || query.contains("--")
            || query.contains("/*")
        {
            return Err("complex SQL requires a separate projection".into());
        }
        let table = identifier(rest.split_whitespace().next().ok_or("missing table")?)?;
        let columns = select.split(',').map(str::trim).collect::<Vec<_>>();
        for name in &columns {
            if name.contains('.') {
                pair(name)?;
            } else {
                identifier(name)?;
            }
        }
        let offset = body.start_byte() + query.len()
            - rest.len()
            - "FROM ".len()
            - (select.len() - select.trim_end().len());
        Ok(Self {
            table,
            columns,
            extra: vec![],
            offset,
        })
    }

    fn lookup(&mut self, key: &str) -> Result<String> {
        let (table, column) = pair(key)?;
        if table != self.table {
            return Err("lookup must refer to the primary table".into());
        }
        if !self.columns.contains(&key)
            && !self.columns.contains(&column)
            && !self.extra.iter().any(|s| s == key)
        {
            if self
                .columns
                .iter()
                .any(|c| c.ends_with(&format!(".{column}")))
            {
                return Err(format!("conflicting column {column}"));
            }
            self.extra.push(key.to_owned());
        }
        Ok(quoted(column))
    }
}

fn attribute<'a>(node: Node<'a>, s: &Source<'_>, name: &str) -> Option<Node<'a>> {
    let f = node.child_by_field_name("function")?;
    if !s.is(f, "attribute", name) {
        return None;
    }
    f.child_by_field_name("object")
}

pub(super) fn extend(
    s: &Source<'_>,
    g: &mut Evidence,
    command: &str,
    option: &str,
    help: &str,
    fields: &[&str],
) -> Result<Vec<Edit>> {
    let flag = option
        .strip_prefix("--")
        .ok_or("expected a long option")?
        .replace('-', "_");
    identifier(&flag)?;
    let report = function(s, g, command)?;
    let params = field(report, "parameters")?;
    let signature = children(params);
    let (new_param, separator) = match signature.as_slice() {
        [first] if first.kind() == "identifier" => (true, ", *, "),
        [first, sep, last]
            if first.kind() == "identifier"
                && sep.kind() == "keyword_separator"
                && s.is(*last, "name", &flag)
                && s.is(*last, "value", "False") =>
        {
            (false, "")
        }
        _ => return Err("expected a single context argument and no conflicting options".into()),
    };
    let parser=g.one(&format!("{command} subcommand"),nodes(s.root(),"call")
        .filter(|n|attribute(*n,s,"add_parser").is_some() && n.child_by_field_name("arguments").is_some_and(|a|
            matches!(children(a).as_slice(),[key] if s.get(*key)==quoted(command) || s.get(*key)==format!("\"{command}\"")))))?;
    let registration = format!(
        ".add_argument(\n{}    {}, action='store_true', help={})",
        s.indent(parser)?,
        quoted(option),
        quoted(help)
    );
    let has_option = s.text[parser.end_byte()..].starts_with(&registration);
    if !has_option
        && parser
            .parent()
            .is_none_or(|n| n.kind() != "expression_statement")
    {
        return Err("expected a standalone subcommand declaration".into());
    }
    let iteration = g.one(
        "loop over database rows",
        nodes(report, "for_statement").filter(|n| {
            enclosing(*n, "function_definition") == Some(report)
                && n.child_by_field_name("right")
                    .is_some_and(|r| attribute(r, s, "execute").is_some())
        }),
    )?;
    let cursor = field(iteration, "right")?;
    let db = identifier(s.get(attribute(cursor, s, "execute").ok_or("missing database")?))?;
    let row = identifier(s.get(field(iteration, "left")?))?;
    let args = children(field(cursor, "arguments")?);
    let [sql] = args.as_slice() else {
        return Err("expected a single SELECT string".into());
    };
    let mut query = Query::read(s, *sql)?;
    let body = field(iteration, "body")?;
    let append = g.one(
        "public row appended per iteration",
        nodes(body, "call").filter(|n| {
            attribute(*n, s, "append").is_some()
                && n.parent().and_then(|stmt| stmt.parent()) == Some(body)
        }),
    )?;
    let target = identifier(s.get(attribute(append, s, "append").ok_or("no result list")?))?;
    g.one(
        &format!("empty list {target} before iteration"),
        nodes(report, "assignment").filter(|n| {
            s.is(*n, "left", target)
                && s.is(*n, "right", "[]")
                && n.end_byte() < iteration.start_byte()
                && enclosing(*n, "function_definition") == Some(report)
        }),
    )?;
    let app_args = children(field(append, "arguments")?);
    let [public] = app_args.as_slice() else {
        return Err("expected a single public record".into());
    };
    if !s.is(*public, "function", "dict") {
        return Err("expected an explicit dict projection".into());
    }
    let mut reserved = BTreeSet::new();
    for item in children(field(*public, "arguments")?) {
        reserved.insert(s.get(field(item, "name")?));
    }
    let indent = s.indent(append)?;
    let step = indent
        .strip_prefix(s.indent(iteration)?)
        .filter(|v| !v.is_empty())
        .ok_or("expected an indented function")?;
    let inner = format!("{indent}{step}");
    let cont = format!("{inner}{step}");
    let mut out = BTreeMap::<&str, Vec<(&str, String)>>::new();
    let mut seen = BTreeSet::new();
    let mut rest = fields;
    if rest.is_empty() {
        return Err("name the requested fields".into());
    }
    while !rest.is_empty() {
        let key = rest[0];
        let (group, leaf) = if key.contains('.') {
            pair(key)?
        } else {
            ("", identifier(key)?)
        };
        if !seen.insert(key)
            || reserved.contains(key)
            || reserved.contains(group)
            || (!group.is_empty() && seen.contains(group))
            || out.contains_key(key)
        {
            return Err(format!("duplicate or overlapping output {key}"));
        }
        let (value,tail)=match rest{
            [_,"as",literal,tail @ ..]=>(quoted(literal),tail),
            [_,"via",helper,"by",column,tail @ ..]=>{
                identifier(column)?;
                let call=function(s,g,helper)?;
                let parameters=children(field(call,"parameters")?);
                if parameters.len()!=2 || !parameters.iter().all(|p|p.kind()=="identifier") || call==report
                    || !query.columns.contains(column){return Err(format!("check {helper} and column {column}"));}
                (format!("{helper}({db}, {row}[{}])",quoted(column)),tail)
            }
            [_,"if",foreign,"matches",primary,tail @ ..]=>{
                let (table,column)=pair(foreign)?;
                let key=query.lookup(primary)?;
                (format!("{db}.execute('SELECT 1 FROM {table} WHERE {column}=?', ({row}[{key}],)).fetchone() is not None"),tail)
            }
            _=>return Err("use <field> as <text>, via <helper> by <column>, or if <table.key> matches <table.key>".into()),
        };
        out.entry(group).or_default().push((leaf, value));
        rest = match tail {
            [] => &[],
            ["and", more @ ..] if !more.is_empty() => more,
            _ => return Err("separate report fields with 'and'".into()),
        };
    }
    let mut result = vec![];
    for (group, entries) in out {
        let pairs = entries
            .into_iter()
            .map(|(k, v)| format!("{k}={v}"))
            .collect::<Vec<_>>();
        if group.is_empty() {
            result.extend(pairs);
        } else {
            result.push(format!(
                "{group}=dict(\n{cont}{step}{},\n{cont})",
                pairs.join(&format!(",\n{cont}{step}"))
            ));
        }
    }
    let update = format!(
        "\n{indent}if {flag}:\n{inner}{target}[-1].update(\n{cont}{},\n{inner})",
        result.join(&format!(",\n{cont}"))
    );
    let has_update = s.text[append.end_byte()..].starts_with(&update);
    if !new_param && has_option && has_update && query.extra.is_empty() {
        return Ok(vec![]);
    }
    if !new_param
        || has_option
        || has_update
        || nodes(report, "identifier").any(|n| s.get(n) == flag)
        || append
            .parent()
            .and_then(|n| n.next_named_sibling())
            .is_some()
    {
        return Err("partial or conflicting report option".into());
    }
    s.line(append)?;
    s.line(parser)?;
    let mut edits = vec![
        Edit::insert(params.end_byte() - 1, format!("{separator}{flag}=False")),
        Edit::insert(append.end_byte(), update),
        Edit::insert(parser.end_byte(), registration),
    ];
    if !query.extra.is_empty() {
        edits.push(Edit::insert(
            query.offset,
            format!(",{}", query.extra.join(",")),
        ));
    }
    Ok(edits)
}
