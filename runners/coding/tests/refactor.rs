//! Independent examples for moving a check and splitting a public function.
use ocelot_code::{propose, Proposal, Request, Snapshot};

const LIMITS:&str = "def require(ok, message):\n    if not ok:\n        raise ValueError(message)\n\n\ndef measure(records, limits):\n    for record in records:\n        weight = record.mass\n        require(weight == 0 or weight <= limits.maximum,\n                'too heavy')\n    return limits.maximum\n";
const FRONT:&str = "from .limits import measure\n\ndef evaluate(records, *, cap):\n    \"\"\"Return the largest allowed weight.\"\"\"\n    # Do not duplicate this work.\n    result = measure(records, cap)\n    return result\n";
const LIFT: &str = "Extract check require tagged `too heavy` as check_mass in measure.";
const LINK: &str = "Import extracted check_mass from .limits after measure.";
const SPLIT: &str = "Split evaluate as estimate via _shared switching estimate_only.";

fn run(text: &str, inputs: &[(&str, &str)]) -> Proposal {
    propose(&Request {
        instructions: text.into(),
        sources: inputs
            .iter()
            .map(|&(path, text)| Snapshot {
                path: path.into(),
                text: text.into(),
            })
            .collect(),
    })
}
fn refuse(out: Proposal) {
    assert_eq!(out.status, "needs_clarification", "{:?}", out.patch);
    assert!(out.patch.is_empty() && out.revisions.is_empty());
}

#[test]
fn a_helper_crosses_modules_only_through_a_real_definition_on_both_passes() {
    let plan =
        format!("In file declaring measure.\n{LIFT}\nIn file declaring evaluate.\n{LINK}\n{SPLIT}");
    let out = run(&plan, &[("pkg/limits.py", LIMITS), ("pkg/front.py", FRONT)]);
    assert_eq!(out.status, "proposed", "{:?}", out.reason);
    assert!(out.patch.contains("def check_mass(weight, limits):"));
    assert!(out.patch.contains("check_mass(weight, limits)"));
    assert!(!out.patch.contains("check_mass(weight, limits.maximum)"));
    assert!(out
        .patch
        .contains("from .limits import measure, check_mass"));
    assert_eq!(
        out.native_graph["edges"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|e| e["type"] == "imports_function")
            .count(),
        2
    );
    let files: Vec<_> = out
        .revisions
        .iter()
        .map(|r| (r.path.as_str(), r.updated.as_ref().unwrap().as_str()))
        .collect();
    let front = files.iter().find(|(k, _)| *k == "pkg/front.py").unwrap().1;
    for pattern in [
        "def estimate(records, *, cap):",
        "def _shared(records, *, cap, estimate_only):",
        "return _shared(records, cap=cap, estimate_only=False)",
        "return _shared(records, cap=cap, estimate_only=True)",
        "# Do not duplicate this work.",
        "result = measure(records, cap)",
        "Return the largest allowed weight.",
    ] {
        assert_eq!(front.matches(pattern).count(), 1, "{pattern}");
    }
    let again = run(&plan, &files);
    assert_eq!(again.status, "already_satisfied", "{:?}", again.reason);
    assert!(again.patch.is_empty());
    refuse(run(
        &plan,
        &[("other/limits.py", LIMITS), ("pkg/front.py", FRONT)],
    ));
    refuse(run(
        &plan,
        &[
            ("pkg/limits.py", LIMITS),
            (
                "pkg/front.py",
                &FRONT.replace("measure\n", "measure as alias\n"),
            ),
        ],
    ));
    refuse(run(
        &plan,
        &[
            ("pkg/limits.py", LIMITS),
            ("pkg/front.py", &format!("{FRONT}\ncheck_mass = 5\n")),
        ],
    ));
    refuse(run(&format!("In pkg/front.py\n{LINK}"), &files));
}

#[test]
fn preserve_short_circuit_reads_crlf_and_differently_named_operands() {
    let source = LIMITS
        .replace("weight", "count")
        .replace("limits", "rules")
        .replace('\n', "\r\n");
    let out = run(LIFT, &[("measures.py", &source)]);
    assert_eq!(out.status, "proposed", "{:?}", out.reason);
    let text = out.revisions[0].updated.as_ref().unwrap();
    assert!(text.contains(
        "check_mass(count, rules):\r\n    require(count == 0 or count <= rules.maximum,"
    ));
    assert_eq!(text.matches("rules.maximum").count(), 2);
    assert!(!text.replace("\r\n", "").contains('\n'));
    assert_eq!(
        run(LIFT, &[("measures.py", text)]).status,
        "already_satisfied"
    );
    refuse(run(
        LIFT,
        &[(
            "measures.py",
            &text.replace("check_mass(count, rules)\r", "check_mass(rules, count)\r"),
        )],
    ));
}

#[test]
fn refuse_unsafe_or_partial_extractions() {
    for source in [
        LIMITS.replace("weight = record.mass", "extra = record.mass"),
        LIMITS.replace(
            "weight = record.mass",
            "if record:\n            weight = record.mass",
        ),
        LIMITS.replace("weight = record.mass", "weight, count = record.mass"),
        LIMITS.replace("        require(", "        return require("),
        LIMITS.replace("weight == 0", "(weight := 0)"),
        LIMITS.replace("weight == 0", "any(x for x in records)"),
        LIMITS.replace(
            "        require(",
            "        require(True, 'too heavy')\n        require(",
        ),
        LIMITS.replace(
            "        require(",
            "        check_mass = 0\n        require(",
        ),
        LIMITS.replace("'too heavy')", "'too heavy')  # annotated"),
        LIMITS.replace("def measure", "@wrap\ndef measure"),
    ] {
        refuse(run(LIFT, &[("m.py", &source)]));
    }
}

#[test]
fn refuse_variants_that_would_change_binding_or_call_semantics() {
    for source in [
        FRONT.replace("def evaluate", "async def evaluate"),
        FRONT.replace("def evaluate", "@register\ndef evaluate"),
        FRONT.replace("*, cap", "*, cap=make()"),
        FRONT.replace("*, cap", "*args, **kwargs"),
        FRONT.replace("result =", "estimate_only ="),
        FRONT.replace("return result", "yield result"),
        FRONT.replace("return result", "return evaluate(records, cap=cap)"),
        FRONT.replace("return result", "return locals()"),
        format!("{FRONT}\n_shared = 'already in use'\n"),
        format!("{FRONT}\ndef estimate(records):\n    pass\n"),
    ] {
        refuse(run(SPLIT, &[("front.py", &source)]));
    }
}

#[test]
fn later_edits_must_preserve_the_check_and_both_wrapper_calls() {
    let trick=format!("Teach invert from `weight == 0` to `weight != 0` varying weight.\n{LIFT}\nApply invert in check_mass.");
    refuse(run(&trick, &[("m.py", LIMITS)]));
    let change=format!("Teach invert from `_shared(records, cap=cap, estimate_only=True)` to `_shared(records, cap=cap, estimate_only=False)` varying records.\n{SPLIT}\nApply invert in estimate.");
    refuse(run(&change, &[("m.py", FRONT)]));
}
