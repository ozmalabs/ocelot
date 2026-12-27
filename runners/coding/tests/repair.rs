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
        "traces":[{"check":"limit","path":"lib.py","lines":[line]},
                  {"check":"inside","path":"lib.py","lines":[line]}]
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

fn preview(issue: &str, text: &str) -> Outcome {
    ticket(issue, json!([{"path":"pkg/limits.py","text":text}]))
}

fn proposed(outcome: &Outcome) -> &str {
    let proposal = &outcome.proposal;
    assert_eq!(proposal.status, "proposed", "{:?}", proposal.reason);
    assert_eq!(outcome.public_checks, "unmeasured");
    assert_eq!(outcome.trials, 0);
    proposal.revisions[0].updated.as_ref().unwrap()
}

#[test]
fn a_ticket_can_name_an_effect_without_supplying_replacement_code() {
    for (text, issue, from, to) in [
        (
            CODE,
            "Make the upper boundary inclusive in accepts().",
            "<",
            "<=",
        ),
        (
            "def valid(year, start):\n    return year >= start\n",
            "In valid, make the start exclusive.",
            ">=",
            ">",
        ),
        (
            "def resolve(value):\n    if not value:\n        return 9\n    return value\n",
            "In resolve, treat only None as missing. Preserve zero.",
            "not value",
            "value is None",
        ),
        (
            "def largest(items):\n    return min(items)\n",
            "largest should return the maximum value.",
            "min(",
            "max(",
        ),
        (
            CODE,
            "In limits.py, please change ``age < upper`` to ``age <= upper``.",
            "<",
            "<=",
        ),
    ] {
        assert_eq!(proposed(&preview(issue, text)), text.replace(from, to));
    }
}

#[test]
fn proposed_line_needs_an_unambiguous_structural_anchor() {
    let text =
        "# label général\r\ndef final(cart, fee):\r\n    return cart.total - fee  # units\r\n";
    for issue in [
        "Suggested fix:\n```python\nreturn cart.total + fee\n```",
        "The line should read: `return cart.total + fee`",
        "A possible fix:\n{{{#!python\ndef final(cart, fee):\n    return cart.total + fee\n}}}",
    ] {
        assert_eq!(
            proposed(&preview(issue, text)),
            text.replace("total -", "total +")
        );
    }
    for bad in [
        "Example:\nreturn cart.total + fee",
        "Wrong solution:\nreturn cart.total + fee",
        "Suggested fix:\nreturn other.value + shipping",
        "Suggested fix:\nreturn cart.total + fee; do_other_work()",
        "Suggested fix:\nnew_name = cart.total\nreturn cart.total + fee",
        "Suggested fix:\nreturn cart.total + fee\nreturn cart.total * fee",
    ] {
        refused(&preview(bad, text));
    }
    refused(&preview(
        "Suggested fix:\nreturn cart.total + fee",
        &format!("{}{}", text, text.replace("final(", "initial(")),
    ));
}

#[test]
fn do_not_complete_a_fragment_of_a_diff_or_guess_the_scope() {
    for issue in [
        "Make the upper boundary inclusive.",
        "Don't make accepts() inclusive.",
        "Make accepts inclusive and exclusive.",
        "In missing.py, make accepts inclusive.",
        "In tests.py, replace `age < upper` with `age <= upper`.",
        "`age < upper` should be `age > upper`.\n`age < upper` should be `age <= upper`.",
        "-    return age < upper\n+    return age <= upper\n-    x = age",
        "-    return age < upper\n+   return age <= upper",
        "Replace `age < upper` with `age <= upper` and then edit the tests.",
        "Do not replace `age < upper` with `age <= upper`.",
    ] {
        refused(&preview(issue, CODE));
    }
    refused(&preview(
        "Make accepts inclusive",
        "def accepts(age, upper):\n    return 0 < age and age < upper\n",
    ));
    refused(&preview(
        "Please return the maximum in choose()",
        "max = local\ndef choose(seq):\n    return min(seq)\n",
    ));
}

#[test]
fn assertion_examples_are_data_and_the_last_one_can_veto_a_fit() {
    let text="def billed(boxes: int, price: int, damaged: int) -> int:\n    return boxes * price + damaged\n";
    let examples="Fix the adjustment\nassert billed(2,5,1) == 9\nassert billed(3,4,2) == 10\nassert billed(1,7,0) == 7\nassert billed(6,8,4) == 44\n";
    let check = "assert billed(0,8,2) == -2";
    let result = preview(&format!("{examples}{check}"), text);
    assert!(proposed(&result).contains(" - damaged"));
    assert_eq!(count(&result, "CodeExpressionCandidate"), 1);
    for check in [
        "assert billed(0,8,2) == -1",
        "assert billed(0,8,2) == read()",
        "assert billed(0,8,2) == -2; other()",
        "assert billed(3,4,2) == 10",
        "assert other(2,5,9) == 1",
    ] {
        refused(&preview(&format!("{examples}{check}"), text));
    }
}

const WRAPPER: &str = "from .emit import deliver as send\n\ndef display(item, *, compact=False):\n    return send(item)\n";
const CALLEE: &str =
    "def deliver(item, *, compact: bool = False):\n    return item if compact else str(item)\n";
const FORWARD: &str = "Forward the compact option from display to deliver.";

fn forwarding(wrapper: &str, callee: &str) -> Outcome {
    ticket(
        FORWARD,
        json!([{"path":"pkg/entry.py","text":wrapper},{"path":"pkg/emit.py","text":callee}]),
    )
}

#[test]
fn connect_a_dropped_option_to_a_unique_signature_in_a_second_module() {
    let outcome = forwarding(WRAPPER, CALLEE);
    assert_eq!(
        proposed(&outcome),
        WRAPPER.replace("send(item)", "send(item, compact=compact)")
    );
    let nodes = outcome.proposal.native_graph["nodes"].as_array().unwrap();
    let proof = &nodes
        .iter()
        .find(|n| n["type"] == "CodeCallBinding")
        .unwrap()["attrs"];
    assert_eq!(proof["caller"], "display");
    assert_eq!(proof["callee"], "deliver");
    assert_eq!(proof["path"], "pkg/emit.py");
    assert_eq!(proof["parameter"], "compact");
    let local = format!(
        "{CALLEE}\n{}",
        WRAPPER
            .replace("from .emit import deliver as send\n", "")
            .replace("send(", "deliver(")
    );
    assert!(proposed(&preview(FORWARD, &local)).contains("deliver(item, compact=compact)"));
    let method = "class Renderer:\n    def display(self, item, compact):\n        return self.deliver(item)\n    def deliver(self, item, *, compact):\n        return item if compact else str(item)\n";
    assert_eq!(
        proposed(&preview(FORWARD, method)),
        method.replace("self.deliver(item)", "self.deliver(item, compact=compact)")
    );
}

#[test]
fn do_not_guess_when_forwarding_is_redundant_shadowed_or_ambiguous() {
    for source in [
        WRAPPER.replace("send(item)", "send(item, compact=True)"),
        WRAPPER.replace("send(item)", "send(item, **options)"),
        WRAPPER.replace("send(item)", "send(item) or send(item)"),
        WRAPPER.replace("    return", "    send = replacement\n    return"),
        WRAPPER.replace("    return", "    compact = False\n    return"),
        WRAPPER.replace(".emit", ".other"),
        WRAPPER.replace("compact=False", "brief=False"),
        WRAPPER.replace("send(item)", "send(item, compact)"),
    ] {
        refused(&forwarding(&source, CALLEE));
    }
    for callee in [
        CALLEE.replace("compact", "concise"),
        CALLEE.repeat(2),
        CALLEE.replace("*, compact", "*, missing, second, compact"),
        CALLEE.replace("def ", "@decorate\ndef "),
        format!("{CALLEE}\ndeliver = override\n"),
    ] {
        refused(&forwarding(WRAPPER, &callee));
    }
    refused(&ticket(
        "Propagate compact",
        json!([{"path":"lib.py","text":CALLEE}]),
    ));
}

#[test]
fn requested_effect_must_match_an_independently_generated_safe_operation() {
    let mut input = request(CODE, 8);
    input.ticket = "Replace `age < upper` with `age > upper`.".into();
    let result = repair(input, |p| {
        let mut r = baseline(p, 2);
        if let Some(revision) = p.revision {
            assert!(revision.updated.as_ref().unwrap().contains("age > upper"));
            success(&mut r);
        }
        Ok(r)
    })
    .unwrap();
    assert_eq!(result.proposal.status, "proposed");
    assert_eq!(count(&result, "CodeRepairConstraint"), 1);
    assert_eq!(count(&result, "CodeRepairCandidate"), 1);
    let mut input = request(CODE, 8);
    input.ticket = "Replace `age < upper` with `external(age, upper)`.".into();
    let result = repair(input, |p| {
        assert!(p.revision.is_none());
        Ok(baseline(p, 2))
    })
    .unwrap();
    assert!(refused(&result).contains("supported"));
}

#[test]
fn previous_experiments_cannot_supply_a_repeated_observation() {
    let mut recorded = None;
    let _ = repair(request(CODE, 2), |p| {
        if p.phase == "parent" {
            recorded = Some(baseline(p, 2));
        }
        Ok(baseline(p, 2))
    })
    .unwrap();
    let second = repair(request(CODE, 2), |p| {
        assert_eq!(p.phase, "parent");
        Ok(recorded.take().unwrap())
    })
    .unwrap();
    assert!(refused(&second).contains("match"));
}

const RENDER_CALLER:&str="from .bridge import Output\n\nclass View:\n    def __init__(self, compact=True):\n        self.compact = compact\n\n    def show_item(self, value):\n        return Output(value)\n";
const DEST:&str="class Emitter:\n    def __init__(self, value, *, compact=False):\n        self.value = value\n        self.compact = compact\n";

fn option(caller: &str, bridge: &str, dest: &str) -> Outcome {
    ticket(
        "View.show_item should honor the compact attribute\nAn Output is created without using it.",
        json!([{"path":"views/view.py","text":caller},{"path":"views/bridge.py","text":bridge},{"path":"views/emit.py","text":dest}]),
    )
}

#[test]
fn follow_an_explicit_alias_to_a_constructor_without_evaluating_modules() {
    let bridge = "from .emit import Emitter as Output\n";
    let out = option(RENDER_CALLER, bridge, DEST);
    assert_eq!(
        proposed(&out),
        RENDER_CALLER.replace("Output(value)", "Output(value, compact=self.compact)")
    );
    let binding = out.proposal.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .find(|n| n["type"] == "CodeCallBinding")
        .unwrap();
    assert_eq!(binding["attrs"]["path"], "views/emit.py");
    assert_eq!(binding["attrs"]["argument"], "self.compact");
    for invalid in [
        "from .emit import *\n",
        "from .bridge import Output\n",
        "from .absent import Emitter as Output\n",
        "from .emit import Emitter as Output\nOutput = another\n",
    ] {
        refused(&option(RENDER_CALLER, invalid, DEST));
    }
    for invalid in [
        RENDER_CALLER.replace("= compact\n", "= False\n"),
        RENDER_CALLER.replace("= compact\n", "= compact\n        self.compact = False\n"),
        RENDER_CALLER.replace(
            "return Output(value)",
            "return Output(value, compact=False)",
        ),
    ] {
        refused(&option(&invalid, bridge, DEST));
    }
    refused(&option(
        RENDER_CALLER,
        bridge,
        &DEST.replace("compact=False", "abbreviate=False"),
    ));
}

