//! Account for *every* direct use of the file or a local descriptor.
//! A read contract for argument one says nothing about argument two.
use super::{
    lifetime::{statements, Coverage},
    *,
};
use tree_sitter::Node;

mod copy;

fn call_for<'n>(node: Node<'n>) -> Option<Node<'n>> {
    node.parent()
        .filter(|p| p.kind() == "call" && p.child_by_field_name("function") == Some(node))
}

fn positional(node: Node<'_>) -> Option<(Node<'_>, usize, Vec<Node<'_>>)> {
    let list = node.parent().filter(|p| p.kind() == "argument_list")?;
    let args = children(list);
    if args.iter().any(|n| {
        matches!(
            n.kind(),
            "list_splat" | "dictionary_splat" | "keyword_argument" | "comment"
        )
    }) {
        return None;
    }
    let index = args.iter().position(|&n| n == node)?;
    Some((list.parent().filter(|p| p.kind() == "call")?, index, args))
}

/// Do not hoist a check out of a condition, expression with earlier
/// effects, comprehension or inner function.
fn statement<'n>(s: &Source<'_>, mut call: Node<'n>) -> Result<Node<'n>> {
    if let Some(comparison) = call
        .parent()
        .filter(|n| n.kind() == "comparison_operator" && n.named_child(0) == Some(call))
    {
        let (outer, 0, args) = positional(comparison).ok_or("unsupported checked write")? else {
            return Err("write is not the first argument".into());
        };
        if args.len() != 1 || field(outer, "function")?.kind() != "identifier" {
            return Err("unsupported write check".into());
        }
        call = outer;
    }
    if let Some(assignment) = call.parent().filter(|n| {
        n.kind() == "assignment"
            && n.child_by_field_name("right") == Some(call)
            && n.child_by_field_name("left")
                .is_some_and(|v| v.kind() == "identifier")
    }) {
        call = assignment;
    }
    let stmt = call
        .parent()
        .filter(|n| {
            matches!(n.kind(), "expression_statement" | "return_statement")
                && n.named_child_count() == 1
                && n.parent().is_some_and(|p| p.kind() == "block")
        })
        .ok_or("need an unconditional write within its block")?;
    s.line(stmt)?;
    Ok(stmt)
}

fn simple(s: &Source<'_>, node: Node<'_>) -> bool {
    node.kind() == "identifier" || (node.kind() == "attribute" && s.is(node, "object", "self"))
}

fn offset(s: &Source<'_>, n: Node<'_>, depth: usize) -> Result<()> {
    let n = ungroup(n);
    if depth >= 8 {
        return Err("offset expression too deep".into());
    }
    if simple(s, n) || n.kind() == "integer" {
        return Ok(());
    }
    if n.kind() != "binary_operator"
        || !matches!(s.get(field(n, "operator")?), "*" | "//" | "%" | "+" | "-")
    {
        return Err("cannot safely repeat this write offset".into());
    }
    offset(s, field(n, "left")?, depth + 1)?;
    offset(s, field(n, "right")?, depth + 1)
}

struct Uses<'a> {
    limit: &'a Limit,
    file: String,
    seen: BTreeSet<String>,
    sites: BTreeSet<usize>,
}

