//! Small independent contexts for the instruction editor. The fixture names,
//! indentation, buffers, counts and operands differ from the replay projects.
use ocelot_code::{propose, Proposal, Request, Snapshot};
use sha2::{Digest, Sha256};

fn run(instructions: &str, files: &[(&str, &str)]) -> Proposal {
    propose(&Request {
        instructions: instructions.to_owned(),
        sources: files
            .iter()
            .map(|&(path, text)| Snapshot {
                path: path.into(),
                text: text.into(),
            })
            .collect(),
    })
}

fn links(result: &Proposal, kind: &str) -> usize {
    result.native_graph["edges"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|e| e["type"] == kind)
        .count()
}

fn digest(text: &str) -> String {
    format!("{:x}", Sha256::digest(text))
}

fn change(path: &str, source: &str, instruction: &str) -> String {
    let res = run(instruction, &[(path, source)]);
    assert_eq!(res.status, "proposed", "{:?}", res.reason);
    assert_eq!(links(&res, "proposes"), 1);
    assert_eq!(links(&res, "requires"), links(&res, "rechecked_against"));
    assert!(!res.patch.is_empty());
    let rev = &res.revisions[0];
    assert_eq!(rev.before, digest(source));
    let result = rev.updated.clone().unwrap();
    assert_eq!(rev.after, digest(&result));
    let again = run(instruction, &[(path, &result)]);
    assert_eq!(again.status, "already_satisfied", "{:?}", again.reason);
    assert!(again.revisions[0].updated.is_none());
    assert!(again.patch.is_empty());
    result
}

fn refuse(instruction: &str, files: &[(&str, &str)]) -> String {
    let res = run(instruction, files);
    assert_eq!(res.status, "needs_clarification", "{}", res.patch);
    assert_eq!(links(&res, "proposes"), 0);
    assert_eq!(links(&res, "needs_clarification"), 1);
    assert!(res.patch.is_empty() && res.revisions.is_empty());
    res.reason.unwrap()
}

const GUARD: &str =
    "def detect(packet):\n    if packet.get('sent') is False:\n        return 0\n    return 1\n";
const REQUIRE: &str = "Require explicit true for sent in detect.";
const LIST: &str = "function save() {\n  confirm('Include a, b, c and d?');\n}\n";
const INCLUDE: &str = "Include \"new name\" after b in confirm for save.";

#[test]
fn invalid_paths_encodings_and_budgets() {
    for name in [
        "",
        "/absolute.py",
        "x/../a.py",
        ".git/refs/x.py",
        ".OzAgia/a.py",
        "./a.py",
        "a//x.py",
        "a b.py",
        "bad\t.py",
        "a.py\n",
        "py",
    ] {
        refuse(REQUIRE, &[(name, GUARD)]);
    }
    refuse(REQUIRE, &[]);
    refuse(REQUIRE, &[("a.py", GUARD), ("a.py", GUARD)]);
    refuse(REQUIRE, &[("a.py", &"x".repeat(4 * 1024 * 1024 + 1))]);
    refuse(REQUIRE, &[("a.py", "def bad(:")]);
    refuse(REQUIRE, &[("a.py", &format!("# mixed\r\n{GUARD}"))]);
    refuse(REQUIRE, &[("a.py", &format!("{GUARD}\0"))]);
    refuse(REQUIRE, &[("a.js", LIST)]);
    for bad in [
        "",
        "In a.py.",
        "exec something",
        "Require \"bad quote",
        "Require \u{1}",
        "Require explicit true for sent in detect and detect",
    ] {
        refuse(bad, &[("a.py", GUARD)]);
    }
}

#[test]
fn request_cannot_smuggle_opaque_patch_or_execution() {
    for s in [
        r#"{"instructions":"test","sources":[],"patch":"do this"}"#,
        r#"{"instructions":"test","sources":[{"path":"a.py","text":"","run":"whoami"}]}"#,
    ] {
        assert!(serde_json::from_str::<Request>(s).is_err());
    }
}

#[test]
fn program_is_ordered_and_verified_atomically() {
    let files = [("b.py", GUARD), ("a.mjs", LIST)];
    let program = format!("In b.py\n{REQUIRE}\nIn a.mjs\n{INCLUDE}");
    let res = run(&program, &files);
    assert_eq!(res.status, "proposed", "{:?}", res.reason);
    for edge in [
        "requires",
        "next_obligation",
        "targets",
        "reads",
        "rechecks",
        "satisfied_by",
        "rechecked_against",
    ] {
        assert_eq!(links(&res, edge), 2, "{edge}");
    }
    assert_eq!(res.revisions[0].path, "a.mjs");
    assert_eq!(res.revisions[1].path, "b.py");
    assert!(res.patch.starts_with("--- a/a.mjs\n+++ b/a.mjs"));
    assert!(res.patch.contains("--- a/b.py"));
    let node = res.native_graph["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .find(|n| n["type"] == "CodeProposal")
        .unwrap();
    assert_eq!(node["attrs"]["patch_sha256"], digest(&res.patch));
    assert_eq!(node["attrs"]["behavioral_checks"], "unmeasured");
    refuse(REQUIRE, &files);
    for tail in [
        "In missing.py",
        "In b.py",
        "unsupported",
        "Include xyz after y in confirm for save.",
        "Include conflict after b in confirm for save.",
    ] {
        refuse(&format!("{program}\n{tail}"), &files);
    }
}

#[test]
fn exact_bytes_bom_crlf_and_no_final_newline() {
    let source = format!(
        "\u{feff}# café\r\n{}",
        GUARD.trim_end().replace('\n', "\r\n")
    );
    let updated = change("lib.py", &source, REQUIRE);
    assert_eq!(updated, source.replace("is False", "is not True"));
}

#[test]
fn guard_respects_lexical_scope_and_unknown_polarity() {
    let source=format!("{GUARD}    # if y.get('sent') is False:\n    def inner():\n        if packet.get('sent') is False:\n            return -1\n");
    assert_eq!(
        change("a.py", &source, REQUIRE),
        source.replacen("is False", "is not True", 1)
    );
    let ambiguity = refuse(REQUIRE, &[("a.py", &format!("{GUARD}\n{GUARD}"))]);
    assert!(ambiguity.contains("ambiguous") && ambiguity.contains("lines"));
    refuse(REQUIRE, &[("a.py", &GUARD.replace("is False", "== False"))]);
    refuse(REQUIRE, &[("a.py", &GUARD.replace("sent", "seen"))]);
}

#[test]
fn exception_delegation_requires_one_compatible_fallback() {
    let source="from store import Slow, Unavailable\n\ndef fetch():\n    try:\n        return load()\n    except Slow:\n        return 'partial'\n    except Unavailable as e:\n        return str(e)\n";
    let task = "Let Unavailable handle Slow in fetch.";
    assert_eq!(
        change("m.py", source, task),
        source.replace("    except Slow:\n        return 'partial'\n", "")
    );
    for mutant in [
        source.replace("except Unavailable", "except Different"),
        source.replace("return 'partial'", "note()\n        return 'partial'"),
        source.replace("except Slow:", "except (Slow, Busy):"),
        source.replace("except Slow:", "except Slow:  # important"),
        source.replace(
            "except Unavailable",
            "except Other:\n        pass\n    except Unavailable",
        ),
    ] {
        refuse(task, &[("m.py", &mutant)]);
    }
    refuse("Let Unavailable handle Typo in fetch.", &[("m.py", source)]);
}

#[test]
fn cardinality_requires_coverage_and_list_guard_earlier_in_the_same_test() {
    let source="def verify(rows, wanted):\n    check(isinstance(rows, list) and {r.get('name') for r in rows} == wanted, 'bad')\n";
    let task = "Require one name per wanted in verify for rows.";
    assert_eq!(
        change("z.py", source, task),
        source.replace(" and {", " and len(rows) == len(wanted) and {")
    );
    for other in [
        source.replace("==", "!="),
        source.replace(" and ", " or "),
        source.replace("r.get", "item.get"),
        source.replace("list", "tuple"),
    ] {
        refuse(task, &[("z.py", &other)]);
    }
}

#[test]
fn labelled_prompts_are_not_unscoped_search_and_replace() {
    let source = format!("// Include a, b, c and d?\n{LIST}const help='Include a, b, c and d?';\n");
    assert_eq!(
        change("page.js", &source, INCLUDE),
        source.replace("confirm('Include a, b,", "confirm('Include a, b, new name,")
    );
    let handler = "byId(\"backup\").onclick = () => confirm(\"Copy names, keys and notes?\");";
    let task = "Include tags after names in confirm for backup.";
    assert!(change("page.cjs", handler, task).contains("names, tags, keys"));
    for other in [
        LIST.replace("b,", "b, b,"),
        LIST.replace("c and", "new name and"),
        LIST.replace("b,", "ab,"),
        LIST.replace("confirm", "notify"),
    ] {
        refuse(INCLUDE, &[("page.js", &other)]);
    }
}

#[test]
fn workflow_edits_are_mapping_scoped() {
    let src="on:\n  release:\n    paths:\n      - 'A'\n  push:\n    paths:\n      - B\njobs:\n  paths:\n    - C\n";
    let task = "Watch ci/probe.py on release and push.";
    let out = change(".github/workflows/check.yml", src, task);
    assert_eq!(out.matches("'ci/probe.py'").count(), 2);
    assert!(out.ends_with("jobs:\n  paths:\n    - C\n"));
    for other in [
        src.replace("release:", "other:"),
        src.replace(" B", " '!A'"),
        src.replace(" - B", " - B\n      - 'ci/probe.py'\n      - 'ci/probe.py'"),
    ] {
        refuse(task, &[("ci.yaml", &other)]);
    }
    refuse("Watch ../other on push.", &[("ci.yml", src)]);
}

#[test]
fn optional_scalar_to_reading_preserves_success_guard_and_other_work() {
    let src="fn decode(input: &Map, output: &mut Data) {\n    let mut found = false;\n    if let Some(raw) = input.read() {\n        if raw.is_finite() {\n            output.level = raw as i32;\n            found = true;\n        }\n    }\n    publish(found);\n}\n";
    let task="Derive output.level from sensor::Level::read of input as sample via units and retain measured in decode.";
    let out = change("levels.rs", src, task);
    assert!(out.contains("let sample = sensor::Level::read(input);"));
    assert!(out.contains("if let Some(units) = sample.units {\n        output.level = units;\n        found = true;\n    }\n    output.measured = Some(sample);\n    publish(found);"));
    for other in [
        src.replace("raw.is_finite()", "raw > 0."),
        src.replace("raw as i32", "raw + 1"),
        src.replace("found = true;", "found = true;\n            log();"),
        src.replace("publish(found);", "let sample = 0;"),
        src.replace("input.read()", "foreign.read()"),
    ] {
        refuse(task, &[("levels.rs", &other)]);
    }
}

#[test]
fn demonstrated_changes_transfer_across_three_languages() {
    for (path, source) in [
        ("a.py", "def compute(bill):\n    return cost(bill)\n"),
        ("a.js", "function compute(bill) { return cost(bill); }\n"),
        ("a.rs", "fn compute(bill: u32) -> u32 { cost(bill) }\n"),
    ] {
        let task="Teach gross from `cost(item)` to `taxed(cost_of(item))` varying item.\nApply gross in compute.";
        let out = change(path, source, task);
        assert_eq!(out, source.replace("cost(bill)", "taxed(cost_of(bill))"));
    }
}

#[test]
fn demo_preserves_repeated_identifiers_and_ignores_strings_comments_and_nested_functions() {
    let task = "Teach reuse from `join(x, x)` to `repeat(x)` varying x.\nApply reuse in build.";
    let source = r#"def build(value):
    # join(n, n)
    def inner():
        return join(z, z)
    log("join(value, value)")
    fresh = join(other, value)
    return join( value ,value)
"#;
    let out = change("sample.py", source, task);
    assert_eq!(out, source.replace("join( value ,value)", "repeat(value)"));
    refuse(
        task,
        &[(
            "sample.py",
            &source.replace("join( value ,value)", "join(left, right)"),
        )],
    );
}

#[test]
fn one_demonstration_can_bind_distinct_sources_and_multiple_sites() {
    let task="Teach order from `combine(a,b)` to `blend(b, a)` varying a and b.\nIn parts.py\nApply order in mix to 2 matches.\nIn web.js\nApply order in divide.";
    let py = "def mix():\n    return combine(aa,bb), combine(cc,dd)\n";
    let web = "function divide() { return combine(x, y); }";
    let files = [("parts.py", py), ("web.js", web)];
    let res = run(task, &files);
    assert_eq!(res.status, "proposed", "{:?}", res.reason);
    assert_eq!(links(&res, "demonstrates"), 1);
    assert_eq!(links(&res, "applies_to"), 4);
    assert!(res.patch.contains("blend(bb, aa), blend(dd, cc)"));
    assert!(res.patch.contains("blend(y, x)"));
    for bad in [
        task.replace(" to 2 matches", ""),
        task.replace("2 matches", "3 matches"),
        task.replace("b, a", "a, a"),
        task.replace("a and b", "a and unknown"),
        task.replace("`combine(a,b)`", "`combine(a,b); side()`"),
        task.replace("blend(b, a)", "combine(b, a)"),
        task.replace("blend(b, a)", "combine(a, b)"),
        task.replace("blend(b, a)", "outer(combine(a,b))"),
        task.replace("Apply order in mix", "Apply unwritten in mix"),
    ] {
        refuse(&bad, &files);
    }
}

#[test]
fn unused_ambiguous_and_contradictory_lessons_have_no_release() {
    let file = [("math.py", "def score(n):\n    return f(n)\n")];
    let to_g = "Teach next from `f(x)` to `g(x)` varying x.\n";
    let to_f = "Teach prev from `g(x)` to `f(x)` varying x.\n";
    refuse(&format!("{to_g}{to_g}Apply next in score."), &file);
    refuse(&format!("{to_g}{to_f}Apply next in score."), &file);
    refuse(
        &format!("{to_g}{to_f}Apply next in score.\nApply prev in score."),
        &file,
    );
    refuse("Apply next in score.", &file);
}

const JS: &str = r#"function poll(render) {
  function hide() { render([]); }
  function load() {
    if (offline) hide();
    try { fetchPage(); } catch (error) { hide(); }
  }
}
function layout() {
  const cards = make("ul");
  const render = (items) => {
    cards.hidden = items.length === 0;
    decorate(items);
  };
  frame.append(cards);
  poll(render);
}
"#;
const FLAG: &str = "Forward flag busy from hide to render on HTTP 429 in load.";
const NOTICE: &str =
    "Announce \"Try again.\" with class \"retry note\" as hint beside cards when busy in render.";

