use ocelot_code::repair::{repair, Outcome, Probe, Reading, Repair};
use serde_json::{json, Value};

fn request(text: &str, budget: usize) -> Repair {
    serde_json::from_value(json!({
        "ticket":"Keep the upper limit inclusive",
        "sources":[{"path":"lib.py","text":text}],
        "checks":{"suite_sha256":"e".repeat(64),"budget":budget}
    }))
    .unwrap()
}

fn baseline(probe: &Probe<'_>, line: usize) -> Reading {
    let snapshot = probe.revision.map_or(probe.corpus_sha256, |r| &r.after);
    let mut r: Reading = serde_json::from_value(json!({
        "token":probe.token, "suite_sha256":probe.suite_sha256, "snapshot_sha256":snapshot,
        "failed":["limit"],"passed":["inside","outside"],
        "traces":[{"check":"limit","path":"lib.py","lines":[line]}]
    }))
    .unwrap();
    if probe.phase != "parent" {
        r.traces.clear();
    }
    r
}

fn refused(result: &Outcome) -> &str {
    let proposal = &result.proposal;
    assert_eq!(proposal.status, "needs_clarification");
    assert!(proposal.patch.is_empty() && proposal.revisions.is_empty());
    assert_eq!(count(result, "CodeProposal"), 0);
    proposal.reason.as_deref().unwrap()
}

fn count(result: &Outcome, kind: &str) -> usize {
    result.proposal.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|n| n["type"] == kind)
        .count()
}

fn success(r: &mut Reading) {
    r.passed.append(&mut r.failed);
}

const CODE: &str = "def accepts(age, upper):\n    return age < upper\n";

#[test]
fn public_improvement_needs_a_second_matching_observation() {
    let mut calls = Vec::new();
    let result = repair(request(CODE, 16), |p| {
        let mut r = baseline(p, 2);
        if let Some(file) = &p.revision {
            assert_eq!(
                file.updated.as_ref().unwrap(),
                "def accepts(age, upper):\n    return age <= upper\n"
            );
            success(&mut r);
        }
        calls.push(p.token.clone());
        Ok(r)
    })
    .unwrap();
    assert_eq!(
        result.proposal.status, "proposed",
        "{:?}",
        result.proposal.reason
    );
    assert_eq!(result.public_checks, "improved_twice");
    assert_eq!(result.trials, 2);
    assert_eq!(calls.len(), 3);
    assert_ne!(calls[1], calls[2]);
    assert_eq!(count(&result, "CodeRepairObservation"), 3);
    assert_eq!(count(&result, "CodeProposal"), 1);
    let graph = &result.proposal.native_graph;
    assert!(graph["edges"]
        .as_array()
        .unwrap()
        .iter()
        .any(|e| e["type"] == "implements_repair"));
    assert!(graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .all(|n| n["attrs"]["plan_sha256"].is_null()));
}

#[test]
fn do_not_treat_an_empty_run_or_a_pass_on_a_different_suite_as_evidence() {
    for what in [
        "ticket",
        "suite",
        "revision",
        "empty",
        "extra",
        "missing",
        "duplicate",
        "contradictory",
        "unstable",
    ] {
        let outcome = repair(request(CODE, 8), |probe| {
            let mut r = baseline(probe, 2);
            if probe.phase != "parent" {
                success(&mut r);
                match what {
                    "ticket" => r.token = "earlier".into(),
                    "suite" => r.suite_sha256 = "b".repeat(64),
                    "revision" => r.snapshot_sha256 = "a".repeat(64),
                    "empty" => r.passed.clear(),
                    "extra" => r.passed.push("new".into()),
                    "missing" => {
                        r.passed.pop();
                    }
                    "duplicate" => r.passed.push("inside".into()),
                    "contradictory" => r.invalid = Some("timed out".into()),
                    "unstable" if probe.phase == "confirmation" => r = baseline(probe, 2),
                    _ => {}
                }
            }
            Ok(r)
        })
        .unwrap();
        assert!(!refused(&outcome).is_empty(), "{what}");
    }
}

