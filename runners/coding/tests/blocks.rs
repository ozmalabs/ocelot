//! Examples are supplied as instructions. The editor has no task registry.
use ocelot_code::{propose, Proposal, Request, Snapshot};
use serde_json::{json, Value};

fn teach(name: &str, lesson: Value) -> String {
    let body = lesson.to_string().replace('\u{60}', "\\u0060");
    format!("Teach {name} block \u{60}{body}\u{60}.")
}

fn run(path: &str, text: &str, instructions: &str) -> Proposal {
    propose(&Request {
        instructions: instructions.into(),
        sources: vec![Snapshot {
            path: path.into(),
            text: text.into(),
        }],
    })
}

fn change(path: &str, original: &str, instructions: &str, expected: &str) {
    let proposal = run(path, original, instructions);
    assert_eq!(proposal.status, "proposed", "{:?}", proposal.reason);
    let revised = proposal.revisions[0].updated.as_ref().unwrap();
    assert_eq!(revised, expected);
    assert!(proposal.native_graph["edges"]
        .as_array()
        .unwrap()
        .iter()
        .any(|e| e["type"] == "agrees_with"));
    let next = run(path, revised, instructions);
    assert_eq!(next.status, "already_satisfied", "{:?}", next.reason);
    assert!(next.patch.is_empty());
}

fn reject(path: &str, source: &str, instructions: &str, expected: &str) {
    let result = run(path, source, instructions);
    assert_eq!(result.status, "needs_clarification", "{}", result.patch);
    assert!(result.revisions.is_empty() && result.patch.is_empty());
    let reason = result.reason.unwrap();
    assert!(
        reason.contains(expected),
        "expected {expected:?} in {reason:?}"
    );
}

fn guard() -> Value {
    json!({
        "language":"python",
        "before":"panel.send(packet, packet)",
        "after":"if ready(packet):\n    panel.send(packet, packet)",
        "also": {
            "before":"out.send(event, event)",
            "after":"if ready(event):\n    out.send(event, event)"
        },
        "exclude":["post.send(a, b)", "post.append(a, a)", "if ready(z):\n    post.send(z, z)"]
    })
}

fn in_flush(example: Value) -> String {
    format!("{}\nApply safe in flush.", teach("safe", example))
}

#[test]
fn infers_and_rechecks_repeated_names_without_crossing_function_boundaries() {
    let previous = "def flush():\r\n    def ignore():\r\n        log.send(x, x)\r\n    log.send(row, other)\r\n    log.send(row, row)\r\n";
    change(
        "notify.py",
        previous,
        &in_flush(guard()),
        &previous.replace(
            "log.send(row, row)",
            "if ready(row):\r\n        log.send(row, row)",
        ),
    );
}

#[test]
fn counts_mixed_and_already_satisfied_sites_in_source_order() {
    let source = "def flush():\n    log.send(a,a)\n    if ready(b):\n        store.send(b,b)\n";
    let lesson = in_flush(guard());
    reject("a.py", source, &lesson, "ambiguous");
    change(
        "a.py",
        source,
        &lesson.replace("flush.", "flush to 2 matches."),
        &source.replace("log.send(a,a)", "if ready(a):\n        log.send(a, a)"),
    );
}

#[test]
fn javascript_lesson_applies_to_an_anonymous_callback() {
    let lesson = teach(
        "report",
        json!({
            "language":"javascript",
            "before":"const state = get(value);\nshow(state);",
            "after":"const state = get(value);\nlog(\u{60}got ${state}\u{60});\nshow(state);",
            "vary":["value","state"]
        }),
    );
    let source = "btn.on('ready', obj => {\n  const view = get(obj); show(view);\n});\n";
    change("events.mjs", source, &format!("{lesson}\nAdapt report."),
        "btn.on('ready', obj => {\n  const view = get(obj);\n  log(\u{60}got ${view}\u{60});\n  show(view);\n});\n");
}

#[test]
fn rust_sequence_keeps_receiver_and_argument() {
    let lesson = teach(
        "finish",
        json!({
            "language":"rust",
            "before":"sink.write(entry);",
            "after":"sink.write(entry);\nsink.finish();",
            "vary":["sink", "entry"]
        }),
    );
    change(
        "audit.rs",
        "fn save() {\n    journal.write(event);\n}\n",
        &format!("{lesson}\nApply finish in save."),
        "fn save() {\n    journal.write(event);\n    journal.finish();\n}\n",
    );
}

#[test]
fn carried_subtree_including_comment_and_unusual_whitespace_remains_exact() {
    let lesson = in_flush(json!({
        "language":"python",
        "before":"return payload",
        "after":"return {**payload, 'ready': True}",
        "carry":{"payload":"dictionary"}
    }));
    let body = "{'lines': a,   # preserve\n            'hint':\"\"\"what\nif\"\"\"}";
    change(
        "x.py",
        &format!("def flush():\n    return {body}\n"),
        &lesson,
        &format!("def flush():\n    return {{**{body}, 'ready': True}}\n"),
    );
    reject(
        "x.py",
        "def flush():\n    return d\n",
        &lesson,
        "no matching",
    );
}

#[test]
fn refuses_inconsistent_examples_and_false_positives() {
    let source = "def flush():\n    log.send(a,a)\n";
    for after in [
        "if ready(event):\n    out.send(event, other)",
        "if ready(event):\n    out.announce(event, event)",
        "if ready(event):\n    out.send(event, 10)",
    ] {
        let mut lesson = guard();
        lesson["also"]["after"] = json!(after);
        reject("io.py", source, &in_flush(lesson), "consistent");
    }
    let mut lesson = guard();
    lesson["exclude"] = json!(["events.send(z, z)"]);
    reject("io.py", source, &in_flush(lesson), "excluded");
    for invalid in [
        json!({"language":"python","before":"return a","after":"return a","vary":["a"]}),
        json!({"language":"python","before":"return a","after":"return a","carry":{"a":"list"}}),
    ] {
        reject("io.py", source, &in_flush(invalid), "distinguish");
    }
}

