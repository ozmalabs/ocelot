//! Extend an existing positive set of suffix introducers. No regular
//! expression or complete replacement string comes from the request.
use super::*;

fn permitted(symbol: u8) -> bool {
    b"/:?#;,=@!%+._".contains(&symbol)
}

pub(in crate::repair::invariants) struct Request(u8);

pub(in crate::repair::invariants) fn parse(ticket: &str) -> Option<Request> {
    let text = ticket.to_ascii_lowercase();
    let mut lines = text.lines().filter_map(|s| {
        let s = s.trim();
        s.strip_prefix("allow ")
            .or_else(|| s.strip_prefix("accept "))
    });
    let line = lines.next()?;
    if lines.next().is_some() {
        return None;
    }
    let [q @ (b'`' | b'\'' | b'"'), symbol, end, b' ', ..] = line.as_bytes() else {
        return None;
    };
    if q != end || !permitted(*symbol) {
        return None;
    }
    let detail = line[4..].split(". ").next()?;
    if !detail.starts_with("to introduce ") && !detail.starts_with("to start ") {
        return None;
    }
    let words: Vec<_> = detail
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|w| !w.is_empty())
        .collect();
    if !words.iter().any(|&w| matches!(w, "suffix" | "tail"))
        || words.iter().any(|&w| {
            matches!(
                w,
                "except"
                    | "not"
                    | "never"
                    | "without"
                    | "unless"
                    | "only"
                    | "instead"
                    | "avoid"
                    | "and"
                    | "or"
                    | "but"
            )
        })
    {
        return None;
    }
    Some(Request(*symbol))
}

/// Only positive, literal punctuation followed by nonempty, non-space
/// text and a terminal anchor. Preserve any existing empty alternative.
fn extend(text: &str, symbol: u8) -> Option<String> {
    let (quote, rest) = text.strip_prefix('r')?.split_at_checked(1)?;
    let body = rest.strip_suffix(quote)?;
    if !matches!(quote, "'" | "\"") || body.len() > 64 || !body.is_ascii() {
        return None;
    }
    let expr = body
        .strip_suffix("\\Z")
        .or_else(|| body.strip_suffix('$'))?;
    let (left, end) = expr.split_once('[')?;
    let (members, right) = end.split_once(']')?;
    if members.is_empty() || !members.bytes().all(permitted) || members.as_bytes().contains(&symbol)
    {
        return None;
    }
    match (left, right) {
        ("", "\\S+") | ("(?:", "\\S+)?") => (),
        (_, "\\S+)") => {
            let empty = left.strip_prefix("(?:")?.strip_suffix("?|")?;
            if empty.len() != 1
                || !b"/:;,@!%#=_".contains(&empty.as_bytes()[0])
                || !members.contains(empty)
            {
                return None;
            }
        }
        _ => return None,
    }
    Some(text.replacen(']', &format!("{}]", char::from(symbol)), 1))
}

/// Follow a direct local name or a tuple assembled in alternatives.
/// Every possible assignment to the tuple must end with the same suffix.
fn assembly(
    s: &Source<'_>,
    f: Node<'_>,
    name: Node<'_>,
    arg: Node<'_>,
) -> Option<Vec<(&'static str, usize)>> {
    let tail = s.get(name);
    let body = f.child_by_field_name("body")?;
    let mut supports = vec![];
    let direct = arg.kind() == "identifier" && s.get(arg) == tail;
    if direct {
        supports.push(("compiled suffix", line(arg)));
    } else {
        if !matches!(
            s.get(arg.child_by_field_name("function")?),
            "\"\".join" | "''.join"
        ) {
            return None;
        }
        let parts = one_arg(arg)?;
        if parts.kind() != "identifier"
            || s.get(parts) == tail
            || argument(s, f, s.get(parts)).is_some()
        {
            return None;
        }
        for id in nodes(body, "identifier").filter(|&v| s.get(v) == s.get(parts) && v != parts) {
            let assignment = id.parent()?;
            let value = assignment.child_by_field_name("right")?;
            if assignment.kind() != "assignment"
                || assignment.child_by_field_name("left")? != id
                || id.start_byte() <= name.end_byte()
                || id.end_byte() >= arg.start_byte()
                || value.kind() != "tuple"
                || supports.len() >= 6
            {
                return None;
            }
            let items = suite(value);
            if !items
                .iter()
                .all(|n| matches!(n.kind(), "identifier" | "string"))
                || s.get(*items.last()?) != tail
                || items.iter().filter(|&&v| s.get(v) == tail).count() != 1
            {
                return None;
            }
            supports.push(("assembled suffix", line(assignment)));
        }
    }
    if supports.is_empty()
        || argument(s, f, tail).is_some()
        || nodes(body, "identifier")
            .filter(|&id| s.get(id) == tail)
            .count()
            != supports.len() + 1
    {
        return None;
    }
    Some(supports)
}

