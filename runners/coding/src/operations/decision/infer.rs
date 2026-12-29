//! Identify a single compatible reader on an instantiated class. The
//! examples give a call shape, never the mapping from facts to outcomes.
use super::*;

pub(crate) struct DecisionReader {
    pub method: String,
    pub input: String,
    pub output: String,
    pub watch: String,
    pub status: String,
    pub states: String,
    pub fields: String,
    pub constructed: usize,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Detail {
    otherwise: String,
    cases: Cases,
}

impl DecisionReader {
    pub fn instruction(&self, owner: &str, name: &str, raw: &str) -> Result<String> {
        if raw.len() > 4096 {
            return Err("expected a decision answer up to 4 KiB".into());
        }
        let detail: Detail =
            serde_json::from_str(raw).map_err(|e| format!("invalid decision answer: {e}"))?;
        let text = serde_json::to_string(&Policy {
            watch: self.watch.clone(),
            result: (self.output.clone(), detail.otherwise),
            cases: detail.cases,
        })
        .map_err(|e| e.to_string())?;
        policy(&text)?;
        Ok(format!(
            "Decide {name} in {owner} from {} using `{text}`",
            self.method
        ))
    }
}

fn joined(values: impl Iterator<Item = String>) -> String {
    values.collect::<Vec<_>>().join(", ")
}

pub(crate) fn decision_reader(
    s: &Source<'_>,
    owner: &str,
    name: &str,
    parameter: &str,
    keys: &BTreeSet<String>,
) -> Result<DecisionReader> {
    let mut g = Evidence::new("identify status reader");
    let class = tail::owner(s, &mut g, owner)?;
    if nodes(class, "identifier").any(|n| s.get(n) == name) {
        return Err("the requested method already occurs on this class".into());
    }
    let constructed = constructed(s, &mut g, class)?;
    let mut watches = BTreeSet::new();
    for cmp in nodes(class, "comparison_operator") {
        let [left, right] = children(cmp)[..] else {
            continue;
        };
        if left.kind() != "subscript"
            || right.kind() != "subscript"
            || field(left, "value")?.kind() != "call"
        {
            continue;
        }
        if let Ok(watch) = literal(s, field(left, "subscript")?) {
            if literal(s, field(right, "subscript")?).ok() == Some(watch) {
                watches.insert(watch);
            }
        }
    }
    let mut candidates = vec![];
    if watches.len() > 16 {
        return Err("too many possible state checks".into());
    }
    for f in statements(field(class, "body")?)
        .into_iter()
        .filter(|n| n.kind() == "function_definition")
    {
        let method = s.get(field(f, "name")?);
        if public(method).is_err()
            || s.get(field(f, "parameters")?) != format!("(self, *, {parameter})")
        {
            continue;
        }
        for &watch in &watches {
            let mut scratch = Evidence::new("check one status reader");
            let Ok(r) = read::bind(s, &mut scratch, class, f, name, watch) else {
                continue;
            };
            let others = keys
                .iter()
                .filter(|k| !r.constants.contains_key(k.as_str()))
                .collect::<Vec<_>>();
            let [output] = others.as_slice() else {
                continue;
            };
            if r.constants.keys().any(|k| !keys.contains(k)) || r.fields.contains(output.as_str()) {
                continue;
            }
            let data = joined(
                r.fields
                    .into_iter()
                    .filter(|k| *k != r.key && !r.constants.contains_key(k)),
            );
            candidates.push(DecisionReader {
                method: method.into(),
                input: parameter.into(),
                output: (*output).clone(),
                watch: watch.into(),
                status: r.key,
                states: joined(r.states.into_iter()),
                fields: data,
                constructed,
            });
        }
    }
    if candidates.len() != 1 {
        return Err("select a unique status reader and stability key for this decision".into());
    }
    Ok(candidates.pop().unwrap())
}

pub(in crate::operations) fn constructed(
    s: &Source<'_>,
    g: &mut Evidence,
    class: Node<'_>,
) -> Result<usize> {
    let init = tail::method(s, g, class, "__init__")?;
    let constructed = statements(field(init, "body")?)
        .into_iter()
        .find(|stmt| {
            stmt.kind() == "expression_statement"
                && stmt
                    .named_child(0)
                    .is_some_and(|n| n.kind() == "assignment")
        })
        .ok_or("expected an observed instance assignment")?
        .start_position()
        .row
        + 1;
    Ok(constructed)
}
