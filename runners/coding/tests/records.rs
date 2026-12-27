use ocelot_code::repair::{repair, Outcome, Probe, Reading, Repair};
use serde_json::{json, Value};

const CODE: &str = "\
def validate(packet):
    if (packet.get('kind') != 'book'
            or packet['version'] != 7
            or packet.get('shade') != 'blue'
            or packet.get('cost') != 3):
        raise ValueError('unexpected edition')
";
const RECORD: &str = "sample = {'kind':'book', 'version':7, 'shade':'red', 'cost':3}\n";

fn spec(code: &str, examples: &str) -> Value {
    json!({
        "ticket":"Accept the current edition",
        "sources":[{"path":"lib.py","text":code}],
        "checks":{
            "suite_sha256":"d".repeat(64),"budget":4,
            "records":[{"path":"editions.py","text":examples}]
        }
    })
}

fn observe(p: &Probe<'_>) -> Reading {
    let snapshot = p.revision.map_or(p.corpus_sha256, |r| &r.after);
    let mut reading: Reading = serde_json::from_value(json!({
        "token":p.token,"suite_sha256":p.suite_sha256,"snapshot_sha256":snapshot,
        "failed":["edition"],"passed":["other"],
        "traces":[{"path":"lib.py","check":"edition","lines":[2,3,4,6],"frames":[6]},
                  {"path":"lib.py","check":"other","lines":[2,6]}]
    }))
    .unwrap();
    if p.revision.is_some() {
        reading.traces.clear();
        reading.passed.append(&mut reading.failed);
    }
    reading
}

fn run(spec: Value, parent: impl Fn(&mut Reading)) -> Outcome {
    let request: Repair = serde_json::from_value(spec).unwrap();
    repair(request, |p| {
        let mut r = observe(p);
        if p.revision.is_none() {
            parent(&mut r);
        }
        Ok(r)
    })
    .unwrap()
}

fn refused(result: Outcome) {
    assert_eq!(result.proposal.status, "needs_clarification");
    assert!(result.proposal.patch.is_empty() && result.proposal.revisions.is_empty());
    assert_eq!(result.trials, 0);
}

#[test]
fn proof_binds_one_token_to_observed_failure_and_supplied_record() {
    let samples = format!("# do not retain this comment\n{RECORD}{RECORD}");
    let result = run(spec(CODE, &samples), |_| {});
    assert_eq!(
        result.proposal.status, "proposed",
        "{:?}",
        result.proposal.reason
    );
    assert_eq!(result.trials, 2);
    assert_eq!(result.public_checks, "improved_twice");
    assert_eq!(
        result.proposal.revisions[0].updated.as_ref().unwrap(),
        &CODE.replace("blue", "red")
    );
    let graph = &result.proposal.native_graph;
    assert!(!graph.to_string().contains("do not retain this comment"));
    let facts = |kind| {
        graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .find(|n| n["type"] == kind)
            .unwrap()["attrs"]
            .clone()
    };
    assert_eq!(
        facts("CodeRecordMatch"),
        json!({
            "example":"editions.py","line":"2","field":"shade","receiver":"packet",
            "agreements":"kind,version,cost","failures":"1","rejection":"6"
        })
    );
    let digest = facts("CodeRepairGoal")["records_sha256"]
        .as_str()
        .unwrap()
        .to_owned();
    assert_eq!(digest.len(), 64);
    let other = run(spec(CODE, RECORD), |_| {});
    assert_ne!(
        other.proposal.native_graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .find(|n| n["type"] == "CodeRepairGoal")
            .unwrap()["attrs"]["records_sha256"],
        digest
    );
}

#[test]
fn keeps_split_literals_and_understands_a_negated_conjunction() {
    let code = CODE
        .replace("if (", "if not (")
        .replace("or packet", "and packet")
        .replace("!=", "==")
        .replace("ValueError", "AssertionError")
        .replace("'blue'", "(\"blue-\" 'trim')");
    let samples = RECORD.replace("'red'", "'red-' 'trim'");
    let result = run(spec(&code, &samples), |_| {});
    assert_eq!(
        result.proposal.status, "proposed",
        "{:?}",
        result.proposal.reason
    );
    assert_eq!(
        result.proposal.revisions[0].updated.as_ref().unwrap(),
        &code.replace("blue-", "red-")
    );
    for different in ["blue-Xtrim", "red-border"] {
        refused(run(spec(&code, &RECORD.replace("red", different)), |_| {}));
    }
}

#[test]
fn refuses_missing_anchors_conflicts_and_non_literal_substitutions() {
    for examples in [
        RECORD.replace("'cost':3", "'price':3"),
        RECORD.replace("'kind':'book'", "'kind':'magazine'"),
        RECORD.replace("'red'", "f'red'"),
        RECORD.replace("'red'", "make_shade()"),
        RECORD.replace("'red'", "b'red'"),
        RECORD.replace("'red'", "'r\\x65d'"),
        RECORD.replace("'red'", "'rød'"),
        RECORD.replace("'red'", "17"),
        RECORD.replace("'red'", "'red', 'shade':'red'"),
        RECORD.replace('}', ", **other}"),
        RECORD.replace('}', ", lookup: 'value'}"),
        format!("{RECORD}{}", RECORD.replace("red", "blue")),
        format!("{RECORD}{}", RECORD.replace("red", "yellow")),
        RECORD.replace("'red'", &format!("'{}'", "x".repeat(257))),
    ] {
        refused(run(spec(CODE, &examples), |_| {}));
    }
}

