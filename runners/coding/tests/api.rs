use ocelot_code::repair::{repair, Outcome, Repair};
use serde_json::json;

const SOURCE:&str="class Report:\n    def __init__(self, total):\n        self.total = total\n\ndef summarize(values):\n    average = sum(values) / len(values)\n    return Report(total=sum(values))\n";
const TASK: &str = "Add average field to Report.";
const HANDLE:&str="def render(job, stream, **options):\n    try:\n        result = job(**options)\n    except Exception as err:\n        result = err\n    stream.flush()\n    return result\n";
const FLAG: &str = "Add raise_on_error parameter to render";

fn preview(ticket: &str, source: &str) -> Outcome {
    let input:Repair=serde_json::from_value(json!({"ticket":ticket,
        "sources":[{"path":"src/api.py","text":source},{"path":"src/client.py","text":"from .api import Report\n"}]})).unwrap();
    repair(input, |_| panic!("preview ran a test")).unwrap()
}

fn none(outcome: Outcome) {
    assert_eq!(
        outcome.proposal.status, "needs_clarification",
        "{}",
        outcome.proposal.patch
    );
    assert!(outcome.proposal.revisions.is_empty() && outcome.proposal.patch.is_empty());
}

fn change(ticket: &str, source: &str) -> String {
    let result = preview(ticket, source);
    assert_eq!(
        result.proposal.status, "proposed",
        "{:?}",
        result.proposal.reason
    );
    assert_eq!(result.public_checks, "unmeasured");
    assert_eq!(result.trials, 0);
    assert_eq!(result.proposal.revisions.len(), 1);
    assert_eq!(result.proposal.revisions[0].path, "src/api.py");
    let updated = result.proposal.revisions[0].updated.clone().unwrap();
    none(preview(ticket, &updated));
    updated
}

#[test]
fn follow_a_local_or_parameter_into_a_returned_data_object() {
    for nl in ["\n", "\r\n"] {
        let after = change(TASK, &SOURCE.replace('\n', nl));
        assert!(after.contains("def __init__(self, total, average=None):"));
        assert!(after.contains(&format!(
            "self.total = total{nl}        self.average = average{nl}"
        )));
        assert!(after.contains("return Report(total=sum(values), average=average)"));
        assert!(!after.replace(nl, "").contains(['\n', '\r']));
    }
    let after = change("Expose field values on Report", SOURCE);
    assert!(after.contains("values=values"));
}

#[test]
fn constructor_and_producer_must_be_plain_unambiguous_and_complete() {
    for (a, b) in [
        ("average =", "if values:\n        average ="),
        ("average =", "other ="),
        ("average =", "average = 2\n    average ="),
        ("return Report", "del average\n    return Report"),
        ("return Report", "Report(total=0)\n    return Report"),
        ("return Report", "if values:\n        return Report"),
        ("def summarize", "@wrapped\ndef summarize"),
        ("class Report:", "class Report(Other):"),
        ("class Report:", "class Report:\n    __slots__ = ('total',)"),
        (
            "class Report:",
            "class Report:\n    def __setattr__(self, key, value):\n        pass",
        ),
        ("self.total = total", "self.total = int(total)"),
        ("total=sum(values)", "sum(values)"),
        ("total=sum(values)", "count=sum(values)"),
        (
            "self.total = total",
            "self.total = total\n        self.average = 0",
        ),
    ] {
        none(preview(TASK, &SOURCE.replace(a, b)));
    }
    for ticket in [
        "Do not add average field to Report.",
        "Add __dict__ field to Report.",
        "Add self field to Report.",
        "Add average field to Report.\nAdd another field to Report.",
        "Add exc_info to Report.",
    ] {
        none(preview(ticket, SOURCE));
    }
}

#[test]
fn preserve_normal_handling_by_default_and_run_finalization_before_propagating() {
    let revised = change(FLAG, HANDLE);
    assert!(revised.contains("stream, raise_on_error=False, **options)"));
    assert!(revised.contains("if raise_on_error:\n            raise\n        result = err"));
    assert!(revised.contains("finally:\n        stream.flush()\n    return result"));
    let managed = HANDLE.replace("    stream.flush()", "    finally:\n        stream.flush()");
    let guarded = change("Add capture_errors flag on render()", &managed);
    assert_eq!(guarded.matches("finally:").count(), 1);
    assert!(guarded.contains("capture_errors=True, **options"));
    assert!(guarded.contains("if not capture_errors:"));
}

#[test]
fn decline_rebinding_mixed_cleanup_and_ambiguous_handlers() {
    for (a, b) in [
        ("Exception as err", "ValueError as err"),
        (
            "except Exception as err:",
            "except Exception as exc:\n        pass\n    except Exception as err:",
        ),
        ("result = err", "raise"),
        ("def render", "Exception = Other\ndef render"),
        ("**options):", "raise_on_error, **options):"),
        ("stream.flush()", "stream.flush()\n    something()"),
        ("stream.flush()", "get_stream().flush()"),
        ("result = err", "result = err\n        raise"),
        ("def render", "@wrapped\ndef render"),
    ] {
        none(preview(FLAG, &HANDLE.replace(a, b)));
    }
    none(preview(FLAG, &format!("{HANDLE}\n{HANDLE}")));
}

#[test]
fn bind_the_diagnostic_only_inside_handlers_feeding_the_result() {
    let src="import sys\nclass Receipt:\n    def __init__(self, fault):\n        self.fault = fault\n\ndef run(f):\n    fault = None\n    try:\n        f()\n    except Exception as e:\n        fault = e\n    return Receipt(fault=fault)\n";
    let ticket = "Add exc_info to Receipt.";
    let after = change(ticket, src);
    assert!(after.contains("exc_info = None\n    try:"));
    assert!(after.contains("fault = e\n        exc_info = sys.exc_info()"));
    for (a, b) in [
        ("import sys", "import bogus as sys"),
        ("import sys", "import sys\nsys = None"),
        ("    fault = None", "    exc_info = 4\n    fault = None"),
        ("fault = e", "other = e"),
        ("fault = e", "return"),
        ("except Exception as e:", "except Exception:"),
    ] {
        none(preview(ticket, &src.replace(a, b)));
    }
}