#[test]
fn thread_http_flag_from_the_catch_parameter_and_clear_status_each_draw() {
    let out = change("api.js", JS, &format!("{FLAG}\n{NOTICE}"));
    for expected in [
        "if (offline) hide();",
        "catch (error) { hide(error.status === 429); }",
        "function hide(busy = false) { render([], busy); }",
        "const render = (items, busy = false)",
        r#"hint.setAttribute("role", "status");"#,
        r#"hint.textContent = busy ? "Try again." : "";"#,
        "frame.append(cards, hint);",
    ] {
        assert!(out.contains(expected), "{expected}");
    }
}

#[test]
fn unrelated_calls_or_collisions_do_not_supply_a_flag() {
    for src in [
        JS.replace("catch (error) { hide(); }", "catch (error) { retry(); }"),
        JS.replace(
            "catch (error) { hide(); }",
            "catch (error) { hide(); hide(); }",
        ),
        JS.replace("function hide()", "function hide(busy)"),
        JS.replace("if (offline) hide();", "if (offline) hide(true);"),
    ] {
        refuse(FLAG, &[("f.js", &src)]);
    }
    for src in [
        JS.replace("decorate(items);", "const hint = 3;"),
        JS.replace("frame.append(cards)", "frame.append(cards,other)"),
        JS.replace("cards.hidden", "cards.empty"),
    ] {
        refuse(NOTICE, &[("f.js", &src)]);
    }
    refuse(&FLAG.replace("429", "999"), &[("f.js", JS)]);
}

#[test]
fn callback_and_view_bindings_must_survive_local_shadowing_and_assignment_checks() {
    let command = format!("{FLAG}\n{NOTICE}");
    for input in [
        JS.replace("hide() { render", "hide() { const render = other; render"),
        JS.replace(
            "hide() { render",
            "hide() { const { render } = other; render",
        ),
        JS.replace("hide() { render", "hide() { let [render] = other; render"),
        JS.replace("function load()", "function load(hide)"),
        JS.replace("catch (error)", "catch (hide)"),
        JS.replace("{ hide(); }", "{ let hide = other; hide(); }"),
        JS.replace("{ hide(); }", "{ error = previous; hide(); }"),
        JS.replace("function hide", "render = other;\n  function hide"),
        JS.replace(
            "function hide",
            "({ sink: render } = other);\n  function hide",
        ),
        JS.replace("cards.hidden", "const cards = other;\n    cards.hidden"),
        JS.replace("cards.hidden", "let { cards } = state;\n    cards.hidden"),
    ] {
        refuse(&command, &[("view.js", &input)]);
    }
    // Reading a callback or writing a property does not rebind its name.
    let working = JS.replace("function hide", "record(render);\n  function hide");
    let done = change("view.js", &working, &command);
    for changed in [
        done.replace("if (offline) hide()", "if (offline) hide(true)"),
        done.replace("render([], busy)", "busy = false; render([], busy)"),
        done.replace("cards.hidden", "busy = false;\n    cards.hidden"),
    ] {
        refuse(&command, &[("view.js", &changed)]);
    }
}

const REPORT: &str = r#"def quota(conn, who):
    return 3

def invoices(account):
    with connect(account) as conn:
        output = []
        for invoice in conn.execute("SELECT id,total FROM bills ORDER BY id"):
            output.append(dict(total=invoice["total"]))
        return output
cli.add_parser("invoices")
"#;
const EXTEND:&str="Extend invoices with --audit-data for \"extra data\" reporting currency as EUR and customer.credit via quota by id and customer.open if reminders.bill matches bills.serial.";

#[test]
fn opt_in_fields_bind_db_row_and_list_with_no_public_join_key() {
    let out = change("cli.py", REPORT, EXTEND);
    for expected in [
        "def invoices(account, *, audit_data=False)",
        "SELECT id,total,bills.serial FROM bills ORDER BY id",
        "if audit_data:\n                output[-1].update(",
        "currency='EUR'","credit=quota(conn, invoice['id'])",
        "open=conn.execute('SELECT 1 FROM reminders WHERE bill=?', (invoice['serial'],)).fetchone() is not None",
        "'--audit-data', action='store_true'",
    ]{assert!(out.contains(expected),"{expected}");}
    assert!(!out.contains("serial="));
}

#[test]
fn refuses_conflicting_dynamic_or_unspecified_report_projections() {
    for task in [
        EXTEND.replace("currency", "total"),
        EXTEND.replace(" by id", " by absent"),
        EXTEND.replace("reminders.bill", "reminders.where=1"),
        EXTEND.replace("bills.serial", "foreign.serial"),
        EXTEND.replace("customer.open", "customer.credit"),
        EXTEND.replace("currency", "customer"),
        EXTEND.replace("quota", "unknown"),
        EXTEND.replace("--audit-data", "--audit;quit"),
    ] {
        refuse(&task, &[("cli.py", REPORT)]);
    }
    for source in [
        REPORT.replace("SELECT id,total", "SELECT *"),
        REPORT.replace("id,total", "id AS owner,total"),
        REPORT.replace("SELECT", "DELETE"),
        REPORT.replace("output.append", "archive.append"),
        REPORT.replace("cli.add_parser", "x = cli.add_parser"),
    ] {
        refuse(EXTEND, &[("cli.py", &source)]);
    }
}

const VIEW: &str = r#"class Panel:
    def setup(self):
        self.rows.bind("<<ListboxSelect>>", self.pick)
        self.state = tk.Label(base, textvariable=self.latest)
        self.state.grid(row=3, column=1, sticky="w")
        tk.Label(base, textvariable=self.count).grid(row=5, column=1, sticky="w")

    def pick(self, event):
        picked = self.rows.curselection()
        if picked:
            self.rows.see(picked[0])
"#;

#[test]
fn view_reuses_existing_bindings_and_grid_geometry() {
    let resize = "Keep self.rows selection visible on resize using reveal in Panel.";
    let layout = "Share grid row of self.state with self.count using pair in Panel.";
    let out = change("view.py", VIEW, &format!("{resize}\n{layout}"));
    for expected in [
        r#"self.rows.bind("<Configure>", self.reveal)"#,
        "self.rows.see(selection[0])",
        "pair = tk.Frame(base)",
        r#"pair.grid(row=3, column=1, sticky="ew")"#,
        r#"self.state.grid(row=0, column=0, sticky="w")"#,
        r#"tk.Label(pair, textvariable=self.count).grid(row=0, column=1, sticky="e")"#,
    ] {
        assert!(out.contains(expected), "{expected}");
    }
    refuse(
        resize,
        &[("view.py", &VIEW.replace("self.rows.see", "other.see"))],
    );
    refuse(layout, &[("view.py", &VIEW.replace("row=5", "row=3"))]);
    refuse(
        layout,
        &[("view.py", &VIEW.replace("row=5", "pady=5, row=5"))],
    );
}

#[test]
fn method_extraction_and_bounded_feedback_preserve_other_callers() {
    let sample = r#"class Inbox:
    def describe(self, key):
        short = key[:5] if len(key) > 5 else key
        return short

    def open(self, position, record):
        key = record["key"]
        self.banner.set("Loading")
        data = self.cache.get("state")
        self.banner.set(f"Ready with {data}")
        self.subject.set(f"Message from {key}")
"#;
    let extract = "Extract short as static clip of key in describe.";
    let ready = "Show \"Ready.\" on self.banner in open replacing \"Ready with \" dropping data.";
    let title="Show \"Mail {position+1}: {title} {ref?}\" on self.subject in open using ref via self.clip by key and title from record.name within 7 default \"none\".";
    let out = change("panel.py", sample, &format!("{extract}\n{ready}\n{title}"));
    assert!(out.contains(
        "@staticmethod\n    def clip(key):\n        return key[:5] if len(key) > 5 else key"
    ));
    assert!(out.contains("short = self.clip(key)"));
    assert!(out.contains("self.banner.set(\"Loading\")\n        self.banner.set(\"Ready.\")"));
    assert!(out.contains("title = title[:6] + \"…\""));
    assert!(out.contains("self.subject.set(f\"Mail {position + 1}: {title} {ref or '?'}\")"));
    refuse(
        ready,
        &[("a.py", &format!("{sample}        return data\n"))],
    );
    refuse(
        extract,
        &[("a.py", &sample.replace("key[:5]", "other[:5]"))],
    );
    refuse(title, &[("a.py", sample)]);
    refuse(
        "Show \"{danger()}\" on self.subject in open.",
        &[("a.py", sample)],
    );
}