#[test]
fn accept_an_explicit_statement_pair_beside_background_files_but_obey_scopes() {
    let source = "def push(record, channel):\n    with route(channel=channel):\n        record.send(kind='post')\n";
    let pair = "record.send(kind='post')\nshould be\nrecord.send(channel=channel, kind='post')";
    let input =
        json!([{"path":"pkg/service.py","text":source},{"path":"main.py","text":"# example\n"}]);
    let res = ticket(
        &format!("We used the main.py program to demonstrate this.\n{pair}"),
        input.clone(),
    );
    assert_eq!(
        proposed(&res),
        source.replace("send(kind=", "send(channel=channel, kind=")
    );
    refused(&ticket(&format!("In main.py\n{pair}"), input.clone()));
    refused(&ticket(
        &format!("In nonexistent.py\n{pair}"),
        input.clone(),
    ));
    refused(&ticket(
        &format!("{pair}\nold(one)\nshould be\nnew(one)"),
        input,
    ));
}

#[test]
fn only_reuse_a_live_keyword_from_the_surrounding_context_manager() {
    let code="def export(item, style):\n    with options(style=style):\n        item.write(lines=True)\n";
    for text in [
        code.to_owned(),
        code.replace("style=style", "style=other"),
        code.replace("item.write", "style = None\n        item.write"),
    ] {
        let mut r = request(&text, 8);
        r.ticket = "item.write(lines=True)\nshould be\nitem.write(style=style, lines=True)".into();
        let out = repair(r, |p| {
            let mut res = baseline(p, text.lines().count());
            if p.revision.is_some() {
                success(&mut res);
            }
            Ok(res)
        })
        .unwrap();
        if text == code {
            assert_eq!(out.proposal.status, "proposed");
        } else {
            refused(&out);
        }
    }
}

const MODEL:&str = "class Album:\n    def inspect(self, field):\n        sample = lookup(self, field.name)\n        return sample in field.missing_values\n\n    def blank(self, column):\n        return lookup(self, column.name) is None\n";

#[test]
fn reuse_a_comparison_with_the_same_value_construction_and_a_rebound_receiver() {
    for code in [
        MODEL.to_owned(),
        MODEL
            .replace("field", "option")
            .replace("column", "item")
            .replace("missing_values", "sentinels"),
    ] {
        let expected = if code.contains("item.") {
            "lookup(self, item.name) in item.sentinels"
        } else {
            "lookup(self, column.name) in column.missing_values"
        };
        let out = repair(request(&code, 24), |p| {
            let mut r = baseline(p, 7);
            r.passed.clear();
            r.traces.retain(|t| t.check == "limit");
            if let Some(rev) = p.revision {
                if rev.updated.as_ref().unwrap().contains(expected) {
                    success(&mut r);
                }
            }
            Ok(r)
        })
        .unwrap();
        assert_eq!(out.proposal.status, "proposed", "{:?}", out.proposal.reason);
        assert!(out.proposal.patch.contains(expected));
        assert_eq!(count(&out, "CodeRepairExample"), 1);
        assert!(out.proposal.native_graph["edges"]
            .as_array()
            .unwrap()
            .iter()
            .any(|edge| edge["type"] == "transfers"));
    }
}

#[test]
fn no_transfer_from_another_type_unrelated_expression_or_overwritten_local() {
    for code in [
        MODEL.replace("field.name", "field.label"),
        MODEL.replace("field.missing_values", "field.all_values"),
        MODEL.replace("sample = lookup", "sample = fetch"),
        MODEL.replace("    def blank", "class Playlist:\n    def blank"),
        MODEL.replace(
            "        return sample",
            "        sample = other()\n        return sample",
        ),
    ] {
        let result = repair(request(&code, 8), |p| Ok(baseline(p, code.lines().count()))).unwrap();
        refused(&result);
        assert_eq!(count(&result, "CodeRepairExample"), 0);
    }
}

#[test]
fn an_unrelated_green_control_cannot_justify_inverting_a_guard() {
    for protected in [true, false] {
        let out=repair(request("def render(options):\n    if options.use_titles:\n        return 1\n    return 0\n",8),|p|{
            let mut r=baseline(p,2);
            if protected {r.traces.retain(|t|t.check=="limit");}
            if let Some(file)=p.revision {
                if file.updated.as_ref().unwrap().contains("if not options.use_titles:"){
                    assert!(!protected);
                    success(&mut r);
                }
            }
            Ok(r)
        }).unwrap();
        if protected {
            refused(&out);
            assert!(out.proposal.native_graph["nodes"]
                .as_array()
                .unwrap()
                .iter()
                .any(|n| n["attrs"]["reason"] == "polarity_change_needs_passing_coverage"));
        } else {
            assert_eq!(out.proposal.status, "proposed");
        }
    }
}

#[test]
fn prefer_a_defined_empty_result_to_widening_an_exception_handler() {
    let code = "def earliest(sizes):\n    try:\n        return min(sizes)\n    except TypeError:\n        return None\n";
    let issue = "ValueError: min() arg is an empty sequence\nreturn min(sizes)\nEmpty inputs should return None.\nOne possible workaround\n- except TypeError:\n+ except (TypeError, ValueError):";
    assert_eq!(
        proposed(&preview(issue, code)),
        code.replace("min(sizes)", "min(sizes, default=None)")
    );
    refused(&preview(
        "- except TypeError:\n+ except (TypeError, ValueError):",
        code,
    ));
    refused(&preview(
        &issue.replace("should return", "should not return"),
        code,
    ));
    refused(&preview(&issue.replace("return None", "return 0"), code));
    refused(&preview(
        &issue.replace("return min(sizes)", "return min(costs)"),
        code,
    ));
    for bad in [
        code.replace("earliest(sizes)", "earliest(sizes, min)"),
        format!("from helpers import *\n{code}"),
        format!("from helpers import min\n{code}"),
        format!("{code}\n{}", code.replace("earliest", "similar")),
    ] {
        refused(&preview(issue, &bad));
    }
    let changed = code.replace("min(sizes)", "min(*sizes)");
    refused(&preview(
        &issue.replace("min(sizes)", "min(*sizes)"),
        &changed,
    ));
}

#[test]
fn require_evidence_of_the_joined_token_and_a_unique_conditional_literal() {
    let code = "def prefix(left):\n    return 'RIGHT' if left else ''\n";
    let issue = "Missing space between right and join. The output includes RIGHTJOIN";
    assert_eq!(
        proposed(&preview(issue, code)),
        code.replace("RIGHT", "RIGHT ")
    );
    for bad in [
        "Missing space between right and join",
        "No missing space between right and join. The output includes RIGHTJOIN",
        "Missing space between right and call. The output includes RIGHTJOIN",
        "Use RIGHTJOIN instead of right join",
    ] {
        refused(&preview(bad, code));
    }
    for bad in [
        code.replace("else ''", "else 'LEFT'"),
        code.replace("RIGHT", "RIGHT "),
        format!("{code}\n{}", code.replace("prefix", "suffix")),
    ] {
        refused(&preview(issue, &bad));
    }
}

#[test]
fn propagate_a_real_import_through_a_generator_record_only_if_it_is_consumed() {
    let code = "from ui import shapes as draw\n\ndef render(item):\n    kinds = [(draw.Box, 'draw.Box', [])]\n    for base, text, extra_imports in kinds:\n        if item == base:\n            return text, set(extra_imports)\n";
    let issue = "Missing import in generated code. NameError: name 'draw' is not defined";
    for stmt in [
        "from ui import shapes as draw",
        "import draw",
        "from ui import draw",
    ] {
        let changed = code.replace("from ui import shapes as draw", stmt);
        assert_eq!(
            proposed(&preview(issue, &changed)),
            changed.replace("[]", &format!("['{stmt}']"))
        );
    }
    for bad in [
        code.replace(
            "from ui import shapes as draw",
            "from .ui import shapes as draw",
        ),
        code.replace("from ui import shapes as draw", "import draw as render"),
        code.replace("from ui import shapes as draw", "from draw import Box"),
        code.replace("render(item)", "render(item, draw)"),
        code.replace("'draw.Box'", "'draw.Use'"),
        code.replace("extra_imports", "labels"),
        code.replace("set(extra_imports)", "set()"),
        code.replace("    for base", "    kinds = other\n    for base"),
        code.replace(
            "            return",
            "            extra_imports = []\n            return",
        ),
        format!("import draw\n{code}"),
    ] {
        refused(&preview(issue, &bad));
    }
    refused(&preview(
        &format!("{issue}\nNameError: name 'other' is not defined"),
        code,
    ));
    refused(&preview(&format!("Don't add imports. {issue}"), code));
    refused(&preview("NameError: name 'draw' is not defined", code));
}

#[test]
fn respect_builtin_arity_and_bindings_in_both_search_modes() {
    let issue = "Use str in display()";
    let code = "def display(piece):\n    return repr(piece)\n";
    let expected = code.replace("repr", "str");
    assert_eq!(proposed(&preview(issue, code)), expected);
    assert_eq!(proposed(&preview("Use repr in display()", &expected)), code);
    for item in [
        code.to_owned(),
        code.replace("repr(piece)", "repr(*piece)"),
        code.replace("repr(piece)", "repr(piece, True)"),
        code.replace("display(piece)", "display(piece, repr)"),
        format!("str = decorate\n{code}"),
        format!("from helpers import repr\n{code}"),
    ] {
        if item != code {
            refused(&preview(issue, &item));
        }
        let mut r = request(&item, 8);
        r.ticket = "Incorrect conversion of input to a display string".into();
        let out = repair(r, |p| {
            let mut observed = baseline(p, item.lines().count());
            if let Some(file) = p.revision {
                if file.updated.as_ref().unwrap().contains("return str(") {
                    assert_eq!(item, code);
                    success(&mut observed);
                }
            }
            Ok(observed)
        })
        .unwrap();
        if item == code {
            assert_eq!(out.proposal.status, "proposed");
            assert!(out.proposal.patch.contains("return str(piece)"));
        } else {
            refused(&out);
        }
    }
}

#[test]
fn qualify_a_nested_object_only_when_assembling_its_module_path() {
    let issue = "The path of a nested object loses the outer class";
    let code = "def path(t):\n    return (t.__module__, t.__name__)\n";
    for (ticket, text) in [
        (issue, code.to_owned()),
        (issue, code.replace("t.__module__", "host.__module__")),
        (issue, code.replace("t.__module__, ", "")),
        ("Show an object name", code.to_owned()),
    ] {
        let mut req = request(&text, 8);
        req.ticket = ticket.to_owned();
        let out = repair(req, |p| {
            let mut seen = baseline(p, 2);
            if let Some(file) = p.revision {
                if file.updated.as_ref().unwrap().contains(".__qualname__") {
                    assert_eq!((&*text, ticket), (code, issue));
                    success(&mut seen);
                }
            }
            Ok(seen)
        })
        .unwrap();
        if (text.as_str(), ticket) == (code, issue) {
            assert_eq!(out.proposal.status, "proposed");
            assert!(out
                .proposal
                .patch
                .contains("(t.__module__, t.__qualname__)"));
        } else {
            refused(&out);
        }
    }
}