#[test]
fn preserves_locals_and_rejects_unreachable_or_partly_commented_blocks() {
    let lesson = in_flush(json!({
        "language":"python",
        "before":"emit(value)",
        "after":"total = size(value)\nemit(value)",
        "vary":["value"]
    }));
    for source in [
        "def flush(total):\n    emit(blob)\n",
        "def flush():\n    emit(blob)\n    consume(total)\n",
        "def flush():\n    total = 0\n    emit(blob)\n",
    ] {
        reject("io.py", source, &lesson, "conflicts");
    }
    reject(
        "io.py",
        "def flush():\n    emit(blob) # old\n",
        &lesson,
        "comment",
    );
    reject(
        "io.py",
        "def flush():\n    return\n    emit(blob)\n",
        &lesson,
        "unreachable",
    );
    reject(
        "io.js",
        "function flush() {\n  emit(blob);\n}\n",
        &lesson,
        "language",
    );
}

#[test]
fn rejects_a_later_substitution_even_if_both_postconditions_still_match() {
    let second = teach(
        "retarget",
        json!({
            "language":"python",
            "before":"if ready(a):\n    log.send(a, a)",
            "after":"if ready(b):\n    log.send(b, b)"
        }),
    );
    let lesson = format!("{}\n{second}\nApply retarget in flush.", in_flush(guard()));
    reject(
        "io.py",
        "def flush():\n    log.send(a,a)\n",
        &lesson,
        "changed the captured operands",
    );
}

#[test]
fn rejects_dropping_duplicating_or_widening_captures() {
    for after in ["write(other)", "write(record, record)"] {
        let lesson = in_flush(json!({
            "language":"python",
            "before":"append(record)",
            "after":after,
            "carry":{"record":"call"}
        }));
        reject("io.py", "def flush():\n    append(load())\n", &lesson, "");
    }
    let lesson = in_flush(json!({
        "language":"python",
        "before":"send(key)",
        "after":"record(key)",
        "carry":{"key":"anything"}
    }));
    reject("io.py", "def flush():\n    send(value)\n", &lesson, "carry");
}

#[test]
fn a_loop_can_change_its_input_while_keeping_the_entire_body() {
    let lesson = in_flush(json!({
        "language":"python",
        "before":"for entry in data[:cap]:\n    work",
        "after":"subset = sample(data, cap)\nfor entry in subset:\n    work",
        "vary":["entry", "data", "cap"],
        "carry":{"work":"block"}
    }));
    let source = "def flush():\n    for row in queue[:limit]:\n        print(row)\n        # Preserve this exactly.\n        if row.live:\n            write(row)\n";
    change(
        "io.py",
        source,
        &lesson,
        &source.replace(
            "for row in queue[:limit]:",
            "subset = sample(queue, limit)\n    for row in subset:",
        ),
    );
    reject(
        "io.py",
        &source.replace("for row", "subset = []\n    for row"),
        &lesson,
        "conflicts",
    );
    reject(
        "io.py",
        &source.replace("        ", "      "),
        &lesson,
        "no matching",
    );
    let mismatch = in_flush(json!({
        "language":"python", "before":"if ready():\n    work",
        "after":"if ready():\n    if ok():\n        work", "carry":{"work":"block"}
    }));
    reject("io.py", source, &mismatch, "indentation");
}

#[test]
fn braced_body_is_transferred_verbatim_in_javascript_and_rust() {
    for (ext, language, kind, source, old, new) in [
        (
            "mjs",
            "javascript",
            "statement_block",
            "function flush() {\n  if (active) { write(); /* gap */ end(); }\n}\n",
            "if (active) { work; }",
            "if (active && ready) { work; }",
        ),
        (
            "rs",
            "rust",
            "block",
            "fn flush() {\n    if active { write(); /* gap */ end(); }\n}\n",
            "if active { work; }",
            "if active && ready { work; }",
        ),
    ] {
        let lesson =
            in_flush(json!({"language":language,"before":old,"after":new,"carry":{"work":kind}}));
        change(
            &format!("example.{ext}"),
            source,
            &lesson,
            &source.replace("active", "active && ready"),
        );
    }
}

fn record_then_emit() -> (String, String) {
    let producer = teach(
        "measure",
        json!({
            "language":"python",
            "before":"row = fetch(key)",
            "after":"row = fetch(key)\nsize = len(row)",
            "vary":["row", "key"]
        }),
    );
    let consumer = teach(
        "emit",
        json!({
            "language":"python",
            "before":"report()",
            "after":"report(value, length)",
            "inputs":{"value":"measure.row","length":"measure.size"}
        }),
    );
    (producer, consumer)
}

#[test]
fn follows_identifiers_across_steps_and_rechecks_the_producer() {
    let (a, b) = record_then_emit();
    let instructions = format!("{a}\n{b}\nApply measure in flush.\nApply emit in flush.");
    for name in ["details", "snapshot", "live_data"] {
        let before = format!("def flush(request):\n    {name} = fetch(request)\n    report()\n");
        let after=format!("def flush(request):\n    {name} = fetch(request)\n    size = len({name})\n    report({name}, size)\n");
        change("io.py", &before, &instructions, &after);
        let graph = run("io.py", &before, &instructions).native_graph;
        let edges = graph["edges"].as_array().unwrap();
        let links: std::collections::BTreeSet<_> = edges
            .iter()
            .filter(|e| e["type"] == "uses_identifier")
            .map(|e| e["tgt"].as_u64().unwrap())
            .collect();
        assert_eq!(links.len(), 4); // independent reads and rechecks for each name
        let exported = graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|n| n["type"] == "CodeIdentifier")
            .map(|n| n["id"].as_u64().unwrap())
            .collect::<std::collections::BTreeSet<_>>();
        assert_eq!(links, exported);
        assert!(!graph.to_string().contains("measure.key"));
    }
}