#[test]
fn rejects_partial_or_ambiguous_comparisons() {
    for code in [
        CODE.replace("packet['version']", "other['version']")
            .replace("packet.get('cost')", "other.get('cost')"),
        CODE.replace("get('cost')", "get('version')"),
        CODE.replace("get('shade')", "get('shade', 'green')"),
        CODE.replace("!= 'blue'", "== 'blue'"),
        CODE.replace("!= 'blue'", "!= 'blue' or invalid"),
        CODE.replace(
            "or packet.get('shade')",
            "or invalid or packet.get('shade')",
        ),
        CODE.replace("!= 'blue'", "!= 'blue' and ready"),
        CODE.replace("packet.get('shade')", "factory().get('shade')"),
        CODE.replace("ValueError", "OtherError"),
        format!("{CODE}    else:\n        return packet\n"),
        format!("{CODE}        return None\n"),
    ] {
        refused(run(spec(&code, RECORD), |_| {}));
    }
    for title in [
        "In other(), accept the current edition",
        "Replace `'blue'` with `'pink'`",
    ] {
        let mut request = spec(CODE, RECORD);
        request["ticket"] = json!(title);
        refused(run(request, |_| {}));
    }
}

#[test]
fn a_single_trace_must_bind_the_throw_and_the_last_reached_condition() {
    refused(run(spec(CODE, RECORD), |r| r.traces[0].frames.clear()));
    refused(run(spec(CODE, RECORD), |r| r.traces[0].frames = vec![4]));
    refused(run(spec(CODE, RECORD), |r| {
        r.traces[0].lines = vec![2, 3, 6]
    }));
    refused(run(spec(CODE, RECORD), |r| r.traces[0].lines.push(5)));
    refused(run(spec(CODE, RECORD), |r| {
        r.traces[1].frames.push(6);
        r.traces[1].lines.push(4);
        r.traces[0].frames.clear();
    }));
    refused(run(spec(CODE, RECORD), |r| {
        r.traces[1].frames.push(6);
        r.traces[1].lines.extend([3, 4, 5]);
        r.failed.append(&mut r.passed);
        r.passed.push("control".into());
    }));
}

#[test]
fn a_second_viable_guard_needs_scope_and_is_never_broken_by_rank() {
    let code = format!("{CODE}{}", CODE.replace("validate", "another"));
    let extra = |r: &mut Reading| {
        r.traces[0].frames.push(12);
        r.traces[0].lines.extend([8, 9, 10, 12]);
    };
    let mut req = spec(&code, RECORD);
    refused(run(req.clone(), extra));
    req["ticket"] = json!("In validate(), accept the current edition");
    let result = run(req, extra);
    assert_eq!(
        result.proposal.status, "proposed",
        "{:?}",
        result.proposal.reason
    );
    assert_eq!(
        result.proposal.revisions[0].updated.as_ref().unwrap(),
        &code.replacen("blue", "red", 1)
    );
}

#[test]
fn a_regression_or_an_unrepeatable_pass_withholds_the_edit() {
    for trial in [1, 2] {
        let mut calls = 0;
        let answer = repair(serde_json::from_value(spec(CODE, RECORD)).unwrap(), |p| {
            let mut r = observe(p);
            if calls == trial {
                r.failed.push(r.passed.remove(0));
            }
            calls += 1;
            Ok(r)
        })
        .unwrap();
        assert_eq!(answer.proposal.status, "needs_clarification");
        assert!(answer.proposal.revisions.is_empty());
        assert_eq!(answer.trials, trial);
    }
}

#[test]
fn record_input_must_be_bounded_separate_and_unambiguous_before_execution() {
    for checks in [
        json!({"records":[]}),
        json!({"records":[{"path":"lib.py","text":RECORD}]}),
        json!({"records":[{"path":"data/cases.py","text":RECORD}]}),
        json!({"records":[{"path":"cases.py","text":RECORD},{"path":"cases.py","text":RECORD}]}),
        json!({"records":[{"path":"cases.py","text":RECORD.repeat(513)}]}),
        json!({"records":[{"path":"cases.py","text":"x".repeat(4*1024*1024+1)}]}),
        json!({"protected":["lib.py"]}),
        json!({"screen":["other"]}),
    ] {
        let mut req = spec(CODE, RECORD);
        req["checks"]
            .as_object_mut()
            .unwrap()
            .extend(checks.as_object().unwrap().clone());
        assert!(repair(serde_json::from_value(req).unwrap(), |_| panic!(
            "unexpected probe"
        ))
        .is_err());
    }
}
