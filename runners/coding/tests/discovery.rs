use ocelot_code::{
    discovery::{discover, Discovery, Search},
    Snapshot,
};

const GOAL: &str = "Report duration as seconds alongside name in snapshot.";
const DATA: &str = "def snapshot(name, duration):\n    return {'name': name}\n";

fn trial(ticket: &str, instructions: Option<&str>, files: &[(&str, &str)]) -> Discovery {
    discover(Search {
        ticket: ticket.to_owned(),
        instructions: instructions.map(str::to_owned),
        sources: files
            .iter()
            .map(|(path, text)| Snapshot {
                path: path.to_string(),
                text: text.to_string(),
            })
            .collect(),
    })
    .unwrap()
}

fn blocked(d: Discovery, reason: &str) {
    let p = d.proposal;
    assert_eq!(p.status, "needs_clarification");
    assert!(
        p.reason.as_ref().unwrap().contains(reason),
        "{:?}",
        p.reason
    );
    assert!(p.patch.is_empty() && p.revisions.is_empty());
    assert!(p.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .all(|n| n["type"] != "CodeProposal"));
}

#[test]
fn binding_checks_the_whole_corpus_independently_of_the_search_limit() {
    let names: Vec<_> = (0..20)
        .map(|i| format!("duration/snapshot/name{i}.py"))
        .collect();
    let mut files: Vec<_> = names
        .iter()
        .map(|n| {
            (
                n.as_str(),
                "# Report duration as seconds alongside name in snapshot.\n",
            )
        })
        .collect();
    files.push(("app.py", DATA));
    let d = trial(GOAL, None, &files);
    assert_eq!(d.files, 21);
    assert_eq!(d.leads.len(), 10);
    assert!(d.leads.iter().all(|lead| lead.path != "app.py"));
    assert_eq!(d.proposal.status, "proposed");
    let rev = &d.proposal.revisions[0];
    assert_eq!(rev.path, "app.py");
    let text = rev.updated.as_ref().unwrap();
    assert!(text.contains("'seconds': duration"));
    files.reverse();
    let again = trial(GOAL, None, &files);
    assert_eq!(again.corpus_sha256, d.corpus_sha256);
    assert_eq!(again.proposal.native_graph, d.proposal.native_graph);
    files[0].1 = text;
    let checked = trial(GOAL, None, &files);
    assert_eq!(checked.proposal.status, "already_satisfied");
    assert_ne!(checked.corpus_sha256, d.corpus_sha256);
    files.push(("z.py", DATA));
    blocked(trial(GOAL, None, &files), "ambiguous source");
}

#[test]
fn a_named_operand_can_distinguish_a_test_double_but_difficulty_cannot() {
    let double = "def snapshot(name):\n    return {'name': name}\n";
    let files = [("live.py", DATA), ("test.py", double)];
    let d = trial(GOAL, None, &files);
    assert_eq!(d.proposal.revisions[0].path, "live.py");
    let other = "def snapshot(duration):\n    return {'name': 1, **extras}\n";
    let both = [("live.py", DATA), ("test.py", other)];
    blocked(trial(GOAL, None, &both), "ambiguous");
    let named = trial(
        GOAL,
        Some("In live.py\nExpose duration as seconds after name in snapshot."),
        &both,
    );
    assert_eq!(named.proposal.status, "proposed");
    blocked(
        trial("In stale.py\nInstall pywidget only on Linux.", None, &both),
        "no supplied source",
    );
}

#[test]
fn unknown_clauses_and_unprovable_competitors_block_the_whole_plan() {
    let mut files = [("a.py", DATA), ("b.py", "def stale(")];
    assert_eq!(trial(GOAL, None, &files).proposal.status, "proposed");
    for ticket in [
        format!("{GOAL}\nRemove slow calls too."),
        format!("{GOAL} Leave all names alone."),
    ] {
        blocked(trial(&ticket, None, &files), "supported change");
    }
    files[1].1 = "def snapshot(duration,";
    blocked(trial(GOAL, None, &files), "syntax error");
    blocked(
        trial("Watch supplied files on push.", None, &files),
        "name each input",
    );
    blocked(
        trial(
            "In b.py\nRun supplied tests alongside tests/peer.py in CI.",
            None,
            &files,
        ),
        "name each input",
    );
}

