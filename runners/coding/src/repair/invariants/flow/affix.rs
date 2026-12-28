//! Extend a string case by an explicitly named prefix or suffix, or
//! exempt it from removal. Bind a single literal in the heading. Never
//! parse a patch, a code snippet or a failed assertion as an operand.
use super::*;

pub(in crate::repair::invariants) struct Request<'a> {
    part: &'a str,
    method: &'static str,
    index: &'static str,
    preserve: bool,
}

fn literal(token: &str) -> Option<&str> {
    let mark = token.chars().next()?;
    let value = token.strip_prefix(mark)?.strip_suffix(mark)?;
    (matches!(mark, '"' | '\'')
        && (1..=16).contains(&value.len())
        && value
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b)))
    .then_some(value)
}

pub(in crate::repair::invariants) fn parse(ticket: &str) -> Option<Request<'_>> {
    let heading = ticket.lines().next()?;
    let lower = heading.to_ascii_lowercase();
    let mut hits = [
        ("ending in ", false),
        ("ending with ", false),
        ("starting with ", true),
        ("beginning with ", true),
        ("prefix ", true),
        ("suffix ", false),
    ]
    .into_iter()
    .flat_map(|(phrase, begin)| {
        lower
            .match_indices(phrase)
            .map(move |(i, _)| (i, phrase, begin))
    });
    let (at, phrase, begin) = hits.next()?;
    if hits.next().is_some() || at > 0 && !heading[..at].ends_with(char::is_whitespace) {
        return None;
    }
    let rest = &heading[at + phrase.len()..];
    let quote = rest.chars().next()?;
    if !matches!(quote, '"' | '\'') {
        return None;
    }
    let end = rest[1..].find(quote)? + 2;
    let token = &rest[..end];
    let part = literal(token)?;
    let tail = &rest[end..];
    if !tail.is_empty() && !tail.starts_with([' ', '.']) {
        return None;
    }
    let words = ticket.to_ascii_lowercase();
    let target = format!(" {} to ", token);
    let add = ticket.match_indices(&target).any(|(at, _)| {
        let prefix = ticket[..at].trim_end();
        let start = prefix.rsplit(['.', '\n', '!', '?']).next().unwrap_or("");
        start.trim().eq_ignore_ascii_case("add")
    });
    let preserve = words.contains("unchanged")
        && lower
            .split_ascii_whitespace()
            .any(|w| matches!(w, "stop" | "preserve" | "keep" | "leave"));
    if add == preserve
        || ["or ", "and "].iter().any(|w| tail.trim().starts_with(w))
        || lower.split_ascii_whitespace().any(|w| {
            matches!(
                w,
                "not" | "never" | "don't" | "avoid" | "except" | "without"
            )
        })
    {
        return None;
    }
    let (method, index) = if begin {
        ("startswith", "0")
    } else {
        ("endswith", "-1")
    };
    Some(Request {
        part,
        method,
        index,
        preserve,
    })
}

// The early return can preserve a saved spelling, provided it really is
// the same argument. In particular, never copy a sentinel from a branch.
fn saved_input(
    s: &Source<'_>,
    f: Node<'_>,
    root: Node<'_>,
    name: &str,
    value: &str,
) -> Option<usize> {
    let body = f.child_by_field_name("body")?;
    if name == value && stable(s, body, name) {
        return Some(line(argument(s, f, name)?));
    }
    let write =
        unique(nodes(body, "identifier").filter(|&n| s.get(n) == value && python_declaration(n)))?;
    let set = enclosing(write, "assignment")?;
    if set.end_byte() >= root.start_byte() || set.parent()?.parent()? != body || name == value {
        return None;
    }
    let left = set.child_by_field_name("left")?;
    let right = set.child_by_field_name("right")?;
    if left != write || s.get(right) != name {
        let [saved, updated] = children(left)[..] else {
            return None;
        };
        let [original, _] = children(right)[..] else {
            return None;
        };
        if saved != write
            || s.get(original) != name
            || s.get(updated) != name
            || !matches!(left.kind(), "pattern_list" | "tuple_pattern")
            || !matches!(right.kind(), "expression_list" | "tuple")
        {
            return None;
        }
    }
    if nodes(body, "identifier")
        .any(|id| id.start_byte() < set.start_byte() && s.get(id) == name && python_declaration(id))
    {
        return None;
    }
    Some(line(write))
}

