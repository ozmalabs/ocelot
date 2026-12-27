use ocelot_code::{propose, Proposal, Request, Snapshot};

const INSTRUCTION: &str =
    "Summarize load over stops at step from base as deliveries and units in schedule.";
const ROUTE: &str = r#"from dataclasses import dataclass

@dataclass(frozen=True)
class Route:
    limit: int
    orders: int
    breaks: int


def schedule(total, capacity):
    base = capacity
    checks = 0
    for level in range(2):
        step = base * 2
        stops = set()
        for index in range(0, total, step):
            stops.add(index)
        checks += len(stops)
        for index in stops:
            load = min(step, total - index)
            checks += load
        base = step
    return Route(capacity, total, checks)
"#;

fn ask(source: &str, instruction: &str) -> Proposal {
    propose(&Request {
        instructions: instruction.into(),
        sources: vec![Snapshot {
            path: "route.py".into(),
            text: source.into(),
        }],
    })
}

fn deny(source: &str) {
    let response = ask(source, INSTRUCTION);
    assert_eq!(response.status, "needs_clarification", "{}", response.patch);
    assert!(response.revisions.is_empty() && response.patch.is_empty());
}

#[test]
fn rebind_the_factory_locals_by_constructor_position_and_preserve_the_loop() {
    for nl in ["\n", "\r\n"] {
        let source = ROUTE.replace('\n', nl);
        let answer = ask(&source, INSTRUCTION);
        assert_eq!(answer.status, "proposed", "{:?}", answer.reason);
        let revised = answer.revisions[0].updated.as_ref().unwrap();
        for expected in [
            "capacity = self.limit",
            "total = self.orders",
            "step = capacity",
            "return tuple(min(step, total - index) for index in stops)",
            "def deliveries(self):",
            "def units(self):",
        ] {
            assert!(revised.contains(expected), "{revised}");
        }
        assert_eq!(
            source.split_once("def schedule").unwrap().1,
            revised.split_once("def schedule").unwrap().1
        );
        assert!(!revised.replace(nl, "").contains('\n'));
        let repeated = ask(revised, INSTRUCTION);
        assert_eq!(
            repeated.status, "already_satisfied",
            "{:?}",
            repeated.reason
        );
        assert!(repeated.patch.is_empty());
        deny(&revised.replace("return sum(", "return max("));
        deny(&revised.replace("base = capacity", "base = capacity + 2"));
    }
}

#[test]
fn decline_when_projection_would_require_effects_or_uncertain_bindings() {
    for (from, to) in [
        ("base = capacity", "base = read_capacity()"),
        ("base = capacity", "base = unknown"),
        ("base = capacity", "base = capacity\n    base = total"),
        ("checks += len(stops)", "stops.clear()"),
        ("stops.add(index)", "other.add(index)"),
        ("stops.add(index)", "stops.add(charge(index))"),
        (
            "stops.add(index)",
            "stops.add(index)\n            print(index)",
        ),
        ("min(step, total - index)", "send(index)"),
        ("stops = set()", "stops = cache"),
        ("    breaks: int", "    deliveries: int"),
        (
            "    breaks: int",
            "    breaks: int\n    def __post_init__(self): pass",
        ),
        ("@dataclass(frozen=True)", "@dataclass"),
        ("class Route:", "class Route(Base):"),
        (
            "return Route(capacity, total, checks)",
            "return Route(total, total, checks)",
        ),
        (
            "return Route(capacity, total, checks)",
            "return Route(capacity, 1, checks)",
        ),
        (
            "return Route(capacity, total, checks)",
            "total += 1\n    return Route(capacity, total, checks)",
        ),
        ("checks = 0", "sum = 0\n    checks = 0"),
        ("step = base * 2", "step = 1"),
        (
            "base = step",
            "base = step\n        for index in stops:\n            pass",
        ),
    ] {
        deny(&ROUTE.replace(from, to));
    }
}

#[test]
fn interval_summaries_need_one_range_an_independent_limit_and_a_matching_measure() {
    let source = ROUTE
        .replace("for index in range(0, total, step):\n            stops.add(index)",
                 "if total:\n            stops.update(range(1, total // step))\n            stops.add(0)")
        .replace("total - index", "total - index * step");
    let plan = INSTRUCTION.replace("Summarize ", "Summarize intervals of ");
    let first = ask(&source, &plan);
    assert_eq!(first.status, "proposed", "{:?}", first.reason);
    let revised = first.revisions[0].updated.as_ref().unwrap();
    assert!(revised.contains("_stops_range = range(1, total // step)"));
    assert!(revised.contains("if index not in _stops_range:"));
    assert_eq!(ask(revised, &plan).status, "already_satisfied");
    for (old, new) in [
        ("range(1, total // step)", "range(1, total // step, 2)"),
        ("range(1, total // step)", "range(total)"),
        ("stops.add(0)", "stops.update(range(1, 3))"),
        ("stops.add(0)", "stops.add(len(stops))"),
        ("stops.add(0)", "stops.add(stops.add)"),
        ("if total:", "for more in (1, 2):"),
        ("if total:", "if not stops:"),
        ("index * step", "index + step"),
        ("total - index", "index - index"),
        ("checks = 0", "_stops_range = 0\n    checks = 0"),
        ("checks = 0", "type = next_type()\n    checks = 0"),
    ] {
        let rejected = ask(&source.replace(old, new), &plan);
        assert_eq!(rejected.status, "needs_clarification", "{old} -> {new}");
        assert!(rejected.patch.is_empty());
    }
}