#[test]
fn a_named_sibling_exception_keeps_precedence() {
    let source="from store import Lost, Busy, Failure\n\ndef read():\n    try:\n        return data()\n    except Lost:\n        return 0\n    except Busy:\n        return retry()\n    except Failure:\n        return -1\n";
    let out = change(
        "reader.py",
        source,
        "Let Failure handle Lost after Busy in read.",
    );
    assert_eq!(
        out,
        source.replace("    except Lost:\n        return 0\n", "")
    );
    refuse(
        "Let Failure handle Lost after Other in read.",
        &[("sample.py", source)],
    );
}

#[test]
fn only_changed_and_rechecked_examples_become_demonstrations() {
    let lesson = "Teach normalize from `read(x)` to `decode(x)` varying x.\nApply normalize in f.";
    let source = "def f(packet): return read(packet)\n";
    for (src, status, count) in [
        (source, "proposed", 1),
        (
            "def f(packet): return decode(packet)\n",
            "already_satisfied",
            0,
        ),
        ("def f(packet): return packet\n", "needs_clarification", 0),
    ] {
        let res = run(lesson, &[("module.py", src)]);
        assert_eq!(res.status, status);
        assert_eq!(links(&res, "demonstrated_in"), count);
    }
    let failed = run(
        &format!("{lesson}\nApply normalize in missing."),
        &[("module.py", source)],
    );
    assert_eq!(links(&failed, "edits"), 1);
    assert_eq!(links(&failed, "demonstrated_in"), 0);
}

#[test]
fn dead_code_does_not_demonstrate_a_change() {
    let lesson = "Teach normalize from `read(x)` to `decode(x)` varying x.\nApply normalize in f.";
    for (path, source) in [
        ("a.py", "def f(x):\n    return x\n    return read(x)\n"),
        ("a.py", "def f(x):\n    if False:\n        return read(x)\n"),
        (
            "a.py",
            "def f(x):\n    if True: return x\n    else: return read(x)\n",
        ),
        ("m.js", "function f(x) { throw x; return read(x); }"),
        ("m.js", "function f(x) { if (false) return read(x); }"),
        ("lib.rs", "fn f(x:T) -> T { return x; read(x) }"),
        (
            "lib.rs",
            "fn f(x:T) -> T { if false { read(x) } else { x } }",
        ),
    ] {
        let reason = refuse(lesson, &[(path, source)]);
        assert!(reason.contains("unreachable"), "{path}: {reason}");
    }
    // A conditional early return does not preclude a subsequent match.
    change(
        "m.py",
        "def f(x):\n    if x is None: return\n    return read(x)\n",
        lesson,
    );
    change(
        "main.js",
        "function f(x) { if (false) { return; } else return read(x); }",
        lesson,
    );
}

#[test]
fn all_matching_guards_are_accounted_for() {
    let before = "def review(a, b):\n    if a.get('ok') is not True: return False\n    if (b.get('ok') is False): return False\n    return True\n";
    let policy = "Require explicit true for ok in review.";
    assert_eq!(
        change("m.py", before, policy),
        before.replace("is False", "is not True")
    );
    for extra in [
        "not b.get('ok')",
        "b.get('ok') is False and ready",
        "b.get('ok', False)",
        "b['ok'] is False",
    ] {
        let text = before.replace("(b.get('ok') is False)", extra);
        refuse(policy, &[("m.py", &text)]);
    }
}

#[test]
fn requested_notice_derives_and_checks_the_whole_callback_path() {
    let task = r#"On HTTP 429 in load announce "Try again." with class "retry note" as hint beside cards using busy."#;
    let both = format!("{FLAG}\n{NOTICE}");
    assert_eq!(change("app.js", JS, task), change("app.js", JS, &both));
    for call in [
        "poll(other);",
        "poll(items => render(items.filter(valid)));",
        "poll((items, b) => render(items, false));",
        "poll((r, b) => render(b,r));",
        "poll(busy => render(busy));",
        "poll(render => render(render));",
        "poll(render); poll(other);",
        "",
    ] {
        let disconnected = JS.replace("poll(render);", call);
        refuse(&both, &[("app.js", &disconnected)]);
        refuse(task, &[("app.js", &disconnected)]);
    }
    let shifted = JS
        .replace("poll(render) {", "poll(timeout, render) {")
        .replace("poll(render);", "poll(100, render);");
    change("app.js", &shifted, task);
    let shadowed = JS.replace("poll(render);", "{ const render = other; poll(render); }");
    refuse(task, &[("app.js", &shadowed)]);
    let alternative = JS
        .replace("hide", "clearRows")
        .replace("render", "repaint")
        .replace("poll", "subscribe");
    assert_eq!(
        change("app.js", &alternative, task),
        change(
            "app.js",
            &alternative,
            &both
                .replace("hide", "clearRows")
                .replace("render", "repaint")
        )
    );
}

#[test]
fn report_values_are_in_scope_and_unshadowed() {
    let cmd = "Expose used as total after limit in snapshot.";
    let source = "def snapshot(used):\n    return {'usage': {'limit': 99}}\n";
    assert_eq!(
        change("m.py", source, cmd),
        source.replace("99", "99, 'total': used")
    );
    let nested = r#"def run():
    used = 0
    def snapshot():
        store({
            "limit": 800,
            **({"label": name} if name else {}),
        })
"#;
    assert_eq!(
        change("m.py", nested, cmd),
        nested.replace("800,", "800,\n            \"total\": used,")
    );
    for src in [
        source.replace("snapshot(used)", "snapshot(missing)"),
        source.replace("99", "99, 'total': 1"),
        source.replace("99", "99, **fields"),
        source.replace("99", "99, kind: value"),
        source.replace("99", "99, 'limit': 98"),
        nested.replace("label", "total"),
        nested.replace("used = 0", "if enabled: used = 0"),
        nested.replace("store({", "used: int\n        store({"),
        nested.replace("store({", "del used\n        store({"),
        nested.replace("800,", "800,  # per day"),
    ] {
        refuse(cmd, &[("record.py", &src)]);
    }
}

#[test]
fn preserves_a_relay_and_repairs_a_dropped_flag_in_a_transparent_arrow() {
    let task = r#"On HTTP 429 in load announce "Try again." with class "retry note" as hint beside cards using busy."#;
    for (before, after) in [
        (
            "items => render(items)",
            "(items, busy) => render(items, busy)",
        ),
        (
            "(rows) => render(rows)",
            "(rows, busy) => render(rows, busy)",
        ),
        (
            "(rows, message) => render(rows, message)",
            "(rows, message) => render(rows, message)",
        ),
    ] {
        let input = JS.replace("poll(render);", &format!("poll({before});"));
        let out = change("app.js", &input, task);
        assert!(out.contains(&format!("poll({after});")));
    }
    let renamed = JS
        .replace("poll(render) {", "poll(send) {")
        .replace("render([])", "send([])");
    let out = change("app.js", &renamed, task);
    assert!(out.contains("send([], busy)"));
    assert!(out.contains("const render = (items, busy = false)"));
}

fn report(input: &str, seen: &[bool]) -> String {
    let data = serde_json::json!({
        "source_sha256":digest(input), "notice":"Try again.",
        "observations":[{"status":429,"flags":seen,"text":""},
                        {"status":500,"flags":vec![false; seen.len()],"text":""}]
    });
    format!("Repair HTTP 429 in load from `{data}`.")
}

#[test]
fn recover_only_the_first_lost_argument_in_an_observed_path() {
    let task = format!("{FLAG}\n{NOTICE}");
    let wrapped = JS.replace(
        "poll(render);",
        "poll((rows, local) => render(rows, local));",
    );
    let whole = change("ui.js", &wrapped, &task);
    for (remove, replacement, flags, loss) in [
        (
            "hide(error.status === 429)",
            "hide()",
            [false, false, false],
            "sender",
        ),
        (
            "render([], busy)",
            "render([])",
            [true, false, false],
            "wrapper",
        ),
        (
            "render(rows, local)",
            "render(rows)",
            [true, true, false],
            "renderer",
        ),
    ] {
        let broken = whole.replace(remove, replacement);
        let command = report(&broken, &flags);
        assert_eq!(change("ui.js", &broken, &command), whole);
        let out = run(&command, &[("ui.js", &broken)]);
        let stages = out.native_graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|n| n["type"] == "CodeStatusPropagation")
            .map(|n| (&n["attrs"]["first_missing_at"], &n["attrs"]["state"]))
            .collect::<Vec<_>>();
        assert_eq!(stages.len(), 2);
        assert!(stages.iter().all(|(stage, _)| **stage == loss));
        assert!(stages
            .iter()
            .any(|(_, state)| **state == "argument_present"));
        refuse(&command, &[("ui.js", &format!("// moved\n{broken}"))]);
        refuse(&command, &[("ui.js", &format!("// moved\n{whole}"))]);
        refuse(&report(&whole, &flags), &[("ui.js", &whole)]);
    }
    let whole = change("ui.js", JS, &task)
        .replace(
            "hint.className",
            "// Only after an explicit status.\n    hint.className",
        )
        .replace('\n', "\r\n");
    let broken = whole.replace("render([], busy)", "render([])");
    assert_eq!(
        change("ui.js", &broken, &report(&broken, &[true, false])),
        whole
    );
    refuse(
        &report(&broken, &[true, false]),
        &[("ui.js", &broken.replace("\r\n", "\n"))],
    );
}

#[test]
fn unsupported_or_ambiguous_observations_cannot_authorise_a_repair() {
    let whole = change("ui.js", JS, &format!("{FLAG}\n{NOTICE}"));
    let broken = whole.replace("render([], busy)", "render([])");
    for flags in [
        &[false, false][..],
        &[true, true],
        &[false, true],
        &[true, false, false],
        &[],
        &[true],
    ] {
        refuse(&report(&broken, flags), &[("ui.js", &broken)]);
    }
    let command = report(&broken, &[true, false]);
    for invalid in [
        command.replace("Try again.", "Something else."),
        command.replace("\"status\":500", "\"status\":429"),
        command.replace("[false,false]", "[true,false]"),
        command.replace("\"text\":\"\"", "\"text\":\"Already displayed\""),
        command.replace("\"flags\"", "\"observation\""),
        command.replace("HTTP 429", "HTTP 503"),
        command.replace("in load", "in hide"),
    ] {
        refuse(&invalid, &[("ui.js", &broken)]);
    }
    for broken_again in [
        broken.replace("error.status === 429", "false"),
        broken.replace("error.status === 429", ""),
        broken.replace("hint.textContent", "elsewhere.textContent"),
        broken.replace("decorate(items);", "hint.textContent = \"\";"),
        broken.replace("hint.className", "// hint.className"),
        broken.replace("render([])", "render([], false)"),
        broken.replace("render([])", "render([]); render([])"),
        broken.replace("render([])", "const render = elsewhere; render([])"),
        broken.replace("poll(render)", "poll(rows => render(rows))"),
        broken.replace("busy = false", "busy = true"),
    ] {
        refuse(
            &report(&broken_again, &[true, false]),
            &[("ui.js", &broken_again)],
        );
    }
}