#[test]
fn a_public_check_cannot_override_a_file_directive_or_named_direction() {
    for issue in [
        "Update missing.py",
        "In other.py, fix the condition",
        "In lib.py, make the boundary inclusive in accepts()",
    ] {
        let mut req = request(CODE, 24);
        req.ticket = issue.to_owned();
        req.sources
            .push(serde_json::from_value(json!({"path":"other.py","text":CODE})).unwrap());
        let out = repair(req, |p| {
            let mut seen = baseline(p, 2);
            if let Some(file) = p.revision {
                assert!(issue.starts_with("In lib.py"));
                assert_eq!(file.path, "lib.py");
                assert!(file.updated.as_ref().unwrap().contains("age <= upper"));
                // An inconsistent check would pass if the comparison were reversed.
                if file.updated.as_ref().unwrap().contains("age > upper") {
                    success(&mut seen);
                }
            }
            Ok(seen)
        })
        .unwrap();
        refused(&out);
        assert_eq!(out.trials, usize::from(issue.starts_with("In lib.py")));
    }
}

#[test]
fn refuse_none_tests_for_nonnullable_predicates() {
    for expr in [
        "isinstance(row, Order)",
        "hasattr(row, 'owner')",
        "bool(row)",
        "all(row)",
    ] {
        let code = format!("def approved(row):\n    if not {expr}:\n        raise TypeError(row)\n    return row\n");
        refused(&preview(
            &format!("Replace `not {expr}` with `{expr} is None`."),
            &code,
        ));
        let out = repair(request(&code, 24), |p| {
            if let Some(rev) = p.revision {
                assert!(!rev.updated.as_ref().unwrap().contains(" is None"));
            }
            Ok(baseline(p, 2))
        })
        .unwrap();
        refused(&out);
    }
}

#[test]
fn a_computed_value_must_keep_a_consumer_when_changing_operands() {
    for code in [
        "def dump(raw):\n    packed = encode(raw)\n    return [packed]\n",
        "def pack(text, enabled):\n    size = measure(text)\n    return emit(length=size)\n",
    ] {
        let out = repair(request(code, 24), |p| {
            let rev = p.revision;
            assert!(rev.is_none(), "discarded the only use of an assignment");
            Ok(baseline(p, 3))
        })
        .unwrap();
        refused(&out);
    }
}

#[test]
fn require_a_relevant_control_before_altering_the_interpretation_of_a_call() {
    let code = "def check(record):\n    if not record.exists():\n        raise ValueError(record)\n    return record\n";
    let out = repair(request(code, 8), |p| {
        let mut r = baseline(p, 2);
        r.traces.retain(|t| t.check == "limit");
        if let Some(rev) = p.revision {
            assert!(!rev.updated.as_ref().unwrap().contains("exists() is None"));
        }
        Ok(r)
    })
    .unwrap();
    assert!(refused(&out).contains("passing check that exercises lib.py:2"));
    assert!(out.proposal.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .any(|n| n["attrs"]["reason"] == "call_result_needs_passing_coverage"));
}

#[test]
fn qualify_repeated_statements_with_the_named_owner_and_refuse_a_second_application() {
    let code = "class Log:\n    def select(self, keys):\n        if keys and self.id in keys:\n            return 1\n";
    let twin = format!("{code}\n{}", code.replace("Log", "Table"));
    let before = "if keys and self.id in keys:";
    let after = "if keys is not None and self.id in keys:";
    let lines = format!("{before}\nwhich should be\n{after}");
    let issue = format!("Log.select() now needs to accept an empty list.\n{lines}");
    let fixed = twin.replacen(before, after, 1);
    assert_eq!(proposed(&preview(&issue, &twin)), fixed);
    refused(&preview(&issue, &fixed));
    refused(&preview(&issue.replace("Log.", ""), &twin));
    refused(&preview(
        &issue.replace("which should be", "which should not be"),
        &twin,
    ));
    let mut r = request(&twin, 2);
    r.ticket = issue;
    let result = repair(r, |p| {
        let mut seen = baseline(p, 3);
        seen.traces.retain(|t| t.check == "limit");
        if let Some(rev) = p.revision {
            assert_eq!(rev.updated.as_ref().unwrap(), &fixed);
            success(&mut seen);
        }
        Ok(seen)
    })
    .unwrap();
    assert_eq!(result.proposal.status, "proposed");
}

#[test]
fn a_boolean_return_expression_is_not_a_compound_condition() {
    let code = "def fallback(opts, values):\n    return opts and values\n";
    let out = repair(request(code, 8), |p| {
        if let Some(file) = p.revision {
            assert!(!file.updated.as_ref().unwrap().contains("is not None"));
        }
        Ok(baseline(p, 2))
    })
    .unwrap();
    refused(&out);
}

const FIELD_CALL: &str = "class Queue:\n    def receive(self, item):\n        return self.group.channel._stale_parser.parse(item)\n";
const FIELD_ISSUE: &str =
    "Queue.receive() should use the current parser instead of the stale parser.";
const FIELD_EXAMPLE: &str =
    "def render(record):\n    return record.stream.group.channel._current_parser.friendly\n";

#[test]
fn verify_a_named_field_substitution_from_a_live_sibling_and_preserve_the_example() {
    let inputs = |text: &str, example: &str, path: &str| {
        json!([
            {"path":"pkg/incoming.py","text":text},
            {"path":path,"text":example}
        ])
    };
    let input = inputs(FIELD_CALL, FIELD_EXAMPLE, "pkg/output.py");
    let out = ticket(FIELD_ISSUE, input.clone());
    assert_eq!(
        proposed(&out),
        FIELD_CALL.replace("_stale_parser", "_current_parser")
    );
    let proof = out.proposal.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .find(|n| n["type"] == "CodeMemberBinding")
        .unwrap();
    assert_eq!(proof["attrs"]["path"], "pkg/output.py");
    assert_eq!(proof["attrs"]["line"], "2");
    assert_eq!(proof["attrs"]["receiver"], "self.group.channel");
    for issue in [
        FIELD_ISSUE.replace("should use", "should not use"),
        FIELD_ISSUE.replace("Queue.", "Other."),
        format!("{FIELD_ISSUE}\nUse an old entry instead of a valid entry."),
    ] {
        refused(&ticket(&issue, input.clone()));
    }
    for bad in [
        inputs(FIELD_CALL, FIELD_EXAMPLE, "other/output.py"),
        inputs(FIELD_CALL, FIELD_EXAMPLE, "pkg/test_output.py"),
        inputs(
            FIELD_CALL,
            &FIELD_EXAMPLE.replace("group.", "feed."),
            "pkg/output.py",
        ),
        inputs(
            FIELD_CALL,
            &format!("# {}", FIELD_EXAMPLE.replace('\n', " ")),
            "pkg/output.py",
        ),
        inputs(
            &FIELD_CALL.replace(
                "return",
                "parser = self.group.channel._stale_parser\n        return",
            ),
            FIELD_EXAMPLE,
            "pkg/output.py",
        ),
    ] {
        refused(&ticket(FIELD_ISSUE, bad));
    }
}

#[test]
fn member_changes_with_checks_still_require_failing_coverage() {
    for line in [2, 3] {
        let mut req = request(FIELD_CALL, 4);
        req.ticket = FIELD_ISSUE.into();
        req.sources[0].path = "pkg/lib.py".into();
        req.sources.push(
            serde_json::from_value(json!({"path":"pkg/helper.py","text":FIELD_EXAMPLE})).unwrap(),
        );
        let out = repair(req, |p| {
            let mut obs = baseline(p, line);
            for t in &mut obs.traces {
                t.path = "pkg/lib.py".into();
            }
            if let Some(rev) = p.revision {
                assert_eq!(line, 3);
                assert!(rev.updated.as_ref().unwrap().contains("_current_parser"));
                success(&mut obs);
            }
            Ok(obs)
        })
        .unwrap();
        if line == 3 {
            assert_eq!(out.proposal.status, "proposed");
            assert_eq!(out.trials, 2);
            assert_eq!(count(&out, "CodeMemberBinding"), 1);
        } else {
            refused(&out);
        }
    }
}

#[test]
fn multiline_forwarding_changes_only_a_complete_final_argument() {
    let code = WRAPPER
        .replace("send(item)", "send(\n        item,\n    )")
        .replace('\n', "\r\n");
    let fixed = code.replace("item,\r\n", "item, compact=compact,\r\n");
    let out = forwarding(&code, CALLEE);
    assert_eq!(proposed(&out), fixed);
    let call = out.proposal.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .find(|n| n["type"] == "CodeRepairCandidate")
        .unwrap();
    assert_eq!(call["attrs"]["line"], "5");
    for bad in [
        code.replace("item,\r\n", "item,  # note\r\n"),
        code.replace("item,\r\n", "*item,\r\n"),
        code.replace("item,\r\n", "produce(\r\n            item),\r\n"),
        fixed,
    ] {
        refused(&forwarding(&bad, CALLEE));
    }
}

#[test]
fn use_the_exact_recursive_slot_and_require_coverage_at_both_ends() {
    let code="class Walker:\n    def descend(self, node, depth, compact=False):\n        if node.child:\n            return self.descend(\n                node.child, depth + 1)\n        return format_leaf(node, compact)\n";
    let issue = "Forward the compact option from descend to descend.";
    let positional = code.replace("depth + 1)", "depth + 1, compact)");
    assert_eq!(proposed(&preview(issue, code)), positional);
    let named = code.replace("depth, compact", "depth, *, compact");
    assert_eq!(
        proposed(&preview(issue, &named)),
        named.replace("depth + 1)", "depth + 1, compact=compact)")
    );
    refused(&preview(
        issue,
        &code.replace("if node.child:", "compact = True\n        if node.child:"),
    ));
    for lines in [vec![4, 5], vec![4], vec![5]] {
        let out = repair(request(code, 12), |p| {
            let mut seen = baseline(p, 4);
            for t in &mut seen.traces {
                t.lines = lines.clone();
            }
            if let Some(file) = p.revision {
                if file.updated.as_ref() == Some(&positional) {
                    assert_eq!(lines, [4, 5]);
                    success(&mut seen);
                }
            }
            Ok(seen)
        })
        .unwrap();
        if lines.len() == 2 {
            assert_eq!(out.proposal.status, "proposed");
            assert_eq!(count(&out, "CodeCallBinding"), 1);
        } else {
            refused(&out);
        }
    }
}

#[test]
fn resolve_an_inherited_signature_only_along_unique_local_paths() {
    let shared="class Base:\n    def save(self, item, *, compact=False):\n        return emit(item, compact)\n";
    let wrapper="class Printer(Base):\n    def display(self, item, compact=False):\n        return self.save(item)\n";
    let issue = "Forward compact from display to save";
    assert_eq!(
        proposed(&preview(issue, &format!("{shared}{wrapper}"))),
        format!("{shared}{wrapper}").replace("self.save(item)", "self.save(item, compact=compact)")
    );
    for code in [
        wrapper.to_string(),
        format!(
            "{shared}{}{}",
            shared.replace("Base", "Other"),
            wrapper.replace("(Base)", "(Base, Other)")
        ),
        format!("{shared}{}", wrapper.replace("(Base)", "(Base, External)")),
        format!("{shared}{}", wrapper.replace("(Base)", "(factory(Base))")),
        format!("{shared}Base = foreign\n{wrapper}"),
        format!(
            "{shared}{}",
            wrapper.replace("    def display", "    save = custom\n    def display")
        ),
    ] {
        refused(&preview(issue, &code));
    }
}

const JOINER:&str="class Batch:\n    mergeable = True\n    def combine(self, peer):\n        if not isinstance(peer, Batch):\n            raise TypeError(peer)\n        return Batch(self.total + peer.total)\n    def __add__(self, other):\n        return self.combine(other)\n";
const PARTNER:&str="from lib import Batch\nclass Enabled:\n    mergeable = True\nclass Join:\n    def __add__(self, right):\n        if getattr(self, 'mergeable', False) and getattr(right, 'mergeable', False):\n            return Batch(self) + Batch(right)\nclass Bag(Enabled, Join):\n    pass\n";

