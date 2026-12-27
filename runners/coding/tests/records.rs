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

const CHECK: &str = "\
def ensure(ok, why):
    if not ok:
        raise ValueError(why)

def catalogue(data):
    shelf = data.get('shelf', {})
    ensure(set(shelf.get('tags', [])) == {'oak', 'elm'}, 'tags')
    ensure(shelf.get('colour') == 'green', 'colour')
    ensure(shelf.get('count') == 2, 'count')
    label = data.get('label', {})
    ensure(label == {'zone_id': 3, 'side': 'east', 'ready': False, 'group': 17}, 'label')
    ensure(data.get('index') == {'names': ['a', 'd'], 'active': True}, 'index')
";
const FIXTURE: &str = "\
def packet():
    return {
        'shelf': {'tags': ['elm', 'fir', 'oak'], 'colour': 'green', 'count': 2},
        'label': {'zone_name': 'west', 'side': 'east', 'ready': False, 'group': 17},
        'index': {'names': ['a', 'b', 'd'], 'active': True},
    }
";

fn target(depth: usize) -> String {
    [
        ("'oak', 'elm'", "'oak', 'elm', 'fir'"),
        ("'zone_id': 3", "'zone_name': 'west'"),
        ("['a', 'd']", "['a', 'b', 'd']"),
    ]
    .iter()
    .take(depth)
    .fold(CHECK.to_string(), |text, (a, b)| text.replace(a, b))
}

fn stage(probe: &Probe<'_>, failures: &[&str], line: usize) -> Reading {
    let snapshot = probe.revision.map_or(probe.corpus_sha256, |r| &r.after);
    let passed = ["order", "latest", "index", "bin", "mixed", "other"]
        .into_iter()
        .filter(|id| !failures.contains(id))
        .collect::<Vec<_>>();
    let traces = failures
        .iter()
        .map(|check| {
            json!({
                "check":check, "path":"lib.py", "lines":[2,3,6,line], "frames":[line,3]
            })
        })
        .collect::<Vec<_>>();
    serde_json::from_value(json!({
        "token":probe.token,"suite_sha256":probe.suite_sha256,"snapshot_sha256":snapshot,
        "failed":failures,"passed":passed,
        "traces":if probe.revision.is_none() || probe.trace_revision { traces } else { vec![] },
    }))
    .unwrap()
}

fn walk(cause: &str, budget: usize) -> Outcome {
    let mut data = spec(CHECK, FIXTURE);
    data["checks"]["budget"] = json!(budget);
    let mut step: usize = 0;
    repair(serde_json::from_value(data).unwrap(), |p| {
        let all = ["order", "latest", "index", "bin", "mixed"];
        if p.revision.is_none() {
            assert!(!p.trace_revision);
            return Ok(stage(p, &all, 7));
        }
        step += 1;
        assert_eq!(
            p.revision.unwrap().updated.as_ref().unwrap(),
            &target(step.min(3))
        );
        if p.phase == "confirmation" {
            assert_eq!(step, 4);
            assert!(!p.trace_revision);
            return Ok(if cause == "unstable" {
                stage(p, &all, 7)
            } else {
                stage(p, &[], 0)
            });
        }
        assert_eq!(p.trace_revision, budget >= step + 2);
        Ok(match (cause, step) {
            ("stalled", 1) => stage(p, &all, 11),
            ("original_pass_lost", 1) => stage(p, &["other"], 11),
            ("earlier_fix_lost", 2) => stage(p, &["order"], 12),
            ("repeated", 1) => stage(p, &all[2..], 7),
            ("missing", 1) => {
                let mut r = stage(p, &all[2..], 11);
                r.traces.clear();
                r
            }
            ("bad_line", 2) => stage(p, &all[4..], 91),
            ("wrong_stack", 2) => stage(p, &all[4..], 8),
            (_, 1) => stage(p, &all[2..], 11),
            (_, 2) => stage(p, &all[4..], 12),
            (_, 3) => stage(p, &[], 0),
            _ => panic!("unexpected trial {step}"),
        })
    })
    .unwrap()
}

