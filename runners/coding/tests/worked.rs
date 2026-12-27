use ocelot_code::{propose, Proposal, Request, Snapshot};

fn edit(file: &str, code: &str, instruction: &str) -> Proposal {
    propose(&Request {
        instructions: instruction.into(),
        sources: vec![Snapshot {
            path: file.into(),
            text: code.into(),
        }],
    })
}

fn apply(file: &str, code: &str, instruction: &str) -> String {
    let first = edit(file, code, instruction);
    assert_eq!(first.status, "proposed", "{:?}", first.reason);
    assert_eq!(first.revisions.len(), 1);
    let revised = first.revisions[0].updated.as_ref().unwrap();
    let repeated = edit(file, revised, instruction);
    assert_eq!(
        repeated.status, "already_satisfied",
        "{:?}",
        repeated.reason
    );
    assert!(repeated.patch.is_empty());
    revised.clone()
}

fn decline(file: &str, code: &str, instruction: &str) {
    let answer = edit(file, code, instruction);
    assert_eq!(answer.status, "needs_clarification", "{}", answer.patch);
    assert!(answer.revisions.is_empty() && answer.patch.is_empty());
}

#[test]
fn distinct_arguments_keep_their_binding_and_their_indent() {
    let source =
        "def send(a, b):\n    notify(a, a)\n    if b:\n        notify(b, b)\n    notify(a, b)\n";
    let rule = "Repeat line 2 from `notify(a, a)` to `notify(a, a, echo=True)` at 2 matches.";
    for nl in ["\n", "\r\n"] {
        let source = source.replace('\n', nl);
        let result = apply("jobs.py", &source, rule);
        assert_eq!(
            result,
            source
                .replace("a, a)", "a, a, echo=True)")
                .replace("b, b)", "b, b, echo=True)")
        );
        assert_eq!(
            apply(
                "jobs.py",
                &source.replacen("a, a)", "a, a, echo=True)", 1),
                rule
            ),
            result
        );
        decline("jobs.py", &source, &rule.replace("at 2", "at 3"));
    }
}

#[test]
fn ignores_literal_text_and_different_receivers() {
    let source = r#"bus.post(first);
const text = 'bus.post(first);';
// bus.post(first);
other.post(first);
bus.post(second);
bus.post(late); // requires separate review
"#;
    let rule = "Repeat line 1 from `bus.post(first);` to `bus.emit(first);`.";
    let result = apply("bus.mjs", source, rule);
    assert_eq!(
        result,
        source
            .replacen("bus.post(", "bus.emit(", 1)
            .replace("bus.post(second)", "bus.emit(second)")
    );
    let python = "put('ñ')\nwords = '''\nput('ñ')\n'''\nput('ñ')\n";
    let change = "Repeat line 1 from `put('ñ')` to `put('π')`.";
    assert_eq!(
        apply("accent.py", python, change),
        "put('π')\nwords = '''\nput('ñ')\n'''\nput('π')\n"
    );
    decline("accent.py", python, &change.replace("line 1", "line 3"));
}

#[test]
fn qualified_prefix_only_crosses_complete_word_boundaries() {
    let code="fn dispatch(op: Task) {\n    match op {\n        Task::AudioPlay => {},\n        Task::AudioStop => {},\n        Task::AudiobookPlay => {},\n        Task::VideoStop => {},\n    }\n}\n";
    let rule = "Repeat line 3 from `Task::AudioPlay => {},` to `Task::LocalAudioPlay => {},`.";
    assert_eq!(
        apply("device.rs", code, rule),
        code.replace("::AudioP", "::LocalAudioP")
            .replace("::AudioS", "::LocalAudioS")
    );
}

#[test]
fn left_operand_of_a_continuation_can_disambiguate_a_duplicate() {
    let code = "def ready(row):\n    if (row.active and row.open\n        and row.flag in (1, 2)):\n        return True\n    if (row.open\n        and row.flag in (1, 2)):\n        return False\n";
    let rule = "Repeat line 3 from `and row.flag in (1, 2)):` to `and row.flag == 1):`.";
    decline("queue.py", code, rule);
}

const RECORDS: &str = r#"def changed(headers, west, east):
    saved = headers.get("west_order_id")
    if (type(headers.get("west_count")) is not int
        or headers.get("west_count") != 1
        or west.get("order_id") != saved
        or type(west.get("count")) is not int
        or west.get("count") != 1
        or type(east.get("count")) is not int
        or east.get("count") != 1
    ):
        raise ValueError("inconsistent")