impl Uses<'_> {
    fn write(
        &mut self,
        steps: &mut Placements<'_, '_>,
        call: Node<'_>,
        amount: Node<'_>,
        at: Option<Node<'_>>,
        copy: bool,
    ) -> Result<()> {
        let s = steps.src;
        let stmt = statement(s, call)?;
        if !self.sites.insert(stmt.start_byte()) || !simple(s, amount) {
            return Err("expected one write with a directly bound buffer or count".into());
        }
        let start = if let Some(v) = at {
            offset(s, v, 0)?;
            s.get(v).to_owned()
        } else {
            format!("{}.tell()", self.file)
        };
        let name = s.get(amount);
        let length = if copy {
            name.to_owned()
        } else {
            format!("memoryview({name}).nbytes")
        };
        let end = format!("{start} + {length}");
        let Limit {
            state,
            guard,
            policy,
            ..
        } = self.limit;
        let check = if copy {
            format!("if self.{state} is not None and {name}:\n    if {name} < 0:\n        raise ValueError('{}')\n    self.{guard}({end})",policy.exceeded)
        } else {
            format!("if self.{state} is not None and {length}:\n    self.{guard}({end})")
        };
        steps.before(stmt, &check)?;
        steps.record(
            call,
            if copy {
                "copy"
            } else if at.is_some() {
                "positioned write"
            } else {
                "write"
            },
            &end,
        )
    }

    fn argument(&mut self, steps: &mut Placements<'_, '_>, node: Node<'_>) -> Result<()> {
        let s = steps.src;
        let (call, index, args) = positional(node).ok_or("writer descriptor escapes its method")?;
        let name = s.get(field(call, "function")?);
        match (name, index, args.as_slice()) {
            ("os.pwrite", 0, [_, amount, at]) => self.write(steps, call, *amount, Some(*at), false),
            ("os.fsync" | "os.fstat", 0, [_]) | ("os.pread", 0, [_, _, _]) => Ok(()),
            (_, 0, _) if self.limit.policy.readers.iter().any(|x| x == name) => {
                self.seen.insert(name.into());
                steps.record(call, "instructor-declared reader", name)
            }
            _ => Err(format!(
                "unaccounted descriptor use in {name}, argument {}",
                index + 1
            )),
        }
    }

    fn descriptor(
        &mut self,
        steps: &mut Placements<'_, '_>,
        method: Node<'_>,
        fd: Node<'_>,
    ) -> Result<()> {
        let s = steps.src;
        let Some(assign) = fd
            .parent()
            .filter(|n| n.kind() == "assignment" && n.child_by_field_name("right") == Some(fd))
        else {
            return self.argument(steps, fd);
        };
        let left = field(assign, "left")?;
        if left.kind() != "identifier"
            || assign.parent().and_then(|p| p.parent()) != method.child_by_field_name("body")
        {
            return Err("unresolved file descriptor alias".into());
        }
        for id in nodes(method, "identifier").filter(|&n| n != left && s.get(n) == s.get(left)) {
            if id.start_byte() < fd.end_byte()
                || enclosing(id, "function_definition") != Some(method)
            {
                return Err("ambiguous descriptor lifetime".into());
            }
            self.argument(steps, id)?;
        }
        Ok(())
    }

    fn file_use(
        &mut self,
        steps: &mut Placements<'_, '_>,
        method: Node<'_>,
        raw: Node<'_>,
        covered: &Coverage,
    ) -> Result<()> {
        let s = steps.src;
        if let Some((call, index, args)) = positional(raw) {
            let name = s.get(field(call, "function")?);
            return match (name, index, args.as_slice()) {
                ("fcntl.flock", 0, [_, _]) => Ok(()),
                (_, 1, [_, _, count]) => {
                    copy::bounded(s, name)?;
                    self.write(steps, call, *count, None, true)
                }
                _ => Err(format!("unknown raw file use in {name}")),
            };
        }
        let target = raw
            .parent()
            .filter(|n| s.is(*n, "object", &self.file))
            .ok_or("raw file escapes or changes")?;
        let call = call_for(target).ok_or("untracked file method")?;
        let args = children(field(call, "arguments")?);
        let operation = s.get(field(target, "attribute")?);
        match (operation, args.as_slice()) {
            ("fileno", []) => self.descriptor(steps, method, call),
            ("write", [buffer]) => self.write(steps, call, *buffer, None, false),
            ("truncate", [_]) if covered.truncate == call.start_byte() => Ok(()),
            ("read" | "readline" | "seek" | "tell" | "close" | "flush", _) => Ok(()),
            _ => Err(format!("unaccounted file operation {operation}")),
        }
    }
}