#[test]
fn discovery_can_compose_demonstrations_and_select_different_languages() {
    let input = "Teach fee from `gross(item)` to `net(item)` varying item.\nApply fee in bill.\nApply fee in invoice.";
    let files = [
        ("a.js", "function invoice(order) { return gross(order); }"),
        ("b.py", "def bill(user):\r\n    return gross(user)\r\n"),
        ("other.py", "# placeholder\n"),
    ];
    let d = trial("Quote both customers at the net rate.", Some(input), &files);
    assert_eq!(d.proposal.status, "proposed", "{:?}", d.proposal.reason);
    assert_eq!(d.proposal.revisions.len(), 2);
    assert_eq!(
        d.proposal.revisions[1].updated.as_deref(),
        Some("def bill(user):\r\n    return net(user)\r\n")
    );
    assert!(d.proposal.patch.contains("net(order)"));
    assert!(!d.proposal.native_graph.to_string().contains("placeholder"));
}

#[test]
fn unrelated_prose_returns_ranked_leads_and_no_authority() {
    let files = [
        ("b.py", "# unrelated\n"),
        ("a.py", "# Budget\ndef recalcTotals(): pass\n"),
    ];
    let d = trial("Investigate recalc_totals and budget drift.", None, &files);
    assert_eq!(d.leads[0].line, Some(2));
    assert_eq!(d.leads[0].path, "a.py");
    assert_eq!(d.leads[0].terms, ["budget", "recalc", "totals"]);
    blocked(d, "before/after");
    let d = trial("It is the.", None, &files);
    assert!(d.leads.is_empty());
    blocked(d, "supported change");
}

#[test]
fn validates_the_corpus_before_selecting_any_subset() {
    for path in ["../unsafe.py", "a.py", "unknown.txt", ".git/a.py"] {
        let sources = ["a.py", path]
            .iter()
            .map(|s| Snapshot {
                path: s.to_string(),
                text: DATA.into(),
            })
            .collect();
        assert!(discover(Search {
            ticket: GOAL.into(),
            instructions: None,
            sources
        })
        .is_err());
    }
}

#[test]
fn grouped_declarations_select_one_source_without_relying_on_editability() {
    let text = format!("{DATA}\ndef persist():\n    pass\n");
    let wrong = "def persist():\n    pass\n\ndef snapshot():\n    pass\n";
    let cmd = format!("In file declaring snapshot and persist.\n{GOAL}");
    let result = trial(
        &cmd,
        None,
        &[
            ("impl.py", &text),
            ("fixture.py", DATA),
            ("calls.py", "def persist():\n    snapshot()\n"),
        ],
    );
    assert_eq!(
        result.proposal.status, "proposed",
        "{:?}",
        result.proposal.reason
    );
    let rev = &result.proposal.revisions[0];
    assert_eq!(rev.path, "impl.py");
    assert_eq!(
        trial(
            &cmd,
            None,
            &[
                ("impl.py", rev.updated.as_deref().unwrap()),
                ("fixture.py", DATA)
            ]
        )
        .proposal
        .status,
        "already_satisfied"
    );
    blocked(
        trial(&cmd, None, &[("a.py", &text), ("b.py", wrong)]),
        "ambiguous source",
    );
    blocked(
        trial(
            &cmd,
            None,
            &[("a.py", DATA), ("b.py", "def persist(): pass\n")],
        ),
        "no source",
    );
    blocked(
        trial(
            &cmd.replace("and persist", "and snapshot"),
            None,
            &[("a.py", &text)],
        ),
        "duplicate",
    );
}

#[test]
fn workflow_scope_binds_only_a_literal_document_name_and_survives_replay() {
    let watch = "Watch \"specs/check.py\" on push and pull_request.";
    let command = format!("In workflow named \"Check formats\".\n{watch}");
    let triggers = "on:\n  push:\n    paths:\n      - 'src/**'\n  pull_request:\n    paths:\n      - 'src/**'\n";
    let decoy =
        format!("name: Other # Check formats\n{triggers}jobs:\n  job:\n    name: Check formats\n");
    for title in ["Check formats", "'Check formats'", "\"Check formats\""] {
        let wanted = format!("'name': {title}\n{triggers}");
        let files = [("first.yml", decoy.as_str()), ("other.yaml", &wanted)];
        blocked(trial(watch, None, &files), "ambiguous source");
        let result = trial(&command, None, &files);
        assert_eq!(
            result.proposal.status, "proposed",
            "{:?}",
            result.proposal.reason
        );
        let rev = &result.proposal.revisions[0];
        assert_eq!(rev.path, "other.yaml");
        let updated = rev.updated.as_deref().unwrap();
        assert_eq!(updated.matches("specs/check.py").count(), 2);
        assert_eq!(
            trial(
                "Which checks?",
                Some(&command),
                &[("first.yml", &decoy), ("moved.yml", updated)]
            )
            .proposal
            .status,
            "already_satisfied"
        );
    }
    blocked(trial(&command, None, &[("first.yml", &decoy)]), "no source");
}