#[test]
fn repeated_localization_binds_each_site_to_the_trial_that_reached_it() {
    for budget in [4, 12] {
        let result = walk("complete", budget);
        assert_eq!(
            result.proposal.status, "proposed",
            "{:?}",
            result.proposal.reason
        );
        assert_eq!(result.public_checks, "improved_twice");
        assert_eq!(result.trials, 4);
        assert_eq!(
            result.proposal.revisions[0].updated.as_ref(),
            Some(&target(3))
        );
        let graph = result.proposal.native_graph;
        let nodes = graph["nodes"].as_array().unwrap();
        let attrs = |kind, key: &str| {
            nodes
                .iter()
                .filter(|n| n["type"] == kind)
                .map(|n| n["attrs"][key].as_str().unwrap())
                .collect::<Vec<_>>()
        };
        assert_eq!(
            attrs("CodeRecordComparison", "rule"),
            ["extend_set", "replace_pair", "extend_list"]
        );
        assert_eq!(
            attrs("CodeRepairObservation", "failed"),
            ["5", "3", "1", "0", "0"]
        );
        assert_eq!(attrs("CodeRepairSite", "failing_checks"), ["5", "3", "1"]);
        assert_eq!(
            graph["edges"]
                .as_array()
                .unwrap()
                .iter()
                .filter(|e| e["type"] == "extends_repair")
                .count(),
            2
        );
    }
}

#[test]
fn never_release_a_prefix_or_trade_previously_fixed_checks_for_a_better_count() {
    for (cause, budget, trials) in [
        ("stalled", 5, 1),
        ("repeated", 5, 1),
        ("missing", 5, 1),
        ("original_pass_lost", 5, 1),
        ("earlier_fix_lost", 5, 2),
        ("wrong_stack", 5, 2),
        ("bad_line", 5, 2),
        ("unstable", 5, 4),
        ("short", 2, 1),
        ("short", 3, 2),
    ] {
        let result = walk(cause, budget);
        assert_eq!(result.proposal.status, "needs_clarification", "{cause}");
        assert!(result.proposal.patch.is_empty() && result.proposal.revisions.is_empty());
        assert_eq!(result.trials, trials, "{cause}");
    }
}

#[test]
fn reject_ambiguous_records_incomplete_evidence_and_nonliteral_terms() {
    let evaluate = |code: &str, source: &str, line, evidence| {
        let data = spec(code, source);
        repair(serde_json::from_value(data).unwrap(), |p| {
            assert!(p.revision.is_none());
            let mut r = stage(p, &["order", "latest"], line);
            match evidence {
                "not_reached" => r.traces[1].lines.pop().unwrap(),
                "no_raise" => {
                    for t in &mut r.traces {
                        t.frames.pop();
                    }
                    0
                }
                _ => 0,
            };
            Ok(r)
        })
        .unwrap()
    };
    for (line, before, after) in [
        (7, "'elm', 'fir', 'oak'", "'oak', 'elm', 'oak'"),
        (7, "'elm', 'fir', 'oak'", "'oak', 'elm', 'ash', 'beech'"),
        (7, "'fir'", "kind()"),
        (7, "'fir'", "f'{extra}'"),
        (7, "'count': 2", "'count': 9"),
        (7, "'colour': 'green'", "'hue': 'green'"),
        (7, "'count': 2", "'count': 2, **newer"),
        (7, "return {", "return {**older, "),
        (7, "return {", "return {'shelf': {}, "),
        (7, "'shelf': {", "'shelf': {'tags': [], "),
        (11, "'zone_name'", "'label_name'"),
        (11, "'west'", r"'we\x73t'"),
        (11, "'ready': False", "'ready': True"),
        (11, "'west'", "lookup()"),
        (12, "'a', 'b', 'd'", "'d', 'b', 'a'"),
        (12, "'active': True", "'active': False"),
    ] {
        refused(evaluate(CHECK, &FIXTURE.replace(before, after), line, ""));
    }
    refused(evaluate(
        CHECK,
        &format!("{FIXTURE}{}", FIXTURE.replace("packet", "alternate")),
        7,
        "",
    ));
    refused(evaluate(
        CHECK,
        &FIXTURE.replace("packet", "test_packet"),
        7,
        "",
    ));
    refused(evaluate(CHECK, FIXTURE, 7, "not_reached"));
    refused(evaluate(CHECK, FIXTURE, 7, "no_raise"));
    for (old, new) in [
        ("def catalogue(data)", "def catalogue(data, set)"),
        ("if not ok:", "if not ok or quiet:"),
        ("raise ValueError(why)", "return False"),
        ("ensure(set", "ensure = other\n    ensure(set"),
        ("shelf = data", "shelf = {}\n    shelf = data"),
        ("catalogue(data)", "catalogue(data, shelf)"),
        ("label = data", "shelf.update(data)\n    label = data"),
        ("'oak', 'elm'", "'oak', 'elm', 'elm'"),
    ] {
        refused(evaluate(&CHECK.replace(old, new), FIXTURE, 7, ""));
    }
}
