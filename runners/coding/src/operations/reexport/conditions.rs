//! Prove coverage for all combinations of at most eight independent cfg
//! atoms. Never substitute the build host's feature or target settings.
use super::*;
use std::fmt::{self, Display, Formatter};
use tree_sitter::Node;

#[derive(Clone, PartialEq, Eq)]
pub(super) enum Guard {
    Atom(String),
    Not(Box<Guard>),
    Any(Vec<Guard>),
    All(Vec<Guard>),
}

impl Display for Guard {
    fn fmt(&self, f: &mut Formatter<'_>) -> fmt::Result {
        match self {
            Self::Atom(atom) => f.write_str(atom),
            Self::Not(g) => write!(f, "not({g})"),
            Self::All(v) if v.is_empty() => f.write_str("true"),
            Self::Any(v) | Self::All(v) => {
                f.write_str(if matches!(self, Self::Any(_)) {
                    "any("
                } else {
                    "all("
                })?;
                for (i, guard) in v.iter().enumerate() {
                    if i > 0 {
                        f.write_str(", ")?;
                    }
                    write!(f, "{guard}")?;
                }
                f.write_str(")")
            }
        }
    }
}

impl Guard {
    pub fn conjunction(guards: impl IntoIterator<Item = Guard>) -> Self {
        let mut v = guards
            .into_iter()
            .filter(|g| !g.unconditional())
            .collect::<Vec<_>>();
        if v.len() == 1 {
            v.pop().unwrap()
        } else {
            Self::All(v)
        }
    }

    pub fn unconditional(&self) -> bool {
        matches!(self,Self::All(v) if v.is_empty())
    }

    pub fn parse(s: &Source<'_>, attr: Node<'_>) -> Result<Self> {
        let args = field(attr, "arguments")?;
        if args.end_byte() - args.start_byte() > 512 {
            return Err("configuration predicate too long".into());
        }
        let mut parts = Self::predicates(s, args, 0)?;
        if parts.len() != 1 {
            return Err("expected one configuration predicate".into());
        }
        Ok(parts.pop().unwrap())
    }

    // Check punctuation too. Concatenating the text of named tokens
    // would confuse foo = "bar" with malformed or commented clauses.
    fn predicates(s: &Source<'_>, tree: Node<'_>, depth: usize) -> Result<Vec<Self>> {
        let tokens = tree.children(&mut tree.walk()).collect::<Vec<_>>();
        let error = "expected bounded cfg flags, all, any or not";
        if tree.kind() != "token_tree"
            || depth > 8
            || tokens.len() < 2
            || tokens[0].kind() != "("
            || tokens.last().unwrap().kind() != ")"
        {
            return Err(error.into());
        }
        let mut parts = Vec::new();
        let mut tokens = &tokens[1..tokens.len() - 1];
        while let Some((head, rest)) = tokens.split_first() {
            if !matches!(
                head.kind(),
                "identifier" | "boolean_literal" | "true" | "false"
            ) {
                return Err(error.into());
            }
            let name = identifier(s.get(*head))?;
            tokens = rest;
            let predicate = match tokens {
                [args, tail @ ..] if args.kind() == "token_tree" => {
                    tokens = tail;
                    let mut terms = Self::predicates(s, *args, depth + 1)?;
                    match name {
                        "not" if terms.len() == 1 => Self::Not(Box::new(terms.pop().unwrap())),
                        "any" => Self::Any(terms),
                        "all" => Self::All(terms),
                        _ => return Err(error.into()),
                    }
                }
                [eq, val, tail @ ..] if eq.kind() == "=" && val.kind() == "string_literal" => {
                    let value = s.get(*val);
                    if value.contains('\\') || value.contains(['\r', '\n']) {
                        return Err(error.into());
                    }
                    tokens = tail;
                    Self::Atom(format!("{name} = {value}"))
                }
                _ if name == "true" => Self::All(vec![]),
                _ if name == "false" => Self::Any(vec![]),
                _ => Self::Atom(name.to_owned()),
            };
            parts.push(predicate);
            if let Some((comma, rest)) = tokens.split_first() {
                if comma.kind() != "," {
                    return Err(error.into());
                }
                tokens = rest;
            }
        }
        Ok(parts)
    }

    fn atoms<'a>(&'a self, names: &mut BTreeSet<&'a str>) {
        match self {
            Self::Atom(name) => {
                names.insert(name);
            }
            Self::Any(v) | Self::All(v) => {
                for item in v {
                    item.atoms(names);
                }
            }
            Self::Not(g) => g.atoms(names),
        }
    }

    fn active(&self, names: &[&str], mask: usize) -> bool {
        match self {
            Self::Atom(name) => mask & (1 << names.binary_search(&name.as_str()).unwrap()) != 0,
            Self::Any(v) => v.iter().any(|p| p.active(names, mask)),
            Self::All(v) => v.iter().all(|p| p.active(names, mask)),
            Self::Not(g) => !g.active(names, mask),
        }
    }

    fn check(&self, alternatives: &[Self], matches: impl Fn(usize) -> bool) -> Result<()> {
        let mut flags = BTreeSet::new();
        for g in alternatives.iter().chain([self]) {
            g.atoms(&mut flags);
        }
        if flags.len() > 8 || alternatives.len() > 16 {
            return Err("too many configuration alternatives".into());
        }
        let flags = flags.into_iter().collect::<Vec<_>>();
        let mut observed = false;
        for mask in 0..1 << flags.len() {
            if self.active(&flags, mask) {
                observed = true;
                if !matches(
                    alternatives
                        .iter()
                        .filter(|g| g.active(&flags, mask))
                        .count(),
                ) {
                    return Err(
                        "the public binding is missing or ambiguous under some configuration"
                            .into(),
                    );
                }
            }
        }
        if !observed {
            return Err("the public binding is never active".into());
        }
        Ok(())
    }

    pub fn route(self, module: Self, import: Self) -> Result<Self> {
        // Require the module and public group to switch together.
        self.check(&[module, import.clone()], |count| count != 1)?;
        let scope = Self::conjunction([self, import]);
        scope.check(&[], |_| true)?;
        Ok(scope)
    }

    pub fn covers(&self, alternatives: &[Self]) -> Result<()> {
        self.check(alternatives, |count| count == 1)
    }
}