#[test]
fn conflicting_workflow_names_withhold_the_whole_change() {
    let cmd = "In workflow named Audit.\nWatch \"checks/run.js\" on push.";
    let valid = "name: Audit\non:\n  push:\n    paths:\n      - 'src/**'\n";
    for other in ["name: Audit\n", "{name: Audit}\n"] {
        blocked(
            trial(cmd, None, &[("a.yml", valid), ("b.yml", other)]),
            "ambiguous source",
        );
    }
    for (other, reason) in [
        ("name: Audit\nname: Other\n", "duplicate top-level"),
        ("name: Other\n---\nname: Audit\n", "single-document"),
        ("name: &title Audit\n", "literal workflow name"),
        ("name: |\n  Audit\n", "literal workflow name"),
    ] {
        blocked(
            trial(cmd, None, &[("a.yml", valid), ("b.yml", other)]),
            reason,
        );
    }
}

#[test]
fn final_recheck_detects_new_contexts_emerging_across_scopes() {
    let text = format!("{DATA}\ndef persist():\n    pass\n");
    let command = concat!(
        "In file declaring snapshot and persist.\n",
        "Expose duration as seconds after name in snapshot.\n",
        "In b.py\n",
        "Teach companion block \u{60}{\"language\":\"python\",\"before\":\"seed()\",\"after\":\"def persist():\\n    pass\"}\u{60}.\n",
        "Adapt companion."
    );
    blocked(
        trial(
            "report missing metrics",
            Some(command),
            &[("a.py", &text), ("b.py", &format!("{DATA}\nseed()\n"))],
        ),
        "ambiguous source",
    );
}

#[test]
fn class_search_distinguishes_calls_from_definitions_and_keeps_uncertain_competitors() {
    let text = "class Queue:\n    def __init__(self):\n        self.count = 0\n    def put(self):\n        self.count += 1\n";
    let goal = "Track maximum of count after += as high in Queue.";
    let file = ("data.py", text);
    let import = "from data import Queue\nclass Example:\n    def make(self):\n        self.count = Queue(\n";
    let one = trial("Track a queue", Some(goal), &[file, ("other.py", import)]);
    assert_eq!(one.proposal.status, "proposed", "{:?}", one.proposal.reason);
    assert_eq!(one.proposal.revisions[0].path, "data.py");
    for broken in [
        "class Queue:\n    ???",
        "class   Queue(\n",
        "class \\\n   Queue(\n",
    ] {
        blocked(
            trial("Track a queue", Some(goal), &[file, ("other.py", broken)]),
            "syntax error",
        );
    }
    let competitor = text.replace("class Queue", "class   Queue");
    blocked(
        trial(
            "Track a queue",
            Some(goal),
            &[file, ("also.py", &competitor)],
        ),
        "ambiguous source",
    );
}

#[test]
fn follows_an_extracted_method_instead_of_an_unrelated_existing_name() {
    let source = include_str!("fixtures/warehouse.py");
    let other = "class Archive:\n    def _store(self, state):\n        return {'size': 1}\n";
    let plan =
        "Extract tail at before as _store repeating stamp with state live in Shelf.publish.\n\
                Expose state as state after size in _store.";
    let out = trial(
        "share the state writer",
        Some(plan),
        &[("other.py", other), ("shelf.py", source)],
    );
    let revisions = &out.proposal.revisions;
    assert_eq!(out.proposal.status, "proposed", "{:?}", out.proposal.reason);
    assert_eq!(revisions.len(), 1);
    assert_eq!(revisions[0].path, "shelf.py");
    let changed = revisions[0].updated.as_ref().unwrap();
    assert!(changed.contains("'size': size, 'state': state"));
    let again = trial(plan, None, &[("other.py", other), ("shelf.py", changed)]);
    assert_eq!(again.proposal.status, "already_satisfied");
    blocked(
        trial(plan, None, &[("other.py", source), ("shelf.py", source)]),
        "ambiguous",
    );
    // A fresh scope finds Archive._store in the parent, then both
    // definitions on the final pass. Refuse the entire plan.
    let restart = plan.replace('\n', "\nIn matching file.\n");
    blocked(
        trial(&restart, None, &[("other.py", other), ("shelf.py", source)]),
        "ambiguous",
    );
}
