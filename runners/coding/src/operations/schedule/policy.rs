//! A small, ordered policy vocabulary. Values must be plain labels, never
//! expressions. The field names are also checked against trusted callers.
use super::*;

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) struct Policy {
    pub priority: String,
    pub labels: Vec<String>,
    pub default: String,
    pub group: String,
    pub first: String,
    pub second: String,
    pub kind: String,
    pub category: String,
    pub status: String,
    pub pending: String,
    pub allowed: String,
    pub blocked: String,
}

impl Policy {
    pub fn parse(raw: &str) -> Result<Self> {
        let args = raw.split_ascii_whitespace().collect::<Vec<_>>();
        let ["Rank", "by", priority, labels @ .., "default", default, "then", group, first, second, "for", kind, category, status, pending, "when", allowed, "unless", blocked] =
            args.as_slice()
        else {
            return Err("expected Rank by FIELD LABELS default LABEL then GROUP KEY KEY for KIND VALUE STATE VALUE when READY unless BLOCKED".into());
        };
        if !(2..=8).contains(&labels.len())
            || labels.iter().copied().collect::<BTreeSet<_>>().len() != labels.len()
            || !labels.contains(default)
            || labels.contains(&"default")
        {
            return Err("specify two to eight distinct priorities and an existing default".into());
        }
        for &word in labels.iter().chain([category, pending]) {
            public(word)?;
        }
        let fields = [
            *priority, *group, *first, *second, *kind, *status, *allowed, *blocked,
        ];
        if fields.iter().copied().collect::<BTreeSet<_>>().len() != fields.len() {
            return Err("use distinct scheduling fields".into());
        }
        for field in fields {
            public(field)?;
        }
        Ok(Self {
            priority: (*priority).into(),
            labels: labels.iter().map(|v| (*v).into()).collect(),
            default: (*default).into(),
            group: (*group).into(),
            first: (*first).into(),
            second: (*second).into(),
            kind: (*kind).into(),
            category: (*category).into(),
            status: (*status).into(),
            pending: (*pending).into(),
            allowed: (*allowed).into(),
            blocked: (*blocked).into(),
        })
    }

    pub fn keys(&self) -> [&str; 8] {
        [
            &self.priority,
            &self.group,
            &self.first,
            &self.second,
            &self.kind,
            &self.status,
            &self.allowed,
            &self.blocked,
        ]
    }

    pub fn order(&self) -> String {
        format!(
            "{} {} default {} then {} {} {}",
            self.priority,
            self.labels.join(" "),
            self.default,
            self.group,
            self.first,
            self.second
        )
    }

    pub fn eligibility(&self) -> String {
        format!(
            "{} {} {} {} when {} unless {}",
            self.kind, self.category, self.status, self.pending, self.allowed, self.blocked
        )
    }

    pub fn text(&self) -> String {
        format!("Rank by {} for {}", self.order(), self.eligibility())
    }
}