"#;
const MOVE: &str = r#"Repeat line 4 from `or headers.get("west_count") != 1` to `or headers.get("west_count") != 124`."#;
#[test]
fn infer_a_peer_from_its_own_identity_and_type_checks() {
    let output = apply("parcel.py", RECORDS, MOVE);
    assert_eq!(output, RECORDS.replacen("!= 1", "!= 124", 2));
    let guarded = RECORDS.replace(
        "west_order_id\")",
        "west_order_id\") if isinstance(headers, dict) else None",
    );
    assert_eq!(
        apply("parcel.py", &guarded, MOVE),
        guarded.replacen("!= 1", "!= 124", 2)
    );
}

#[test]
fn no_join_when_the_witness_is_missing_ambiguous_or_inconsistent() {
    for (from, to) in [
        ("west_order_id", "other_order_id"),
        ("west_order_id", "west_other_id"),
        (
            "or west.get(\"order_id\") != saved",
            "or west.get(\"order_id\") != something",
        ),
        (
            "type(west.get(\"count\")) is not int",
            "type(west.get(\"count\")) is not str",
        ),
        ("west.get(\"count\") != 1", "west.get(\"count\") != 3"),
        (
            "or type(east",
            "or east.get(\"order_id\") != saved\n        or type(east",
        ),
        (
            "or type(east",
            "or west.get(\"count\") != 1\n        or type(east",
        ),
        ("saved = headers.get", "saved = headers.copy().get"),
        ("saved = headers.get", "saved = unused = headers.get"),
        ("headers, west", "headers, type, west"),
    ] {
        let damaged = RECORDS.replace(from, to);
        assert_ne!(damaged, RECORDS);
        decline("parcel.py", &damaged, MOVE);
    }
    for write in ["headers = {}", "saved = 0"] {
        let changed = RECORDS.replace("    if (", &format!("    {write}\n    if ("));
        decline("parcel.py", &changed, &MOVE.replace("line 4", "line 5"));
    }
}

#[test]
fn stale_invalid_or_unreplicated_requests_do_not_edit_the_example_in_isolation() {
    let rule = "Repeat line 1 from `emit(x)` to `sink(x)`.";
    for source in [
        "emit(x)\n",
        "emit(x)\nsink(x)\n",
        "emit(y)\nemit(x)\n",
        "emit(x)\n# emit(x)\n",
    ] {
        decline("code.py", source, rule);
    }
    for plan in [
        rule.replace("1", "0"),
        rule.replace("1", "19"),
        rule.replace("sink(x)", "sink("),
        rule.replace("sink(x)", "emit( x )"),
        rule.replace("sink(x)", "sink(x) # hi"),
    ] {
        decline("code.py", "emit(x)\nemit(x)\n", &plan);
    }
    decline("code.py", &"emit(x)\n".repeat(65), rule);
}

#[test]
fn do_not_change_a_local_binding_without_its_uses() {
    for (name, line, new) in [
        ("a.rs", "let tmp = collect();", "let first = collect();"),
        ("b.py", "tmp = collect()", "first = collect()"),
        ("c.mjs", "let tmp = collect();", "let first = collect();"),
    ] {
        let source = format!("{line}\n{line}\n");
        let instruction = format!("Repeat line 1 from `{line}` to `{new}`.");
        decline(name, &source, &instruction);
    }
}

#[test]
fn require_the_same_receiver_on_continued_operations() {
    let source = r#"fn examples() {
    reader
        .open()
        .expect("failure");
    writer.open()
        .expect("failure");
    reader.close()
        .expect("failure");
    if test {
        reader
            .open()
            .expect("failure");
    }
}
"#;
    let instruction = r#"Repeat line 4 from `.expect("failure");` to `.expect("reader open");`."#;
    let result = apply("ports.rs", source, instruction);
    assert_eq!(result.matches("reader open").count(), 2);
    assert!(result.contains("writer.open()\n        .expect(\"failure\");"));
    assert!(result.contains("reader.close()\n        .expect(\"failure\");"));
}

#[test]
fn ask_when_the_new_word_only_matches_some_functions() {
    let source = "def test_cold_storage():\n    mode = 'auto'\n\ndef test_colder():\n    mode = 'auto'\n\ndef test_start_cold():\n    mode = 'auto'\n";
    let change = "Repeat line 2 from `mode = 'auto'` to `mode = 'cold'`";
    let response = edit("checks.py", source, change);
    assert!(response
        .reason
        .unwrap()
        .contains("in functions matching cold"));
    assert!(response.patch.is_empty());
    let filtered = format!("{change} in functions matching cold at 2 matches.");
    let revised = apply("checks.py", source, &filtered);
    assert!(revised.contains("def test_colder():\n    mode = 'auto'"));
    assert_eq!(revised.matches("mode = 'cold'").count(), 2);
    decline(
        "checks.py",
        source,
        &format!("{change} in functions matching start."),
    );
    decline("checks.py", source, &format!("{change} at 2 matches."));
    let all = apply("checks.py", source, &format!("{change} at 3 matches."));
    assert_eq!(all.matches("mode = 'cold'").count(), 3);
}