#[test]
fn guard_stale_inputs_and_replaced_dataclass_decorators() {
    for (a, b) in [
        (
            "from dataclasses import dataclass",
            "from somewhere import dataclass",
        ),
        ("@dataclass", "dataclass = custom\n@dataclass"),
        ("    orders: int", "    orders: ClassVar[int]"),
        (
            "base = capacity",
            "base = capacity\n    capacity = adjusted()",
        ),
        ("step = base * 2", "step = base * 2\n        step += 1"),
        ("base = capacity", "factor = capacity\n    base = factor"),
    ] {
        let mut candidate = ROUTE.replace(a, b);
        if b.contains("factor") {
            candidate =
                candidate.replace("checks += load", "checks += load\n            factor = 0");
        }
        deny(&candidate);
    }
}

#[test]
fn a_record_example_can_request_the_same_non_interval_plan_but_cannot_confirm_it() {
    use ocelot_code::repair::{repair, Repair};
    use serde_json::json;
    let example = r#"import unittest
from route import schedule

class Check(unittest.TestCase):
    def example(self, expected):
        route = schedule(6, 4)
        self.assertEqual((route.deliveries, route.units), expected)
        log = [('A', 4), ('B', 2)]
        self.assertEqual((len(log), sum(value for key, value in log)), expected)

    def test_result(self):
        self.example((2, 6))
"#;
    let method = "test_route.Check.test_result";
    let error = "AttributeError: 'Route' object has no attribute 'deliveries'";
    let returned = ROUTE
        .lines()
        .position(|s| s.contains("return Route"))
        .unwrap()
        + 1;
    let reference = ask(ROUTE, INSTRUCTION);
    for (test, observed, message, attempts) in [
        (example.to_owned(), returned, error, 2),
        (example.to_owned(), returned - 1, error, 0),
        (
            example.to_owned(),
            returned,
            "AttributeError: 'Other' object has no attribute 'deliveries'",
            0,
        ),
        (
            example.replace("value for key", "typo for key"),
            returned,
            error,
            0,
        ),
        (
            example.replace("in log)", "in log if value)"),
            returned,
            error,
            0,
        ),
        (
            example.replace("self.example(", "other.example("),
            returned,
            error,
            0,
        ),
        (
            format!("{example}\n    def example(self, expected): pass\n"),
            returned,
            error,
            0,
        ),
        (
            format!("{example}\n    def assertEqual(self, a, b): pass\n"),
            returned,
            error,
            0,
        ),
    ] {
        let request: Repair = serde_json::from_value(json!({
            "ticket":"Report deliveries and units on each route",
            "sources":[{"path":"route.py","text":ROUTE}],
            "checks":{"suite_sha256":"a".repeat(64),"budget":2,"records":[{"path":"test_route.py","text":test}]}
        })).unwrap();
        let outcome = repair(request, |probe| {
            let mut reading = json!({"token":probe.token,"suite_sha256":probe.suite_sha256,
                "snapshot_sha256":probe.revision.map_or(probe.corpus_sha256, |r| &r.after),
                "failed":[method],"passed":["control"]});
            if let Some(revision) = probe.revision {
                assert_eq!(revision.updated, reference.revisions[0].updated);
                assert!(!probe.trace_revision);
                if probe.phase == "candidate" {
                    reading["passed"] = json!([method, "control"]);
                    reading["failed"] = json!([]);
                }
            } else {
                reading["traces"] = json!([{"check":method,"path":"route.py","lines":[observed]}]);
                reading["diagnostics"] = json!({method:message});
            }
            Ok(serde_json::from_value(reading).unwrap())
        })
        .unwrap();
        assert_eq!(
            outcome.trials, attempts,
            "{test}: {:?}",
            outcome.proposal.reason
        );
        assert_eq!(outcome.proposal.status, "needs_clarification");
        assert!(outcome.proposal.patch.is_empty() && outcome.proposal.revisions.is_empty());
    }
}