#[test]
fn fit_returns_from_examples_in_parameter_order_and_rechecks_both_sets() {
    let text = "def combine(x: int, y: int) -> int:\r\n    \"\"\"A calculation.\"\"\"\r\n    return x + y  # units\r\n";
    let request = "Fit return of combine from `[[2,3,25],[-1,4,9],[2,1,9],[0,0,0]]` check `[[0,5,25],[7,-3,16]]`.";
    let edited = change("formula.py", text, request);
    assert_eq!(
        edited,
        text.replace("return x + y", "return ((x + y) * (x + y))")
    );
    let request =
        "Fit return of margin from `[[5,2,3],[1,6,-5],[0,-2,2]]` check `[[10,10,0],[-2,4,-6]]`.";
    let text = "def margin(sell, buy): return 0\n";
    let edited = change("cost.py", text, request);
    assert_eq!(edited, "def margin(sell, buy): return (sell - buy)\n");
}

#[test]
fn conflicting_check_refutes_a_fit_without_becoming_a_search_example() {
    let source = [("square.py", "def units(x): return 0\n")];
    for (target, status) in [(5, "proposed"), (25, "needs_clarification")] {
        let instruction =
            format!("Fit return of units from `[[0,0],[1,1]]` check `[[5,{target}]]`.");
        let res = run(&instruction, &source);
        assert_eq!(res.status, status);
        let candidate = res.native_graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .find(|n| n["type"] == "CodeExpressionCandidate")
            .unwrap();
        assert_eq!(candidate["attrs"]["expression"], "x");
        assert_eq!(
            candidate["attrs"]["check_failures"],
            if target == 5 { "0" } else { "1" }
        );
        if target != 5 {
            assert!(res.revisions.is_empty());
            assert_eq!(links(&res, "proposes"), 0);
        }
    }
    let corrected = change(
        source[0].0,
        source[0].1,
        "Fit return of units from `[[0,0],[1,1],[2,4]]` check `[[5,25]]`.",
    );
    assert_eq!(corrected, "def units(x): return (x * x)\n");
}

#[test]
fn fit_requires_separate_well_formed_examples_and_checkable_python() {
    let instruction = "Fit return of f from `[[1,2],[2,4]]` check `[[4,8]]`.";
    for source in [
        "def f(x): return side_effect(x)\n",
        "def f(x): return x + global_value\n",
        "def f(x):\n    log(x)\n    return x\n",
        "def f(x): return x / 2\n",
        "def f(x): return x + 9223372036854775807\n",
        "def f(x): return x if x else 1\n",
        "def f(x=1): return x\n",
        "def f(x: str): return x\n",
        "async def f(x): return x\n",
        "@cache\ndef f(x): return x\n",
        "def f(x): return x\ndef f(y): return y\n",
        "class C:\n    def f(x): return x\n",
    ] {
        refuse(instruction, &[("file.py", source)]);
    }
    for bad in [
        "Fit return of f from `[[1,2]]` check `[[4,8]]`.",
        "Fit return of f from `[[1,2],[1,2]]` check `[[4,8]]`.",
        "Fit return of f from `[[1,2],[2,4]]` check `[[2,4]]`.",
        "Fit return of f from `[[1,2],[2,4]]` check `[]`.",
        "Fit return of f from `[[1,2],[2,4]]` check `[[4,8,9]]`.",
        "Fit return of f from `[[true,2],[2,4]]` check `[[4,8]]`.",
        "Fit return of f from `[[1,2],[2,4]]` check `[[1,3]]`.",
    ] {
        refuse(bad, &[("file.py", "def f(x): return -x\n")]);
    }
    refuse(instruction, &[("file.js", "function f(x){return x;}\n")]);
}

#[test]
fn a_later_edit_cannot_revoke_an_example_contract() {
    let instructions = "Fit return of f from `[[1,1],[2,4],[3,9]]` check `[[5,25]]`.\n\
        Teach increment from `x * x` to `x + 1` varying x.\nApply increment in f.";
    let reason = refuse(instructions, &[("f.py", "def f(x): return x\n")]);
    assert!(reason.contains("did not hold"), "{reason}");
}

#[test]
fn optional_modules_and_their_members_follow_consumers_preserving_docstrings() {
    let source = r#"import pytest
image = pytest.importorskip('image.draw')
paint = image.paint
def size():
    """Public contract."""
    return image.width()
def demo():
    def nested():
        paint()
    nested()
def unrelated():
    return "image"
"#;
    let out = change(
        "test_render.py",
        source,
        "Defer optional image.draw as image with paint.",
    );
    assert_eq!(out.matches("pytest.importorskip").count(), 2);
    assert_eq!(out.matches("paint = image.paint").count(), 1);
    assert!(out
        .starts_with("import pytest\ndef size():\n    \"\"\"Public contract.\"\"\"\n    image = "));
    assert!(out.contains("    paint = image.paint\n    def nested():"));
    assert!(out.ends_with("def unrelated():\n    return \"image\"\n"));
}

#[test]
fn avoid_ambiguous_optional_bindings() {
    let intro = "import pytest\nwidget = pytest.importorskip('draw')\n";
    for tail in [
        "current = widget.new()\n",
        "def f(widget):\n    return widget.new()\n",
        "def f(pytest):\n    return widget.new()\n",
        "def f(x=widget.new()):\n    return x\n",
        "widget = other\ndef f():\n    return widget.new()\n",
        "def f():\n    return unused\n",
    ] {
        refuse(
            "Defer optional draw as widget.",
            &[("test_draw.py", &format!("{intro}{tail}"))],
        );
    }
}

#[test]
fn disclosure_targets_first_direct_click_and_can_require_state_observations() {
    let source = r#"from playwright.sync_api import expect
def verify(panel):
    def elsewhere():
        panel.locator('x').click()
    panel.locator('x').click()
    panel.locator('x').click()
"#;
    let request = "Expand Actions before first click on x in verify";
    let initial = change("verify.py", source, request);
    assert_eq!(
        initial
            .matches("if not panel.locator('x').is_visible():")
            .count(),
        1
    );
    assert_eq!(initial.matches("panel.locator('x').click()").count(), 3);
    let observed = format!("{request} verifying data-state from closed to open.");
    let out = change("verify.py", source, &observed);
    assert_eq!(out, change("verify.py", &initial, &observed));
    assert_eq!(out.matches("to_have_attribute").count(), 2);
    assert!(out.contains("to_have_attribute(\"data-state\", \"closed\")"));
    assert!(
        out.contains("to_have_attribute(\"data-state\", \"open\")\n    panel.locator('x').click()")
    );
    let no_import = source.split_once('\n').unwrap().1;
    refuse(&observed, &[("verify.py", no_import)]);
    refuse(
        &observed.replace("to open", "to closed"),
        &[("verify.py", source)],
    );
}

#[test]
fn locate_by_declaration_rechecks_each_source_after_editing() {
    let distractor = "# def detect(packet):\nprint(detect(item))\n";
    let files = [("call.py", distractor), ("b.py", GUARD), ("a.mjs", LIST)];
    let task = format!("In matching file\n{REQUIRE}\n{INCLUDE}");
    let result = run(&task, &files);
    assert_eq!(result.status, "proposed", "{:?}", result.reason);
    assert_eq!(links(&result, "located_by"), 4);
    assert_eq!(links(&result, "candidate_source"), 4);
    assert_eq!(links(&result, "selects"), 4);
    assert!(result.revisions[2].updated.is_none());
    let named = run(&format!("In b.py\n{REQUIRE}\nIn a.mjs\n{INCLUDE}"), &files);
    assert_eq!(named.patch, result.patch);
    let final_files = result
        .revisions
        .iter()
        .map(|r| (r.path.as_str(), r.updated.as_deref().unwrap_or(distractor)))
        .collect::<Vec<_>>();
    assert_eq!(run(&task, &final_files).status, "already_satisfied");
    assert_eq!(
        run(&task, &[files[1], files[2], files[0]]).patch,
        result.patch
    );
}

#[test]
fn localization_refuses_ties_even_if_only_one_definition_can_be_edited() {
    let files = [
        ("other.py", "def detect(x): return x\n"),
        ("packet.py", GUARD),
    ];
    let task = format!("In matching file\n{REQUIRE}");
    let why = refuse(&task, &files);
    assert!(why.contains("ambiguous") && why.contains("other.py") && why.contains("packet.py"));
    assert_eq!(
        run(&format!("In packet.py\n{REQUIRE}"), &files).status,
        "proposed"
    );
    refuse(
        &task,
        &[
            ("other.py", "# def detect(x): return x\n"),
            ("bad.py", "broken ="),
        ],
    );
    refuse(&task, &[("other.py", "detect(packet)\n")]);
    refuse("In matching file", &files);
    refuse(&format!("In packet.py\n{task}"), &files);
}

#[test]
fn localization_reopens_when_an_edit_introduces_a_competing_definition() {
    let first = "def label(value):\n    return value + 1\n";
    let other = "class Viewer:\n    def render(self, edition):\n        short = edition[:5]\n        return short\n";
    let task = "In matching file\nFit return of label from `[[1,2],[2,4],[3,6]]` check `[[7,14]]`.\nIn view.py\nExtract short as static label of edition in render.";
    let files = [("a.py", first), ("view.py", other)];
    assert!(refuse(task, &files).contains("ambiguous source"));
}

#[test]
fn locate_intersects_the_anchors_named_by_the_user() {
    let js_decoy = "function load() { /* hide render cards */ }";
    let files = [("ajax.js", JS), ("loader.js", js_decoy)];
    let lines = format!("In matching file\n{FLAG}\n{NOTICE}");
    let result = run(&lines, &files);
    assert_eq!(result.status, "proposed", "{:?}", result.reason);
    assert!(result.revisions[1].updated.is_none());
    assert_eq!(
        result.patch,
        run(&format!("{FLAG}\n{NOTICE}"), &files[0..1]).patch
    );
    let effects = r#"In matching file
On HTTP 429 in load announce "Try again." with class "retry note" as hint beside cards using busy."#;
    assert_eq!(run(effects, &files).patch, result.patch);
    let metric = "In matching file\nExpose used as total after limit in snapshot.";
    let active = "def snapshot(used):\n    return {'limit': 12}\n";
    let unrelated =
        "def snapshot():\n    def other(): return {'limit': 15}\n    return {'key': 'limit'}\n";
    let result = run(metric, &[("old.py", unrelated), ("stats.py", active)]);
    assert_eq!(result.status, "proposed", "{:?}", result.reason);
    assert!(result.revisions[0].updated.is_none());
    // A matching key in both owners is a tie, even when only one body binds used.
    refuse(
        metric,
        &[
            ("other.py", "def snapshot(): return {'limit': 0}\n"),
            ("stats.py", active),
        ],
    );
    let guard = "In matching file\nRequire one name per wanted in verify for rows.";
    let valid="def verify(rows, wanted):\n    check(isinstance(rows, list) and {r.get('name') for r in rows} == wanted, 'bad')\n";
    let fake = "def verify(wanted):\n    def rows_fn(rows): return rows\n    return 'rows'\n";
    assert_eq!(
        run(guard, &[("one.py", fake), ("two.py", valid)]).status,
        "proposed"
    );
}

#[test]
fn ambiguous_workflow_needs_an_explicit_scope() {
    let triggers = "on:\n  push:\n    paths:\n      - main.py\n";
    let files = [("ci.yml", triggers), ("smoke.yml", triggers)];
    let instruction = "Watch helper.py on push.";
    assert!(refuse(&format!("In matching file\n{instruction}"), &files).contains("ambiguous"));
    assert_eq!(
        run(&format!("In ci.yml\n{instruction}"), &files).status,
        "proposed"
    );
}

const TEST_CI: &str = r#"on:
  push:
    paths:
      - 'checks/test_grid.py'
  pull_request:
    paths:
      - checks/test_grid.py