#[test]
fn local_captures_are_rechecked_without_recording_their_spelling() {
    let source = "def flush():\n    outbox.send(private_data, private_data)\n";
    let proposal = run("notify.py", source, &in_flush(guard()));
    assert_eq!(proposal.status, "proposed", "{:?}", proposal.reason);
    assert!(proposal.patch.contains("ready(private_data)"));
    let graph = proposal.native_graph.to_string();
    assert!(graph.contains("agrees_with"));
    for absent in [
        "private_data",
        "outbox",
        "CodeIdentifier",
        "exports_identifier",
        "identifier_inputs",
    ] {
        assert!(!graph.contains(absent), "{absent} retained");
    }
}

#[test]
fn input_must_exist_earlier_on_the_same_source_and_match_if_already_present() {
    let (a, b) = record_then_emit();
    let source = "def flush():\n    card = fetch(order)\n    report()\n";
    let steps = format!("{a}\n{b}\nApply measure in flush.\nApply emit in flush.");
    reject(
        "a.py",
        source,
        &format!("{a}\n{b}\nApply emit in flush.\nApply measure in flush."),
        "earlier binding",
    );
    reject(
        "a.py",
        source,
        &steps.replace("measure.size", "measure.missing"),
        "earlier binding",
    );
    reject(
        "a.py",
        source,
        &steps.replace("Apply emit", "Apply measure in flush.\nApply emit"),
        "earlier binding",
    );
    reject(
        "a.py",
        &source.replace("report()", "report(wrong, size)"),
        &steps,
        "conflicts",
    );
    let scoped =
        format!("{a}\n{b}\nIn a.py\nApply measure in flush.\nIn b.py\nApply emit in flush.");
    let result = propose(&Request {
        instructions: scoped,
        sources: ["a.py", "b.py"]
            .into_iter()
            .map(|p| Snapshot {
                path: p.into(),
                text: source.into(),
            })
            .collect(),
    });
    assert!(result.reason.unwrap().contains("earlier binding"));
    assert!(result.patch.is_empty());
}

#[test]
fn a_parameter_can_be_a_required_input_but_an_unrelated_signature_cannot() {
    let invoke = teach(
        "notify",
        json!({"language":"javascript","before":"draw();",
        "after":"draw(chosen);","inputs":{"chosen":"render.theme"}}),
    );
    let source = "function render() {\n  draw();\n}\n";
    let use_lesson = format!("{invoke}\nApply notify in render.");
    reject("ui.js", source, &use_lesson, "earlier binding");
    change(
        "ui.js",
        source,
        &format!("Add parameter theme to render.\n{use_lesson}"),
        "function render(theme) {\n  draw(theme);\n}\n",
    );
}

#[test]
fn rejects_indented_siblings_even_if_tree_sitter_recovers_without_error() {
    let cmd = in_flush(guard());
    for source in [
        "def flush():\n    log.send(a,a)\n        after()\n",
        "def unrelated():\n    assert ok\n\n\n        unrelated()\n\ndef flush():\n    log.send(a,a)\n",
        "def flush():\n    log.send(a,a)\n\tlog(a)\n"
    ] {
        reject("a.py",source,&cmd,"indentation");
    }
    let good = "\u{feff}def ignore(x): return x\n\ndef flush():\n    x = (1 +\n               2)\n # comment\n    before(); other()\n    log.send(a,a)\n";
    change(
        "a.py",
        good,
        &cmd,
        &good.replace("log.send(a,a)", "if ready(a):\n        log.send(a, a)"),
    );
}

#[test]
fn offers_only_unique_identifier_choices_and_respects_an_explicit_count() {
    let source = "def a():\n    log.send(x,x)\n\ndef b():\n    log.send(y,y)\n";
    let original = format!("{}\nAdapt guard.", teach("guard", guard()));
    let ambiguous = run("io.py", source, &original);
    assert!(ambiguous
        .reason
        .unwrap()
        .contains("Adapt guard where packet is x."));
    let choices = ambiguous.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|n| n["type"] == "BlockChoice")
        .map(|n| n["attrs"]["instruction"].as_str().unwrap())
        .collect::<Vec<_>>();
    assert_eq!(
        choices,
        [
            "Adapt guard where packet is x.",
            "Adapt guard where packet is y."
        ]
    );
    let only_y = source.replace("log.send(y,y)", "if ready(y):\n        log.send(y, y)");
    change(
        "io.py",
        source,
        &original.replace("guard.", "guard where packet is y."),
        &only_y,
    );
    change(
        "io.py",
        source,
        &original.replace("guard.", "guard to 2 matches."),
        &only_y.replace("log.send(x,x)", "if ready(x):\n        log.send(x, x)"),
    );
    for (suffix, why) in [
        (" where packet is z.", "no matching"),
        (" where panel is log.", "ambiguous"),
        (" where send is x.", "varying"),
        (" to 3 matches.", "expected 3"),
        (" to 0 matches.", "match count"),
    ] {
        reject(
            "io.py",
            source,
            &format!("{}{suffix}", original.trim_end_matches('.')),
            why,
        );
    }
}

fn control(language: &str, after: &str) -> String {
    let before = if language == "python" {
        "emit(row)"
    } else {
        "emit(row);"
    };
    let lesson = teach(
        "emit",
        json!({"language":language, "before":before, "after":after, "vary":["row"]}),
    );
    format!("{lesson}\nAdapt emit.")
}

#[test]
fn refuses_module_level_dead_code_and_generated_control_without_a_target() {
    reject(
        "a.py",
        "raise RuntimeError()\nemit(x)\n",
        &control("python", "send(row)"),
        "unreachable",
    );
    reject(
        "a.js",
        "throw Error();\nemit(x);\n",
        &control("javascript", "send(row);"),
        "unreachable",
    );
    for after in ["return row", "if row:\n    break", "if row:\n    continue"] {
        reject(
            "a.py",
            "emit(x)\n",
            &control("python", after),
            "has no enclosing target",
        );
    }
    reject(
        "a.py",
        "class C:\n    emit(x)\n",
        &control("python", "return row"),
        "no enclosing",
    );
    reject(
        "a.mjs",
        "emit(x);\n",
        &control("javascript", "return row;"),
        "no enclosing",
    );
    reject(
        "a.py",
        "while flag:\n    def f():\n        emit(x)\n",
        &control("python", "if row:\n    break"),
        "no enclosing",
    );
    reject(
        "a.py",
        "for x in rows:\n    pass\nelse:\n    emit(x)\n",
        &control("python", "if row:\n    continue"),
        "no enclosing",
    );
}