fn combine(issue: &str, local: &str, peer: &str, frame: usize) -> Outcome {
    let mut input = request(local, 8);
    input.ticket = issue.to_owned();
    input
        .sources
        .push(serde_json::from_value(json!({"path":"units.py","text":peer})).unwrap());
    repair(input, |p| {
        let mut r = baseline(p, 4);
        r.traces.retain(|t| t.check == "limit");
        if p.phase == "parent" {
            r.traces[0].frames = vec![frame];
            r.traces[0].lines.push(5);
            r.diagnostics.insert(
                "limit".into(),
                "TypeError: <units.Bag object at 0xaa>".into(),
            );
        }
        if let Some(file) = p.revision {
            if file
                .updated
                .as_ref()
                .unwrap()
                .contains("getattr(peer, 'mergeable', False) is True")
            {
                success(&mut r);
            }
        }
        Ok(r)
    })
    .unwrap()
}

#[test]
fn require_a_matching_operation_and_guarded_capability_on_both_classes() {
    let issue = "Batch + Bag should work in either order";
    let out = combine(issue, JOINER, PARTNER, 5);
    assert_eq!(out.proposal.status, "proposed", "{:?}", out.proposal.reason);
    assert_eq!(count(&out, "CodeOperatorProtocol"), 1);
    assert!(out
        .proposal
        .patch
        .contains("not (isinstance(peer, Batch) or getattr(peer, 'mergeable', False) is True)"));
    for other in [
        PARTNER.replace("from lib", "from unrelated"),
        format!("{PARTNER}\nBatch = alternative\n"),
        PARTNER.replace("mergeable = True", "mergeable = 1"),
        PARTNER.replace("and getattr", "or getattr"),
        PARTNER.replace("getattr(right", "getattr(other"),
        PARTNER.replace(" + Batch", " * Batch"),
        PARTNER.replace("Enabled, Join", "Enabled, Join, Unknown"),
        PARTNER.replace("    pass", "    mergeable = False"),
        PARTNER.replace("Batch(right)", "Batch(self)"),
    ] {
        refused(&combine(issue, JOINER, &other, 5));
    }
    refused(&combine("Batch + Bag reports an error", JOINER, PARTNER, 5));
    refused(&combine(
        issue,
        &JOINER.replace("mergeable = True", "mergeable = False"),
        PARTNER,
        5,
    ));
    refused(&combine(issue, JOINER, PARTNER, 4));
}

#[test]
fn do_not_reverse_state_updates_on_one_failing_path_without_a_control_or_direction() {
    let code = "def adjust(total, cost):\n    total += cost\n    return total\n";
    for (direct, covered) in [(false, false), (true, false), (false, true)] {
        let mut r = request(code, 12);
        r.ticket = if direct {
            "Replace `total += cost` with `total -= cost`."
        } else {
            "The balance is incorrect."
        }
        .into();
        let out = repair(r, |p| {
            let mut obs = baseline(p, 2);
            if !covered {
                obs.traces.retain(|t| t.check == "limit");
            }
            if let Some(file) = p.revision {
                if file.updated.as_ref().unwrap().contains("total -= cost") {
                    assert!(direct || covered);
                    success(&mut obs);
                }
            }
            Ok(obs)
        })
        .unwrap();
        if direct || covered {
            assert_eq!(out.proposal.status, "proposed", "{:?}", out.proposal.reason);
        } else {
            assert!(refused(&out).contains("passing check"));
        }
    }
}

#[test]
fn check_membership_against_the_input_only_if_a_filtered_list_tracks_remaining_values() {
    let code="def submit(keys, optional, incoming):\n    waiting = [k for k in keys if k not in optional]\n    for name in incoming:\n        if name not in waiting:\n            raise ValueError('unknown')\n        if name in waiting:\n            waiting.remove(name)\n    return waiting\n";
    for text in [
        code.to_string(),
        code.replace("k for", "k.lower() for"),
        code.replace("waiting.remove(name)", "waiting.remove(other)"),
        code.replace("waiting.remove(name)", "print(name)"),
        code.replace("not in optional", "not in blocked"),
        code.replace("    for name", "    keys = other\n    for name"),
        code.replace("raise ValueError('unknown')", "continue"),
    ] {
        let line = text
            .lines()
            .position(|l| l.contains("if name not"))
            .unwrap()
            + 1;
        let mut r = request(&text, 8);
        r.ticket = "An optional field is incorrectly rejected".into();
        let out = repair(r, |p| {
            let mut obs = baseline(p, line);
            obs.traces.retain(|t| t.check == "limit");
            if let Some(file) = p.revision {
                if file.updated.as_ref().unwrap().contains("name not in keys") {
                    assert_eq!(text, code);
                    success(&mut obs);
                }
            }
            Ok(obs)
        })
        .unwrap();
        if text == code {
            assert_eq!(out.proposal.status, "proposed");
            assert_eq!(count(&out, "CodeCollectionBinding"), 1);
            assert!(out.proposal.revisions[0]
                .updated
                .as_ref()
                .unwrap()
                .contains("if name in waiting:"));
        } else {
            refused(&out);
            assert_eq!(count(&out, "CodeCollectionBinding"), 0);
        }
    }
}

#[test]
fn keep_partial_application_metadata_only_with_existing_functors_and_a_live_function() {
    let code = "from functools import partial, wraps\n\ndef later(fn, arg):\n    return partial(fn, arg)\n";
    let issue = "Preserve the function name of the partial";
    let fixed = code.replace(
        "return partial(fn, arg)",
        "return wraps(fn)(partial(fn, arg))",
    );
    assert_eq!(proposed(&preview(issue, code)), fixed);
    refused(&preview(
        "Do not preserve function metadata on the partial",
        code,
    ));
    for bad in [
        fixed,
        code.replace("functools", "other"),
        code.replace("partial, wraps", "partial"),
        code.replace("partial, wraps", "partial, arbitrary as wraps"),
        code.replace("later(fn, arg)", "later(fn, arg, wraps)"),
        code.replace("    return", "    fn = override\n    return"),
        code.replace("partial(fn", "partial(other"),
        code.replace(
            "return partial(fn, arg)",
            "p = partial(fn, arg)\n    update_wrapper(p, fn)\n    return p",
        ),
    ] {
        refused(&preview(issue, &bad));
    }
}

#[test]
fn a_named_function_also_binds_later_details_and_assisted_trials() {
    let text = "class Public:\n    def ready(self, x, y):\n        return x < y\nclass Audit:\n    def ready(self, x, y):\n        return x < y\n";
    let ticket = "Off by one.\nIn Audit.ready(), make the boundary inclusive.";
    let expected = format!("{}return x <= y\n", text.rsplit_once("return").unwrap().0);
    assert_eq!(proposed(&preview(ticket, text)), expected);
    for (mention, line, ok) in [
        (ticket, 6, true),
        (ticket, 3, false),
        (
            "In Public.ready().\nIn Audit.ready(), make the boundary inclusive.",
            6,
            false,
        ),
        ("Fix Unknown.ready()", 6, false),
        ("The issue is reproducible.\nIn Public.ready().", 6, false),
    ] {
        let mut req = request(text, 10);
        req.ticket = mention.into();
        let answer = repair(req, |p| {
            let mut r = baseline(p, line);
            if let Some(revision) = p.revision {
                assert!(ok);
                assert_eq!(revision.updated.as_deref(), Some(expected.as_str()));
                success(&mut r);
            }
            Ok(r)
        })
        .unwrap();
        if ok {
            assert_eq!(answer.public_checks, "improved_twice");
            assert_eq!(
                answer.proposal.revisions[0].updated.as_ref().unwrap(),
                &expected
            );
            assert_eq!(answer.trials, 2);
        } else {
            refused(&answer);
            assert_eq!(answer.trials, 0);
        }
    }
}

#[test]
fn a_single_numeric_counterexample_filters_the_observed_candidates() {
    let text = "def adjust(left, right):\n    return left + right\n";
    for (example, expected) in [
        ("assert adjust(3, 2) == 1", Some("-")),
        ("assert adjust(3, 2) == 6", Some("*")),
        ("assert adjust(3, 2) == 100", None),
        ("assert adjust(3, 2, 1) == 1", None),
        ("assert absent(3, 2) == 1", None),
        ("assert adjust(3, 2) == 1\nassert adjust(3, 2) == 6", None),
        (
            "assert adjust(3, 2) == 1\nassert adjust(0, 2) == run()",
            None,
        ),
    ] {
        let mut req = request(text, 8);
        req.ticket = format!("The adjustment is wrong.\n{example}");
        let output = repair(req, |p| {
            let mut r = baseline(p, 2);
            if let Some(rev) = p.revision {
                assert_eq!(rev.updated, Some(text.replace('+', expected.unwrap())));
                success(&mut r);
            }
            Ok(r)
        })
        .unwrap();
        if let Some(op) = expected {
            assert_eq!(output.public_checks, "improved_twice");
            assert_eq!(
                output.proposal.revisions[0].updated,
                Some(text.replace('+', op))
            );
            assert_eq!(count(&output, "CodeRepairExamples"), 1);
            assert_eq!(output.trials, 2);
        } else {
            refused(&output);
            assert_eq!(output.trials, 0);
        }
    }
    refused(&preview(
        "Replace `left + right` with `left * right`.\nassert adjust(3, 2) == 1",
        text,
    ));
}

#[test]
fn screening_retains_new_counterexamples_and_still_requires_two_full_runs() {
    let mut req = request(CODE, 16);
    req.checks.as_mut().unwrap().screen = vec!["limit".into()];
    let mut measured = vec![];
    let answer = repair(req, |probe| {
        let mut r = baseline(probe, 2);
        r.passed.push("extra".into());
        measured.push((
            probe.phase.to_owned(),
            probe.only.unwrap_or_default().to_vec(),
        ));
        if let Some(file) = probe.revision {
            let text = file.updated.as_ref().unwrap();
            success(&mut r);
            if let Some(only) = probe.only {
                r.passed.retain(|id| only.contains(id));
            }
            // The first plausible fix breaks a passing control. Subsequent
            // trials must carry that example as well as the original failure.
            if text.contains("<=") && probe.only.is_none() {
                r.passed.retain(|id| id != "outside");
                r.failed.push("outside".into());
            }
        }
        Ok(r)
    })
    .unwrap();
    assert_eq!(answer.trials, measured.len() - 1);
    assert!(measured
        .iter()
        .any(|(p, ids)| p == "screen" && ids == &["limit"]));
    assert!(measured
        .iter()
        .any(|(p, ids)| p == "screen" && ids == &["limit", "outside"]));
    assert_eq!(measured.last().unwrap().0, "confirmation");
    assert_eq!(answer.public_checks, "improved_twice");
    assert_eq!(count(&answer, "CodeScreenObservation"), 2);
    assert_eq!(count(&answer, "CodeRepairObservation"), 4);
    assert_eq!(count(&answer, "CodeRepairScreen"), 1);
    assert_eq!(
        answer.proposal.native_graph["edges"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|x| x["type"] == "promotes")
            .count(),
        1
    );
}

