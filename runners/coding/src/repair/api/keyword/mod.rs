//! A call can fail at argument binding before its first line event.
//! Use the same exact diagnosis across failed tests, explicit names
//! in the ticket and a declaration that explains the new operand.
use super::*;
use crate::repair::Reading;
mod forward;
mod order;
mod sequence;

fn missing(reading: &Reading) -> Option<(&str, &str)> {
    let diagnostic = reading.diagnostics.get(reading.failed.first()?)?;
    if !reading
        .failed
        .iter()
        .all(|id| reading.diagnostics.get(id) == Some(diagnostic))
    {
        return None;
    }
    rejected_keyword(diagnostic)
}

pub(crate) fn rejected_keyword(diagnostic: &str) -> Option<(&str, &str)> {
    let diagnostic = if let Some((error, suggestion)) = diagnostic.split_once(". Did you mean '") {
        public_name(suggestion.strip_suffix("'?")?).ok()?;
        error
    } else {
        diagnostic
    };
    let (owner, name) = diagnostic
        .strip_prefix("TypeError: ")?
        .strip_suffix('\'')?
        .split_once("() got an unexpected keyword argument '")?;
    if let Some((class, method)) = owner.split_once('.') {
        public_name(class).ok()?;
        public_name(method).ok()?;
    } else {
        public_name(owner).ok()?;
    }
    Some((owner, public_name(name).ok()?))
}

impl Proof {
    pub(crate) fn rejected_call(&self, reading: &Reading) -> bool {
        writer::matches(self, reading)
            || matches!(self.effect, Effect::Keyword | Effect::Handle(_))
                && missing(reading) == Some((&self.owner, &self.name))
    }
}

pub(super) fn diagnosed(ticket: &str, reading: &Reading) -> Option<Proof> {
    let (owner, name) = missing(reading)?;
    let function = owner.rsplit('.').next()?;
    let words = ticket
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .filter(|word| !word.is_empty())
        .collect::<Vec<_>>();
    let mentions = |cues: &[&str]| {
        words
            .iter()
            .any(|w| cues.iter().any(|v| w.eq_ignore_ascii_case(v)))
    };
    let &requested = words.iter().find(|&&term| term == name)?;
    if !words.contains(&function)
        || !mentions(&[
            "add", "allow", "support", "forward", "pass", "accept", "expose", "handle",
        ])
        || mentions(&[
            "not", "don", "shouldn", "without", "avoid", "never", "remove", "reject", "refuse",
        ])
        || matches!(name, "self" | "cls")
        || name == function
    {
        return None;
    }
    Some(Proof {
        owner: owner.into(),
        name: requested.into(),
        effect: Effect::Keyword,
        uses: vec![],
    })
}

fn parameter(
    plan: &mut Build<'_>,
    func: Node<'_>,
    default: &str,
    keyword_only: bool,
) -> Result<()> {
    let params = field(func, "parameters")?;
    let args = children(params);
    if args.iter().any(|n| {
        !matches!(
            n.kind(),
            "identifier"
                | "default_parameter"
                | "keyword_separator"
                | "typed_parameter"
                | "typed_default_parameter"
        )
    }) {
        return Err("unsupported existing signature".into());
    }
    let star = keyword_only && !args.iter().any(|n| n.kind() == "keyword_separator");
    let at = args
        .last()
        .map_or(params.start_byte() + 1, |n| n.end_byte());
    let separator = if args.is_empty() { "" } else { ", " };
    let prefix = if star { "*, " } else { "" };
    plan.insert(
        params,
        "parameter",
        at,
        format!("{separator}{prefix}{}={default}", plan.proof.name),
    )
}

pub(super) fn extend<'n>(plan: &mut Build<'n>, func: Node<'n>) -> Result<Node<'n>> {
    let s = plan.src;
    let name = &plan.proof.name;
    if has(s, func, name)
        || plan.proof.owner.contains('.') != enclosing(func, "class_definition").is_some()
        || nodes(func, "call").nth(64).is_some()
        || nodes(s.root(), "wildcard_import").next().is_some()
        || (func.parent() != Some(s.root())
            && !enclosing(func, "class_definition").is_some_and(|c| {
                c.parent() == Some(s.root()) && func.parent() == c.child_by_field_name("body")
            }))
    {
        return Err("conflicting option or dynamic method binding".into());
    }
    s.check_reachable(func)?;
    if !s.get(func).starts_with("def ")
        || nodes(func, "function_definition").any(|v| v != func)
        || nodes(func, "class_definition").next().is_some()
    {
        return Err("expected one plain function body".into());
    }
    let declared = field(func, "name")?;
    if nodes(func.parent().ok_or("missing module")?, "identifier").any(|id| {
        id != declared
            && s.get(id) == s.get(declared)
            && python_declaration(id)
            && enclosing(id, "function_definition").is_none()
    }) {
        return Err("callee name may be reassigned".into());
    }
    if let Some(call) = forward::bind(plan, func)? {
        return Ok(call);
    }
    if matches!(
        plan.proof.name.as_str(),
        "strict" | "inclusive" | "allow_equal"
    ) {
        return order::bind(plan, func);
    }
    sequence::bind(plan, func)
}