jobs:
  browser:
    steps:
      - name: suite
        run: |
          echo hello
          python -m pytest -q checks/test_grid.py
"#;

#[test]
fn follow_the_same_test_across_triggers_and_a_job() {
    let cmd = "Run checks/test_row.py and checks/test_col.py alongside checks/test_grid.py in CI.";
    let out = change("run.yml", TEST_CI, cmd);
    for path in ["checks/test_col.py", "checks/test_row.py"] {
        assert_eq!(out.matches(path).count(), 3);
    }
    assert!(out.ends_with("checks/test_grid.py checks/test_row.py checks/test_col.py\n"));
    let task = "In matching file\nRun supplied tests alongside checks/test_grid.py in CI.";
    let res = run(
        task,
        &[
            ("run.yml", TEST_CI),
            ("checks/test_row.py", "def test_row(): pass\n"),
            ("checks/test_col.py", "def test_col(): pass\n"),
            ("docs.yml", "name: Docs\n"),
        ],
    );
    assert_eq!(res.status, "proposed", "{:?}", res.reason);
    assert_eq!(links(&res, "includes_test"), 4);
    assert_eq!(
        res.revisions.iter().filter(|r| r.updated.is_some()).count(),
        1
    );
    let revised = res.revisions.last().unwrap().updated.as_ref().unwrap();
    assert!(revised.ends_with("checks/test_grid.py checks/test_col.py checks/test_row.py\n"));
    assert_eq!(
        change(
            "run.yml",
            TEST_CI,
            "Run checks/test_col.py and checks/test_row.py alongside checks/test_grid.py in CI."
        ),
        *revised
    );
    refuse(task, &[("run.yml", TEST_CI)]);
    refuse(task, &[("run.yml", TEST_CI), ("docs.py", "")]);
}

#[test]
fn no_inferred_script_or_argument_for_ambiguous_ci() {
    let instruction = "Run checks/test_row.py alongside checks/test_grid.py in CI.";
    for text in [
        TEST_CI.replace("run: |", "run: >"),
        TEST_CI.replace("run: |", "description: |"),
        TEST_CI.replace("pytest -q", "pytest -q --exitfirst"),
        TEST_CI.replace("python -m", "echo python -m"),
        TEST_CI.replace("python -m", "false && python -m"),
        TEST_CI.replace("python -m", "# python -m"),
        TEST_CI.replace("- checks/test_grid.py", "- other.py"),
        TEST_CI.replace("- 'checks/test_grid.py'", "- 'elsewhere.py'"),
        format!("{TEST_CI}          python -m pytest -q checks/test_grid.py\n"),
        format!("{TEST_CI}          python -m pytest -q checks/test_row.py\n"),
    ] {
        refuse(instruction, &[("ci.yml", &text)]);
    }
    for name in [
        "-p/test_plugin.py",
        "notes.txt",
        "test_$HOME.py",
        "../test_x.py",
        "test_x.py;exit",
        "checks/test_grid.py",
    ] {
        refuse(
            &instruction.replace("checks/test_row.py", name),
            &[("ci.yml", TEST_CI)],
        );
    }
}

#[test]
fn preflight_binds_an_export_before_the_selected_tests() {
    let cmd = "Run tests/test_extra.py alongside checks/test_grid.py in CI requiring executable RUNTIME_BIN.";
    let input = TEST_CI.replace("echo hello", "export RUNTIME_BIN=/opt/runtime");
    let revised = change("active.yaml", &input, cmd);
    assert!(revised.contains("test -x \"$RUNTIME_BIN\"\n          python -m pytest"));
    for source in [
        TEST_CI.to_string(),
        input.replace("export ", "# export "),
        input.replace("run: |", "shell: pwsh\n        run: |"),
        input.replace("run: |", "if: false\n        run: |"),
        input.replace("run: |", "working-directory: nested\n        run: |"),
        input.replace("export RUNTIME_BIN", "export ALT_BIN"),
        input.replace(
            "export RUNTIME_BIN",
            "export RUNTIME_BIN=x\n          export RUNTIME_BIN",
        ),
        format!("{TEST_CI}          export RUNTIME_BIN=/usr/bin/runtime\n"),
    ] {
        refuse(cmd, &[("active.yaml", &source)]);
    }
    refuse(
        &cmd.replace("RUNTIME_BIN", "RUNTIME_BIN$x"),
        &[("active.yaml", &input)],
    );
}

#[test]
fn narrow_a_named_dependency_without_changing_its_version() {
    let contents = "# data\nGeo.Lite[db]>=2.0,<4  # optional\ncache\n";
    let task = "Limit geo_lite to Windows.";
    assert_eq!(
        change("desktop/requirements.txt", contents, task),
        contents.replace("<4", "<4; sys_platform == \"win32\"")
    );
    assert_eq!(
        change("requirements.txt", "cache\n", "Limit cache to macOS."),
        "cache; sys_platform == \"darwin\"\n"
    );
    for other in [
        "geo-lite; python_version > '3.8'\n",
        "geo-lite\nGeo.Lite\n",
        "geo-lite @ https://example.org/path\n",
        "other[geo-lite]\n",
    ] {
        refuse(task, &[("requirements.txt", other)]);
    }
    refuse(task, &[("notes.txt", contents)]);
    refuse("Limit cache to win32!.", &[("requirements.txt", contents)]);
}

#[test]
fn watch_all_supplied_inputs_and_restrict_the_package_in_one_proposal() {
    let cmd =
        "In matching file\nLimit capture to Linux.\nWatch supplied files on push and pull_request.";
    let files = [
        ("smoke.yml", TEST_CI),
        ("app/requirements.txt", "capture>=3\n"),
    ];
    let res = run(cmd, &files);
    assert_eq!(res.status, "proposed", "{:?}", res.reason);
    assert_eq!(links(&res, "watches_input"), 4);
    assert_eq!(
        res.revisions[0].updated.as_deref(),
        Some("capture>=3; sys_platform == \"linux\"\n")
    );
    for path in ["smoke.yml", "app/requirements.txt"] {
        assert_eq!(
            res.revisions[1]
                .updated
                .as_ref()
                .unwrap()
                .matches(path)
                .count(),
            2
        );
    }
    refuse(
        cmd,
        &[files[0], files[1], ("config/requirements.txt", "Capture\n")],
    );
}

const CLOSE: &str = "Close handles from pool.borrow after use.";
const FACTORY: &str = r#""""Reader."""
from __future__ import annotations

def _readable(name: str) -> Stream:
    reader = pool.borrow(name)
    reader.mode = "read"
    reader.open()
    return reader

def get(name):
    with _readable(name) as stream:
        return stream.take()
"#;

#[test]
fn close_handles_traces_factory_setup_and_transaction_without_changing_callers() {
    let changed = change("reader.py", FACTORY, CLOSE);
    assert!(changed.starts_with("\"\"\"Reader.\"\"\"\nfrom __future__ import annotations\n"));
    assert!(changed.contains("@contextmanager\ndef _readable(name: str) -> Iterator[Stream]"));
    assert!(changed.contains(
        "try:\n        reader.mode = \"read\"\n        reader.open()\n        with reader as reader_value:\n            yield reader_value\n    finally:\n        reader.close()"
    ));
    assert!(changed.ends_with(FACTORY.split_once("return reader").unwrap().1));
    let command = format!("In matching file\n{CLOSE}");
    let other = "def visit():\n    with pool.borrow('test') as reader:\n        pass\n";
    let p = run(&command, &[("read.py", FACTORY), ("probe.py", other)]);
    assert_eq!(p.status, "proposed", "{:?}", p.reason);
    assert!(p.revisions[0].updated.is_none());
    assert_eq!(p.revisions[1].updated.as_deref(), Some(changed.as_str()));
    refuse(&command, &[("read.py", FACTORY), ("other.py", FACTORY)]);
    for broken in [
        changed.replace("reader.close()", "reader.reset()"),
        changed.replace("yield reader_value", "yield reader"),
        changed.replace("from contextlib", "from elsewhere"),
        changed.replace("reader.open()", "reader = pool.reserve()"),
    ] {
        refuse(CLOSE, &[("read.py", &broken)]);
    }
}

#[test]
fn close_handles_refuses_escaping_or_ambiguous_ownership() {
    for bad in [
        FACTORY.replace("_readable", "readable"),
        FACTORY.replace("with _readable(name) as stream:", "if _readable(name):"),
        FACTORY.replace("with _readable(name)", "with borrowed(_readable(name))"),
        FACTORY.replace("def _readable", "async def _readable"),
        FACTORY.replace("return reader", "return reader.stream"),
        FACTORY.replace("reader.open()", "reader.close()"),
        FACTORY.replace("reader.open()", "other = reader"),
        FACTORY.replace("reader.open()", "reader.enable(reader)"),
        FACTORY.replace("reader.open()", "reader.configure(\n        123\n    )"),
        FACTORY.replace("reader.open()", "reader = a_different_handle()"),
        FACTORY.replace("reader.open()", "reader.open()  # keep this comment"),
        FACTORY.replace("reader.open()", "reader.open(); leak(reader)"),
        FACTORY.replace("reader.open()", "reader.open()\n    if name: return reader"),
        format!("{FACTORY}\ncopy_of_factory = _readable\n"),
        format!("{FACTORY}\ncontextmanager = external\n"),
        format!("{FACTORY}\nIterator = thing\n"),
    ] {
        refuse(CLOSE, &[("read.py", &bad)]);
    }
}

#[test]
fn direct_lifetimes_preserve_enter_values_and_refuse_shadowing() {
    let instruction = "Close direct handles from pool.borrow after use.";
    let simple = "def save(k):\n    with pool.borrow(k) as stream:\n        stream.write(k)\n";
    let example = format!("{simple}\n{}", simple.replace("save", "put"));
    let managed = change("context.py", &example, instruction);
    assert_eq!(managed.matches("from contextlib import closing").count(), 1);
    assert_eq!(
        managed
            .matches("with closing(pool.borrow(k)) as _managed_stream, _managed_stream as stream:")
            .count(),
        2
    );
    assert_eq!(
        change(
            "context.py",
            &managed.replacen(
                "closing(pool.borrow(k)) as _managed_stream, _managed_stream",
                "pool.borrow(k)",
                1
            ),
            instruction
        ),
        managed
    );
    for bad in [
        format!("{example}\nprint(_managed_stream)\n"),
        format!("{example}\nclosing = handler\n"),
        simple.replace(" as stream", ""),
        simple.replace(" as stream", " as stream, log()"),
        simple.replace("with ", "async with "),
        simple.replace("pool.borrow(k)", "other(pool.borrow(k))"),
        managed.replace("_managed_stream as", "strange as"),
        managed.replace("from contextlib", "from other"),
    ] {
        refuse(instruction, &[("context.py", &bad)]);
    }
}

