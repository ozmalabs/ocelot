//! A fully qualified method rename and a missing attribute on a known
//! receiver can identify an API change before a method body is reached.
//! Check local inheritance and callers. Reversing the rename must recover
//! the original source byte for byte.
use super::*;
use crate::repair::{hierarchy, records::summary, Reading};
use std::collections::BTreeSet;

pub(super) fn request(ticket: &str) -> Option<(&str, &str, &str)> {
    let words = ticket
        .trim()
        .trim_end_matches('.')
        .split_whitespace()
        .collect::<Vec<_>>();
    let [verb, from, "to", to] = words[..] else {
        return None;
    };
    if !verb.eq_ignore_ascii_case("rename") {
        return None;
    }
    let (owner, old) = from
        .trim_matches('`')
        .trim_end_matches("()")
        .split_once('.')?;
    let (other, new) = to
        .trim_matches('`')
        .trim_end_matches("()")
        .split_once('.')?;
    for n in [owner, old, new] {
        public_name(n).ok()?;
    }
    (owner == other && new != old).then_some((owner, old, new))
}

pub(super) fn diagnosed(ticket: &str, reading: &Reading) -> Option<Proof> {
    let (owner, old, new) = request(ticket)?;
    let (observed, attribute) = summary::missing(reading)?;
    (new == attribute).then(|| Proof {
        owner: owner.into(),
        name: new.into(),
        effect: Effect::Rename {
            old: old.into(),
            observed: observed.into(),
            inherited: vec![],
        },
        uses: vec![],
    })
}

impl Proof {
    pub(crate) fn rename(&self) -> Option<(&str, &str)> {
        if let Effect::Rename { old, observed, .. } = &self.effect {
            Some((old, observed))
        } else {
            None
        }
    }
    pub(crate) fn inherited(&self) -> &[(String, String, usize)] {
        if let Effect::Rename { inherited, .. } = &self.effect {
            inherited
        } else {
            &[]
        }
    }
    pub(crate) fn missing_method(&self, reading: &Reading) -> bool {
        if matches!(self.effect, Effect::Predicate) {
            return summary::missing(reading) == Some((&self.owner, &self.name));
        }
        self.rename().is_some_and(|(_, observed)| {
            summary::missing(reading) == Some((observed, self.name.as_str()))
        })
    }
}

fn bases<'a>(n: Node<'a>) -> Vec<Node<'a>> {
    n.child_by_field_name("superclasses")
        .map(children)
        .unwrap_or_default()
}

fn protected(s: &Source<'_>, class: Node<'_>, old: &str, new: &str) -> Result<()> {
    if class.parent() != Some(s.root())
        || hierarchy::class(s, s.root(), s.get(field(class, "name")?)) != Some(class)
    {
        return Err("rename requires one plain class per name".into());
    }
    let names = [
        old,
        new,
        "__getattr__",
        "__getattribute__",
        "__setattr__",
        "__slots__",
    ];
    for id in nodes(class, "identifier").filter(|&id| names.contains(&s.get(id))) {
        if python_declaration(id)
            && (enclosing(id, "function_definition").is_none()
                || id
                    .parent()
                    .is_some_and(|p| p.kind() == "function_definition"))
        {
            if s.get(id) == old
                && id.parent().is_some_and(|n| {
                    n.kind() == "function_definition"
                        && n.parent() == class.child_by_field_name("body")
                })
            {
                continue;
            }
            return Err(
                "name collision or custom attribute handling in the class hierarchy".into(),
            );
        }
    }
    Ok(())
}