#[test]
fn a_screen_cannot_manufacture_progress_or_exceed_the_trial_budget() {
    for mode in [
        "unknown",
        "duplicate",
        "wrong_subset",
        "empty",
        "foreign",
        "invalid",
        "unstable",
        "partial_full",
        "missing_final",
    ] {
        let mut req = request(CODE, 8);
        req.checks.as_mut().unwrap().screen = match mode {
            "unknown" => vec!["never_authorized".into()],
            "duplicate" => vec!["limit".into(), "limit".into()],
            _ => vec!["limit".into()],
        };
        let mut calls = 0;
        let answer = repair(req, |probe| {
            calls += 1;
            let mut r = baseline(probe, 2);
            if probe.revision.is_none() {
                return Ok(r);
            }
            if probe.phase == "screen" {
                r.passed = vec!["limit".into()];
                r.failed.clear();
                match mode {
                    "wrong_subset" => r.passed = vec!["outside".into()],
                    "empty" => r.passed.clear(),
                    "foreign" => r.passed.push("surprise".into()),
                    "invalid" => {
                        r.invalid = Some("no response".into());
                        r.passed.clear();
                    }
                    _ => {}
                }
            } else if mode == "partial_full"
                || mode == "missing_final" && probe.phase == "confirmation"
            {
                r.passed = vec!["limit".into()];
                r.failed.clear();
            } else if mode != "unstable" && mode != "invalid" {
                success(&mut r);
            }
            Ok(r)
        })
        .unwrap();
        refused(&answer);
        assert_eq!(answer.trials, calls - 1, "{mode}");
        assert!(answer.trials <= 8);
        if matches!(mode, "unknown" | "duplicate") {
            assert_eq!(calls, 1);
        }
        if mode == "unstable" {
            assert!(refused(&answer).contains("instability"));
        }
    }
}

#[test]
fn a_small_budget_is_still_enough_for_two_complete_successes() {
    for budget in 2..9 {
        let mut req = request(CODE, budget);
        req.checks.as_mut().unwrap().screen = vec!["inside".into()];
        let mut full = 0;
        let answer = repair(req, |p| {
            let mut r = baseline(p, 2);
            if let Some(methods) = p.only {
                assert_eq!(methods, ["inside", "limit"]);
                success(&mut r);
                r.passed.retain(|id| methods.contains(id));
            } else if p.revision.is_some() {
                full += 1;
                success(&mut r);
            }
            Ok(r)
        })
        .unwrap();
        assert_eq!(full, 2);
        assert_eq!(answer.public_checks, "improved_twice");
        assert_eq!(answer.trials, budget.min(3));
    }
}

fn contrast_request() -> Repair {
    let mut req = request(CODE, 24);
    req.ticket = "The wrong order was returned".into();
    req.checks.as_mut().unwrap().examples = Some(
        serde_json::from_value(json!({
            "function":"lib.accepts", "known":[[3,3],[4,3]],
            "known_sha256":"a".repeat(64), "questions":[[3,3],[8,1],[2,3]],
        }))
        .unwrap(),
    );
    req
}

fn contrast_result(p: &Probe<'_>, mode: &str) -> Reading {
    let mut r = baseline(p, 2);
    r.failed = vec!["example_0".into()];
    r.passed = vec!["example_1".into()];
    if p.phase == "parent" {
        r.traces[0].check = r.failed[0].clone();
        r.traces[1].check = r.passed[0].clone();
        if mode == "missing_label" {
            r.passed.clear();
        }
        return r;
    }
    let file = p.revision.unwrap().updated.as_ref().unwrap();
    let le = file.contains("<=");
    if let Some(questions) = p.questions {
        assert!(matches!(p.phase, "contrast" | "repeat_contrast"));
        assert!(p.only.is_none());
        r.passed.clear();
        r.failed.clear();
        let mut results: Vec<_> = questions
            .iter()
            .map(|input| {
                assert_ne!(*input, json!([3, 3]).as_array().unwrap().clone());
                let below = input[0] == 2;
                if mode == "exception" && below && le {
                    return json!({"status":"unavailable","args":input});
                }
                let mut value = json!(below && le && mode != "no_difference");
                if mode == "unstable" && p.phase == "repeat_contrast" {
                    value = json!(0);
                }
                if mode == "bad_number" {
                    value = json!(0.5);
                }
                if mode == "changed_type" && below {
                    value = if le { json!(0) } else { json!(false) };
                }
                json!({"status":"returned","args":input,"value":value})
            })
            .collect();
        match mode {
            "wrong_args" => results[0]["args"] = json!([7, 7]),
            "order" => results.reverse(),
            "truncated" => results.clear(),
            "test_credit" => r.passed.push("example_0".into()),
            "stale" => r.token = "stale".into(),
            "invalid" => r.invalid = Some("timeout".into()),
            _ => {}
        }
        if mode != "no_predictions" {
            r.predictions = Some(serde_json::from_value(json!(results)).unwrap());
        }
    } else if p.phase == "reproduction" && mode == "reproduction_failed" {
        // Preserve the original failure.
    } else if le || file.contains("==") {
        success(&mut r);
        if mode == "early" {
            r.predictions = Some(vec![]);
        }
    }
    r
}

#[test]
fn a_repeated_question_identifies_a_difference_without_releasing_a_patch() {
    for mode in ["ok", "changed_type"] {
        let outcome = repair(contrast_request(), |p| Ok(contrast_result(p, mode))).unwrap();
        refused(&outcome);
        let q = outcome.question.as_ref().expect("missing question");
        assert_eq!(q.function, "lib.accepts");
        assert_eq!(json!(q.args), json!([2, 3]));
        assert_eq!(count(&outcome, "CodeBehaviorPrediction"), 4);
        assert_eq!(count(&outcome, "CodeRepairReproduction"), 2);
        assert_eq!(count(&outcome, "CodeBehaviorQuestion"), 1);
        assert_eq!(outcome.trials, 9);
    }
}

#[test]
fn refuse_incomplete_unstable_or_incomparable_predictions() {
    for mode in [
        "reproduction_failed",
        "exception",
        "missing_label",
        "wrong_args",
        "order",
        "truncated",
        "test_credit",
        "stale",
        "invalid",
        "no_predictions",
        "early",
        "bad_number",
        "unstable",
        "no_difference",
    ] {
        let mut calls = 0;
        let outcome = repair(contrast_request(), |p| {
            calls += 1;
            Ok(contrast_result(p, mode))
        })
        .unwrap();
        refused(&outcome);
        assert!(outcome.question.is_none(), "{mode}");
        assert_eq!(count(&outcome, "CodeBehaviorQuestion"), 0, "{mode}");
        assert_eq!(outcome.trials, calls - 1);
    }
}

#[test]
fn examples_require_a_unique_module_and_distinct_small_json_arguments() {
    for field in [
        json!({"function":"lib.other.execute"}),
        json!({"known":[[7],[7]]}),
        json!({"known":[[1.25]]}),
        json!({"known":[["x".repeat(4097)]]}),
        json!({"questions":vec![vec![1];33]}),
    ] {
        let mut req = contrast_request();
        let mut meta =
            json!({"function":"lib.accepts","known":[[1],[2]],"known_sha256":"d".repeat(64)});
        meta.as_object_mut()
            .unwrap()
            .extend(field.as_object().unwrap().clone());
        req.checks.as_mut().unwrap().examples = Some(serde_json::from_value(meta).unwrap());
        assert!(repair(req, |_| panic!("invalid inputs reached execution")).is_err());
    }
}

#[test]
fn named_range_endpoints_obey_the_stride_and_do_not_shift_again() {
    for (source, expected) in [
        ("range(last)", "range(last + 1)"),
        ("range(first, last)", "range(first, last + 1)"),
        ("range(first, last, 1)", "range(first, last + 1, 1)"),
        ("range(first, last, -1)", "range(first, last - 1, -1)"),
    ] {
        let module = |expr: &str| format!("def ticks(first, last):\n    return list({expr})\n");
        let add = "In ticks(), make the range stop inclusive.";
        let remove = "In ticks(), make the range stop exclusive.";
        assert_eq!(proposed(&preview(add, &module(source))), module(expected));
        assert_eq!(
            proposed(&preview(remove, &module(expected))),
            module(source)
        );
        refused(&preview(add, &module(expected)));
        refused(&preview(remove, &module(source)));
    }
    for source in [
        "def ticks(last, range):\n    return range(last)\n",
        "def ticks(last, step):\n    return range(0, last, step)\n",
        "def ticks(last):\n    return range(0, last, 2)\n",
        "def ticks(last):\n    return range(last), range(8)\n",
        "def ticks(last):\n    return range(*last)\n",
        "def ticks(last):\n    return range(last.end())\n",
        "def ticks(last):\n    return range(last + 1)\n",
    ] {
        refused(&preview(
            "In ticks(), make the range endpoint inclusive.",
            source,
        ));
    }
}

#[test]
fn sequence_evidence_is_local_to_the_observed_role_and_its_own_exception() {
    for (text,line,forbidden) in [
        ("def gather(out, values):\n    for x in values:\n        out.append(x)\n    return out\n",3,"list_accumulation"),
        ("def gather(values):\n    out = []\n    for x, out in values:\n        out.append(x)\n    return out\n",4,"list_accumulation"),
        ("def gather(values):\n    for i in range(len(values)):\n        if i:\n            yield values[i-1], values[i]\n",2,"window_start"),
        ("def gather(values):\n    return next(values)\n",2,"iterator_input"),
        ("def gather(values):\n    return gather(values) + [values[0]]\n",2,"recursive_remainder"),
    ] {
        let mut req=request(text,8);
        req.ticket="Collect the nested sequence into a flat output.".into();
        let outcome=repair(req,|p| {
            let mut r=baseline(p,line);
            r.failed.push("separate".into());
            if p.revision.is_none() {
                r.diagnostics.insert("limit".into(),"AssertionError: wrong".into());
                r.diagnostics.insert("separate".into(),"TypeError: not an iterator".into());
                r.traces[0].frames=vec![line];
            }
            Ok(r)
        }).unwrap();
        refused(&outcome);
        assert!(!outcome.proposal.native_graph["nodes"].as_array().unwrap().iter()
            .any(|n|n["attrs"]["operation"]==forbidden),"{text}");
    }
}

#[test]
fn weak_public_checks_do_not_license_substituting_the_error_result() {
    for (code, line, forbidden) in [
        (
            "def choose(feed, missing: object = None):\n    try:\n        return feed[0]\n    except LookupError:\n        return missing\n",
            3, "missing[0]",
        ),
        (
            "def unpack(feed, missing=None):\n    if hasattr(feed, 'load'):\n        return feed.load()\n    return missing\n",
            2, "hasattr(missing",
        ),
        (
            "def unpack(feed, spare):\n    if isinstance(feed, list):\n        return feed[0]\n    return spare\n",
            2, "isinstance(spare",
        ),
        (
            "def decode(data, on_empty=False):\n    return data[1] or on_empty\n",
            2, "on_empty[",
        ),
    ] {
        let mut job = request(code, 64);
        job.ticket = "Handle alternative input types.".to_string();
        let result = repair(job, |probe| {
            if let Some(file) = &probe.revision {
                assert!(!file.updated.as_ref().unwrap().contains(forbidden));
            }
            Ok(baseline(probe, line))
        }).unwrap();
        refused(&result);
    }
}