#[test]
fn standalone_scope_keeps_compound_and_already_wrapped_contexts_unchanged() {
    let plain = "def read(k):\n    with ports.open(k) as port:\n        return port.read()\n";
    let other = r#"
def pair(a,b):
    with ports.open(a) as left, ports.open(b) as right:
        copy(left, right)

def capture(key):
    from contextlib import closing
    with closing(ports.open(key)) as stream:
        return stream.tell()
"#;
    let command = "Close standalone handles from ports.open after use.";
    let source = format!("{plain}{other}");
    let changed = change("io.py", &source, command);
    assert!(changed.ends_with(other));
    assert_eq!(changed.matches("_managed_port").count(), 2);
    refuse(
        "Close direct handles from ports.open after use.",
        &[("io.py", &source)],
    );
    refuse(command, &[("io.py", other)]);
    let automatic = format!("In matching file\n{command}");
    let matched = run(&automatic, &[("a.py", other), ("b.py", plain)]);
    assert_eq!(matched.status, "proposed", "{:?}", matched.reason);
    assert!(matched.revisions[0].updated.is_none());
    assert!(matched.revisions[1].updated.is_some());
    for bad in [
        source.replace("contextlib", "custom"),
        source.replace("read(k)", "read(k, closing)"),
        source.replace("read(k)", "read(k, _managed_port)"),
        source.replace(
            "from contextlib import closing",
            "from contextlib import closing as unused",
        ),
        changed.replace("_managed_port as port", "unrelated as port"),
    ] {
        refuse(command, &[("io.py", &bad)]);
    }
}

#[test]
fn append_parameters_preserves_positional_and_keyword_boundaries() {
    for (old, expected) in [
        ("", "*, trace=False"),
        ("src, dst", "src, dst, *, trace=False"),
        ("src, /, flag=1", "src, /, flag=1, *, trace=False"),
        ("src, *, old=False,", "src, *, old=False, trace=False,"),
        ("src, *items", "src, *items, trace=False"),
        (
            "\n    src, *, old=None,\n",
            "\n    src, *, old=None,\n    trace=False,\n",
        ),
    ] {
        let program = |p: &str| format!("def open_doc({p}):\n    return obj.trace\n");
        let result = change(
            "x.py",
            &program(old),
            "Add keyword trace default False to open_doc.",
        );
        assert_eq!(result, program(expected));
    }
    let js = "function compose(a,b,) {\n  return a.trace(b);\n}\n";
    assert_eq!(
        change("x.js", js, "Add parameter trace to compose."),
        js.replace("b,)", "b, trace,)")
    );
}

#[test]
fn refuses_conflicting_signatures_or_non_constant_defaults() {
    for arg in [
        "trace",
        "*, trace=True",
        "trace=False",
        "**rest",
        "*, trace: int",
    ] {
        let src = format!("def generate({arg}):\n    pass\n");
        refuse(
            "Add keyword trace default False to generate.",
            &[("g.py", &src)],
        );
    }
    for value in ["tick()", "f'{read()}'", "True,other=2", "()", "[]"] {
        refuse(
            &format!("Add keyword flag default {value} to generate."),
            &[("g.py", "def generate():\n    pass\n")],
        );
    }
    for js in [
        "function render(...rest) {}",
        "function render(flag, b) {}",
        "function render() { return flag; }",
        "function render(a) { const flag = 0; }",
    ] {
        refuse("Add parameter flag to render.", &[("a.js", js)]);
    }
    refuse(
        "Add keyword flag default None to render.",
        &[("a.py", "def render():\n    return flag\n")],
    );
}

#[test]
fn pin_whole_instructions_only_after_every_demonstration_contributed_an_edit() {
    use sha2::{Digest, Sha256};
    let instructions = "Teach first from `read(v)` to `decode(v)` varying v.\n\
                         Teach second from `encode(v)` to `write(v)` varying v.\n\
                         Apply first in f.\nApply second in f.";
    for (a, b, count) in [
        ("read", "encode", 2),
        ("read", "write", 1),
        ("decode", "write", 0),
    ] {
        let source = format!("def f(x):\n    {a}(x)\n    {b}(x)\n");
        let result = run(instructions, &[("a.py", &source)]);
        assert_eq!(links(&result, "demonstrated_in"), count);
        let attrs = &result.native_graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .find(|n| n["type"] == "CodeProposal")
            .unwrap()["attrs"];
        if count == 2 {
            assert_eq!(
                attrs["plan_sha256"],
                format!("{:x}", Sha256::digest(instructions.as_bytes()))
            );
            assert_eq!(attrs["plan_lessons"], "2");
        } else {
            assert!(attrs.get("plan_sha256").is_none());
            assert!(attrs.get("plan_lessons").is_none());
        }
    }
}

const TRIGGERS: &str = r#"name: Tunnel
on:
  push:
    paths:
      - "**/*.txt"
      - "checks/old.rs"
      - "end"
  pull_request:
    paths:
      - checks/old.rs
jobs:
  paths:
    - "checks/old.rs"
"#;
const PATTERN_GROUP: &str =
    "Watch patterns checks/speed_*.rs and tools/new.js after checks/old.rs on push and pull_request.";

#[test]
fn explicit_trigger_patterns_keep_order_quoting_and_the_literal_file_boundary() {
    let expected = TRIGGERS
        .replace(
            "      - \"checks/old.rs\"",
            "      - \"checks/old.rs\"\n      - \"checks/speed_*.rs\"\n      - \"tools/new.js\"",
        )
        .replace(
            "      - checks/old.rs",
            "      - checks/old.rs\n      - 'checks/speed_*.rs'\n      - 'tools/new.js'",
        );
    for eol in ["\n", "\r\n"] {
        assert_eq!(
            change("ci.yaml", &TRIGGERS.replace('\n', eol), PATTERN_GROUP),
            expected.replace('\n', eol)
        );
    }
    let partial = TRIGGERS.replace(
        "      - checks/old.rs",
        "      - checks/old.rs\n      - 'checks/speed_*.rs'\n      - 'tools/new.js'",
    );
    assert_eq!(change("ci.yaml", &partial, PATTERN_GROUP), expected);
    refuse("Watch checks/speed_*.rs on push.", &[("ci.yaml", TRIGGERS)]);
    refuse(PATTERN_GROUP, &[("checks/f*.yaml", TRIGGERS)]);
    // The existing literal-only command can still name a file called patterns.
    assert!(change("ci.yaml", TRIGGERS, "Watch patterns on push.").contains("- 'patterns'"));
}

#[test]
fn decline_broad_or_conflicting_patterns_without_partial_workflow_edits() {
    for invalid in [
        "../bad",
        "checks/**.rs",
        "checks/*",
        "*/tests/ok",
        "checks/*.rs",
        "tools/*x.js",
        "bad+name",
        "!something",
        "*",
        "**",
        ".git/f*.rs",
        "d*/a.rs",
        "tools/new.js",
        "checks/old.rs",
        "a*/b",
        "x'y",
        "x?y",
        "abc\\x",
    ] {
        refuse(
            &PATTERN_GROUP.replace("checks/speed_*.rs", invalid),
            &[("ci.yaml", TRIGGERS)],
        );
    }
    for changed in [
        TRIGGERS.replace("  push:", "  push:\n    paths-ignore: ['skip']"),
        TRIGGERS.replace("      - checks/old.rs", "      - checks/new.rs"),
        TRIGGERS.replace(
            "      - checks/old.rs",
            "      - checks/old.rs\n      - checks/old.rs",
        ),
        TRIGGERS.replace(
            "      - checks/old.rs",
            "      - tools/new.js\n      - checks/old.rs",
        ),
        TRIGGERS.replace(
            "      - checks/old.rs",
            "      - checks/old.rs\n      - 'checks/speed_*.rs'",
        ),
        TRIGGERS.replace("\"end\"", "'!tools/new.js'"),
        TRIGGERS.replace("\"end\"", "*files"),
        TRIGGERS.replace("\"end\"", "[tools/new.js]"),
        TRIGGERS.replace("\"end\"", "&key tools/new.js"),
        TRIGGERS.replace("\"end\"", "true"),
    ] {
        refuse(PATTERN_GROUP, &[("ci.yaml", &changed)]);
    }
}

const METER: &str = r#"class Meter:
    def __init__(self):
        self.level = 0

    def clear(self):
        self.level = 0

    def step(self, delta):
        if delta:
            self.level += delta
        self.level -= 2
        self.level += 1


class Gauge:
    current = None

    def start(self):
        self.current = Meter()

    def reading(self):
        return self.current.level if self.current is not None else None

    def stop(self):
        self.current = None
"#;
const TRACK: &str = "Track maximum of level after += as highest in Meter.";
const OPTIONAL_FIELD: &str = "Report highest of optional current as peak after reading in Gauge.";

#[test]
fn sample_each_matching_update_and_follow_the_optional_owner() {
    let command = format!("{TRACK}\n{OPTIONAL_FIELD}");
    let input = format!("class Log:\n    def reset(self):\n        self.level = 0\n\n{METER}");
    for eol in ["\n", "\r\n"] {
        let revised = change("gauge.py", &input.replace('\n', eol), &command).replace("\r\n", "\n");
        assert!(revised.starts_with("class Log:\n    def reset(self):\n        self.level = 0\n"));
        assert_eq!(revised.matches("self.highest = 0").count(), 1);
        assert_eq!(revised.matches("if self.level > self.highest:").count(), 2);
        assert!(revised.contains("self.level += delta\n            if self.level > self.highest:\n                self.highest = self.level\n        self.level -= 2"));
        assert!(revised.contains("def peak(self):\n        source = self.current\n        return source.highest if source is not None else None\n\n    def stop"));
    }
    let other = "Track minimum of level after -= as floor in Meter.";
    let low = change("gauge.py", METER, other);
    assert_eq!(low.matches("if self.level < self.floor:").count(), 1);
    assert!(low.contains("self.level -= 2\n        if self.level < self.floor:"));
    let measured = change("gauge.py", METER, TRACK);
    let added = change("gauge.py", &measured, &command);
    let planned = change("gauge.py", METER, &command);
    assert_eq!(added, planned);
    assert_eq!(
        links(&run(&command, &[("gauge.py", METER)]), "agrees_with"),
        2
    );
}

#[test]
fn counters_with_conflicting_writes_or_unsupported_scopes_are_refused() {
    let ok = change("gauge.py", METER, TRACK);
    for broken in [
        METER.replace("class Meter:", "class Meter(Base):"),
        METER.replace(
            "    def clear",
            "    @property\n    def level(self):\n        return 2\n\n    def clear",
        ),
        METER.replacen(
            "self.level = 0",
            "if disabled:\n            return\n        self.level = 0",
            1,
        ),
        METER.replace(
            "    def step",
            "    def skip(self):\n        alias = self\n        alias.level += 2\n\n    def step",
        ),
        format!("{METER}\ndef reset(meter):\n    meter.highest = 0\n"),
        METER.replace("self.current = None", "self.current.highest = 0"),
        METER.replace("class Meter:", "class Meter:\n    __slots__ = ('level',)"),
        METER.replace("class Meter:", "class Meter:\n    highest = 0"),
        METER.replace(
            "def clear(self):",
            "def clear(self):\n        self.highest = 0",
        ),
        METER.replace("self.level = 0", "self.level = seed"),
        METER.replace("self.level = 0", "if enabled:\n            self.level = 0"),
        METER.replace("self.level += delta", "self.level = delta"),
        METER.replace("self.level += delta", "self.level, other = values"),
        METER.replace("self.level += delta", "del self.level"),
        METER.replace("self.level += delta", "setattr(self, 'level', 1)"),
        METER.replace("self.level += delta", "self.level *= 2"),
        METER.replace(
            "self.level += delta",
            "self = other\n            self.level += delta",
        ),
        METER.replace(
            "self.level += delta",
            "def other(self):\n                self.level += delta",
        ),
        METER.replace(
            "self.level += delta",
            "return\n            self.level += delta",
        ),
        METER.replace("self.level += delta", "self.level += delta; log()"),
        METER.replace("self.level += delta", "self.level += delta # existing note"),
        METER.replace("self.level +=", "self.level -="),
        ok.replace("self.highest = self.level", "self.highest = 1"),
        ok.replace("if self.level >", "if self.level <"),
        ok.replacen("self.highest = 0", "pass", 1),
        ok.replace(
            "def clear(self):",
            "def clear(self):\n        self.highest = 0",
        ),
        format!("{METER}\nclass Meter:\n    pass\n"),
    ] {
        refuse(TRACK, &[("gauge.py", &broken)]);
    }
    for task in [
        TRACK.replace("highest", "level"),
        TRACK.replace("highest", "__private"),
        TRACK.replace("highest", "false name"),
        TRACK.replace("maximum", "average"),
        TRACK.replace("+=", "*="),
    ] {
        refuse(&task, &[("gauge.py", METER)]);
    }
}

