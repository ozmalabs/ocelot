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