#[test]
fn checks_control_context_on_the_file_instead_of_the_demo_fragment() {
    change(
        "a.cjs",
        "emit(x);\n",
        &control("javascript", "return row;"),
        "return x;\n",
    );
    change(
        "a.py",
        "for x in rows:\n    emit(x)\n",
        &control("python", "if row:\n    continue"),
        "for x in rows:\n    if x:\n        continue\n",
    );
    change(
        "a.js",
        "function* produce() {\n  emit(x);\n}\n",
        &control("javascript", "return row;"),
        "function* produce() {\n  return x;\n}\n",
    );
    change(
        "a.mjs",
        "for (const x of items) {\n  emit(x);\n}\n",
        &control("javascript", "if (row) break;"),
        "for (const x of items) {\n  if (x) break;\n}\n",
    );
}

#[test]
fn labelled_jumps_require_the_named_destination_in_javascript() {
    let loop_body = "outer: inner: while (active) {\n  emit(x);\n}\n";
    let alternate = "outer: {\n  emit(x);\n}\n";
    let next = control("javascript", "if (row) continue outer;");
    change(
        "a.mjs",
        loop_body,
        &next,
        &loop_body.replace("emit(x);", "if (x) continue outer;"),
    );
    reject("a.mjs", alternate, &next, "no enclosing");
    reject(
        "a.mjs",
        loop_body,
        &control("javascript", "if (row) break unknown;"),
        "no enclosing",
    );
    change(
        "a.mjs",
        alternate,
        &control("javascript", "if (row) break outer;"),
        &alternate.replace("emit(x);", "if (x) break outer;"),
    );
}

#[test]
fn goals_require_the_minimal_shared_chain_in_either_declaration_order() {
    let (producer, consumer) = record_then_emit();
    let sibling = teach(
        "audit",
        json!({
            "language":"python", "before":"log()", "after":"log(number)",
            "inputs":{"number":"measure.size"}
        }),
    );
    let source = "def flush():\n    records = fetch(customer)\n    report()\n    log()\n";
    let result = "def flush():\n    records = fetch(customer)\n    size = len(records)\n    report(records, size)\n    log(size)\n";
    for request in [
        format!("{producer}\n{consumer}\n{sibling}\nAchieve emit and audit in flush."),
        format!("Achieve audit and emit in flush.\n{sibling}\n{consumer}\n{producer}"),
    ] {
        change("m.py", source, &request, result);
        let graph = run("m.py", source, &request).native_graph;
        for (edge, expected) in [
            ("plans", 3),
            ("requests_step", 2),
            ("depends_on_step", 2),
            ("instantiates", 3),
        ] {
            assert_eq!(
                graph["edges"]
                    .as_array()
                    .unwrap()
                    .iter()
                    .filter(|e| e["type"] == edge)
                    .count(),
                expected
            );
        }
    }
}

#[test]
fn goals_refuse_ambiguous_absent_cyclic_or_unused_lessons_atomically() {
    let (p, c) = record_then_emit();
    let source = "def flush():\n    records = fetch(customer)\n    report()\n";
    let run = "Achieve emit in flush.";
    for (lessons, reason) in [
        (c.clone(), "one block lesson for measure"),
        (format!("{p}\n{p}\n{c}"), "one block lesson for measure"),
        (c.replace("measure.", "emit."), "cyclic"),
        (
            format!(
                "{}\n{c}",
                c.replace("Teach emit", "Teach measure")
                    .replace("measure.", "emit.")
            ),
            "cyclic",
        ),
        (
            format!("{p}\n{c}\n{}", teach("extra", guard())),
            "unused demonstration",
        ),
        (
            format!("{p}\n{c}").replace("measure.row", "measure.unknown"),
            "earlier binding",
        ),
    ] {
        reject("m.py", source, &format!("{lessons}\n{run}"), reason);
    }
    reject(
        "m.py",
        source,
        &format!("{p}\n{c}\nAchieve emit and emit."),
        "duplicate selector",
    );
    reject(
        "m.py",
        source,
        &format!("{p}\n{c}\nAchieve emit or measure in flush."),
        "separate operands",
    );
    reject(
        "m.py",
        source,
        "Teach v from \u{60}f(x)\u{60} to \u{60}g(x)\u{60} varying x.\nAchieve v in flush.",
        "block lesson",
    );
}

#[test]
fn implicit_dependencies_cannot_escape_the_selected_function() {
    let (p, c) = record_then_emit();
    let source = "def loop():\n    records = fetch(customer)\n\ndef flush():\n    report()\n";
    reject(
        "m.py",
        source,
        &format!("{p}\n{c}\nAchieve emit in flush."),
        "no matching statement",
    );
    let twice = source.replace(
        "    report()",
        "    records = fetch(customer)\n    report()",
    );
    reject(
        "m.py",
        &twice,
        &format!("{p}\n{c}\nAchieve emit."),
        "ambiguous",
    );
    change(
        "m.py",
        &twice,
        &format!("{p}\n{c}\nAchieve emit in flush."),
        &twice.replace("report()", "size = len(records)\n    report(records, size)"),
    );
}

