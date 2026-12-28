//! Active clarification for trusted, deterministic functions. The public
//! oracle stays in the observer. No predicted value is a training label.
use super::{
    assessment, sha, Change, Context, Deserialize, Evidence, Experiment, NodeID, Probe, Reading,
    Result, Revision, Serialize,
};
use serde_json::{json, Value as Json};
use std::collections::{BTreeMap, BTreeSet};

mod pairs;
pub(crate) use pairs::PairSource;

type Args = Vec<Json>;
const MAX_LABELS: usize = 64;
const MAX_QUESTIONS: usize = 32;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Contract {
    pub function: String,
    pub known: Vec<Args>,
    pub known_sha256: String,
    #[serde(default)]
    pub questions: Vec<Args>,
    #[serde(default)]
    pub nearby: bool,
    #[serde(default)]
    pub complete_pairs: bool,
}

#[derive(Default)]
pub(super) struct Pool {
    pub(super) inputs: Vec<Args>,
    pub(super) sources: BTreeMap<usize, PairSource>,
}

impl Pool {
    fn add(&mut self, known: &[Args], input: Args, source: Option<PairSource>) {
        if self.inputs.len() == MAX_QUESTIONS
            || known.contains(&input)
            || self.inputs.contains(&input)
            || !valid_args(&input)
        {
            return;
        }
        if let Some(source) = source {
            self.sources.insert(self.inputs.len(), source);
        }
        self.inputs.push(input);
    }

    fn single(&self, i: usize) -> Self {
        Self {
            inputs: vec![self.inputs[i].clone()],
            sources: self
                .sources
                .get(&i)
                .map(|source| (0, source.clone()))
                .into_iter()
                .collect(),
        }
    }
}

#[derive(Deserialize, Serialize, PartialEq, Eq)]
#[serde(tag = "status", rename_all = "snake_case", deny_unknown_fields)]
pub enum Prediction {
    Returned { args: Args, value: Json },
    Unavailable { args: Args },
}

#[derive(Serialize)]
pub struct Question {
    pub function: String,
    pub args: Args,
}

fn supported(value: &Json, depth: usize) -> bool {
    if depth > 8 {
        return false;
    }
    match value {
        Json::Null | Json::Bool(_) | Json::String(_) => true,
        Json::Number(n) => n.is_i64(),
        Json::Array(items) => items.len() <= 128 && items.iter().all(|v| supported(v, depth + 1)),
        Json::Object(obj) => obj.len() <= 128 && obj.values().all(|v| supported(v, depth + 1)),
    }
}

fn valid_args(args: &Args) -> bool {
    args.len() <= 16
        && args.iter().all(|v| supported(v, 0))
        && serde_json::to_vec(args).is_ok_and(|b| b.len() <= 4096)
}

fn identifiers(name: &str) -> bool {
    name.split('.').all(|s| {
        !s.is_empty()
            && !s.starts_with("__")
            && s.bytes()
                .enumerate()
                .all(|(i, b)| b.is_ascii_alphabetic() || b == b'_' || i > 0 && b.is_ascii_digit())
    })
}

impl Contract {
    pub(super) fn validate(&self, ctx: &Context<'_>, prefix: &str) -> Result<()> {
        let (module, _) = self
            .function
            .rsplit_once('.')
            .ok_or("expected module.function")?;
        let module = module.replace('.', "/");
        let files = [
            format!("{prefix}{module}.py"),
            format!("{prefix}{module}/__init__.py"),
        ];
        if self.function.len() > 255
            || !identifiers(&self.function)
            || files
                .iter()
                .filter(|p| ctx.files.contains_key(p.as_str()))
                .count()
                != 1
            || !assessment::digest_ok(&self.known_sha256)
            || !(1..=MAX_LABELS).contains(&self.known.len())
            || self.questions.len() > MAX_QUESTIONS
            || !self.known.iter().chain(&self.questions).all(valid_args)
        {
            return Err(
                "expected one supplied module, 1–64 known calls and up to 32 permitted questions"
                    .into(),
            );
        }
        let mut distinct = BTreeSet::new();
        for args in &self.known {
            if !distinct.insert(serde_json::to_vec(args).map_err(|e| e.to_string())?) {
                return Err("give each labelled input once".into());
            }
        }
        Ok(())
    }

    fn bindings(&self, parent: &Reading) -> Result<()> {
        let expected: BTreeSet<_> = (0..self.known.len())
            .map(|i| format!("example_{i}"))
            .collect();
        let actual: BTreeSet<_> = parent
            .passed
            .iter()
            .chain(&parent.failed)
            .cloned()
            .collect();
        if actual != expected {
            return Err("missing or unexpected labelled input".into());
        }
        Ok(())
    }

    pub(super) fn bind(&self, parent: &Reading, graph: &mut Evidence) -> Result<()> {
        self.bindings(parent)?;
        let count = self.known.len().to_string();
        let permitted = self.questions.len().to_string();
        let mut attrs = vec![
            ("function", self.function.as_str()),
            ("count", &count),
            ("known_sha256", &self.known_sha256),
            ("nearby", if self.nearby { "true" } else { "false" }),
            ("permitted", &permitted),
        ];
        if self.complete_pairs {
            attrs.push(("complete_pairs", "true"));
        }
        graph.record("tests_behavior", "CodeBehaviorExamples", &attrs)
    }