#[test]
fn optional_report_requires_a_unique_initialized_field_and_compatible_peer() {
    let command = format!("{TRACK}\n{OPTIONAL_FIELD}");
    let complete = change("gauge.py", METER, &command);
    refuse(OPTIONAL_FIELD, &[("gauge.py", METER)]);
    refuse(
        &format!("{OPTIONAL_FIELD}\n{TRACK}"),
        &[("gauge.py", METER)],
    );
    for broken in [
        METER.replace(
            "current = None\n\n    def start",
            "other = None\n\n    def start",
        ),
        METER.replace("self.current = Meter()", "self.current = Other()"),
        METER.replace("def start(self)", "def start(self, Meter)"),
        METER.replace("self.current = Meter()", "self.current = load.Meter()"),
        METER.replace(
            "self.current = Meter()",
            "self.current = Meter()\n        self.current = Meter()",
        ),
        METER.replace("def stop(self)", "def peak(self)"),
        METER.replace("def stop(self)", "def reading(self)"),
        METER.replace(
            "return self.current.level if self.current is not None else None",
            "return None",
        ),
        METER.replace("self.current = None", "self.current = fallback"),
        METER.replace(
            "self.current = None",
            "other = self\n        other.current = fallback",
        ),
        METER.replace(
            "    def reading",
            "    @property\n    def current(self):\n        return None\n\n    def reading",
        ),
        format!("{METER}\ngauge = Gauge()\ngauge.peak = fallback\n"),
        complete.replace(
            "return source.highest if source is not None else None",
            "return source.highest",
        ),
        complete.replace("source = self.current", "source = other"),
        complete.replace("def stop(self):", "def stop(self):\n        self.peak = 0"),
    ] {
        refuse(&command, &[("gauge.py", &broken)]);
    }
}

const FIXTURE: &str = "import unittest\n\nclass Orders(unittest.TestCase):\n    def setUp(self):\n        self.cart = ['pears']\n\n    def total(self, items):\n        return len(items)\n\n    # Existing quantities\n    def test_empty(self):\n        self.assertEqual(self.total([]), 0)\n";
const TEST_ORDER: &str = r#"Add regression test_filled in Orders using `{"checks":[{"method":"total","args":[{"fixture":"cart"}],"expect":{".":1}}]}`."#;

#[test]
fn explicit_tests_keep_siblings_and_resolve_renamed_fixtures() {
    for (field, method) in [("cart", "total"), ("delivery", "size")] {
        let src = FIXTURE
            .replace("cart", field)
            .replace("total", method)
            .replace('\n', "\r\n");
        let command = TEST_ORDER.replace("cart", field).replace("total", method);
        let rendered = change("test_quantity.py", &src, &command);
        let addition=format!("    def test_filled(self):\r\n        result_1 = self.{method}(self.{field})\r\n        self.assertEqual(result_1, 1)\r\n\r\n");
        assert_eq!(
            rendered,
            src.replace("    # Existing", &format!("{addition}    # Existing"))
        );
    }
}