fn family<'s, 'n>(
    s: &Source<'s>,
    root: Node<'n>,
    old: &str,
    new: &str,
) -> Result<BTreeSet<&'s str>> {
    let mut item = root;
    for depth in 0..=16 {
        let args = bases(item);
        if args.is_empty() {
            break;
        }
        let [base] = args[..] else {
            return Err("multiple inheritance in method rename".into());
        };
        if s.get(base) == "object" {
            break;
        }
        if base.kind() != "identifier" || depth == 16 {
            return Err("unknown ancestor".into());
        }
        let parent = hierarchy::class(s, s.root(), s.get(base)).ok_or("unknown ancestor")?;
        if parent.start_byte() >= item.start_byte() || has(s, parent, old) || has(s, parent, new) {
            return Err("inherited name collision".into());
        }
        protected(s, parent, old, new)?;
        item = parent;
    }
    let mut classes = BTreeSet::from([s.get(field(root, "name")?)]);
    for c in nodes(s.root(), "class_definition") {
        let args = bases(c);
        if !args
            .iter()
            .any(|&a| nodes(a, "identifier").any(|id| classes.contains(s.get(id))))
        {
            continue;
        }
        if args.len() != 1
            || args[0].kind() != "identifier"
            || c.start_byte() < root.start_byte()
            || classes.len() >= 16
        {
            return Err("uncertain subtype relationship".into());
        }
        classes.insert(s.get(field(c, "name")?));
    }
    Ok(classes)
}

// The editor releases a single file. A different module can have an
// unrelated method of the same name, but an unresolved use blocks release.
pub(super) fn external(
    ctx: &Context<'_>,
    path: &str,
    proof: &Proof,
    source: &Source<'_>,
) -> Result<Vec<(String, String, usize)>> {
    let Some((old, _)) = proof.rename() else {
        return Ok(vec![]);
    };
    if request(ctx.ticket) != Some((&proof.owner, old, &proof.name)) {
        return Err("changed method rename".into());
    }
    let base = one(proof.targets(source).into_iter(), &proof.owner)?;
    let family = family(source, base, old, &proof.name)?;
    let mut inherited = Vec::new();
    let names = [old, proof.name.as_str()];
    for (&p, &text) in &ctx.files {
        if p == path
            || !ctx.editable(p)
            || !(names.iter().any(|n| text.contains(n)) || family.iter().any(|&n| text.contains(n)))
        {
            continue;
        }
        let s = Source::snapshot(p, text)?;
        if nodes(s.root(), "assignment").any(|n| {
            n.child_by_field_name("right")
                .is_some_and(|r| family.contains(s.get(r)))
        }) || nodes(s.root(), "aliased_import")
            .any(|n| nodes(n, "identifier").any(|id| family.contains(s.get(id))))
        {
            return Err("aliased external class in a method rename".into());
        }
        for child in nodes(s.root(), "class_definition").filter(|&n| {
            bases(n)
                .iter()
                .any(|&b| nodes(b, "identifier").any(|id| family.contains(s.get(id))))
        }) {
            if family.len() != 1
                || inherited.len() >= 16
                || !hierarchy::sibling_base(ctx, path, p, &s, child, &proof.owner)
                || names.iter().any(|n| has(&s, child, n))
            {
                return Err("a subclass in another file needs review".into());
            }
            protected(&s, child, old, &proof.name)?;
            let class = s.get(field(child, "name")?);
            if inherited.iter().any(|(_, name, _)| name == class) {
                return Err("ambiguous external subclass".into());
            }
            inherited.push((
                p.to_owned(),
                class.to_owned(),
                child.start_position().row + 1,
            ));
        }
        for attr in
            nodes(s.root(), "attribute").filter(|&n| names.iter().any(|k| s.is(n, "attribute", k)))
        {
            if !independent(&s, attr, s.get(field(attr, "attribute")?)) {
                return Err("check callers in other modules before renaming the method".into());
            }
        }
        if dynamic(&s, old, &proof.name) {
            return Err("dynamic method lookup in another module".into());
        }
    }
    // Do not accidentally extend this single edge to a second level
    // imported elsewhere or to an unresolved qualified base.
    if !inherited.is_empty() {
        for (&p, &text) in &ctx.files {
            if !ctx.editable(p) || !inherited.iter().any(|(_, name, _)| text.contains(name)) {
                continue;
            }
            let s = Source::snapshot(p, text)?;
            if nodes(s.root(), "assignment").any(|n| {
                n.child_by_field_name("right")
                    .is_some_and(|r| inherited.iter().any(|(_, name, _)| s.get(r) == name))
            }) || nodes(s.root(), "class_definition")
                .flat_map(bases)
                .chain(nodes(s.root(), "aliased_import"))
                .any(|item| {
                    nodes(item, "identifier")
                        .any(|id| inherited.iter().any(|(_, name, _)| s.get(id) == name))
                })
            {
                return Err("unresolved further use of an inherited method".into());
            }
        }
    }
    Ok(inherited)
}

