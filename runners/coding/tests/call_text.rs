//! Literal call arguments are selected by structure, never by old wording.
use ocelot_code::{
    discovery::{discover, Search},
    Proposal, Snapshot,
};

const EDIT: &str = r#"Set title on ui.card in paint to "Ready to ship."."#;

fn run(plan: &str, sources: &[(&str, &str)]) -> Proposal {
    discover(Search {
        ticket: plan.into(),
        instructions: None,
        sources: sources
            .iter()
            .map(|&(path, text)| Snapshot {
                path: path.into(),
                text: text.into(),
            })
            .collect(),
    })
    .unwrap()
    .proposal
}

fn check(plan: &str, before: &str, after: &str) -> Proposal {
    let apply = |source: &str| run(plan, &[("page.py", source)]);
    let first = apply(before);
    assert_eq!(first.status, "proposed", "{:?}", first.reason);
    assert_eq!(first.revisions[0].updated.as_deref(), Some(after));
    let again = apply(after);
    assert_eq!(again.status, "already_satisfied", "{:?}", again.reason);
    assert!(again.patch.is_empty() && again.revisions.iter().all(|r| r.updated.is_none()));
    first
}

fn decline(plan: &str, sources: &[(&str, &str)], reason: &str) {
    let answer = run(plan, sources);
    assert_eq!(answer.status, "needs_clarification", "{}", answer.patch);
    assert!(
        answer.reason.as_deref().is_some_and(|v| v.contains(reason)),
        "{:?}",
        answer.reason
    );
    assert!(answer.patch.is_empty() && answer.revisions.is_empty());
}

#[test]
fn selects_only_the_enclosing_callable_and_preserves_comments_and_endings() {
    let before = "def paint(ui):
    def extra():
        return ui.card(title='inner')
    class Nested:
        item = ui.card(title='inner')
    build = lambda: ui.card(title='later')
    return ui.card('one', title = 'old', body=\"old\")  # keep

def elsewhere(ui):
    return ui.card(title='old')
"
    .replace('\n', "\r\n");
    let plan = format!("{EDIT}\nSet body on ui.card in paint to \"Eddy's order!\".");
    let after = before
        .replace("title = 'old'", "title = 'Ready to ship.'")
        .replace("body=\"old\"", "body=\"Eddy's order!\"");
    let out = check(&plan, &before, &after);
    let facts: Vec<_> = out.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|n| n["type"] == "CodeCallText")
        .map(|n| &n["attrs"])
        .collect();
    assert_eq!(facts.len(), 4);
    assert_eq!(facts[0]["line"], "7");
    assert_eq!(facts[0]["keyword"], "title");
    assert_ne!(facts[0]["value_sha256"], facts[0]["requested_sha256"]);
    assert_eq!(facts[0]["requested_sha256"], facts[2]["value_sha256"]);
    assert_eq!(facts[3]["status"], "satisfied");
}

#[test]
fn quote_and_escape_the_requested_text_without_interpreting_it() {
    let before = "def paint(ui):\n    ui.card(title='a' \"b\")\n";
    let after = r#"def paint(ui):
    ui.card(title='Renée said "it\'s C:\\bin".')
"#;
    check(
        r#"Set title on ui.card in paint to `Renée said "it's C:\bin".`."#,
        before,
        after,
    );
    check(
        r#"Set title on ui.card in paint to "'); go(); ('"."#,
        before,
        "def paint(ui):\n    ui.card(title='\\'); go(); (\\'')\n",
    );
}

#[test]
fn wraps_on_spaces_and_preserves_existing_segments_for_the_same_value() {
    let before = "def paint(ui):\n    ui.card(\n        title='old',\n    )\n";
    let text = "A request to carry  two parcels down 1 Orchard Lane using the second entrance.";
    let plan = format!("Set title on ui.card in paint to \"{text}\".");
    let after = "def paint(ui):\n    ui.card(\n        title=('A request to carry  two parcels down 1 Orchard Lane using the '\n               'second entrance.'),\n    )\n";
    check(&plan, before, after);
    let other = before.replace("'old'", "('Ready'  \" to ship.\")");
    let result = run(EDIT, &[("page.py", &other)]);
    assert_eq!(result.status, "already_satisfied");
    assert!(result.patch.is_empty());
}

#[test]
fn keep_ties_even_when_one_value_is_dynamic_or_missing() {
    let file = "def paint(ui):\n    ui.card(title='old')\n";
    for arg in ["title=load()", "**options", "body='other'"] {
        let second = format!("def paint(ui):\n    ui.card({arg})\n");
        decline(
            EDIT,
            &[("a.py", file), ("b.py", &second)],
            "ambiguous source",
        );
        let same = format!("{file}    ui.card({arg})\n");
        decline(EDIT, &[("a.py", &same)], "ambiguous call");
    }
    let other = "def paint(ui):\n    ui.note(title='old')\n";
    let out = run(EDIT, &[("a.py", other), ("b.py", file)]);
    assert_eq!(out.status, "proposed", "{:?}", out.reason);
    assert_eq!(out.revisions[0].path, "b.py");
}

#[test]
fn decline_changes_that_need_more_than_plain_literal_knowledge() {
    for value in [
        "lookup()",
        "note",
        "r'old'",
        "b'old'",
        "f'{x}'",
        "'''old'''",
        "'one' + 'two'",
        "'a\\nb'",
        "('one' # retained\n        'two')",
        "('one',)",
    ] {
        let file = format!("def paint(ui):\n    ui.card(title={value})\n");
        decline(
            EDIT,
            &[("a.py", &file)],
            if value.contains('\\') {
                "escape"
            } else {
                "plain string"
            },
        );
    }
    for (args, reason) in [
        ("**data", "unpacking"),
        ("title='old', **stuff", "unpacking"),
        ("body='old'", "no matching keyword"),
        ("title='old',title='new'", "ambiguous keyword"),
    ] {
        let file = format!("def paint(ui):\n    ui.card({args})\n");
        decline(EDIT, &[("a.py", &file)], reason);
    }
}

#[test]
fn refuse_hidden_calls_and_conflicting_requests_without_a_partial_diff() {
    for line in [
        "def inner(): ui.card(title='old')",
        "lambda: ui.card(title='old')",
        "[ui.card(title='old') for x in orders]",
        "ui.cardboard(title='old')",
    ] {
        let file = format!("def paint(ui):\n    {line}\n");
        decline(EDIT, &[("a.py", &file)], "no source");
    }
    let file = "def paint(ui):\n    ui.card(title='old')\n";
    let conflict = format!("{EDIT}\nSet title on ui.card in paint to \"other\".");
    decline(&conflict, &[("a.py", file)], "did not hold");
    let bad = format!("{EDIT}\nSet title on ui.card in paint to \"tab\there\".");
    decline(&bad, &[("a.py", file)], "control");
    let dead = "def paint(ui):\n    return\n    ui.card(title='old')\n";
    decline(EDIT, &[("a.py", dead)], "unreachable");
}