fn only(block: Node<'_>) -> Option<Node<'_>> {
    unique(suite(block).into_iter())
}

fn result<'n, 's>(s: &Source<'s>, stmt: Node<'n>) -> Option<(&'s str, Node<'n>)> {
    if stmt.kind() == "return_statement" && stmt.named_child_count() == 1 {
        Some(("return", stmt.named_child(0)?))
    } else {
        let (name, expr) = plain_assignment(stmt)?;
        (stmt.named_child(0)?.child_count() == 3).then_some((s.get(name), expr))
    }
}

impl Request<'_> {
    fn call<'s>(&self, s: &Source<'s>, n: Node<'_>) -> Option<(&'s str, &'s str)> {
        let f = n.child_by_field_name("function")?;
        let variable = f.child_by_field_name("object")?;
        let a = one_arg(n)?;
        if variable.kind() != "identifier"
            || !s.is(f, "attribute", self.method)
            || a.kind() != "string"
        {
            return None;
        }
        Some((s.get(variable), literal(s.get(a))?))
    }

    fn extend(
        &self,
        s: &Source<'_>,
        stmt: Node<'_>,
        branch: Node<'_>,
        f: Node<'_>,
    ) -> Option<Rewrite> {
        let yes = only(branch.child_by_field_name("consequence")?)?;
        if result(s, yes)?.0 != result(s, stmt)?.0 {
            return None;
        }
        let condition = branch.child_by_field_name("condition")?;
        let mut left = condition;
        let mut others = vec![];
        while left.kind() == "boolean_operator" && s.is(left, "operator", "or") {
            if others.len() >= 8 {
                return None;
            }
            others.push(self.call(s, left.child_by_field_name("right")?)?);
            left = left.child_by_field_name("left")?;
        }
        let (name, edit) = match left.kind() {
            "comparison_operator" if left.child_count() == 3 && s.get(left.child(1)?) == "==" => {
                let read = left.child(0)?;
                let name = read.child_by_field_name("value")?;
                let old = literal(s.get(left.child(2)?))?;
                if read.kind() != "subscript"
                    || !s.is(read, "subscript", self.index)
                    || name.kind() != "identifier"
                    || old.len() != 1
                    || self.part.len() != 1
                    || old == self.part
                {
                    return None;
                }
                (
                    s.get(name),
                    Edit::replace(left, format!("{} in '{old}{}'", s.get(read), self.part)),
                )
            }
            "call" => {
                let (name, old) = self.call(s, left)?;
                if self.redundant(old) {
                    return None;
                }
                (
                    name,
                    Edit::replace(one_arg(left)?, format!("('{old}', '{}')", self.part)),
                )
            }
            _ => return None,
        };
        if others.iter().any(|&(n, v)| n != name || self.redundant(v))
            || nodes(condition, "comment").next().is_some()
        {
            return None;
        }
        let input = argument(s, f, name)?;
        Some(Rewrite {
            rule: "extend_affix_case",
            line: line(stmt),
            value: self.part.into(),
            supports: vec![
                ("input parameter", line(input)),
                ("checked affix", line(condition)),
                ("matching result", line(yes)),
            ],
            edits: vec![edit],
        })
    }

    fn redundant(&self, old: &str) -> bool {
        if self.index == "0" {
            self.part.starts_with(old)
        } else {
            self.part.ends_with(old)
        }
    }

    fn preserve(
        &self,
        s: &Source<'_>,
        stmt: Node<'_>,
        fallback: Node<'_>,
        f: Node<'_>,
    ) -> Option<Rewrite> {
        let (_, take) = result(s, stmt)?;
        let name = take.child_by_field_name("value")?;
        if take.kind() != "subscript"
            || name.kind() != "identifier"
            || !s.is(
                take,
                "subscript",
                if self.index == "0" { "1:" } else { ":-1" },
            )
        {
            return None;
        }
        let var = s.get(name);
        let input = argument(s, f, var)?;
        let earlier = unique(suite(fallback.parent()?).into_iter().filter(|n| {
            n.kind() == "elif_clause"
                && n.child_by_field_name("condition").is_some_and(|a| {
                    a.kind() == "not_operator"
                        && a.named_child(0)
                            .and_then(|test| self.call(s, test))
                            .is_some_and(|(k, old)| {
                                k == var
                                    && old.len() == 1
                                    && self.part.len() > 1
                                    && self.redundant(old)
                            })
                })
        }))?;
        let exit = only(earlier.child_by_field_name("consequence")?)?;
        let value = exit.named_child(0)?;
        if exit.kind() != "return_statement"
            || value.kind() != "identifier"
            || exit.named_child_count() != 1
            || nodes(fallback.parent()?, "identifier")
                .any(|id| (s.get(id) == var || s.get(id) == s.get(value)) && python_declaration(id))
        {
            return None;
        }
        simple(s, exit)?;
        let saved = saved_input(s, f, fallback.parent()?, var, s.get(value))?;
        let nl = newline(s);
        let base = s.indent(fallback).ok()?;
        let indent = s.indent(stmt).ok()?;
        let guard = format!(
            "elif {var}.{}('{}'):{nl}{indent}{}{nl}{base}",
            self.method,
            self.part,
            s.get(exit)
        );
        Some(Rewrite {
            rule: "preserve_affix",
            line: line(stmt),
            value: self.part.into(),
            supports: vec![
                ("input parameter", line(input)),
                ("checked affix", line(earlier)),
                ("original input", saved),
                ("return unchanged", line(exit)),
            ],
            edits: vec![Edit::insert(fallback.start_byte(), guard)],
        })
    }

    pub(in crate::repair::invariants) fn derive(
        &self,
        s: &Source<'_>,
        stmt: Node<'_>,
    ) -> Option<Rewrite> {
        let block = stmt.parent()?;
        let fallback = block.parent()?;
        if fallback.kind() != "else_clause" || only(block)? != stmt {
            return None;
        }
        let f = enclosing(stmt, "function_definition")?;
        let root = fallback.parent()?;
        if root.kind() != "if_statement" || !plain_scope(s, f) {
            return None;
        }
        if self.preserve {
            return self.preserve(s, stmt, fallback, f);
        }
        let branch = fallback.prev_named_sibling()?;
        self.extend(
            s,
            stmt,
            if branch.kind() == "elif_clause" {
                branch
            } else {
                root
            },
            f,
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_one_requested_literal() {
        assert!(parse("Include names ending in 'a'\nAdd 'a' to the group").is_some());
        for bad in [
            "ending in ''\nAdd '' to the group",
            "ending in 'a'\nDo not add 'a' to the group",
            "ending in 'a'\nAdd 'A' to the group",
            "ending in 'a' or 'b'\nAdd 'a' to the group",
            "ending in 'a' starting with 'b'\nAdd 'a' to the group",
            "not ending in 'a'\nAdd 'a' to the group",
            "ending in 'a'foo\nAdd 'a' to the group",
            "suffix 'a+b'\nAdd 'a+b' to the group",
            "prefix 'é'\nAdd 'é' to the group",
            "ending in 'a'\nAssertionError: Add 'a' to the group",
        ] {
            assert!(parse(bad).is_none(), "{bad}");
        }
    }

    fn count(code: &str, ticket: &str) -> usize {
        let s = Source::snapshot("mod.py", code).unwrap();
        let request = parse(ticket).unwrap();
        nodes(s.root(), "return_statement")
            .filter(|&stmt| request.derive(&s, stmt).is_some())
            .count()
    }

    #[test]
    fn reject_an_unrelated_return_or_slice() {
        let code="def base(name):\n    raw = name\n    if not name:\n        return name\n    elif not name.startswith('_'):\n        return raw\n    else:\n        return name[1:]\n";
        let request = "Keep names starting with '__' unchanged";
        assert_eq!(count(code, request), 1);
        for bad in [
            code.replace("= name", "= other"),
            code.replace("return raw", "return missing"),
            code.replace("name[1:]", "name[2:]"),
            code.replace("startswith", "endswith"),
            code.replace("startswith('_')", "startswith('.')"),
            code.replace("raw =", "first ="),
            code.replace("return raw", "return strip(name)"),
        ] {
            assert_eq!(count(&bad, request), 0, "{bad}");
        }
    }
}