#[test]
fn fallback_default_has_a_declaration_and_a_covered_read() {
    let code = "def other(items):\n    for next in items:\n        next()\n\ndef lookup(values, empty: object=False):\n    return next(iter(values), empty)\n";
    let issue = "In lookup(), make the default return value be None.";
    let expected = code.replace("object=False", "object=None");
    let outcome = preview(issue, code);
    assert_eq!(proposed(&outcome), expected);
    assert_eq!(count(&outcome, "CodeDefaultBinding"), 1);
    refused(&preview(issue, &expected));
    for (line, ok) in [(6, true), (3, false)] {
        let mut job = request(code, 8);
        job.ticket = issue.into();
        let outcome = repair(job, |probe| {
            let mut r = baseline(probe, line);
            if let Some(rev) = probe.revision {
                assert!(ok);
                assert_eq!(rev.updated.as_deref(), Some(expected.as_str()));
                success(&mut r);
            }
            Ok(r)
        })
        .unwrap();
        if ok {
            assert_eq!(outcome.public_checks, "improved_twice");
            assert_eq!(outcome.trials, 2);
        } else {
            refused(&outcome);
        }
    }
}

#[test]
fn optional_argument_requires_a_specific_positive_literal_and_a_live_fallback() {
    let code = "def lookup(data, empty=None):\n    return data.get('item', empty)\n";
    let issue = "In lookup(), set the empty default to True.";
    assert_eq!(
        proposed(&preview(issue, code)),
        code.replace("=None", "=True")
    );
    for text in [
        "In lookup(), do not set the empty default to True.",
        "In lookup(), set the empty default to True or False.",
        "In lookup(), set the alternate default to True.",
        "In lookup(), set the empty default to callable().",
        "Replace `empty=None` with `empty=False`.",
    ] {
        refused(&preview(text, code));
    }
    for body in [
        "return empty + data",
        "empty = data\n    return empty",
        "return 0\n    return empty",
        "return lambda: data.get('item', empty)",
        "return data.get(empty, 3)",
    ] {
        refused(&preview(
            issue,
            &format!("def lookup(data, empty=None):\n    {body}\n"),
        ));
    }
    for binding in [
        "next = alt\n",
        "def setup():\n    global next\n    next = alt\n",
        "from stuff import *\n",
    ] {
        refused(&preview(
            issue,
            &format!(
                "{binding}def lookup(data, empty=None):\n    return next(iter(data), empty)\n"
            ),
        ));
    }
}

#[test]
fn disabled_protocol_is_grounded_in_the_receiver_that_uses_it() {
    let issue = "Fix measure() when __len__ is None.";
    let code="def measure(sample):\n    if hasattr(sample, '__len__'):\n        return len(sample)\n    return 0\n";
    let expected = code.replace(
        "hasattr(sample, '__len__')",
        "getattr(sample, '__len__', None) is not None",
    );
    assert_eq!(proposed(&preview(issue, code)), expected);
    refused(&preview(issue, &expected));
    refused(&preview("Fix measure() when __iter__ is None.", code));
    for altered in [
        code.replace("len(sample)", "len(other)"),
        code.replace("len(sample)", "bool(sample)"),
        code.replace("if hasattr", "if not hasattr"),
        format!("getattr = helper\n{code}"),
        format!("len = helper\n{code}"),
    ] {
        refused(&preview(issue, &altered));
    }
}

#[test]
fn lazy_flattening_requires_a_single_unshadowed_starred_source() {
    let issue = "Allow collapse() to accept infinite inputs.";
    let code = "from itertools import chain as combine\n\ndef collapse(stream):\n    return combine(*stream)\n";
    assert_eq!(
        proposed(&preview(issue, code)),
        code.replace("combine(*stream)", "combine.from_iterable(stream)")
    );
    for altered in [
        code.replace("itertools", "custom"),
        code.replace("chain as", "product as"),
        code.replace("*stream", "*stream, *stream"),
        code.replace("collapse(stream)", "collapse(stream, combine)"),
        code.replace("collapse(stream)", "collapse(stream, combine: object=None)"),
        code.replace("    return", "    combine = custom\n    return"),
        code.replace("    return", "    return []\n    return"),
    ] {
        refused(&preview(issue, &altered));
    }
}

fn grouped(code: &str, line: usize, diagnostic: &str, expect: Option<&str>) {
    let mut job = request(code, 64);
    job.ticket = "Check negative inputs and numeric stability.".into();
    let answer = repair(job, |probe| {
        let mut r = baseline(probe, line);
        if probe.phase == "parent" {
            r.traces[0].frames.push(line);
            r.diagnostics.insert("limit".into(), diagnostic.into());
        } else if let Some(file) = probe.revision {
            if file.updated.as_deref() == expect {
                success(&mut r);
            }
        }
        Ok(r)
    })
    .unwrap();
    if let Some(wanted) = expect {
        assert_eq!(
            answer.public_checks, "improved_twice",
            "{:?}",
            answer.proposal.reason
        );
        assert_eq!(
            answer.proposal.revisions[0].updated.as_deref(),
            Some(wanted)
        );
        assert_eq!(count(&answer, "CodeRepairInvariant"), 1);
    } else {
        refused(&answer);
        assert_eq!(count(&answer, "CodeRepairInvariant"), 0);
    }
}

#[test]
fn use_a_fresh_consumed_counter_total_at_both_reads_or_neither() {
    let msg = "TypeError: object of type 'list_iterator' has no len()";
    let code="from collections import Counter as Tally\r\ndef widths(events):\r\n    freq = Tally(events)\r\n    return freq, len(events), len(events) - 2\r\n";
    let expected = code
        .replace(
            "    return",
            "    length = sum(freq.values())\r\n    return",
        )
        .replace("len(events)", "length");
    grouped(code, 4, msg, Some(&expected));
    grouped(code, 4, "TypeError: unrelated", None);
    for changed in [
        code.replace("Tally(events)", "Tally(previous)"),
        code.replace("collections", "local"),
        code.replace("widths(events)", "widths(events, length)"),
        code.replace("widths(events)", "widths(events, Tally)"),
        code.replace("widths(events)", "widths(events, sum)"),
        code.replace("return freq", "return events"),
        code.replace("Tally(events)", "Tally(events) # keep this"),
    ] {
        grouped(&changed, 4, msg, None);
    }
}

#[test]
fn typed_zero_needs_both_branches_and_the_affected_operand() {
    let msg = "TypeError: '<' not supported between instances of 'datetime.timedelta' and 'int'";
    let code="def sign(interval):\n    if interval < 0:\n        return -1\n    elif interval > 0:\n        return 1\n    return 0\n";
    let expected = code
        .replace(
            "    if interval",
            "    zero = type(interval)(0)\n    if interval",
        )
        .replace(" 0:", " zero:");
    grouped(code, 2, msg, Some(&expected));
    for changed in [
        code.replace("elif interval", "elif other"),
        code.replace("> 0", "> 1"),
        code.replace("sign(interval)", "sign(interval, zero)"),
        code.replace("sign(interval)", "sign(interval, type)"),
    ] {
        grouped(&changed, 2, msg, None);
    }
}

#[test]
fn a_bounded_count_must_actually_count_elements() {
    let msg = "ValueError: Indices for islice() must be integers";
    let code="from itertools import islice as cap\ndef measure(it):\n    return sum(1 for _ in it)\n\ndef fits(items, limit):\n    return measure(cap(items, limit + 1)) == limit\n";
    let expected = code.replace("return measure", "return limit >= 0 and measure");
    grouped(code, 6, msg, Some(&expected));
    for changed in [
        code.replace("sum(1 ", "sum(2 "),
        code.replace("sum(1 ", "sum(-1 "),
        code.replace("itertools", "local"),
        code.replace("== limit", "== extra"),
        code.replace("limit + 1", "limit - 1"),
    ] {
        grouped(&changed, 6, msg, None);
    }
}

#[test]
fn reorder_only_adjacent_pure_accumulator_updates() {
    let msg = "AssertionError: floating point discrepancy";
    let add = "        balance += amount\n";
    let trim = "        if len(recent) > width:\n            balance -= recent.popleft()\n";
    let code=format!("from collections import deque\ndef rolling(bills, width):\n    recent = deque()\n    balance = 0\n    for amount in bills:\n        recent.append(amount)\n{add}{trim}        yield balance\n");
    let expected = code.replace(&format!("{add}{trim}"), &format!("{trim}{add}"));
    grouped(&code, 7, msg, Some(&expected));
    for changed in [
        code.replace("append(amount)", "append(previous)"),
        code.replace("+= amount", "+= debit(amount)"),
        code.replace("recent.popleft()", "other.popleft()"),
        code.replace("balance -=", "saving -="),
        code.replace("+= amount", "+= amount  # keep"),
        code.replace("recent = deque()", "recent = deque(maxlen=3)"),
    ] {
        grouped(&changed, 7, msg, None);
    }
}

#[test]
fn only_closed_parameter_expressions_can_form_repair_patterns() {
    let code = "def occupied(units, capacity):\n    return units // capacity\n";
    let example = preview(
        "Replace `units // capacity` with `(units + capacity - 1) // capacity`.",
        code,
    );
    assert_eq!(count(&example, "CodeRepairPattern"), 1);
    for expr in [
        "units",
        "units // other",
        "units // capacity + 1000",
        "units(count=capacity)",
        "units + capacity.size",
        "units + capacity + 'extra'",
        "units[capacity]",
        "units ** capacity",
    ] {
        let result = preview(&format!("Replace `units // capacity` with `{expr}`."), code);
        assert_eq!(count(&result, "CodeRepairPattern"), 0, "{expr}");
    }
}

#[test]
fn return_patterns_keep_scalar_types_and_omit_documentation_and_guards() {
    let code = "def bins(n: int, width: int) -> int:\n    \"\"\"Container count.\"\"\"\n    # No zero-width bins.\n    if width <= 0:\n        raise ValueError('invalid size')\n    return n // width\n";
    let prompt = "Replace `n // width` with `(n + width - 1) // width`.";
    let outcome = preview(prompt, code);
    let nodes = outcome.proposal.native_graph["nodes"].as_array().unwrap();
    let proof = nodes
        .iter()
        .find(|n| n["type"] == "CodeRepairPattern")
        .unwrap();
    let pattern: Value = serde_json::from_str(proof["attrs"]["pattern"].as_str().unwrap()).unwrap();
    assert_eq!(
        pattern,
        json!({
            "arity":2,"types":["int","int","int"],
            "before":["$0","//","$1"],
            "after":["(","$0","+","$1","-","1",")","//","$1"]
        })
    );
    let plain = preview(prompt, "def bins(n, width):\n    return n // width\n");
    let evidence = plain.proposal.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .find(|n| n["type"] == "CodeRepairPattern")
        .unwrap();
    assert_eq!(
        evidence["attrs"]["pattern"],
        r#"{"arity":2,"before":["$0","//","$1"],"after":["(","$0","+","$1","-","1",")","//","$1"]}"#
    );
}

#[test]
fn unsupported_parameter_scopes_never_become_reusable_return_patterns() {
    let prompt = "Replace `n // width` with `(n + width - 1) // width`.";
    for prefix in [
        "def bins(n: int, width: int = 1):",
        "def bins(n: tuple[int], width: int):",
        "def bins(n, width) -> str:",
        "def bins(n, width):\n    f'order {n}'",
        "def bins(n, width):\n    width += 1",
        "def bins(n, width):\n    'doc'\n    'other'",
        "def bins(n, width):\n    if n < 0:\n        return 0",
        "def bins(n, width):\n    if width == 0:\n        width = 1",
        "def bins(n, width):\n    if (width := n):\n        raise ValueError",
        "def bins(n, width):\n    if check(width):\n        raise ValueError",
        "def bins(n, width):\n    if width < 0:\n        raise ValueError\n    else:\n        width += 1",
        "def bins(n, width):\n    if n < 0:\n        raise ValueError(f'bad {n}')",
    ] {
        let code = format!("{prefix}\n    return n // width\n");
        let result = preview(prompt, &code);
        assert_eq!(count(&result, "CodeRepairPattern"), 0, "{prefix}");
    }
}