#[test]
fn signatures_must_be_explicit_earlier_local_and_unambiguous() {
    let declare = "Add parameter theme to render.";
    let goal = format!(
        "{}\nAchieve notify in render.",
        teach(
            "notify",
            json!({"language":"javascript","before":"draw();","after":"draw(chosen);",
            "inputs":{"chosen":"render.theme"}})
        )
    );
    let source = "function render() {\n  draw();\n}\n";
    change(
        "ui.js",
        source,
        &format!("{declare}\n{goal}"),
        "function render(theme) {\n  draw(theme);\n}\n",
    );
    reject(
        "ui.js",
        source,
        &format!("{goal}\n{declare}"),
        "one block lesson for render",
    );
    reject(
        "ui.js",
        source,
        &format!("{declare}\n{declare}\n{goal}"),
        "ambiguous producer",
    );
    reject(
        "ui.js",
        source,
        &format!("{declare}\n{}\n{goal}", teach("render", guard())),
        "ambiguous producer",
    );
    let result = propose(&Request {
        instructions: format!("In one.js\n{declare}\nIn two.js\n{goal}"),
        sources: ["one.js", "two.js"]
            .into_iter()
            .map(|p| Snapshot {
                path: p.into(),
                text: source.into(),
            })
            .collect(),
    });
    assert!(result.patch.is_empty() && result.revisions.is_empty());
    assert!(result
        .reason
        .unwrap()
        .contains("one block lesson for render"));
}

#[test]
fn retry_only_a_derived_body_before_rechecking_the_identical_output() {
    for (path, lang, kind, source, old, new, statement, replacement) in [
        (
            "a.py",
            "python",
            "block",
            "def flush():\r\n    if live:\r\n        store()\r\n",
            "if live:\n    action",
            "if live and ready:\n    action",
            "store()",
            "save()",
        ),
        (
            "b.js",
            "javascript",
            "statement_block",
            "function flush() {\n  if (live) {\n    store();\n  }\n}\n",
            "if (live) { action; }",
            "if (live && ready) { action; }",
            "store();",
            "save();",
        ),
        (
            "c.rs",
            "rust",
            "block",
            "fn flush() {\n  if live {\n    store();\n  }\n}\n",
            "if live { action; }",
            "if live && ready { action; }",
            "store();",
            "save();",
        ),
    ] {
        let outer = teach(
            "frame",
            json!({"language":lang,"before":old,"after":new,"carry":{"action":kind}}),
        );
        let inner = teach(
            "send",
            json!({"language":lang,"before":statement,"after":replacement}),
        );
        let lessons = format!("{outer}\n{inner}");
        let request = format!("{lessons}\nAchieve frame and send in flush.");
        let expected = source
            .replace(
                "live",
                if lang == "python" {
                    "live and ready"
                } else {
                    "live && ready"
                },
            )
            .replace("store", "save");
        change(path, source, &request, &expected);
        let graph = run(path, source, &request).native_graph;
        let nodes = graph["nodes"].as_array().unwrap();
        let repair = nodes
            .iter()
            .find(|n| n["type"] == "CodeReschedule")
            .unwrap();
        assert_eq!(repair["attrs"]["from"], "1");
        assert_eq!(repair["attrs"]["to"], "2");
        assert_ne!(
            repair["attrs"]["before_sha256"],
            repair["attrs"]["recheck_sha256"]
        );
        assert_eq!(
            nodes.iter().filter(|n| n["type"] == "CodeProposal").count(),
            1
        );
        let manual = format!("{lessons}\nApply send in flush.\nApply frame in flush.");
        change(path, source, &manual, &expected);
        for steps in [
            "Apply frame in flush.\nApply send in flush.",
            "Achieve frame in flush.\nAchieve send in flush.",
            "Achieve frame in flush.\nApply send in flush.",
        ] {
            let first = format!("{lessons}\n{steps}");
            reject(path, source, &first, "changed the captured operands");
            assert!(!run(path, source, &first)
                .native_graph
                .to_string()
                .contains("CodeReschedule"));
        }
    }
}

#[test]
fn a_carried_body_cannot_move_past_its_consumer_or_hide_a_rebound_name() {
    let outer = teach(
        "frame",
        json!({"language":"python",
        "before":"if enabled:\n    work", "after":"switch = enabled\nif switch:\n    work",
        "carry":{"work":"block"}}),
    );
    let inner = teach(
        "send",
        json!({"language":"python","before":"store()","after":"save(flag)",
        "inputs":{"flag":"frame.switch"}}),
    );
    let source = "def flush():\n    if enabled:\n        store()\n";
    let request = format!("{outer}\n{inner}\nAchieve send in flush.");
    reject("m.py", source, &request, "changed the captured operands");
    assert!(!run("m.py", source, &request)
        .native_graph
        .to_string()
        .contains("CodeReschedule"));

    let outer = teach(
        "frame",
        json!({"language":"python",
        "before":"if enabled:\n    work", "after":"if enabled and ready:\n    work",
        "vary":["enabled"], "carry":{"work":"block"}}),
    );
    let inner = teach(
        "redirect",
        json!({"language":"python",
        "before":"if enabled and ready:\n    store()", "after":"if other and ready:\n    save()"}),
    );
    let request = format!("{outer}\n{inner}\nAchieve frame and redirect in flush.");
    reject("m.py", source, &request, "changed the captured operands");
    assert!(!run("m.py", source, &request)
        .native_graph
        .to_string()
        .contains("CodeReschedule"));
}

#[test]
fn a_second_unresolved_body_change_ends_the_search_without_a_partial_patch() {
    let mut lessons = Vec::new();
    for (test, call) in [("live", "store"), ("waiting", "send")] {
        lessons.push(teach(test,json!({"language":"python",
            "before":format!("if {test}:\n    work"),"after":format!("if {test} and ready:\n    work"),
            "carry":{"work":"block"}})));
        lessons.push(teach(
            call,
            json!({"language":"python","before":format!("{call}()"),
            "after":format!("{call}(True)")}),
        ));
    }
    let request = format!(
        "{}\nAchieve live and waiting and store and send in flush.",
        lessons.join("\n")
    );
    let source = "def flush():\n    if live:\n        store()\n    if waiting:\n        send()\n";
    reject("m.py", source, &request, "changed the captured operands");
    let graph = run("m.py", source, &request).native_graph;
    assert_eq!(
        graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|n| n["type"] == "CodeReschedule")
            .count(),
        1
    );
}

