use ocelot_code::repair::{repair, Probe, Reading, Repair};
use serde_json::{json, Value};

fn task() -> Repair {
    serde_json::from_value(json!({
        "ticket": "Honor pending jobs",
        "sources":[{"path":"service.py","text":"def ready(full, pending):\n    if full:\n        return 'ready'\n    return 'wait'\n"}],
        "checks": {"suite_sha256":"e".repeat(64), "budget":4, "conditions":true}
    })).unwrap()
}

fn answer(p: &Probe<'_>) -> Value {
    let mut v = json!({
        "token":p.token, "snapshot_sha256":p.revision.map_or(p.corpus_sha256, |r| &r.after),
        "suite_sha256":p.suite_sha256, "passed":["regular"], "failed":["pending"]
    });
    if p.revision.is_none() {
        v["traces"] = json!([
            {"check":"regular","path":"service.py","lines":[2,3]},
            {"check":"pending","path":"service.py","lines":[2,3]}
        ]);
    }
    if p.phase == "conditions" {
        assert_eq!(p.watch.unwrap()[0].names, ["pending"]);
        for (i, s) in ["no", "yes"].iter().enumerate() {
            v["traces"][i]["visits"] = json!([{"line":2,"after":3,"shapes":[s]}]);
        }
    } else if p.phase == "force_branch" {
        v["passed"] = json!(["pending"]);
        v["failed"] = json!(["regular"]);
    } else if p.revision.is_some() {
        v["passed"] = json!(["regular", "pending"]);
        v["failed"] = json!([]);
    }
    v
}

#[test]
fn observations_must_bind_to_the_initial_execution_and_requested_slots() {
    for failure in [
        "parent",
        "labels",
        "line",
        "after",
        "width",
        "visits",
        "inventory",
        "confirmation",
    ] {
        let response = repair(task(), |p| {
            let mut v = answer(p);
            match (p.phase, failure) {
                ("parent", "parent") => {
                    v["traces"][0]["visits"] = json!([{"line":2,"after":3,"shapes":["no"]}])
                }
                ("conditions", "labels") => {
                    v["failed"] = json!(["regular"]);
                    v["passed"] = json!(["pending"]);
                }
                ("conditions", "line") => v["traces"][0]["visits"][0]["line"] = json!(3),
                ("conditions", "after") => v["traces"][0]["visits"][0]["after"] = json!(4),
                ("conditions", "width") => {
                    v["traces"][0]["visits"][0]["shapes"] = json!(["no", "no"])
                }
                ("conditions", "visits") => {
                    v["traces"][0]["visits"] = json!(vec![v["traces"][0]["visits"][0].clone(); 10])
                }
                ("force_branch", "inventory") => v["passed"] = json!(["different"]),
                ("confirmation", "confirmation") => {
                    v["passed"] = json!(["regular"]);
                    v["failed"] = json!(["pending"]);
                }
                _ => (),
            }
            Ok(serde_json::from_value::<Reading>(v).unwrap())
        })
        .unwrap();
        assert_eq!(response.proposal.status, "needs_clarification", "{failure}");
        assert!(response.proposal.patch.is_empty());
        assert!(response.trials <= 4);
    }
}

#[test]
fn only_the_ordinary_change_can_be_confirmed() {
    let mut phases = vec![];
    let result = repair(task(), |p| {
        phases.push(p.phase);
        if let Some(r) = p.revision {
            let expected = if p.phase == "force_branch" {
                "if full and False:"
            } else {
                "if full and not pending:"
            };
            assert!(r.updated.as_ref().unwrap().contains(expected));
        }
        Ok(serde_json::from_value(answer(p)).unwrap())
    })
    .unwrap();
    assert_eq!(
        phases,
        [
            "parent",
            "conditions",
            "force_branch",
            "candidate",
            "confirmation"
        ]
    );
    assert_eq!(result.trials, 4);
    assert_eq!(result.proposal.status, "proposed");
}

#[test]
fn conditions_cannot_be_combined_with_a_screen_or_incomplete_inventory() {
    for screen in [false, true] {
        let mut job = task();
        let checks = job.checks.as_mut().unwrap();
        if screen {
            checks.screen.push("method".to_owned());
        } else {
            checks.protected.push("service.py".to_owned());
        }
        assert!(repair(job, |_| panic!("no probe expected")).is_err());
    }
}

#[test]
fn retain_the_challenge_when_diagnostics_spend_the_remaining_budget() {
    let mut job = task();
    job.sources[0].text = job.sources[0].text.replace("'ready'", "1");
    let result = repair(job, |p| Ok(serde_json::from_value(answer(p)).unwrap())).unwrap();
    assert_eq!(result.proposal.status, "needs_clarification");
    assert!(result
        .proposal
        .reason
        .as_deref()
        .unwrap()
        .contains("competing site"));
    assert_eq!(result.trials, 3);
    assert!(result.proposal.patch.is_empty());
}
