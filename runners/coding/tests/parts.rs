//! Scripted observations isolate the scheduling rule. The CLI tests
//! separately check the same plan with a disposable Python process.
use ocelot_code::repair::{repair, Outcome, Probe, Reading, Repair};
use serde_json::{json, Value};

fn trial(n: usize, budget: usize, mode: &str) -> Outcome {
    let program = |i: usize| format!("def allowed_{i}(x, y):\n    return x > y\n");
    let source = (0..n).map(program).collect::<String>();
    let fragments = if mode == "different files" {
        vec![
            json!({"path":"demo.py","text":program(0)}),
            json!({"path":"other.py","text":program(1)}),
        ]
    } else {
        vec![json!({"path":"demo.py","text":source})]
    };
    let task: Repair = serde_json::from_value(json!({
        "ticket":"Include the boundary", "sources":fragments,
        "checks":{"suite_sha256":"a".repeat(64),"budget":budget}
    }))
    .unwrap();
    repair(task,|p:&Probe<'_>| {
        let revision=p.revision.and_then(|r|r.updated.as_deref());
        let mut passed=vec![];
        let mut failed=vec![];
        let mut traces=vec![];
        let active=revision.map_or(0,|text|text.matches(">=").count());
        for i in 0..n {
            let path=if i==1 && mode=="different files" {"other.py"} else {"demo.py"};
            let line=if mode=="different files" {2}else{2*(i+1)};
            let hit=revision.is_some_and(|text|text.contains(&program(i).replace(" > "," >= ")));
            let id=format!("boundary_{i}");
            if hit && !(mode=="conflict" && active>1 || mode=="unstable" && p.phase=="confirmation") {
                passed.push(id.clone());
            } else {failed.push(id.clone());}
            let control=format!("interior_{i}");
            if hit && mode=="regresses" && i==0 && active==1 {
                failed.push(control.clone());
            } else {passed.push(control.clone());}
            if revision.is_none() {
                let reached=if mode=="overlap" {vec![2,4]} else {vec![line]};
                traces.push(json!({"check":id,"path":path,"lines":reached}));
                if mode!="no control" || i>0 {
                    traces.push(json!({"check":control,"path":path,"lines":[line]}));
                }
            }
        }
        Ok(serde_json::from_value::<Reading>(json!({"snapshot_sha256":p.revision.map_or(p.corpus_sha256,|r|&r.after),
            "suite_sha256":p.suite_sha256,"token":p.token,"passed":passed,"failed":failed,"traces":traces})).unwrap())
    }).unwrap()
}

fn links<'a>(result: &'a Outcome, key: &str) -> Vec<&'a Value> {
    result.proposal.native_graph["edges"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|e| e["type"] == key)
        .collect()
}

#[test]
fn complementary_repairs_keep_their_measured_predecessors() {
    for n in 2..=4 {
        let result = trial(n, n + 2, "good");
        assert_eq!(
            result.proposal.status, "proposed",
            "{:?}",
            result.proposal.reason
        );
        assert_eq!(result.trials, n + 2);
        assert_eq!(
            result.proposal.revisions[0]
                .updated
                .as_ref()
                .unwrap()
                .matches(">=")
                .count(),
            n
        );
        assert_eq!(links(&result, "independent_part").len(), n);
        let [whole] = links(&result, "assembled")[..] else {
            panic!()
        };
        let parts = links(&result, "combines");
        assert_eq!(parts.len(), n);
        assert!(parts.iter().all(|edge| edge["src"] == whole["tgt"]));
        assert_eq!(links(&result, "implements_repair")[0]["tgt"], whole["tgt"]);
        assert!(links(&result, "illustrates").is_empty());
        assert_eq!(links(&result, "public_observation").len(), 2);
    }
}

#[test]
fn no_release_for_incompatible_fragments_or_a_missing_confirmation() {
    for (n, budget, mode) in [
        (2, 3, "good"),
        (5, 25, "good"),
        (2, 25, "conflict"),
        (2, 25, "unstable"),
        (2, 25, "overlap"),
        (2, 25, "no control"),
        (2, 25, "regresses"),
        (2, 25, "different files"),
    ] {
        let result = trial(n, budget, mode);
        assert_eq!(result.proposal.status, "needs_clarification", "{mode}");
        assert!(
            result.trials <= budget
                && result.proposal.patch.is_empty()
                && result.proposal.revisions.is_empty()
        );
        if matches!(
            mode,
            "overlap" | "no control" | "regresses" | "different files"
        ) || n == 5
        {
            assert!(links(&result, "assembled").is_empty(), "{mode}");
        }
    }
}