#[test]
fn empty_demonstrated_lines_stay_empty_and_captured_whitespace_is_preserved() {
    let lesson = teach(
        "snapshot",
        json!({
            "language":"python","before":"def info(self):\n    body",
            "after":"def info(self):\n    body\n\ndef total(self):\n    return self.used",
            "carry":{"body":"block"}
        }),
    );
    let source="class View:\r\n    def info(self):\r\n        prepare()\r\n  \r\n        return fields\r\n";
    change(
        "view.py",
        source,
        &format!("{lesson}\nAdapt snapshot."),
        &format!("{source}\r\n    def total(self):\r\n        return self.used\r\n"),
    );
}

fn threshold() -> Value {
    json!({
        "language":"python",
        "before":"send(n)",
        "after":"if permitted(n):\n    send(n)",
        "vary":["n"],
        "guards":{"permitted":{"examples":[[4,1],[5,0]],"checks":[[0,1],[6,0]]}}
    })
}

const OUTBOX: &str = "def flush():\n    send(size)\n";

#[test]
fn fits_the_unique_inclusive_boundary_and_rebinds_the_operand() {
    let mut lesson = threshold();
    for (rows, test) in [
        (lesson["guards"]["permitted"].clone(), "size <= 4"),
        (
            json!({"examples":[[-5,1],[-6,0]],"checks":[[-7,0],[0,1]]}),
            "size >= -5",
        ),
    ] {
        lesson["guards"]["permitted"] = rows;
        let command = in_flush(lesson.clone());
        change(
            "box.py",
            OUTBOX,
            &command,
            &format!("def flush():\n    if ({test}):\n        send(size)\n"),
        );
        let result = run("box.py", OUTBOX, &command);
        for kind in ["GuardSearch", "GuardRule"] {
            assert!(result.native_graph["nodes"]
                .as_array()
                .unwrap()
                .iter()
                .any(|n| n["type"] == kind));
        }
    }
}

#[test]
fn learns_ordered_differences_and_spread_without_relying_on_builtins() {
    let source = "def flush(max, min, abs):\n    send(max, min, abs)\n";
    let lesson = json!({
        "language":"python",
        "before":"send(a, b, c)",
        "after":"if not late(a, b) or tight(a, b, c):\n    send(a, b, c)",
        "vary":["a","b","c"],
        "guards":{
            "late":{"examples":[[5,0,1],[4,0,0],[8,3,1],[7,3,0]],"checks":[[-10,-15,1],[1,2,0]]},
            "tight":{"examples":[[0,0,2,1],[1,0,3,0],[2,0,1,1],[0,3,1,0],[0,2,0,1],[3,1,0,0],
                [0,1,2,1],[3,0,1,0],[1,2,0,1],[0,1,3,0],[2,1,0,1],[1,3,0,0]],
                "checks":[[9,11,10,1],[11,8,8,0]]}
        }
    });
    change("box.py", source, &in_flush(lesson),
        "def flush(max, min, abs):\n    if not (max - min >= 5) or (-2 <= max - min <= 2 and -2 <= max - abs <= 2 and -2 <= min - abs <= 2):\n        send(max, min, abs)\n");
}

#[test]
fn an_unlabeled_question_separates_bounds_even_when_checks_would_break_the_tie() {
    for check in [json!([5, 0]), json!([5, 1]), json!([0, 1])] {
        let mut lesson = threshold();
        lesson["guards"]["permitted"] = json!({"examples":[[4,1],[6,0]],"checks":[check]});
        let command = in_flush(lesson);
        reject("box.py", OUTBOX, &command, "Should [5] be accepted?");
        let graph = run("box.py", OUTBOX, &command).native_graph;
        assert!(graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .any(|n| n["type"] == "GuardQuestion"));
        assert!(!graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .any(|n| n["type"] == "GuardRule"));
    }
    let mut lesson = threshold();
    lesson["after"] = json!("if permitted(n, m):\n    send(n)");
    lesson["guards"]["permitted"] = json!({"examples":[[4,4,1],[5,5,0]],"checks":[[4,5,1]]});
    reject("box.py", OUTBOX, &in_flush(lesson), "ambiguous guard");
}

#[test]
fn counterexamples_or_malformed_observations_prevent_any_edit() {
    for (rows, reason) in [
        (
            json!({"examples":[[4,1],[5,0]],"checks":[[0,0]]}),
            "checks refute permitted at row 1",
        ),
        (
            json!({"examples":[[4,1],[5,0],[6,1]],"checks":[[0,1]]}),
            "no integer guard",
        ),
        (
            json!({"examples":[[4,0],[5,0]],"checks":[[0,1]]}),
            "both accepted and rejected",
        ),
        (
            json!({"examples":[[4,1],[5,0]],"checks":[[4,1]]}),
            "distinct rows",
        ),
        (
            json!({"examples":[[4,1],[4,0]],"checks":[[5,0]]}),
            "distinct rows",
        ),
        (
            json!({"examples":[[4,1],[5,2]],"checks":[[0,1]]}),
            "distinct rows",
        ),
        (
            json!({"examples":[[4,1],[5,0]],"checks":[[0]]}),
            "distinct rows",
        ),
        (
            json!({"examples":[[4,1],[5,0]],"checks":[]}),
            "separate checks",
        ),
        (
            json!({"examples":[[4,1],[5,0]],"checks":[[0,1]], "extra":1}),
            "invalid block example",
        ),
    ] {
        let mut lesson = threshold();
        lesson["guards"]["permitted"] = rows;
        reject("box.py", OUTBOX, &in_flush(lesson), reason);
    }
}