#[test]
fn a_regression_does_not_terminate_the_search_with_a_wrong_answer() {
    let result = repair(request(CODE, 32), |p| {
        let mut r = baseline(p, 2);
        if let Some(revision) = p.revision {
            let code = revision.updated.as_ref().unwrap();
            if code.contains(" <= ") {
                success(&mut r);
                r.failed.push(r.passed.remove(0));
            }
            if code.contains(" > ") {
                success(&mut r);
            }
        }
        Ok(r)
    })
    .unwrap();
    assert_eq!(result.proposal.status, "proposed");
    assert!(result.proposal.patch.contains("age > upper"));
    assert_eq!(result.trials, 3);
    assert!(result.proposal.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .any(|n| n["attrs"]["status"] == "regressed"));
}

#[test]
fn tied_successes_need_a_discriminating_check() {
    let result = repair(request("def number():\n    return 3\n", 8), |p| {
        let mut r = baseline(p, 2);
        if p.phase != "parent" {
            success(&mut r);
        }
        Ok(r)
    })
    .unwrap();
    assert!(refused(&result).contains("distinguishes"));
    assert_eq!(result.trials, 2);
}

#[test]
fn do_not_release_an_unconfirmed_change_or_silently_skip_an_alternative() {
    let result = repair(request("def number():\n    return 3\n", 2), |p| {
        let mut r = baseline(p, 2);
        if p.phase != "parent" {
            success(&mut r);
        }
        Ok(r)
    })
    .unwrap();
    assert!(refused(&result).contains("budget"));
}

#[test]
fn no_reproduction_or_no_covered_site_means_no_search() {
    for kind in [
        "passing",
        "no_path",
        "stale",
        "duplicate",
        "protected",
        "failed_import",
    ] {
        let mut input = request(CODE, 8);
        if kind == "protected" {
            input
                .checks
                .as_mut()
                .unwrap()
                .protected
                .push("lib.py".into());
        }
        let result = repair(input, |p| {
            assert_eq!(p.phase, "parent");
            let mut r = baseline(p, 2);
            match kind {
                "passing" => success(&mut r),
                "no_path" => r.traces.clear(),
                "stale" => r.traces[0].lines.push(5),
                "duplicate" => r.traces.extend(baseline(p, 2).traces),
                "failed_import" => {
                    r.invalid = Some("import failed".into());
                    r.traces.clear();
                    r.passed.clear();
                    r.failed.clear();
                }
                _ => {}
            }
            Ok(r)
        })
        .unwrap();
        refused(&result);
    }
}

fn ticket(issue: &str, sources: Value) -> Outcome {
    let r: Repair = serde_json::from_value(json!({"ticket":issue,"sources":sources})).unwrap();
    repair(r, |_| panic!("read-only mode cannot execute")).unwrap()
}

#[test]
fn exact_replacement_is_a_preview_and_respects_scope_and_line_endings() {
    let text = "# année\r\ndef accepts(age, upper):\r\n    return age < upper\r\n";
    let sources = json!([{"path":"lib.py","text":text},{"path":"copy.py","text":text}]);
    let instruction = "Replace `age < upper` with `age <= upper`.";
    let result = ticket(instruction, sources.clone());
    assert!(refused(&result).contains("multiple"));
    for request in [format!("lib.py\n{instruction}"),
                   "--- a/lib.py\n+++ b/lib.py\n@@ -3,1 +3,1 @@\n-    return age < upper\n+    return age <= upper".to_owned()] {
        let result=ticket(&request,sources.clone());
        assert_eq!(result.proposal.status,"proposed","{:?}",result.proposal.reason);
        assert_eq!(result.trials,0);
        assert_eq!(result.public_checks,"unmeasured");
        assert_eq!(result.proposal.revisions[0].updated,Some(text.replace(" < "," <= ")));
    }
}

#[test]
fn partial_changes_to_literals_comments_tests_and_unreachable_sites_are_refused() {
    for (path, code) in [
        ("lib.py", "def f():\n    return 'a < b'\n"),
        ("lib.py", "# a < b\n"),
        ("lib.py", "def f():\n    return 1\n    return a < b\n"),
        ("tests/spec.py", CODE),
        ("test_api.py", CODE),
    ] {
        let request = if code == CODE {
            "Replace `age < upper` with `age <= upper`."
        } else {
            "Replace `a < b` with `a <= b`."
        };
        refused(&ticket(request, json!([{"path":path,"text":code}])));
    }
}