#[test]
fn ask_before_using_an_ordered_prefix_in_other_statements() {
    let requested = r#"Repeat line 1 from `send([app, "run", "now", target])` to `send([app, "run", "soon", target])`"#;
    let source = r#"send([app, "run", "now", target])
batch = [app, "run",
         "now", *rest]
other([app, "wait", "now", target])
other([app, "run", key, "now"])
other([app, "run", "fast", "now"])
other([get(), "run", "now"])
data = {"app": "run", "now": "now"}
# [app, "run", "now"]
"#;
    let refusal = edit("run.py", source, requested);
    assert!(refusal
        .reason
        .unwrap()
        .contains("in matching lists at 2 matches"));
    let scoped = format!("{requested} in matching lists at 2 matches.");
    let result = apply("run.py", source, &scoped);
    assert_eq!(result, source.replacen("\"now\"", "\"soon\"", 2));
    assert_eq!(
        apply(
            "run.py",
            &source.replacen("\"now\"", "\"soon\"", 1),
            &scoped
        ),
        result
    );
    for suffix in [
        "in matching lists",
        "in matching lists at 3 matches",
        "in matching lists at 1 matches",
        "at 2 matches",
    ] {
        decline("run.py", source, &format!("{requested} {suffix}."));
    }
    decline(
        "run.py",
        &source.replace("batch = [app", "batch = [tmp"),
        &scoped,
    );
    decline(
        "run.py",
        source,
        &scoped.replace("\"soon\", target", "\"soon\", changed"),
    );
}

#[test]
fn require_literal_anchors_and_stable_positions_in_array_edits() {
    let js = r#"const args = [tool.main, 'go', 'next'];
run([tool.main, 'go', 'next', ...others]);
run([...tool.main, 'go', 'next']);
run([tool.main,, 'go', 'next']);
run([tool.main, 'go', /* later */ 'next']);
run([tool.other, 'go', 'next']);
"#;
    let change = "Repeat line 1 from `const args = [tool.main, 'go', 'next'];` to `const args = [tool.main, 'go', 'last'];` in matching lists at 2 matches.";
    let result = apply("tools.js", js, change);
    assert_eq!(result, js.replacen("'next'", "'last'", 2));
    for anchor in [
        "mode",
        "...opts",
        "getMode()",
        "'g\\x6f'",
        "'a', ...opts",
        "/* note */ 'go'",
    ] {
        decline(
            "tools.js",
            &js.replace("'go'", anchor),
            &change.replace("'go'", anchor),
        );
    }
    let rust = r#"fn invoke() {
    let args = [cmd, "go", "next"];
    call([cmd, "go", "next", tail]);
    call([cmd, "other", "next"]);
}
"#;
    let change = r#"Repeat line 2 from `let args = [cmd, "go", "next"];` to `let args = [cmd, "go", "last"];` in matching lists at 2 matches."#;
    let result = apply("cmd.rs", rust, change);
    assert_eq!(result, rust.replacen("\"next\"", "\"last\"", 2));
}

fn change(path: &str, original: &str, working: &str) -> ocelot_code::example::Change {
    let snapshot = |text: &str| Snapshot {
        path: path.into(),
        text: text.into(),
    };
    ocelot_code::example::Change {
        original: snapshot(original),
        working: snapshot(working),
        scope: None,
    }
}

