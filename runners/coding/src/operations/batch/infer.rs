//! Find a single triangle of existing operations. An observed call fixes
//! the required interface. The reviewer chooses the enabling state.
use super::*;

pub(crate) struct BatchPlan {
    pub constructed: usize,
    pub planner: String,
    pub preview: String,
    pub selector: String,
    pub gate: String,
    pub field: String,
    pub states: Vec<String>,
    pub output: String,
    pub pins: String,
    pub collection: String,
    pub optional: BTreeSet<String>,
}

impl BatchPlan {
    pub fn instruction(&self, owner: &str, name: &str, detail: &str) -> Result<String> {
        let words = detail.split_whitespace().collect::<Vec<_>>();
        let ["Batch", "requires", key, state] = words[..] else {
            return Err(format!("answer Batch requires {} LABEL", self.field));
        };
        if key != self.field || !self.states.iter().any(|v| v == state) {
            return Err("choose a state offered by the gate".into());
        }
        Ok(format!(
            "Prepare {name} in {owner} from {} through {} when {} returns {key} {state} as {}",
            self.planner, self.preview, self.gate, self.output
        ))
    }
}

fn direct(n: Node<'_>) -> impl Iterator<Item = Node<'_>> {
    statements(n)
        .into_iter()
        .filter(|n| n.kind() == "function_definition")
}

pub(crate) fn find_batch(
    s: &Source<'_>,
    owner: &str,
    name: &str,
    input: &BTreeSet<String>,
    output: &BTreeSet<String>,
) -> Result<BatchPlan> {
    let mut g = Evidence::new("identify reviewed selection");
    let class = tail::owner(s, &mut g, owner)?;
    if nodes(class, "identifier").any(|n| s.get(n) == name) {
        return Err("the requested method already occurs on this class".into());
    }
    let constructed = super::super::decision::constructed(s, &mut g, class)?;
    let body = field(class, "body")?;
    let mut choices = vec![];
    let mut remaining: usize = 192;
    for f in direct(body) {
        let gate = s.get(field(f, "name")?);
        if public(gate).is_err()
            || !input
                .iter()
                .any(|k| s.is(f, "parameters", &format!("(self, *, {k})")))
        {
            continue;
        }
        let Ok(decision) = gate::bind(s, &mut g, class, f) else {
            continue;
        };
        for plan in direct(s.root()).filter(|&p| nodes(p, "dictionary_splat").next().is_some()) {
            remaining = remaining
                .checked_sub(1)
                .ok_or("narrow the reviewed selection scope")?;
            let planner = s.get(field(plan, "name")?);
            let Ok(pick) = select::selector(s, &mut g, plan, &decision) else {
                continue;
            };
            if !input.contains(pick.pins)
                || !output.contains(pick.result)
                || !pick.fixed.iter().all(|k| output.contains(*k))
            {
                continue;
            }
            let others = output
                .iter()
                .filter(|k| !pick.fixed.contains(k.as_str()) && **k != pick.result)
                .collect::<Vec<_>>();
            let [out] = others[..] else {
                continue;
            };
            for p in direct(body) {
                let preview = s.get(field(p, "name")?);
                if public(preview).is_err()
                    || !s.get(field(p, "parameters")?).contains(decision.input)
                {
                    continue;
                }
                remaining = remaining
                    .checked_sub(1)
                    .ok_or("narrow the reviewed selection scope")?;
                let Ok(view) = preview::preview(s, &mut g, p, &pick, &decision) else {
                    continue;
                };
                let required = view
                    .signature
                    .keys
                    .iter()
                    .copied()
                    .filter(|k| {
                        *k != view.projection.argument && !view.signature.defaults.contains_key(k)
                    })
                    .chain([pick.pins])
                    .collect::<BTreeSet<_>>();
                if !required.iter().all(|k| input.contains(*k))
                    || !input.iter().all(|k| {
                        required.contains(k.as_str())
                            || view.signature.defaults.contains_key(k.as_str())
                    })
                {
                    continue;
                }
                choices.push(BatchPlan {
                    constructed,
                    planner: planner.to_owned(),
                    preview: preview.to_owned(),
                    selector: pick.name.to_owned(),
                    gate: gate.to_owned(),
                    field: decision.field.to_owned(),
                    states: decision.states.iter().map(|x| (*x).to_owned()).collect(),
                    output: out.clone(),
                    pins: pick.pins.to_owned(),
                    collection: view.collection.to_owned(),
                    optional: view
                        .signature
                        .defaults
                        .keys()
                        .map(|x| (*x).to_owned())
                        .collect(),
                });
            }
        }
    }
    if choices.len() != 1 {
        return Err(
            "expected one gated planner and independent preview for the observed interface".into(),
        );
    }
    Ok(choices.pop().unwrap())
}
