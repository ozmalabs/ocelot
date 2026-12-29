//! Assess reported observations without executing programs or conferring
//! write or teaching authority. A passing suite may only preserve old passes.
use crate::{check_path, evidence::Evidence, sha, source::Result};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct File {
    pub path: String,
    pub before: String,
    pub after: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Observation {
    pub suite_sha256: String,
    pub sources: BTreeMap<String, String>,
    pub passed: Vec<String>,
    pub failed: Vec<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Trial {
    pub patch_sha256: String,
    pub revisions: Vec<File>,
    pub parent: Observation,
    pub candidate: Observation,
}

#[derive(Serialize)]
pub struct Assessment {
    pub engine: &'static str,
    pub status: &'static str,
    pub fixed: Vec<String>,
    pub regressed: Vec<String>,
    pub still_failing: Vec<String>,
    pub preserved: usize,
    pub native_graph: serde_json::Value,
}

pub(crate) fn digest_ok(s: &str) -> bool {
    s.len() == 64
        && s.bytes()
            .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
}

pub(crate) fn outcomes(obs: &Observation) -> Result<BTreeMap<&str, bool>> {
    let n = obs.passed.len() + obs.failed.len();
    if !(1..=4096).contains(&n) {
        return Err("report between 1 and 4096 named checks".into());
    }
    let mut rows = BTreeMap::new();
    for (ids, ok) in [(&obs.passed, true), (&obs.failed, false)] {
        for id in ids {
            if id.len() > 1024
                || id.trim().is_empty()
                || id.chars().any(char::is_control)
                || rows.insert(id.as_str(), ok).is_some()
            {
                return Err("checks must have distinct nonempty names".into());
            }
        }
    }
    Ok(rows)
}

pub fn compare(trial: Trial) -> Result<Assessment> {
    let Trial {
        revisions,
        patch_sha256,
        parent,
        candidate,
    } = trial;
    if !digest_ok(&parent.suite_sha256) || parent.suite_sha256 != candidate.suite_sha256 {
        return Err("use the same identified test suite on both revisions".into());
    }
    if !digest_ok(&patch_sha256)
        || patch_sha256 == sha("")
        || revisions.is_empty()
        || revisions.len() > 16
        || revisions.iter().all(|f| f.before == f.after)
    {
        return Err("expected a nonempty source change".into());
    }
    let mut before = BTreeMap::new();
    let mut after = BTreeMap::new();
    for file in revisions {
        check_path(&file.path)?;
        if !(digest_ok(&file.before) || file.before == crate::ABSENT && file.after != sha(""))
            || !digest_ok(&file.after)
            || before.insert(file.path.clone(), file.before).is_some()
        {
            return Err("need a unique digest pair for each file".into());
        }
        after.insert(file.path, file.after);
    }
    if before != parent.sources || after != candidate.sources {
        return Err("test snapshots differ from the proposed source revisions".into());
    }
    let baseline = outcomes(&parent)?;
    let observed = outcomes(&candidate)?;
    if !baseline.keys().eq(observed.keys()) {
        return Err("the two runs must include the same checks".into());
    }
    let observation_id = sha(&serde_json::to_string(&(
        &patch_sha256,
        &parent.suite_sha256,
        &before,
        &baseline,
        &after,
        &observed,
    ))
    .map_err(|e| e.to_string())?);
    let mut graph = Evidence::root(
        "CodeBehaviorComparison",
        &[
            ("patch_sha256", &patch_sha256),
            ("suite_sha256", &parent.suite_sha256),
            ("comparison_sha256", &observation_id),
            ("source", "reported_observations"),
        ],
    );
    for (rel, files, rows) in [
        ("before_change", before, &baseline),
        ("after_change", after, &observed),
    ] {
        let digest = sha(&serde_json::to_string(&(files, rows)).map_err(|e| e.to_string())?);
        graph.record(
            rel,
            "CodeCheckRun",
            &[
                ("digest", &digest),
                ("count", &rows.len().to_string()),
                ("passed", &rows.values().filter(|v| **v).count().to_string()),
            ],
        )?;
    }
    let (mut fixed, mut regressed, mut still_failing) = (vec![], vec![], vec![]);
    let mut preserved = 0;
    for (name, passed) in baseline {
        let (relation, group) = match (passed, observed[name]) {
            (false, true) => ("fixes", &mut fixed),
            (true, false) => ("regresses", &mut regressed),
            (false, false) => ("still_fails", &mut still_failing),
            (true, true) => {
                preserved += 1;
                continue;
            }
        };
        graph.record(relation, "CodeCheck", &[("name", name)])?;
        group.push(name.to_owned());
    }
    let status = if graph.has("regresses") {
        "regressed"
    } else if graph.has("still_fails") {
        "incomplete"
    } else if graph.has("fixes") {
        "improved"
    } else {
        "preservation_only"
    };
    graph.record("concludes", "CodeCheckOutcome", &[("status", status)])?;
    Ok(Assessment {
        engine: "ocelot:code/1",
        status,
        fixed,
        regressed,
        still_failing,
        preserved,
        native_graph: graph.export(),
    })
}