fn dynamic(s: &Source<'_>, old: &str, new: &str) -> bool {
    nodes(s.root(), "call").any(|n| {
        n.child_by_field_name("function").is_some_and(|name| {
            matches!(s.get(name), "getattr" | "hasattr" | "setattr" | "delattr")
        }) && n
            .child_by_field_name("arguments")
            .and_then(|args| args.named_child(1))
            .is_some_and(|arg| [old, new].contains(&s.get(arg).trim_matches(['\'', '"'])))
    })
}

fn independent(s: &Source<'_>, access: Node<'_>, name: &str) -> bool {
    s.is(access, "object", "self")
        && receiver(s, access).is_some()
        && enclosing(access, "class_definition")
            .and_then(|c| hierarchy::member(s, c, name))
            .is_some_and(|f| f.kind() == "function_definition")
}

fn documentation(
    plan: &mut Build<'_>,
    f: Node<'_>,
    aliases: &BTreeSet<&str>,
    old: &str,
) -> Result<()> {
    let s = plan.src;
    let Some(doc) = field(f, "body")?
        .named_child(0)
        .filter(|e| e.kind() == "expression_statement")
        .and_then(|e| e.named_child(0))
        .filter(|d| d.kind() == "string")
    else {
        return Ok(());
    };
    let text = s.get(doc);
    let mut updated = String::new();
    for line in text.split_inclusive('\n') {
        let mut changed = line.to_owned();
        for base in aliases {
            // Restrict examples to a direct constructor receiver. Keep
            // references to library functions in the same docstring.
            let start = format!(">>> {base}(");
            let example = line
                .trim_start()
                .strip_prefix(&start)
                .and_then(|v| v.split_once(')'));
            if example.is_some_and(|(args, tail)| {
                !args.contains('(') && tail.starts_with(&format!(".{old}("))
            }) {
                changed =
                    changed.replacen(&format!(").{old}("), &format!(").{}(", plan.proof.name), 1);
            }
            for prefix in [":meth:`.", ":meth:`"] {
                changed = changed.replace(
                    &format!("{prefix}{base}.{old}`"),
                    &format!("{prefix}{base}.{}`", plan.proof.name),
                );
            }
        }
        updated.push_str(&changed);
    }
    if updated != text {
        plan.replace(doc, "update method documentation", updated)?;
    }
    Ok(())
}

fn receiver<'s>(s: &Source<'s>, n: Node<'_>) -> Option<&'s str> {
    let c = enclosing(n, "class_definition")?;
    let f = enclosing(n, "function_definition")?;
    (f.parent() == c.child_by_field_name("body")
        && s.get(f.child_by_field_name("parameters")?.named_child(0)?) == "self"
        && !nodes(f.child_by_field_name("body")?, "identifier")
            .any(|id| s.get(id) == "self" && python_declaration(id)))
    .then_some(s.get(c.child_by_field_name("name")?))
}