#[test]
fn infer_a_single_change_without_losing_the_example_or_the_line_endings() {
    use ocelot_code::example::instruction;

    for (path, source) in [
        (
            "cmd.rs",
            "fn run() {\n    mark(\"ø\");\n    mark(\"ø\");\n}",
        ),
        (
            "tasks.mjs",
            "function act() {\n\tmark(\"ø\");\n\tmark(\"ø\");\n}\n",
        ),
        ("steps.py", "if True:\n    mark(\"ø\");\n    mark(\"ø\");\n"),
    ] {
        let source = source.replace('\n', "\r\n");
        let working = source.replacen('ø', "台", 1);
        let mut example = change(path, &source, &working);
        example.scope = Some("At 2 matches.".into());
        let plan = instruction(example).unwrap();
        assert_eq!(plan.line, 2);
        assert_ne!(plan.original_sha256, plan.working_sha256);
        assert_eq!(
            plan.instructions,
            "Repeat line 2 from `mark(\"ø\");` to `mark(\"台\");` at 2 matches."
        );
        let expected = source.replace('ø', "台");
        assert_eq!(apply(path, &working, &plan.instructions), expected);
        let result = edit(path, &working, &plan.instructions);
        assert_eq!(result.revisions[0].before, plan.working_sha256);
        assert_eq!(
            result
                .patch
                .lines()
                .filter(|s| s.starts_with('-') && !s.starts_with("---"))
                .count(),
            1
        );
    }
}

#[test]
fn reject_ambiguous_examples_instead_of_guessing_the_developers_edit() {
    use ocelot_code::example::instruction;

    let source = "one()\ntwo()\n";
    let good = "one(1)\ntwo()\n";
    for bad in [
        source,
        "one(1)\ntwo(2)\n",
        "one(1)\n",
        "one(1)\ntwo()\n\n",
        "one()\n  two(2)\n",
        "one(1)\r\ntwo()\r\n",
        "one(1)\r\ntwo()\n",
        "one()\ntwo(2)",
        "one()\ntwo(`x`)\n",
        "one()\ntwo(\0)\n",
        "one()\ntwo(3) \n",
        "one()\n\n",
        "one()\ntwo(\t2)\n",
    ] {
        assert!(instruction(change("a.py", source, bad)).is_err(), "{bad:?}");
    }
    for file in ["a.yml", "../a.py", "a/.git/b.py"] {
        assert!(instruction(change(file, source, good)).is_err());
    }
    let mut different = change("a.py", source, good);
    different.working.path = "b.py".into();
    assert!(instruction(different).is_err());
    assert!(instruction(change("a.py", &"a".repeat(513), "b")).is_err());
    assert!(instruction(change("a.py", &"a".repeat(256 * 1024 + 1), "b")).is_err());
    for text in [
        "",
        "In b.py",
        "At 2 matches.\nIn b.py",
        "In functions matching `uses`.",
    ] {
        let mut example = change("a.py", source, good);
        example.scope = Some(text.into());
        assert!(instruction(example).is_err());
    }
}

#[test]
fn preserve_binding_mutability_and_confirm_mapping_entries_or_numeric_arguments() {
    let file = "fn one() {\n    let mut x = next();\n    let mut x = next();\n}\n";
    decline(
        "a.rs",
        file,
        "Repeat line 2 from `let mut x = next();` to `let x = next();` at 2 matches.",
    );
    let file = "function one() {\n  let x = next();\n}\nfunction two() {\n  let x = next();\n}\n";
    decline(
        "a.js",
        file,
        "Repeat line 2 from `let x = next();` to `const x = next();` at 2 matches.",
    );
    for (file, code, old, new) in [
        (
            "a.py",
            "a = {\n    'max': 5,\n}\nb = {\n    'max': 5,\n}\n",
            "'max': 5,",
            "'max': 7,",
        ),
        (
            "a.js",
            "open();\nwait(3);\nwait(3);\n",
            "wait(3);",
            "wait(5);",
        ),
        (
            "a.rs",
            "fn one() {\n    wait(3);\n    wait(3);\n}\n",
            "wait(3);",
            "wait(5);",
        ),
        (
            "a.rs",
            "fn a() { assert!(\n    wait(3),\n); assert!(\n    wait(3),\n); }\n",
            "wait(3),",
            "wait(5),",
        ),
        (
            "a.py",
            "start()\nwait(3.5)\nwait(3.5)\n",
            "wait(3.5)",
            "wait(5.5)",
        ),
    ] {
        let edit_line = format!("Repeat line 2 from `{old}` to `{new}`");
        let first = edit(file, code, &edit_line);
        assert!(
            first.reason.unwrap_or_default().contains("at 2 matches"),
            "{file} {code}"
        );
        assert_eq!(
            apply(file, code, &format!("{edit_line} at 2 matches.")),
            code.replace(old, new)
        );
    }
}