/// The lease does not cover construction. A second, retained reference
/// created there would let later writes escape the direct-use inventory.
pub(in crate::operations) fn initialization(s: &Source<'_>, attr: Node<'_>) -> Result<bool> {
    let parent = attr.parent().ok_or("unbound file")?;
    if parent.kind() == "assignment" && parent.child_by_field_name("left") == Some(attr) {
        let rhs = field(parent, "right")?;
        if rhs.kind() == "call" {
            let callee = field(rhs, "function")?;
            let args = children(field(rhs, "arguments")?);
            if s.is(callee, "attribute", "open") && args.is_empty() {
                return Ok(true);
            }
            if s.get(callee) == "open" && args.len() >= 2 {
                let mode = args[1];
                let binary = |v: Node<'_>| {
                    v.kind() == "string"
                        && matches!(
                            s.get(v).trim_matches(['\'', '"']),
                            "rb" | "rb+" | "r+b" | "wb+" | "w+b" | "wb"
                        )
                };
                if binary(mode)
                    || (mode.kind() == "conditional_expression"
                        && matches!(children(mode).as_slice(),[a,_,b] if binary(*a)&&binary(*b)))
                {
                    return Ok(true);
                }
            }
        }
        return Err("expected a non-append binary file binding".into());
    }
    if call_for(parent).is_some()
        && matches!(
            s.get(field(parent, "attribute")?),
            "truncate" | "seek" | "read" | "tell" | "close"
        )
    {
        return Ok(false);
    }
    if let Some((call, 0, args)) = positional(attr) {
        if args.len() == 3 {
            copy::bounded(s, s.get(field(call, "function")?))?;
            return Ok(false);
        }
    }
    Err("unaccounted use of the file during construction".into())
}

pub(super) fn account(
    steps: &mut Placements<'_, '_>,
    limit: &Limit,
    class: Node<'_>,
    coverage: &Coverage,
) -> Result<()> {
    let s = steps.src;
    let os: Vec<_> = nodes(s.root(), "identifier")
        .filter(|&id| s.get(id) == "os" && tail::declares(id))
        .collect();
    if !matches!(os.as_slice(),[id] if enclosing(*id,"import_statement").is_some_and(|n| n.parent()==Some(s.root()) && s.get(n)=="import os"))
    {
        return Err("expected an unshadowed import os".into());
    }
    let mut uses = Uses {
        limit,
        file: format!("self.{}", limit.file),
        seen: BTreeSet::new(),
        sites: BTreeSet::new(),
    };
    let body = field(class, "body")?;
    if nodes(class,"function_definition").any(|m|s.is(m,"name","__bool__")||s.is(m,"name","__len__")) ||
        nodes(class,"call").any(|call| {
            ["getattr","setattr","delattr"].iter().any(|f|s.is(call,"function",f)) &&
            call.child_by_field_name("arguments").is_some_and(|args|matches!(children(args).as_slice(),
                [owner,name,..] if s.get(*owner)=="self" && (name.kind()!="string" || s.get(*name).trim_matches(['\'','"'])==limit.file)))
        }) {
        return Err("dynamic file access or conditional writer truth".into());
    }
    let mut bindings = 0;
    for (i, attr) in nodes(class, "attribute")
        .filter(|&n| s.is(n, "attribute", &limit.file))
        .enumerate()
    {
        if i >= 128 || s.get(attr) != uses.file {
            return Err("unresolved file receiver or too many uses".into());
        }
        let method = enclosing(attr, "function_definition")
            .filter(|m| {
                m.parent() == Some(body)
                    && m.child_by_field_name("parameters")
                        .and_then(|p| p.named_child(0))
                        .is_some_and(|n| s.get(n) == "self")
            })
            .ok_or("file use outside an instance method")?;
        let name = s.get(field(method, "name")?);
        if name == "__init__" {
            bindings += usize::from(initialization(s, attr)?);
            continue;
        }
        if attr
            .parent()
            .is_some_and(|n| n.child_by_field_name("left") == Some(attr))
        {
            return Err("file binding changes after initialization".into());
        }
        if !coverage.skipped.contains(name) {
            let prior = uses.sites.len();
            uses.file_use(steps, method, attr, coverage)?;
            if prior != uses.sites.len()
                && [coverage.acquiring, coverage.releasing].contains(&method.start_byte())
            {
                return Err("unexpected write during acquisition or release".into());
            }
        }
    }
    if bindings == 0 || uses.seen.len() != limit.policy.readers.len() {
        return Err("missing file binding or declared reader".into());
    }
    Ok(())
}