#[test]
fn guard_markers_are_unique_calls_in_boolean_contexts_with_bare_operands() {
    for (expression, reason) in [
        ("permitted(n, n)", "distinct identifiers"),
        ("permitted(3)", "distinct identifiers"),
        ("permitted(size())", "distinct identifiers"),
        ("permitted(n + 1)", "distinct identifiers"),
        ("permitted(n, # note\n    )", "distinct identifiers"),
        ("ready(permitted(n))", "direct call"),
        ("permitted(n) == 0", "direct call"),
        ("permitted(n) and permitted(n)", "ambiguous guard marker"),
        ("x.permitted(n)", "direct call"),
        ("unknown(n)", "no matching guard marker"),
    ] {
        let mut lesson = threshold();
        lesson["after"] = json!(format!("if {expression}:\n    send(n)"));
        reject("box.py", OUTBOX, &in_flush(lesson), reason);
    }
    let mut lesson = threshold();
    lesson["before"] = json!("permitted(n)");
    reject("box.py", OUTBOX, &in_flush(lesson), "must be new");
    let mut lesson = threshold();
    lesson["language"] = json!("javascript");
    reject(
        "box.js",
        "function flush(){ send(size); }",
        &in_flush(lesson),
        "Python block",
    );
}

#[test]
fn guard_comparisons_use_exact_integer_arithmetic_and_reject_intermediate_overflow() {
    let mut minimum = threshold();
    minimum["guards"]["permitted"] =
        json!({"examples":[[i64::MIN,1],[i64::MIN+1,0]],"checks":[[0,0]]});
    change(
        "box.py",
        OUTBOX,
        &in_flush(minimum),
        "def flush():\n    if (size <= -9223372036854775808):\n        send(size)\n",
    );
    let mut lesson = threshold();
    lesson["guards"]["permitted"] = json!({"examples":[[9007199254740992i64,1],[9007199254740993i64,0]],
        "checks":[[9007199254740991i64,1],[i64::MAX,0]]});
    change(
        "box.py",
        OUTBOX,
        &in_flush(lesson),
        "def flush():\n    if (size <= 9007199254740992):\n        send(size)\n",
    );
    let mut difference = json!({
        "language":"python", "before":"send(n)", "after":"if permitted(n, minimum):\n    send(n)",
        "vary":["n"], "guards":{"permitted":{
            "examples":[[1,0,1],[0,0,0],[3,2,1],[2,2,0]],"checks":[[i64::MAX,-1,1]]
        }}
    });
    reject(
        "box.py",
        OUTBOX,
        &in_flush(difference.clone()),
        "outside the signed 64-bit range",
    );
    difference["guards"]["permitted"]["checks"] = json!([[2, 0, 1]]);
    reject(
        "box.py",
        "def flush():\n    send(minimum)\n",
        &in_flush(difference),
        "resolve to the same name",
    );
}

#[test]
fn a_plain_multiline_python_literal_can_only_be_an_exact_input_anchor() {
    let before = "send('''first\\n\n        second''')";
    let after = "send('replacement')";
    let rule = |a: &str, b: &str| in_flush(json!({"language":"python","before":a,"after":b}));
    let source = format!("def flush():\n    {before}\n");
    change(
        "io.py",
        &source,
        &rule(before, after),
        &source.replace(before, after),
    );
    for drift in [
        "earlier\\n\n        second",
        "first\\n\n        other",
        "first\\n\n     second",
    ] {
        reject(
            "io.py",
            &format!("def flush():\n    send('''{drift}''')\n"),
            &rule(before, after),
            "no matching",
        );
    }
    let one = format!("def flush():\n    {after}\n");
    reject("io.py", &one, &rule(after, before), "multiline");
    let dynamic = "send(f'''{x}\n        second''')";
    reject("io.py", &one, &rule(dynamic, after), "multiline");
}

#[test]
fn keyword_and_field_names_are_not_uses_of_a_new_local() {
    let lesson = in_flush(json!({"language":"python","before":"send(limit=1)",
        "after":"limit = config.limit\nsend(limit=limit)"}));
    let source = "def flush():\n    send(limit=1)\n";
    change(
        "io.py",
        source,
        &lesson,
        "def flush():\n    limit = config.limit\n    send(limit=limit)\n",
    );
    let field = "def flush():\n    use(context.limit)\n    send(limit=1)\n";
    change(
        "io.py",
        field,
        &lesson,
        &field.replace(
            "send(limit=1)",
            "limit = config.limit\n    send(limit=limit)",
        ),
    );
    for extra in [
        "read(limit)",
        "read(cap=limit)",
        "limit.start()",
        "def limit(): pass",
    ] {
        reject(
            "io.py",
            &format!("def flush():\n    {extra}\n    send(limit=1)\n"),
            &lesson,
            "conflicts",
        );
    }
}

#[test]
fn a_wholly_demonstrated_helper_owns_its_locals_and_exports_only_its_name() {
    let rules = |reference: &str| {
        let first = teach(
            "make",
            json!({"language":"python","before":"def reuse():\n    work",
            "after":"def helper(key):\n    result = read(key)\n    return result\n\ndef reuse():\n    work",
            "carry":{"work":"block"}}),
        );
        let second = teach(
            "use_it",
            json!({"language":"python","before":"report()",
            "after":"report(callback)","inputs":{"callback":reference}}),
        );
        format!("{first}\n{second}\nAchieve use_it.")
    };
    let source = "def reuse():\n    result = get()\n    return result\n\nreport()\n";
    change(
        "h.py",
        source,
        &rules("make.helper"),
        &format!(
            "def helper(key):\n    result = read(key)\n    return result\n\n{}",
            source.replace("report()", "report(helper)")
        ),
    );
    for name in ["make.key", "make.result"] {
        reject("h.py", source, &rules(name), "earlier binding");
    }
    reject(
        "h.py",
        &format!("def helper(row): return row\n\n{source}"),
        &rules("make.helper"),
        "conflicts",
    );
}

