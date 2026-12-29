use super::*;
use tree_sitter::Node;

pub(super) struct Group<'n> {
    node: Node<'n>,
    prefix: String,
    names: Vec<String>,
    pub line: usize,
    pub scope: Guard,
    pub globs: BTreeSet<String>,
}

fn local(text: &str) -> &str {
    text.strip_prefix("crate::")
        .or_else(|| text.strip_prefix("self::"))
        .unwrap_or(text)
}

pub(super) fn members(s: &Source<'_>, arg: Node<'_>) -> Result<Vec<String>> {
    let entries = match arg.kind() {
        "scoped_identifier" => vec![field(arg, "name")?],
        "scoped_use_list" => children(field(arg, "list")?),
        _ => return Err("use a direct name or a flat group".into()),
    };
    if entries.is_empty()
        || entries.len() > 512
        || entries.iter().any(|item| item.kind() != "identifier")
        || ["line_comment", "block_comment"]
            .into_iter()
            .any(|kind| nodes(arg, kind).next().is_some())
    {
        return Err("cannot preserve the meaning of a nested, aliased or annotated group".into());
    }
    let names = entries
        .into_iter()
        .map(|n| items::plain(s.get(n)).map(String::from))
        .collect::<Result<Vec<_>>>()?;
    if names.iter().collect::<BTreeSet<_>>().len() != names.len() {
        return Err("repeated import".into());
    }
    Ok(names)
}

pub(super) fn inspect<'s>(
    s: &'s Source<'_>,
    module: &str,
    wanted: &BTreeSet<String>,
) -> Result<Group<'s>> {
    let root = items::explicit(s)?;
    let module_guard = items::module(s, module)?;
    let mut globs = BTreeSet::new();
    let mut found = None;
    for n in children(s.root()) {
        if n.kind() == "use_declaration" {
            let arg = field(n, "argument")?;
            if let Some(glob) = nodes(n, "use_wildcard").next() {
                let path = s
                    .get(glob)
                    .strip_suffix("::*")
                    .ok_or("unknown glob source")?;
                let name = local(path);
                if arg != glob || name == module || !globs.insert(name.to_owned()) {
                    return Err("expected one unambiguous public group".into());
                }
                items::module(s, name)?;
            }
            if items::visible(s, n)
                && arg
                    .child_by_field_name("path")
                    .is_some_and(|node| local(s.get(node)) == module)
            {
                if found.is_some() {
                    return Err(format!("more than one public group for {module}"));
                }
                let guard = items::guard(s, n)?;
                let prefix = s.get(field(arg, "path")?).to_string();
                let names = members(s, arg)?;
                if !s.indent(n)?.is_empty() || !s.get(n).starts_with("pub use ") {
                    return Err("expected a top-level public use".into());
                }
                found = Some((arg, prefix, names, guard));
                continue;
            }
        }
        if wanted.iter().any(|name| items::conflict(s, n, name)) {
            return Err("a requested name is already bound elsewhere in the library".into());
        }
    }
    let (node, prefix, names, guard) =
        found.ok_or_else(|| format!("expected one existing public group for {module}"))?;
    Ok(Group {
        scope: root.route(module_guard, guard)?,
        node,
        line: node.start_position().row + 1,
        prefix,
        names,
        globs,
    })
}

// Follow the common snake_case, type, constant grouping only if it
// already describes the list. Otherwise preserve order and append.
fn order(name: &str) -> (u8, &str) {
    let family = if name.starts_with(|c: char| c.is_ascii_lowercase() || c == '_') {
        0
    } else if name.bytes().all(|b| !b.is_ascii_lowercase()) {
        2
    } else {
        1
    };
    (family, name)
}

impl Group<'_> {
    pub fn contains(&self, name: &str) -> bool {
        self.names.iter().any(|x| x == name)
    }

    fn format(&self, original: &str, desired: &[String]) -> String {
        let short = format!("{}::{{{}}}", self.prefix, desired.join(", "));
        if !original.contains('\n') && "pub use ;".len() + short.len() <= 100 {
            return short;
        }
        let mut out = format!("{}::{{", self.prefix);
        let mut first = 0;
        // Leave complete rows before the first insertion alone. Existing
        // code can have a different width or a deliberate grouping.
        for row in original.lines().skip(1) {
            let words = row
                .trim()
                .trim_end_matches(',')
                .split(',')
                .map(str::trim)
                .collect::<Vec<_>>();
            if !row.ends_with(',')
                || !desired[first..]
                    .iter()
                    .map(String::as_str)
                    .take(words.len())
                    .eq(words.iter().copied())
            {
                break;
            }
            if first + words.len() == self.names.len() && first + words.len() != desired.len() {
                break;
            }
            first += words.len();
            out.push('\n');
            out.push_str(row);
        }
        let mut width = 0;
        for name in &desired[first..] {
            if width == 0 || width + name.len() + 2 > 100 {
                out.push_str("\n    ");
                width = 4;
            } else {
                out.push(' ');
                width += 1;
            }
            out.push_str(name);
            out.push(',');
            width += name.len() + 1;
        }
        out.push_str("\n}");
        out
    }

    pub fn update(
        &self,
        s: &Source<'_>,
        requested: &BTreeSet<String>,
        g: &mut Evidence,
    ) -> Result<Vec<Edit>> {
        let mut names = self.names.clone();
        names.extend(
            requested
                .iter()
                .filter(|name| !self.contains(name))
                .cloned(),
        );
        if self.names.windows(2).all(|w| order(&w[0]) < order(&w[1])) {
            names.sort_by(|a, b| order(a).cmp(&order(b)));
        }
        // An independently parsed second pass must preserve the order
        // and spelling of every binding and every byte outside the group.
        let key = sha(&format!(
            "{}\0{}\0{}\0{}",
            &s.text[..self.node.start_byte()],
            self.prefix,
            names.join(","),
            &s.text[self.node.end_byte()..]
        ));
        g.operands(&key, None)?;
        if names == self.names {
            return Ok(vec![]);
        }
        Ok(vec![Edit::replace(
            self.node,
            self.format(s.get(self.node), &names),
        )])
    }
}
