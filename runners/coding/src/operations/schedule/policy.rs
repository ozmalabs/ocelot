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
    pub date: Option<String>,
    pub reject: bool,
    pub originals: bool,
}

impl Policy {
    pub fn parse(raw: &str) -> Result<Self> {
        let mut args = raw.split_ascii_whitespace().collect::<Vec<_>>();
        let originals = args.ends_with(&["return", "originals", "as", "list"]);
        if originals {
            args.truncate(args.len() - 4);
        }
        let reject = args.ends_with(&["reject", "invalid", "and", "duplicate", "rows"]);
        if reject {
            args.truncate(args.len() - 5);
        }
        let mut date = None;
        if let Some(index) = args.iter().position(|item| *item == "default") {
            if let [_, _, "then", "earliest", field, "missing", "last", "then", ..] = &args[index..]
            {
                date = Some(public(field)?.to_owned());
                args.drain(index + 3..index + 8);
            }
        }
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
        if fields.iter().copied().collect::<BTreeSet<_>>().len() != fields.len()
            || date.as_deref().is_some_and(|d| fields.contains(&d))
        {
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
            date,
            reject,
            originals,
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
        let date = self.date.as_ref().map_or_else(String::new, |field| {
            format!("earliest {field} missing last then ")
        });
        format!(
            "{} {} default {} then {date}{} {} {}",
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

    pub fn handling(&self) -> String {
        let invalid = if self.reject {
            "Reject invalid rows and duplicate identities"
        } else {
            "Skip invalid rows and allow duplicates"
        };
        let result = if self.originals {
            "return a list of original rows"
        } else {
            "return a tuple of shallow copies"
        };
        format!("{invalid}, then {result}")
    }

    pub fn text(&self) -> String {
        let reject = if self.reject {
            " reject invalid and duplicate rows"
        } else {
            ""
        };
        let originals = if self.originals {
            " return originals as list"
        } else {
            ""
        };
        format!(
            "Rank by {} for {}{reject}{originals}",
            self.order(),
            self.eligibility()
        )
    }
}
