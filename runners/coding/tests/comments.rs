use ocelot_code::{propose, Proposal, Request, Snapshot};

const SOURCE: &str =
    "def send(item):\n    # Check the item.\n    # Keep this line.\n    store(item)\n";
const CHANGE: &str =
    "Revise comment above store in send from `Check the item.` to `Save the item.`.";

fn ask(input: &str, instructions: &str) -> Proposal {
    propose(&Request {
        instructions: instructions.into(),
        sources: vec![Snapshot {
            path: "orders.py".into(),
            text: input.into(),
        }],
    })
}

#[test]
fn locate_the_standalone_call_before_matching_an_attached_line() {
    let answer = ask(SOURCE, CHANGE);
    assert_eq!(answer.status, "proposed", "{:?}", answer.reason);
    let after = answer.revisions[0].updated.as_ref().unwrap();
    assert_eq!(after, &SOURCE.replace("Check the", "Save the"));
    assert_eq!(ask(after, CHANGE).status, "already_satisfied");
    for input in [
        SOURCE.replace("    store(", "\n    store("),
        SOURCE.replace("# Check", "# Other"),
        SOURCE.replace("store(", "return store("),
        SOURCE.replace("Keep this line.", "Check the item."),
        SOURCE.replace("Keep this line.", "Save the item."),
        format!("{SOURCE}    store(item)\n"),
        format!("{SOURCE}\ndef send(item):\n    store(item)\n"),
        SOURCE.replace("# Check", "item = 1  # Check"),
        SOURCE.replace("    # Check", "    return\n    # Check"),
    ] {
        let result = ask(&input, CHANGE);
        assert!(
            result.patch.is_empty() && result.revisions.is_empty(),
            "{input}"
        );
    }
}

#[test]
fn do_not_convert_prose_into_an_annotation_or_remove_a_directive() {
    for annotation in [
        "noqa",
        "type: ignore",
        "fmt off",
        "x = action()",
        "# more",
        "a\\bcd",
    ] {
        for (source, plan) in [
            (
                SOURCE.to_string(),
                CHANGE.replace("Save the item.", annotation),
            ),
            (
                SOURCE.replace("Check the item.", annotation),
                CHANGE.replace("Check the item.", annotation),
            ),
        ] {
            let answer = ask(&source, &plan);
            assert_eq!(answer.status, "needs_clarification", "{plan}");
            assert!(answer.revisions.is_empty() && answer.patch.is_empty());
        }
    }
}