    fn pool(&self) -> Pool {
        let mut result = Pool::default();
        for args in &self.questions {
            result.add(&self.known, args.clone(), None);
        }
        if self.complete_pairs {
            for template in 0..self.known.len() {
                for base in 0..self.known.len() {
                    if result.inputs.len() == MAX_QUESTIONS {
                        return result;
                    }
                    if let Some((call, proof)) = pairs::complete(&self.known, template, base) {
                        result.add(&self.known, call, Some(proof));
                    }
                }
            }
        }
        if self.nearby {
            for args in &self.known {
                for (i, v) in args.iter().enumerate() {
                    for alt in adjacent(v) {
                        if result.inputs.len() == MAX_QUESTIONS {
                            return result;
                        }
                        let mut item = args.clone();
                        item[i] = alt;
                        result.add(&self.known, item, None);
                    }
                }
            }
        }
        result
    }
}

fn adjacent(value: &Json) -> Vec<Json> {
    match value {
        Json::Number(n) => n
            .as_i64()
            .into_iter()
            .flat_map(|x| [x.checked_sub(1), x.checked_add(1), Some(0)])
            .flatten()
            .map(Json::from)
            .collect(),
        Json::Bool(b) => vec![json!(!b)],
        Json::String(s) if !s.is_empty() => {
            let mut shorter = s.clone();
            shorter.pop();
            vec![
                json!(shorter),
                json!(""),
                json!(s.chars().rev().collect::<String>()),
            ]
        }
        Json::Array(items) if !items.is_empty() => {
            let n = items.len();
            vec![
                json!(&items[..n - 1]),
                json!(&items[1..]),
                json!([]),
                json!(items.iter().rev().collect::<Vec<_>>()),
                json!([items[0], items[0]]),
            ]
        }
        _ => vec![],
    }
}

pub(super) fn validate_predictions(inputs: &[Args], reading: &Reading) -> Result<()> {
    let Some(values) = reading.predictions.as_ref() else {
        return Err("missing predictions".into());
    };
    if !reading.passed.is_empty() || !reading.failed.is_empty() || values.len() != inputs.len() {
        return Err("a prediction cannot count as a check".into());
    }
    for (prediction, input) in values.iter().zip(inputs) {
        let valid = match prediction {
            Prediction::Returned { args, value } => {
                args == input && supported(value, 0) && value.to_string().len() <= 4096
            }
            Prediction::Unavailable { args } => args == input,
        };
        if !valid {
            return Err("unrequested input or invalid result in comparison".into());
        }
    }
    Ok(())
}

impl<F: FnMut(&Probe<'_>) -> Result<Reading>> Experiment<'_, F> {
    fn predict(
        &mut self,
        graph: &mut Evidence,
        candidate: NodeID,
        revision: &Revision,
        pool: &Pool,
        phase: &'static str,
    ) -> Result<Vec<Prediction>> {
        let r = self.execute(phase, Some(revision), None, Some(pool), false, None)?;
        let values = r.predictions.as_ref().ok_or("comparison could not run")?;
        let digest = sha(&serde_json::to_string(values).map_err(|e| e.to_string())?);
        graph.prediction(candidate, phase, &r, &digest, pool.inputs.len())?;
        r.predictions
            .ok_or_else(|| "comparison could not run".to_owned())
    }

    pub(super) fn contrast(
        &mut self,
        graph: &mut Evidence,
        changes: &[Change],
        pair: [(NodeID, usize); 2],
    ) -> Result<(String, Revision)> {
        let contract = self
            .checks
            .examples
            .as_ref()
            .ok_or("a comparison needs trusted examples")?;
        // Clarification must retain every prior label and append one.
        if contract.known.len() >= MAX_LABELS {
            return Err(format!(
                "two repairs pass. All {MAX_LABELS} example slots are full. Start a new repair with fewer examples to leave room for an answer"
            ));
        }
        let pool = contract.pool();
        if pool.inputs.is_empty() {
            return Err(
                "two repairs pass. Supply more labelled examples or permit inputs for comparison"
                    .into(),
            );
        }
        if self.checks.budget - self.trial < 6 {
            return Err(
                "two repairs pass. Insufficient budget to repeat both and compare inputs".into(),
            );
        }
        let [(left, a), (right, b)] = pair;
        let (_, a) = self.ctx.materialize(&changes[a])?;
        let (_, b) = self.ctx.materialize(&changes[b])?;
        // An unstable public outcome is evidence against the experiment.
        for (candidate, revision) in [(left, &a), (right, &b)] {
            let check = self.measure("reproduction", Some(revision))?;
            if check.invalid.is_some()
                || !check.failed.is_empty()
                || contract.bindings(&check).is_err()
            {
                return Err("one of the competing public results did not repeat".into());
            }
            graph.reproduced(candidate, &check)?;
        }
        let first = self.predict(graph, left, &a, &pool, "contrast")?;
        let second = self.predict(graph, right, &b, &pool, "contrast")?;
        for (i, (x, y)) in first.iter().zip(&second).enumerate() {
            let (Prediction::Returned { value: xv, .. }, Prediction::Returned { value: yv, .. }) =
                (x, y)
            else {
                continue;
            };
            if xv == yv {
                continue;
            }
            // Repeat this one call by itself on both edits. This also
            // challenges results that depended on preceding calls.
            let single = pool.single(i);
            let single_a = self.predict(graph, left, &a, &single, "repeat_contrast")?;
            let single_b = self.predict(graph, right, &b, &single, "repeat_contrast")?;
            if single_a[0] != *x || single_b[0] != *y {
                return Err("competing results changed when the input was repeated alone".into());
            }
            let question = Question {
                function: contract.function.clone(),
                args: pool.inputs[i].clone(),
            };
            let args = serde_json::to_string(&question.args).map_err(|e| e.to_string())?;
            graph.distinguish(left, right, &question.function, &args, pool.sources.get(&i))?;
            self.question = Some(question);
            return Err(format!(
                "two repairs pass. What should {} return for the positional arguments {args}?",
                contract.function
            ));
        }
        Err("two repairs pass. No permitted input produced distinct comparable results".into())
    }
}