#[test]
fn package_search_keeps_the_full_inventory_and_rejects_outside_traces() {
    let scoped = |root: &str, other: &str| -> Repair {
        serde_json::from_value(json!({
            "ticket":"Keep the upper limit inclusive",
            "sources":[
                {"path":"lib.py","text":other},
                {"path":"src/app/lib.py","text":CODE},
                {"path":"src/application/lib.py","text":CODE}
            ],
            "checks":{"suite_sha256":"a".repeat(64),"budget":16,"python_root":root}
        }))
        .unwrap()
    };
    for bad in [
        "..",
        "",
        "src/../src",
        "src/",
        "/src",
        "src//app",
        "absent",
        ".git",
    ] {
        assert!(repair(scoped(bad, CODE), |_| panic!("ran out of scope")).is_err());
    }
    let mut seen = Vec::new();
    for outside in [CODE, "pass\n"] {
        let result = repair(scoped("src/app", outside), |p| {
            let mut r = baseline(p, 2);
            for row in &mut r.traces {
                row.path = "src/app/lib.py".to_owned();
            }
            if let Some(revision) = &p.revision {
                assert_eq!(revision.path, "src/app/lib.py");
                if revision.updated.as_ref().unwrap().contains("age <= upper") {
                    success(&mut r);
                }
            }
            Ok(r)
        })
        .unwrap();
        assert_eq!(result.files, 3);
        assert_eq!(result.public_checks, "improved_twice");
        assert!(result.proposal.patch.contains("+++ b/src/app/lib.py"));
        seen.push(result.corpus_sha256);
    }
    assert_ne!(seen[0], seen[1]);
    let outside = repair(scoped("src/app", CODE), |p| Ok(baseline(p, 2))).unwrap();
    assert!(refused(&outside).contains("supplied source"));
    assert_eq!(outside.trials, 0);
}

const SUMMARY: &str = r#"def summary(entries: list[dict], totals):
    for part in entries:
        if part.get("role") != "paid" or part.get("status") == "hidden":
            continue
        totals[part["sku"]] += 1
"#;
const ORDER: &str = r#"def order(entries):
    for row in entries:
        if row.get('status') == 'hidden':
            continue
        emit(row["sku"])
"#;

#[test]
fn sibling_skip_condition_requires_the_same_record_and_repeats_on_the_chosen_patch() {
    for (pred, expected) in [
        (
            r#"part.get("role") != "paid" or part.get("status") == "hidden""#,
            r#"row.get("role") != "paid" or row.get('status') == 'hidden'"#,
        ),
        (
            r#"part.get("status") == "hidden" or part.get("role") == "part""#,
            r#"row.get('status') == 'hidden' or row.get("role") == "part""#,
        ),
    ] {
        let donor = SUMMARY.replace(
            SUMMARY.lines().nth(2).unwrap(),
            &format!("        if {pred}:"),
        );
        let text = format!("{donor}{ORDER}");
        let planned = text.replace("row.get('status') == 'hidden'", expected);
        let result = repair(request(&text, 16), |p| {
            let mut r = baseline(p, 8);
            if let Some(revision) = p.revision {
                assert_eq!(revision.updated.as_deref(), Some(planned.as_str()));
                success(&mut r);
            }
            Ok(r)
        })
        .unwrap();
        assert_eq!(
            result.public_checks, "improved_twice",
            "{:?}",
            result.proposal.reason
        );
        assert_eq!(result.trials, 2);
        let binding = result.proposal.native_graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .find(|n| n["type"] == "CodeLoopGuard")
            .unwrap();
        assert_eq!(
            binding["attrs"],
            json!({"path":"lib.py","line":"3","collection":"entries",
            "bound":"row","variable":"part","function":"summary","fields":"sku"})
        );
    }
}

#[test]
fn do_not_infer_skip_conditions_from_unrelated_unsafe_or_conflicting_sources() {
    let extra = SUMMARY
        .replace("summary(", "other(")
        .replace("paid", "refunded");
    for donor in [
        SUMMARY.replace("entries", "other"),
        SUMMARY.replace("entries: list[dict], ", ""),
        SUMMARY.replace("    for", "    entries = load()\n    for"),
        SUMMARY.replace("part.get(\"role\")", "other.get(\"role\")"),
        SUMMARY.replace("role", "status"),
        SUMMARY.replace("sku", "price"),
        SUMMARY.replace("hidden", "cancelled"),
        SUMMARY.replace(" or ", " and "),
        SUMMARY.replace("continue", "break"),
        SUMMARY.replace("continue", "record_skip()\n            continue"),
        SUMMARY.replace("continue", "continue\n        else:\n            log()"),
        SUMMARY.replace("totals[part[\"sku\"]] += 1", "part[\"sku\"] = 1"),
        SUMMARY.replace(
            "        totals",
            "        part = new_part()\n        totals",
        ),
        SUMMARY.replace("        totals", "        inspect(part)\n        totals"),
        SUMMARY.replace("\"paid\"", "pay()"),
        SUMMARY.replace("\"paid\"", "EXPECTED"),
        SUMMARY.replace("part.get(\"role\")", "part.get(\"role\", \"none\")"),
        SUMMARY.replace("role", "r\\x6fle"),
        format!("{SUMMARY}{extra}"),
    ] {
        let line = donor.lines().count() + 3;
        let r = repair(request(&format!("{donor}{ORDER}"), 4), |p| {
            Ok(baseline(p, line))
        })
        .unwrap();
        refused(&r);
        assert_eq!(count(&r, "CodeLoopGuard"), 0, "{donor}");
    }
}

#[test]
fn a_sibling_condition_cannot_replace_a_control_or_override_an_execution() {
    let text = format!("{SUMMARY}{ORDER}");
    for control in [false, true] {
        let mut tested = false;
        let outcome = repair(request(&text, 16), |p| {
            let mut r = baseline(p, 8);
            if !control {
                r.traces.retain(|t| t.check == "limit");
            }
            if let Some(file) = p.revision {
                tested |= file.updated.as_ref().unwrap().contains("row.get(\"role\")");
            }
            Ok(r)
        })
        .unwrap();
        refused(&outcome);
        assert_eq!(count(&outcome, "CodeLoopGuard"), 1);
        assert_eq!(tested, control);
    }
    // The previous (unexecuted) loop alone cannot create an edit site.
    let wrong = repair(request(&text, 4), |p| Ok(baseline(p, 10))).unwrap();
    assert_eq!(count(&wrong, "CodeLoopGuard"), 0);
}

const CHECKPOINT: &str = "\
def watch(hub):
    clock, queue = hub.clock, hub.channel

    def read():
        if queue is not None:
            demand(queue.peek()[2] == queue.offset, 'stale')
        return clock.now

    before = read()
    hub.run()
    demand(read() == before, 'time changed')
";

fn checkpoint_outcome(
    code: &str,
    ticket: &str,
    msg: &str,
    covered: &[usize],
    expected: Option<&str>,
) -> Outcome {
    let mut job = request(code, 32);
    job.ticket = ticket.into();
    repair(job, |probe| {
        let mut r = baseline(probe, 6);
        if probe.phase == "parent" {
            r.traces[0].lines = covered.to_vec();
            r.traces[1].lines = vec![2, 6, 9, 11];
            r.diagnostics.insert("limit".into(), msg.into());
        } else if let Some(file) = probe.revision {
            if file.updated.as_deref() == expected {
                success(&mut r);
            }
        }
        Ok(r)
    })
    .unwrap()
}

#[test]
fn a_single_failing_trace_must_reach_both_observations_and_the_specific_field() {
    let code = CHECKPOINT.replace('\n', "\r\n");
    let wanted = code
        .replace(
            "hub.channel\r\n",
            "hub.channel\r\n    before_offset = queue.offset if queue is not None else None\r\n",
        )
        .replace("== queue.offset,", "== queue.offset == before_offset,");
    let msg = "AssertionError: RuntimeError not raised";
    let ticket = "Reject a change in the offset during a read";
    let covered: &[usize] = &[2, 6, 9, 11];
    let answer = checkpoint_outcome(&code, ticket, msg, covered, Some(&wanted));
    assert_eq!(
        answer.public_checks, "improved_twice",
        "{:?}",
        answer.proposal.reason
    );
    assert_eq!(count(&answer, "CodeRepairInvariant"), 1);
    assert_eq!(count(&answer, "CodeRepairUse"), 2);
    assert_eq!(
        answer.proposal.revisions[0].updated.as_deref(),
        Some(wanted.as_str())
    );
    for (subject, fault, hits) in [
        ("Reject a change to the time", msg, covered),
        (ticket, "AssertionError: 3 != 4", covered),
        (ticket, "RuntimeError: not raised", covered),
        (ticket, msg, &[2, 9, 11]),
        (ticket, msg, &[2, 6, 11]),
        (ticket, msg, &[2, 6, 9]),
        (ticket, msg, &[6, 9, 11]),
    ] {
        let answer = checkpoint_outcome(&code, subject, fault, hits, None);
        refused(&answer);
        assert_eq!(count(&answer, "CodeRepairInvariant"), 0);
    }
}

#[test]
fn skip_conflicting_names_rebinding_and_mismatched_checkpoints() {
    for bad in [
        CHECKPOINT.replace("watch(hub)", "watch(hub, before_offset)"),
        CHECKPOINT.replace("hub.channel", "other.channel"),
        CHECKPOINT.replace("hub.channel", "hub.channel  # keep"),
        CHECKPOINT.replace("def read():", "def read(queue=None):"),
        CHECKPOINT.replace("def read():", "def read():\n        queue = another"),
        CHECKPOINT.replace("def read():", "def read():\n        global before_offset"),
        CHECKPOINT.replace("def read():", "def read():\n        nonlocal queue"),
        CHECKPOINT.replace("def read():", "@cache\n    def read():"),
        CHECKPOINT.replace("peek()", "peek(hub)"),
        CHECKPOINT.replace("queue.offset", "clock.offset"),
        CHECKPOINT.replace("== queue.offset", "== queue.offset == old"),
        CHECKPOINT.replace("peek()[2]", "peek()[get_index()]"),
        CHECKPOINT.replace("queue is not None", "queue is None"),
        CHECKPOINT.replace("hub.run()", "queue = None"),
        CHECKPOINT.replace("hub.run()", "(before := other)"),
        CHECKPOINT.replace("hub.run()", "read = other"),
        CHECKPOINT.replace("before = read()", "before = poll()"),
        CHECKPOINT.replace("demand(read()", "log(read()"),
        CHECKPOINT.replace("read() == before", "read() == latest"),
        CHECKPOINT.replace("hub.run()", "return 1"),
        CHECKPOINT.replace("hub.run()", "demand = other"),
    ] {
        let answer = checkpoint_outcome(
            &bad,
            "Keep the offset constant",
            "AssertionError: RuntimeError not raised",
            &(1..=bad.lines().count()).collect::<Vec<_>>(),
            None,
        );
        refused(&answer);
        assert_eq!(count(&answer, "CodeRepairInvariant"), 0, "{bad}");
    }
}

const PATTERNS: &str = r#"import re
FROM_CODE_RE = re.compile(r"^[a-z]+$")
TO_CODE_RE = re.compile('^[0-9]+$')
OTHER_RE = re.compile('^news$')