pub(super) fn forward<'s>(plan: &mut Build<'s>, class: Node<'s>) -> Result<Node<'s>> {
    let s = plan.src;
    let goal = plan.proof.clone();
    let (old, observed) = goal.rename().ok_or("missing member names")?;
    let new = goal.name.as_str();
    let classes = family(s, class, old, new)?;
    if !(classes.contains(observed) || goal.inherited().iter().any(|(_, name, _)| name == observed))
        || !s.is(class, "name", &goal.owner)
        || nodes(s.root(), "wildcard_import").next().is_some()
    {
        return Err("the failing receiver does not identify this class family".into());
    }
    let mut aliases = classes.clone();
    for n in nodes(s.root(), "assignment")
        .filter(|&n| n.parent().and_then(|p| p.parent()) == Some(s.root()))
    {
        if n.child_by_field_name("right")
            .is_some_and(|r| classes.contains(s.get(r)))
        {
            let left = field(n, "left")?;
            if left.kind() == "identifier" {
                aliases.insert(s.get(left));
            }
        }
    }
    for &alias in &aliases {
        one(
            nodes(s.root(), "identifier")
                .filter(|&id| s.get(id) == alias && python_declaration(id)),
            alias,
        )?;
    }
    if nodes(s.root(), "class_definition").any(|c| {
        bases(c).iter().any(|&b| {
            nodes(b, "identifier")
                .any(|id| aliases.contains(s.get(id)) && !classes.contains(s.get(id)))
        })
    }) {
        return Err("a subclass uses an alias for its base".into());
    }
    let mut anchor = None;
    for &name in &classes {
        let c = hierarchy::class(s, s.root(), name).ok_or("ambiguous subtype")?;
        protected(s, c, old, new)?;
        let f = hierarchy::member(s, c, old).ok_or("missing or ambiguous method")?;
        if f.parent() != c.child_by_field_name("body") {
            continue;
        }
        plain(s, f)?;
        let id = field(f, "name")?;
        if receiver(s, id) != Some(name) {
            return Err("expected an instance method".into());
        }
        let role = if c == class {
            anchor = Some(id);
            "rename method"
        } else {
            "rename override"
        };
        plan.replace(id, role, new.to_owned())?;
        documentation(plan, f, &aliases, old)?;
    }
    for access in nodes(s.root(), "attribute")
        .filter(|&n| s.is(n, "attribute", old) || s.is(n, "attribute", new))
    {
        let obj = field(access, "object")?;
        let base = s.get(obj);
        if base == "super()" && !crate::repair::edits::builtin_at(s, "super", access) {
            return Err("ambiguous parent method lookup".into());
        }
        let bound = match base {
            "self" | "super()" => receiver(s, access).is_some_and(|name| {
                classes.contains(name) && (base == "self" || name != goal.owner)
            }),
            _ => {
                aliases.contains(base)
                    || obj.kind() == "call" && aliases.contains(s.get(field(obj, "function")?))
            }
        };
        if !bound {
            if independent(s, access, s.get(field(access, "attribute")?)) {
                continue;
            }
            let imported = children(s.root())
                .into_iter()
                .any(|n| n.kind() == "import_statement" && s.get(n) == format!("import {base}"));
            if imported
                && nodes(s.root(), "identifier")
                    .filter(|&id| s.get(id) == base && python_declaration(id))
                    .count()
                    == 1
            {
                continue;
            }
            return Err("unresolved owner of a matching attribute".into());
        }
        if !s.is(access, "attribute", old)
            || access.parent().is_none_or(|p| {
                p.kind() != "call" || p.child_by_field_name("function") != Some(access)
            })
        {
            return Err("existing destination or indirect method reference".into());
        }
        plan.replace(
            field(access, "attribute")?,
            "rename method call",
            new.to_owned(),
        )?;
    }
    if plan.edits.len() > 64 || dynamic(s, old, new) {
        return Err("too many uses or a dynamic method lookup".into());
    }
    anchor.ok_or_else(|| "method must be declared by the named class".into())
}

pub(super) fn verify(s: &Source<'_>, after: &Source<'_>, proof: &Proof) -> Result<()> {
    let (old, observed) = proof.rename().ok_or("missing method proof")?;
    let reverse = Proof {
        owner: proof.owner.clone(),
        name: old.into(),
        effect: Effect::Rename {
            old: proof.name.clone(),
            observed: observed.into(),
            inherited: proof.inherited().to_vec(),
        },
        uses: vec![],
    };
    let (back, _) = reverse.build(after)?;
    if back.proof.uses != proof.uses || after.rewrite(back.edits)? != s.text {
        return Err("rename is not reversible".into());
    }
    Ok(())
}