#[test]
fn deny_ambiguous_tests_or_executable_fragments_in_scenarios() {
    for request in [
        TEST_ORDER.replace("test_filled", "test_empty"),
        TEST_ORDER.replace("cart", "missing"),
        TEST_ORDER.replace("cart", "cart[0]"),
        TEST_ORDER.replace("total", "setUp"),
        TEST_ORDER.replace("total", "total()"),
        TEST_ORDER.replace(r#"".""#, r#""a[0]()"#),
        TEST_ORDER.replace(r#"".""#, r#""__class__"#),
        TEST_ORDER.replace(r#"".""#, r#""value[0:4]"#),
        TEST_ORDER.replace(r#""expect":{".":1}"#, r#""expect":{}"#),
        TEST_ORDER.replace(r#""expect":{".":1}"#, r#""expect":{".":1},"extra":1"#),
    ] {
        refuse(&request, &[("test_order.py", FIXTURE)]);
    }
    for altered in [
        FIXTURE.replace("(unittest.TestCase)", "(object)"),
        FIXTURE.replace("self, items", "self, items, store"),
        FIXTURE.replace("self.cart =", "if True:\n            self.cart ="),
        FIXTURE.replace("self.cart =", "self.cart = None\n        self.cart ="),
        FIXTURE.replace("def total", "@property\n    def total"),
        format!("{FIXTURE}\n    test_filled = object()\n"),
    ] {
        refuse(TEST_ORDER, &[("test_order.py", &altered)]);
    }
    refuse(TEST_ORDER, &[("library.py", FIXTURE)]);
}

const FORM: &str = "<main>\n  <p id='notes'>One</p>\n  <button type='button' id='upload'>Upload</button>\n</main>\n";
const LABEL: &str =
    "Label button upload from Upload to `Send now` with help details `One < two & three > four.`";
const CLICK: &str = "Report click on upload via announce on failure from `Missing.` to `Can't send.` on success `Sent!`";
const SAVE_JS: &str = "const find = (key) => document.getElementById(key);\nfunction announce(message) { show(message); }\nfind('upload').onclick = () => {\n  if (!file) { announce('Choose file'); return; }\n  try { send(file); }\n  catch { announce('Missing.'); return; }\n  update(); clear();\n};\n";

#[test]
fn a_button_description_is_text_and_uses_one_existing_button() {
    let request = format!("Change text of notes from One to `More details`\n{LABEL}");
    let result = change("page.html", &FORM.replace('\n', "\r\n"), &request);
    assert!(result.contains("<p id='notes'>More details</p>\r\n"));
    assert!(result.contains("<small id=\"details\">One &lt; two &amp; three &gt; four.</small>\r\n  <button type='button' id='upload' aria-describedby=\"details\">Send now</button>"));
    for wrong in [
        FORM.replace("Upload", "<span>Upload</span>"),
        FORM.replace("Upload", "<!-- note -->Upload"),
        FORM.replace("Upload", "Send"),
        FORM.replace("'upload'", "'upload' ID='other'"),
        FORM.replace("type=", "aria-labelledby='notes' type="),
        FORM.replace("type=", "aria-describedby='notes' type="),
        format!("{FORM}<div id='details'>Something else</div>"),
        format!("{FORM}<input id=upload>"),
        format!("<template>{FORM}</template>"),
        FORM.replace("button", "span"),
    ] {
        refuse(LABEL, &[("test.html", &wrong)]);
    }
}

#[test]
fn report_click_distinguishes_a_success_from_early_exit_and_prior_status() {
    for script in [
        SAVE_JS.to_string(),
        SAVE_JS.replace("find('upload')", "document.getElementById('upload')"),
    ] {
        let result = change("test.mjs", &script, CLICK);
        assert_eq!(
            result,
            script
                .replace("Missing.", "Can\\'t send.")
                .replace("clear();", "clear();\n  announce('Sent!');")
        );
    }
    for bad in [
        SAVE_JS.replace("return; }", "}"),
        SAVE_JS.replace("send(file);", "return send(file);"),
        SAVE_JS.replace("send(file);", "send(file); announce('Ok');"),
        SAVE_JS.replace("getElementById(key)", "getElementById('fixed')"),
        SAVE_JS.replace("getElementById", "getElementsByName"),
        SAVE_JS.replace("clear();", "clear(); announce('Already done');"),
        SAVE_JS.replace("clear();", "if (!ok) return;"),
        SAVE_JS.replace("Missing.", "Changed."),
        format!("{SAVE_JS}find('upload').onclick=run;\n"),
        format!("{SAVE_JS}announce = other;\n"),
    ] {
        refuse(CLICK, &[("script.js", &bad)]);
    }
}

#[test]
fn a_failed_callback_change_withholds_the_entire_html_edit() {
    let request = format!("In matching file\n{LABEL}\n{CLICK}");
    let files = [("page.html", FORM), ("send.js", SAVE_JS)];
    let result = run(&request, &files);
    assert_eq!(result.status, "proposed", "{:?}", result.reason);
    assert_eq!(result.revisions.len(), 2);
    refuse(
        &request,
        &[
            ("page.html", FORM),
            ("send.js", &SAVE_JS.replace("Missing.", "Stale.")),
        ],
    );
    refuse(&request, &[files[0], files[1], ("duplicate.html", FORM)]);
}

const ITEM: &str = "Insert item freight after tax in invoice.";
const CALL: &str = "Insert call `check(r.get('freight', 0), 500)` after `check(r['count'], MAX)` in invoice varying r.";
const TERM: &str = "Insert term `r.get('freight', 0)` after `r['cost']` in invoice varying r.";

#[test]
fn short_insertions_bind_independent_names_and_keep_unrelated_computation() {
    let before = r#"def invoice(orders):
    for record in orders:
        fields(record, ("count", "cost"), ("tax",))
        check(record['count'], MAX)
    for product in orders:
        amount = (
            product['tax']
            + product['cost']
            + adjustments(product, scale=2) // 3
        )
"#;
    let steps = [ITEM, CALL, TERM].join("\n");
    let after = before
        .replace("(\"tax\",)", "(\"tax\", \"freight\")")
        .replace("MAX)", "MAX)\n        check(record.get('freight', 0), 500)")
        .replace(
            "['cost']",
            "['cost']\n            + product.get('freight', 0)",
        );
    assert_eq!(change("calc.py", before, &steps), after);
    let partial = change("calc.py", before, CALL);
    assert_eq!(change("calc.py", &partial, &steps), after);
    let reply = run(&steps, &[("calc.py", before)]);
    assert_eq!(links(&reply, "agrees_with"), 2);
}

#[test]
fn insertions_into_sequences_keep_local_quotes_indentation_and_commas() {
    for (a, b) in [
        ("['tax', 'late']", "['tax', 'freight', 'late']"),
        ("('a', 'tax',)", "('a', 'tax', 'freight',)"),
        (
            "(\n        'tax',\n    )",
            "(\n        'tax',\n        'freight',\n    )",
        ),
        ("[\"tax\"]", "[\"tax\", \"freight\"]"),
    ] {
        let src = format!("def invoice():\n    return {a}\n");
        assert_eq!(change("v.py", &src, ITEM), src.replace(a, b));
    }
}

#[test]
fn refuse_sequence_insertions_on_ambiguous_or_conflicting_data() {
    for expr in [
        "['tax', 'tax']",
        "['freight', 'tax']",
        "['tax', 'freight', 'freight']",
        "['tax', *unknown]",
        "['tax', other]",
        "['tax', # note\n     'x']",
        "f(('freight',), ('tax',))",
        "f(('tax',), ('tax',))",
        "('tax')",
        "['tax', 'fr\\x65ight']",
        "['Tax']",
    ] {
        refuse(
            ITEM,
            &[("v.py", &format!("def invoice():\n    return {expr}\n"))],
        );
    }
    let good = "def invoice():\n    return ['tax']\n";
    for name in ["tax", "a-b", "v')", "many words"] {
        refuse(&ITEM.replace("freight", name), &[("v.py", good)]);
    }
}

#[test]
fn insert_a_term_at_either_end_or_in_the_middle_of_an_addition() {
    for (old, new) in [
        ("p['cost']+x", "p['cost']+p.get('freight', 0)+x"),
        ("x + p['cost']", "x + p['cost'] + p.get('freight', 0)"),
        (
            "x * 3 + p['cost'] + y % 3",
            "x * 3 + p['cost'] + p.get('freight', 0) + y % 3",
        ),
        (
            "A * (p['cost'] + y)",
            "A * (p['cost'] + p.get('freight', 0) + y)",
        ),
    ] {
        let src = format!("def invoice(p):\n    return {old}\n");
        assert_eq!(change("v.py", &src, TERM), src.replace(old, new));
    }
}

#[test]
fn insert_only_at_a_unique_direct_operand_or_statement_in_this_scope() {
    let src = "def invoice(p):\n    def inner(x):\n        check(x['count'], MAX)\n        return x['cost']+3\n    check(p['count'], MAX)\n    return 10 + p['cost']\n";
    let after = change("v.py", src, &format!("{CALL}\n{TERM}"));
    assert!(after.contains("return x['cost']+3\n"));
    assert_eq!(after.matches("p.get('freight', 0)").count(), 2);
    assert!(!after.contains("x.get("));
    for expr in [
        "p['cost']*x + y",
        "x - p['cost']",
        "p['cost'] + p['cost']",
        "x + p['cost'] + p.get('freight', 5)",
        "p.get('freight', 0) + p['cost']",
        "p['cost'] + p.get(\"freight\", 0)",
        "p['cost'] + q.get('freight', 0)",
        "p['cost'] + 1 + p.get('freight', 0)",
        "p['cost'] + (p['freight'] + 1)",
        "[p['cost'] + 1 for p in orders]",
        "(lambda p: p['cost']+1)",
        "(p['cost']  # amount\n        + 1)",
        "f\"{p['cost']+1}\"",
    ] {
        refuse(
            TERM,
            &[("v.py", &format!("def invoice(p):\n    return {expr}\n"))],
        );
    }
    for body in [
        "x = check(p['count'], MAX)", "check(p['count'], MAX)  # note",
        "check(p['count'], MAX); more()", "return\n    check(p['count'], MAX)",
        "check(p['count'], MAX)\n    check(q['count'], MAX)",
        "check(p['count'], MAX)\n    check(p.get('freight', 0), 250)",
        "check(p['count'], MAX)\n    other()\n    check(p.get('freight', 0), 500)",
        "check(p['count'], MAX)\n    check(p.get('freight', 0), 500)\n    check(p.get('freight', 0), 500)",
    ] {
        refuse(CALL, &[("v.py",&format!("def invoice(p):\n    {body}\n"))]);
    }
}

#[test]
fn insertion_requires_the_same_identifiers_in_two_single_expressions() {
    let src = "def invoice(p):\n    check(p['count'], MAX)\n    return p['cost'] + 3\n";
    for bad in [
        CALL.replace("r.get", "other.get"),
        CALL.replace("500)", "500); change()"),
        CALL.replace("500)", "500) # result"),
        CALL.replace("varying r", "varying r and r"),
        CALL.replace("varying r", "varying f"),
        TERM.replace("r.get('freight', 0)", "term * 2"),
        TERM.replace("r.get('freight', 0)", "r['cost']"),
        TERM.replace("r.get('freight', 0)", "r['cost'] if enabled else 0"),
    ] {
        refuse(&bad, &[("v.py", src)]);
    }
    let two = "Insert call `close(a, b)` after `open(a, b)` in invoice varying a and b.";
    let two_src = "def invoice(l,r):\n    open(l,r)\n";
    assert_eq!(
        change("v.py", two_src, two),
        format!("{two_src}    close(l, r)\n")
    );
    refuse(two, &[("v.py", &two_src.replace("open(l,r)", "open(l,l)"))]);
}

#[test]
fn later_changes_cannot_rebind_earlier_insertion_operands_or_move_a_neighbour() {
    let src = "def invoice(p):\n    check(p['count'], MAX)\n";
    let other = "Insert call `audit(r)` after `check(r['count'], MAX)` in invoice varying r.";
    refuse(&format!("{CALL}\n{other}"), &[("v.py", src)]);
    let change_row = r#"Teach rename block `{"language":"python","before":"check(p['count'], MAX)\ncheck(p.get('freight', 0), 500)","after":"check(q['count'], MAX)\ncheck(q.get('freight', 0), 500)"}`.
Apply rename in invoice."#;
    let reason = refuse(&format!("{CALL}\n{change_row}"), &[("v.py", src)]);
    assert!(reason.contains("captured operands"), "{reason}");
}

#[test]
fn direct_expression_examples_preserve_text_on_both_sides_of_escapes() {
    let s = "def invoice(p):\n    check(p['base\\nunits'])\n";
    let teach="Teach apply_fee from `check(r['tax\\nunits'])` to `fee(r['tax\\nunits'])` varying r.\nApply apply_fee in invoice.";
    refuse(teach, &[("x.py", s)]);
    assert_eq!(
        change("x.py", s, &teach.replace("tax", "base")),
        s.replace("check", "fee")
    );
}

const PALETTE: &str = include_str!("fixtures/palette.mjs");
const DETACH: &str = "End stroke.tone outside swatches on entry to updateList";
const PREVIEW: &str = "Restore preview fields for stroke.tone on board cancellation using stroke.inputs unless edited";

#[test]
fn restore_the_observed_fields_without_capturing_existing_names() {
    let plan = format!("In matching file\n{DETACH}\n{PREVIEW} because `Respect later edits.`");
    for nl in ["\n", "\r\n"] {
        let text = change("a.mjs", &PALETTE.replace('\n', nl), &plan);
        assert!(text.contains(&format!("updateList(){{{nl}  if(stroke?.tone && !swatches.includes(stroke.tone))stroke=undefined;")));
        assert!(
            text.contains("stroke.inputs??=[\"hue\",\"gain\"].map(i=>field(\"tone-\"+i).value);")
        );
        assert!(text.contains(&format!(
            "// Respect later edits.{nl}    for(const [i_,i] of [\"hue\",\"gain\"].entries())"
        )));
        assert!(text.contains("const field_=field(\"tone-\"+i);"));
        assert!(text.contains(
            "if(field_.value===stroke.tone[i].toFixed(2))field_.value=stroke.inputs[i_];"
        ));
        assert_eq!(
            text.matches("Object.assign(stroke.tone,stroke.saved)")
                .count(),
            1
        );
    }
    let linked = run(&plan, &[("a.mjs", PALETTE)]);
    for (kind, key, value) in [
        ("CodeCollectionMembership", "collection", "swatches"),
        ("CodeFieldRollback", "format", ".toFixed(2)"),
    ] {
        assert!(linked.native_graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .any(|n| n["type"] == kind && n["attrs"][key] == value));
    }
    refuse(&plan, &[("a.mjs", PALETTE), ("b.mjs", PALETTE)]);
}

#[test]
fn infer_the_capitalization_from_the_lookup_and_the_precision_from_the_model() {
    let variant = PALETTE
        .replace("field(", "document.getElementById(")
        .replace("tone-\"+i)", "tone-\"+i.toUpperCase())")
        .replace("toFixed(2)", "toFixed(6)")
        .replace("const i of", "const channel of")
        .replace("+i.to", "+channel.to")
        .replace("patch[i]", "patch[channel]");
    let plan = format!("In matching file\n{PREVIEW}");
    let result = change("colour.js", &variant, &plan);
    assert!(result.contains(
        "[\"HUE\",\"GAIN\"].map(channel=>document.getElementById(\"tone-\"+channel).value)"
    ));
    assert!(
        result.contains("const field=document.getElementById(\"tone-\"+channel.toUpperCase());")
    );
    assert!(result.contains("stroke.tone[channel].toFixed(6)"));
    assert!(!result.contains("swatches.includes"));
}

#[test]
fn one_ambiguous_or_conflicting_preview_withholds_both_gesture_changes() {
    let plan = format!("In matching file\n{DETACH}\n{PREVIEW}");
    for altered in [
        PALETTE.replace("let stroke", "let stroke=old"),
        PALETTE.replace("stroke={}", "stroke={inputs:old}"),
        PALETTE.replace("stroke={}", "stroke={...old}"),
        PALETTE.replace("stroke={}", "stroke={__proto__:old}"),
        PALETTE.replace("stroke={}", "stroke=previous"),
        PALETTE.replace("stroke={}", "if(event.valid)stroke={}"),
        PALETTE.replace("stroke.saved={...stroke.tone}", "stroke.saved=stroke.tone"),
        PALETTE.replace("updateList()", "updateList(swatches)"),
        PALETTE.replace("of swatches", "of entries"),
        PALETTE.replace("swatches = []", "swatches = {}"),
        PALETTE.replace("const patch", "const alias=stroke;\n    const patch"),
        PALETTE.replace("const patch", "const stroke=other;\n    const patch"),
        PALETTE.replace("const patch", "stroke['inputs']=8;\n    const patch"),
        PALETTE.replace("if(!stroke)return;", "if(!event.ok)return;"),
        PALETTE.replace("hue\",\"gain", "hue\",\"Hue"),
        PALETTE.replace("hue\",\"gain", "hue\",,\"gain"),
        PALETTE.replace("patch[i]", "patch[other]"),
        PALETTE.replace("toFixed(2)", "toFixed(digits)"),
        PALETTE.replace("tone-\"+i", "tone-\"+id(i)"),
        PALETTE.replace("field(\"tone-", "missing(\"tone-"),
        PALETTE.replace("getElementById(key)", "getElementById('fixed')"),
        PALETTE.replace("stroke.saved);refresh", "stroke.saved);other"),
        PALETTE.replace("if(stroke?.tone)", "if(stroke?.tone) /* keep */"),
        PALETTE.replace("stroke.saved);refresh", "stroke.saved);report();refresh"),
        format!("{PALETTE}board.onpointermove=fallback;\n"),
        format!("{PALETTE}board['onpointercancel']=fallback;\n"),
        format!("{PALETTE}board.addEventListener('pointermove', handle);\n"),
        format!("{PALETTE}document.getElementById=other;\n"),
        format!("{PALETTE}Object.assign=update;\n"),
        format!("{PALETTE}const Object=other;\n"),
        format!("{PALETTE}const undefined=4;\n"),
        format!("{PALETTE}if(stroke)stroke.inputs=0;\n"),
    ] {
        refuse(&plan, &[("a.mjs", &altered)]);
    }
    for request in [
        plan.replace("stroke.inputs", "stroke.saved"),
        plan.replace("stroke.inputs", "stroke.toString"),
        plan.replace("stroke.inputs", "stroke.tone"),
        plan.replace("stroke.inputs", "other.inputs"),
        plan.replace("stroke.inputs", "stroke.extra.inputs"),
        format!("{plan} because `split\u{2028}line`"),
    ] {
        refuse(&request, &[("a.mjs", PALETTE)]);
    }
    let complete = change("a.mjs", PALETTE, &plan);
    for partial in [
        complete.replace("inputs??=", "inputs="),
        complete.replace("===stroke.tone[i]", "===old[i]"),
        complete.replace("!swatches.includes", "swatches.includes"),
        complete
            .lines()
            .filter(|line| !line.contains("inputs??="))
            .collect::<Vec<_>>()
            .join("\n"),
    ] {
        refuse(&plan, &[("a.mjs", &partial)]);
    }
}