impl Request {
    pub(in crate::repair::invariants) fn derive(
        &self,
        s: &Source<'_>,
        stmt: Node<'_>,
    ) -> Option<Rewrite> {
        let (name, literal) = plain_assignment(stmt)?;
        if literal.kind() != "string" {
            return None;
        }
        let replacement = extend(s.get(literal), self.0)?;
        let f = enclosing(stmt, "function_definition")?;
        let body = f.child_by_field_name("body")?;
        if stmt.parent()? != body || !plain_scope(s, f) {
            return None;
        }
        let import = pattern_module(s, f)?;
        let compile = unique(nodes(body, "call").filter(|&c| s.is(c, "function", "re.compile")))?;
        let args = children(compile.child_by_field_name("arguments")?);
        if !matches!(args.as_slice(), [_])
            && !matches!(args.as_slice(),[_,flag] if matches!(s.get(*flag),"re.I"|"re.IGNORECASE"))
        {
            return None;
        }
        if stmt.end_byte() >= compile.start_byte() {
            return None;
        }
        let mut supports = assembly(s, f, name, args[0])?;
        supports.push(("pattern module", line(import)));
        supports.push(("compiled pattern", line(compile)));
        Some(Rewrite {
            rule: "extend_suffix_delimiters",
            value: char::from(self.0).to_string(),
            line: line(stmt),
            supports,
            edits: vec![Edit::replace(literal, replacement)],
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn require_one_unqualified_positive_instruction() {
        for ticket in [
            "Allow '-' to introduce the tail.",
            "Allow '\\d' to introduce a tail.",
            "Allow '^' to introduce the suffix.",
            "Allow '~' to introduce a tail.",
            "Allow '|' to introduce the suffix.",
            "Allow ']' to introduce the suffix.",
            "Allow '/' to introduce the tail only on Sundays.",
            "Allow ':' to introduce a tail.\nAllow '%' to start a suffix.",
            "Never allow '?' to introduce a tail.",
            "Allow ':' to introduce the header.",
        ] {
            assert!(parse(ticket).is_none(), "{ticket}");
        }
        assert_eq!(parse("Accept `:` to start the suffix.").unwrap().0, b':');
    }

    #[test]
    fn no_ranges_negation_escapes_or_unanchored_patterns() {
        for text in [
            r"r'[:;]\S+'",
            r"r'[^:]\S+$'",
            r"r'[@:]\S+\Z'",
            r"r'[a-z]\S+\Z'",
            r"r'[\d]\S+\Z'",
            r"r'(?:a?|[;]\S+)\Z'",
            r"r'[;].*\Z'",
            r"r'[;][%]\S+\Z'",
            r"r'[;/]\S+|xyz$'",
            r"fr'[;,]\S+\Z'",
        ] {
            assert!(extend(text, b'@').is_none(), "{text}");
        }
        for text in [r"r'(?:/?|[/;]\S+)\Z'", r"r'(?:[/;]\S+)?$'", r"r'[/;]\S+\Z'"] {
            assert_eq!(extend(text, b'@').unwrap(), text.replace("/;", "/;@"));
        }
    }
}