#[test]
fn a_closing_delimiter_does_not_select_the_expression_above_it() {
    for (file, source, old, new) in [
        (
            "jobs.py",
            "a = [\n    1,\n]\nb = [\n    2,\n]\n",
            "]",
            "] + extra",
        ),
        (
            "jobs.js",
            "a = [\n    1,\n];\nb = [\n    2,\n];\n",
            "];",
            "].sort();",
        ),
        (
            "jobs.rs",
            "fn one() {\n    send(\n        a,\n    );\n    send(\n        b,\n    );\n}\n",
            ");",
            ").finish();",
        ),
    ] {
        let n = if file.ends_with(".rs") { 4 } else { 3 };
        let plan = format!("Repeat line {n} from `{old}` to `{new}`");
        for scope in ["", " at 2 matches", &format!(" at lines {n} {}", n + 3)] {
            decline(file, source, &format!("{plan}{scope}."));
            decline(
                file,
                &source.replacen(old, new, 1),
                &format!("{plan}{scope}."),
            );
        }
        assert!(edit(file, source, &plan)
            .reason
            .unwrap()
            .contains("punctuation"));
    }
}

#[test]
fn choose_text_replacements_across_functions_by_line() {
    for (file, begin, end, old, new) in [
        (
            "status.py",
            "def check_F():",
            "",
            "show('draft')",
            "show('available')",
        ),
        (
            "status.js",
            "const check_F = () => {",
            "}\n",
            "show('draft');",
            "show('available');",
        ),
        (
            "status.rs",
            "fn check_F() {",
            "}\n",
            r#"assert!(s.contains("draft"));"#,
            r#"assert!(s.contains("available"));"#,
        ),
    ] {
        let unit = format!("{begin}\n    {old}\n{end}");
        let width = unit.lines().count();
        let source: String = ["a", "b", "c", "d"]
            .iter()
            .map(|v| unit.replace("_F", &format!("_{v}")))
            .collect();
        let first = 2 + width;
        let last = 2 + 3 * width;
        let plan = format!("Repeat line {first} from `{old}` to `{new}`");
        let scoped = format!("{plan} at lines {first} {last}.");
        let expected = source.replace(old, new).replacen(new, old, 1);
        let mut lines: Vec<_> = expected.lines().collect();
        let extra = format!("    {old}");
        lines[1 + 2 * width] = &extra;
        let expected = lines.join("\n") + "\n";
        let current = source.replacen(old, new, 2).replacen(new, old, 1);
        for input in [&source, &current] {
            let response = edit(file, input, &plan);
            assert_eq!(
                response.status, "needs_clarification",
                "{file} {:?}",
                response.reason
            );
            let reason = response.reason.unwrap();
            assert!(
                reason.contains("at lines") && reason.contains("at 4 matches"),
                "{reason}"
            );
            assert!(response.patch.is_empty());
            assert_eq!(apply(file, input, &scoped), expected);
            assert_eq!(
                apply(file, input, &format!("{plan} at 4 matches.")),
                source.replace(old, new)
            );
        }
        for bad in [
            format!("{first}"),
            format!("2 {last}"),
            format!("{first} {first}"),
            format!("{last} {first}"),
            format!("0 {first} {last}"),
            format!("{first} {}", last - 1),
            format!("{first} 1000000"),
            format!("{first} {last} at 2 matches"),
        ] {
            decline(file, &source, &format!("{plan} at lines {bad}."));
        }
    }
}

#[test]
fn selected_lines_keep_local_arguments_and_reject_shape_drift() {
    let source = "send(one)\nsend(two)\nhold(now)\nsend(three)\n";
    let plan = "Repeat line 1 from `send(one)` to `notify(one)` at lines 1 4.";
    let expected = "notify(one)\nsend(two)\nhold(now)\nnotify(three)\n";
    assert_eq!(apply("tasks.py", source, plan), expected);
    for sites in ["1, 4", "1,4"] {
        assert_eq!(
            apply("tasks.py", source, &plan.replace("1 4", sites)),
            expected
        );
    }
    for bad in ["1,,4", "1,4,", "1,2 4", "1, 1, 4", ",1,4", "1 4 2"] {
        decline("tasks.py", source, &plan.replace("1 4", bad));
    }
    decline(
        "tasks.py",
        &source.replace("send(three)", "save(three)"),
        plan,
    );
    decline("tasks.py", source, &plan.replace("1 4", "1 3 4"));
    decline("tasks.py", source, &plan.replace("1 4", "1 +4"));
    decline("tasks.py", source, &plan.replace("1 4", "1 04"));
    decline(
        "tasks.py",
        source,
        &plan.replace("1 4", "1 4 999999999999999999999999"),
    );
    decline(
        "parcel.py",
        &format!("{RECORDS}{}", RECORDS.replacen("changed", "next", 1)),
        &format!("{} at lines 4 15.", MOVE.trim_end_matches('.')),
    );
}