#[test]
fn nested_bindings_still_protect_renamed_references_and_carried_code() {
    let rule = in_flush(json!({"language":"python","before":"send(item)",
        "after":"def helper(data):\n    return item + data\nsend(item)","vary":["item"]}));
    reject(
        "io.py",
        "def flush():\n    send(data)\n",
        &rule,
        "conflicts",
    );
    let carried = in_flush(json!({"language":"python","before":"if ready:\n    work",
        "after":"def helper(data):\n    work","carry":{"work":"block"}}));
    reject(
        "io.py",
        "def flush():\n    if ready:\n        write(data)\n",
        &carried,
        "conflicts",
    );
    let rust = in_flush(json!({"language":"rust","before":"emit(row);",
        "after":"if good { let seen = row; record(seen); }\nemit(row);","vary":["row"]}));
    let source = "fn flush() {\n    let seen = 0;\n    emit(item);\n}\n";
    change(
        "io.rs",
        source,
        &rust,
        &source.replace(
            "emit(item);",
            "if good { let seen = item; record(seen); }\n    emit(item);",
        ),
    );
    reject(
        "io.rs",
        &source.replace("emit(item)", "emit(seen)"),
        &rust,
        "conflicts",
    );
}

#[test]
fn local_parameter_cannot_hide_a_resolved_name_from_another_scope() {
    let producer = teach(
        "origin",
        json!({"language":"python","before":"load()","after":"available = load()"}),
    );
    let consumer = teach(
        "wrap",
        json!({"language":"python","before":"send()",
        "after":"def amount(available):\n    return available + prior\nsend()",
        "inputs":{"prior":"origin.available"}}),
    );
    let request = format!("{producer}\n{consumer}\nAdapt origin.\nApply wrap in flush.");
    let source = "load()\n\ndef flush():\n    send()\n";
    reject("io.py", source, &request, "new binding available conflicts");
    change("io.py",source,&request.replace("amount(available)","amount(extra)").replace("available + prior","extra + prior"),
        "available = load()\n\ndef flush():\n    def amount(extra):\n        return extra + available\n    send()\n");
}

#[test]
fn top_level_checks_module_statements_and_ignores_completed_or_pending_nested_sites() {
    let rule = teach(
        "startup",
        json!({
            "language": "python", "scope": "top_level",
            "before": "start()", "after": "if enabled:\n    start()",
            "exclude": ["class Lazy:\n    start()", "if delayed:\n    start()"]
        }),
    );
    let plan = format!("{rule}\nAchieve startup.");
    let nested = "def callback():\n    start()\n    if enabled:\n        start()\nif delayed:\n    start()\n";
    change(
        "main.py",
        &format!("start()\n{nested}"),
        &plan,
        &format!("if enabled:\n    start()\n{nested}"),
    );
    reject("main.py", nested, &plan, "no matching");
    reject("main.py", "start()\nstart()\n", &plan, "ambiguous");
    reject(
        "main.py",
        nested,
        &format!("{rule}\nApply startup in callback."),
        "cannot target a function",
    );
}

#[test]
fn top_level_is_explicit_and_preserves_exclusions_and_count_checks() {
    let mut lesson = json!({
        "language": "javascript", "scope": "top_level",
        "before": "start();", "after": "begin();",
    });
    let plan = |rule| format!("{}\nAdapt boot to 2 matches.", teach("boot", rule));
    let nested = "function ready() { start(); }\n";
    let source = format!("start();\nbegin();\n{nested}");
    change(
        "app.js",
        &source,
        &plan(lesson.clone()),
        &format!("begin();\nbegin();\n{nested}"),
    );
    lesson["scope"] = json!("module");
    reject(
        "app.js",
        &source,
        &plan(lesson.clone()),
        "invalid block example",
    );
    lesson["scope"] = json!("top_level");
    lesson["exclude"] = json!(["start();"]);
    reject("app.js", &source, &plan(lesson), "excluded");
}

#[test]
fn top_level_does_not_select_local_rust_items() {
    let rule = teach(
        "limit",
        json!({
            "language": "rust", "scope": "top_level",
            "before": "const SIZE: u8 = 2;", "after": "const SIZE: u8 = 4;"
        }),
    );
    let nested = "fn test() { const SIZE: u8 = 2; }\n";
    change(
        "lib.rs",
        &format!("const SIZE: u8 = 2;\n{nested}"),
        &format!("{rule}\nAdapt limit."),
        &format!("const SIZE: u8 = 4;\n{nested}"),
    );
}

#[test]
fn top_level_python_detects_import_collisions_and_removed_names_even_on_replay() {
    for import in [
        "import local.paths",
        "import paths as local",
        "from .helpers import tool, local",
        "from helpers import paths as local",
    ] {
        let lesson = teach(
            "setup",
            json!({
                "language": "python", "scope": "top_level",
                "before": "old = load()",
                "after": format!("{import}\nload()")
            }),
        );
        let plan = format!("{lesson}\nAdapt setup.");
        reject(
            "main.py",
            "old = load()\nlocal()\n",
            &plan,
            "new binding local",
        );
        reject(
            "main.py",
            &format!("{import}\nload()\nfrom service import local\n"),
            &plan,
            "new binding local",
        );
        reject(
            "main.py",
            "old = load()\ndef view():\n    return old\n",
            &plan,
            "removed binding old",
        );
        reject(
            "main.py",
            &format!("{import}\nload()\nprint(old)\n"),
            &plan,
            "removed binding old",
        );
        let labels = "send(old=obj.local, local=obj.old)\n";
        change(
            "main.py",
            &format!("old = load()\n{labels}"),
            &plan,
            &format!("{import}\nload()\n{labels}"),
        );
    }
}

#[test]
fn top_level_python_distinguishes_a_module_name_from_its_imported_alias() {
    let example = teach(
        "setup",
        json!({
            "language":"python", "scope":"top_level",
            "before":"from one import current", "after":"from two import backup as current"
        }),
    );
    change(
        "setup.py",
        "from one import current\ntwo(backup, current)\n",
        &format!("{example}\nAdapt setup."),
        "from two import backup as current\ntwo(backup, current)\n",
    );
}