def from_code(word):
    if not FROM_CODE_RE.match(word):
        return f"Expected {FROM_CODE_RE.pattern}"
    return OTHER_RE.match(word)

# A different consumer, including a comment about .match(word).
def to_code(word):
    return TO_CODE_RE.match(word)
"#;

fn matched() -> String {
    PATTERNS.replace("CODE_RE.match", "CODE_RE.fullmatch")
}

#[test]
fn match_in_full_checks_only_bound_family_calls_and_keeps_original_layout() {
    for topic in [
        "limits: codes must match in full",
        "limits.py: CODE must match in full (the extra character matched).",
        "pkg/limits.py: codes must match in full (a final newline was accepted); found by tests",
    ] {
        let dry = preview(topic, &PATTERNS.replace('\n', "\r\n"));
        assert_eq!(proposed(&dry), matched().replace('\n', "\r\n"));
        assert_eq!(count(&dry, "CodePatternCall"), 2);
        assert_eq!(count(&dry, "CodeWholeMatch"), 1);
        refused(&preview(topic, &matched()));
    }
    let one_done = PATTERNS.replace("TO_CODE_RE.match", "TO_CODE_RE.fullmatch");
    let dry = preview("limits: codes must match in full", &one_done);
    assert_eq!(proposed(&dry), matched());
    assert_eq!(count(&dry, "CodePatternCall"), 1);
}

#[test]
fn match_in_full_needs_one_module_no_exceptions_and_no_ambiguous_uses() {
    let topic = "limits: codes must match in full";
    let files = json!([{"path":"pkg/limits.py","text":PATTERNS},
                       {"path":"other/limits.py","text":PATTERNS}]);
    refused(&ticket(topic, files.clone()));
    let chosen = ticket("pkg/limits.py: codes must match in full", files);
    assert_eq!(proposed(&chosen), matched());
    assert_eq!(chosen.proposal.revisions[0].path, "pkg/limits.py");
    for issue in [
        "unknown: codes must match in full",
        "limits: sizes must match in full",
        "limits: some codes must match in full",
        "limits: codes must match in full except at input",
        "limits: codes must match in full; found by tests but exclude to_code",
        "limits: codes must match in full\nIn from_code()",
        "limits: codes must match in full (never change to_code)",
    ] {
        refused(&preview(issue, PATTERNS));
    }
    for (from, to) in [
        ("import re", "from stuff import re"),
        ("import re", "from stuff import *\nimport re"),
        ("import re", "import re\nre.compile = custom"),
        ("import re", "import re\nre = something"),
        ("^[0-9]+$", "^[0-9]+"),
        ("^[0-9]+$", r"^[0-9]+\$"),
        ("^[0-9]+$", "^a|b$"),
        ("'^[0-9]+$'", "'^[0-9]+$', flags=8"),
        ("'^[0-9]+$'", "f'^{word}$'"),
        ("TO_CODE_RE = re.compile('^[0-9]+$')", "TO_CODE_RE = other"),
        ("TO_CODE_RE.match(word)", "TO_CODE_RE.match(word, 2)"),
        ("to_code(word)", "to_code(word, TO_CODE_RE)"),
        ("to_code(word)", "to_code(word, re)"),
        ("TO_CODE_RE.match(word)", "TO_CODE_RE.match(word.strip())"),
        ("TO_CODE_RE.match(word)", "TO_CODE_RE.search(word)"),
        (
            "return TO_CODE_RE",
            "alias = TO_CODE_RE\n    return TO_CODE_RE",
        ),
        ("return TO_CODE_RE", "return None\n    return TO_CODE_RE"),
    ] {
        let source = PATTERNS.replace(from, to);
        assert_ne!(source, PATTERNS);
        refused(&preview(topic, &source));
    }
}

#[test]
fn match_in_full_can_start_from_the_second_call_but_requires_a_reached_call_and_confirmation() {
    for (anchor, repeat) in [(13, true), (13, false), (9, true)] {
        let mut req = request(PATTERNS, 3);
        req.ticket = "lib: codes must match in full".into();
        let result = repair(req, |p| {
            let mut r = baseline(p, anchor);
            if let Some(file) = p.revision {
                assert_eq!(file.updated.as_ref().unwrap(), &matched());
                if p.phase == "candidate" || repeat {
                    success(&mut r);
                }
            }
            Ok(r)
        })
        .unwrap();
        if anchor == 9 {
            assert!(refused(&result).contains("reached"));
            assert_eq!(result.trials, 0);
        } else if repeat {
            assert_eq!(result.public_checks, "improved_twice");
            assert_eq!(result.trials, 2);
            let nodes = result.proposal.native_graph["nodes"].as_array().unwrap();
            let reached = nodes
                .iter()
                .filter(|n| n["type"] == "CodePatternCall")
                .map(|n| (&n["attrs"]["line"], &n["attrs"]["reached_by_failure"]))
                .collect::<Vec<_>>();
            assert_eq!(
                reached,
                vec![(&json!("7"), &json!("no")), (&json!("13"), &json!("yes"))]
            );
        } else {
            refused(&result);
            assert_eq!(result.trials, 2);
        }
    }
}

const ROWS: &str = r#"LABEL_ROWS = [
    "桜 ▖",
    "界 ø   ",
    "猫 ═",
]
OTHER_ROWS = ['one', 'two   ', 'six']

def number():
    return max(map(len, LABEL_ROWS))
"#;
const ROW_CHECK: &str = "test_layout.py::test_label_rows_are_aligned";
const ROW_DIAG: &str = "AssertionError: Unequal row lengths: [3, 6, 3]";
const ROW_TICKET: &str = "Align the label rows";

fn lengths(p: &Probe<'_>, check: &str, message: &str) -> Reading {
    let mut result = baseline(p, 2);
    result.traces.clear();
    result.failed[0] = check.into();
    if p.phase == "parent" {
        result.diagnostics.insert(check.into(), message.into());
    }
    result
}

#[test]
fn row_alignment_records_the_diagnostic_separately_from_actual_coverage() {
    refused(&preview(ROW_TICKET, ROWS));
    let text = ROWS.replace('\n', "\r\n");
    let mut req = request(&text, 2);
    req.ticket = ROW_TICKET.into();
    let result = repair(req, |p| {
        let mut r = lengths(p, ROW_CHECK, ROW_DIAG);
        if let Some(file) = p.revision {
            assert_eq!(
                file.updated.as_deref(),
                Some(text.replace("ø   ", "ø").as_str())
            );
            success(&mut r);
        }
        Ok(r)
    })
    .unwrap();
    assert_eq!(result.public_checks, "improved_twice");
    assert_eq!(result.trials, 2);
    assert_eq!(count(&result, "CodeRepairSite"), 0);
    assert_eq!(count(&result, "CodeDiagnosticSite"), 1);
    assert_eq!(count(&result, "CodeMeasuredRows"), 1);
    let graph = &result.proposal.native_graph;
    let attrs = |name: &str| {
        &graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .find(|n| n["type"] == name)
            .unwrap()["attrs"]
    };
    assert_eq!(attrs("CodeDiagnosticSite")["failing_checks"], "0");
    assert_eq!(attrs("CodeMeasuredRows")["symbol"], "LABEL_ROWS");
    assert_eq!(attrs("CodeMeasuredRows")["row"], "2");
    assert_eq!(attrs("CodeMeasuredRows")["removed"], "3");
    assert_eq!(attrs("CodeMeasuredRows")["widths"], "3,6,3");
    let edges = graph["edges"].as_array().unwrap();
    assert!(edges.iter().any(|e| e["type"] == "reports_widths"));
    assert!(!edges.iter().any(|e| e["type"] == "reaches"));
}

#[test]
fn row_alignment_requires_the_named_constant_complete_vector_and_only_excess_spaces() {
    for (ticket, check, diagnostic) in [
        (ROW_TICKET, ROW_CHECK, "AssertionError: [3, 6, 3]"),
        (
            ROW_TICKET,
            ROW_CHECK,
            "AssertionError: Unequal row lengths: [3, 6, 3] and more",
        ),
        (
            ROW_TICKET,
            ROW_CHECK,
            "AssertionError: Unequal row lengths: [3, 6, 3, 3]",
        ),
        (
            ROW_TICKET,
            ROW_CHECK,
            "AssertionError: Unequal row lengths: [6, 3, 3]",
        ),
        (
            ROW_TICKET,
            ROW_CHECK,
            "AssertionError: Unequal row lengths: [3, 7, 3]",
        ),
        (ROW_TICKET, "test_other_rows_are_aligned", ROW_DIAG),
        ("Align other rows", ROW_CHECK, ROW_DIAG),
        ("Align label rows except row two", ROW_CHECK, ROW_DIAG),
        ("Never align label rows", ROW_CHECK, ROW_DIAG),
    ] {
        let mut req = request(ROWS, 2);
        req.ticket = ticket.into();
        let r = repair(req, |p| Ok(lengths(p, check, diagnostic))).unwrap();
        refused(&r);
        assert_eq!(r.trials, 0);
    }
    for (text, diagnostic) in [
        (ROWS.replace("ø   ", "ø  x"), ROW_DIAG),
        (ROWS.replace("ø   ", "ø  \t"), ROW_DIAG),
        (ROWS.replace("ø   ", r"ø\ta "), ROW_DIAG),
        (ROWS.replace("ø   ", "ø  \u{a0}"), ROW_DIAG),
        (
            ROWS.replace("猫 ═", "猫 ═   "),
            "AssertionError: Unequal row widths: [3, 6, 6]",
        ),
        (
            ROWS.replace("猫 ═", "猫 ═ "),
            "AssertionError: Unequal row widths: [3, 6, 4]",
        ),
        (ROWS.replace("\"桜", "f\"桜"), ROW_DIAG),
        (ROWS.replace("number()", "number(len)"), ROW_DIAG),
        (format!("{ROWS}\nLABEL_ROWS[1] = 'ok'\n"), ROW_DIAG),
        (format!("{ROWS}\nLABEL_ROWS.append('abc')\n"), ROW_DIAG),
        (format!("{ROWS}\nLABEL_ROWS = OTHER_ROWS\n"), ROW_DIAG),
    ] {
        let mut req = request(&text, 2);
        req.ticket = ROW_TICKET.into();
        let r = repair(req, |p| Ok(lengths(p, ROW_CHECK, diagnostic))).unwrap();
        refused(&r);
        assert_eq!(r.trials, 0);
    }
}

#[test]
fn row_alignment_rejects_duplicate_targets_bad_traces_and_unrepeatable_success() {
    for cause in [
        "duplicate",
        "trace",
        "unstable",
        "regression",
        "second_failure",
    ] {
        let mut req = request(ROWS, 4);
        req.ticket = ROW_TICKET.into();
        if cause == "duplicate" {
            req.sources
                .push(serde_json::from_value(json!({"path":"other.py","text":ROWS})).unwrap());
        }
        let result = repair(req, |p| {
            let mut r = lengths(p, ROW_CHECK, ROW_DIAG);
            if p.phase == "parent" {
                if cause == "trace" {
                    r.traces = baseline(p, 999).traces;
                    r.traces[0].check = ROW_CHECK.into();
                } else if cause == "second_failure" {
                    r.failed.push("another".into());
                }
            } else if p.phase == "candidate" {
                success(&mut r);
                if cause == "regression" {
                    r.failed.push(r.passed.remove(0));
                }
            }
            Ok(r)
        })
        .unwrap();
        refused(&result);
        assert_eq!(
            result.trials,
            match cause {
                "unstable" => 2,
                "regression" => 1,
                _ => 0,
            }
        );
    }
}
