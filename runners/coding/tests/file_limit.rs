use ocelot_code::{
    discovery::{discover, Search},
    propose, Proposal, Request, Snapshot,
};

const TASK: &str = r#"Cap Ledger.data with ceiling during Store.batch using `{"bits":32,"invalid":"bad size","unavailable":"detached","exceeded":"too long"}`"#;
const OWNER: &str = include_str!("fixtures/ledger/api.py");
const WRITER: &str = include_str!("fixtures/ledger/ledger.py");

fn inputs(owner: &str, writer: &str) -> Vec<Snapshot> {
    vec![
        Snapshot {
            path: "demo/ledger.py".into(),
            text: writer.into(),
        },
        Snapshot {
            path: "demo/api.py".into(),
            text: owner.into(),
        },
    ]
}

fn apply(owner: &str, writer: &str, task: &str) -> Proposal {
    propose(&Request {
        instructions: task.into(),
        sources: inputs(owner, writer),
    })
}

fn edits(p: Proposal) -> (String, String) {
    assert_eq!(p.status, "proposed", "{:?}", p.reason);
    assert_eq!(p.revisions.len(), 2);
    let get = |suffix: &str| {
        p.revisions
            .iter()
            .find(|r| r.path.ends_with(suffix))
            .unwrap()
            .updated
            .clone()
            .unwrap()
    };
    (get("api.py"), get("ledger.py"))
}

fn refused(p: Proposal) {
    assert_eq!(p.status, "needs_clarification", "{}", p.patch);
    assert!(p.patch.is_empty() && p.revisions.is_empty());
}

#[test]
fn discovers_both_ends_and_rechecks_the_same_effects() {
    let mut sources = inputs(OWNER, WRITER);
    sources.push(Snapshot {
        path: "demo/client.py".into(),
        text: "class Stub:\n    pass\nfrom .api import Store\n".into(),
    });
    let p = discover(Search {
        ticket: "Bound batches".into(),
        instructions: Some(TASK.into()),
        sources,
    })
    .unwrap()
    .proposal;
    let graph = &p.native_graph;
    let count = |kind: &str| {
        graph["edges"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|e| e["type"] == kind)
            .count()
    };
    assert_eq!(count("forwards_limit"), 1);
    assert_eq!(count("satisfied_by"), 2);
    assert_eq!(count("rechecks_file_use"), 5);
    let (api, writer) = edits(p);
    assert!(api.contains("def batch(self, reason=None, *, ceiling=None):"));
    assert!(api.contains("self.sink.enter(ceiling)"));
    assert!(api.contains("0 <= ceiling < 2**32"));
    assert!(writer.contains("\"Open détaché\"\n        self._ceiling = None"));
    assert_eq!(writer.matches("self._ceiling = None").count(), 2);
    assert!(writer.contains("self._check_data_end(pos + memoryview(buf).nbytes)"));
    assert!(writer.contains("self._check_data_end(self.data.tell() + memoryview(block).nbytes)"));
    assert!(writer.find("max(os.fstat").unwrap() < writer.find("self.data.truncate").unwrap());
    assert_eq!(apply(&api, &writer, TASK).status, "already_satisfied");
}

#[test]
fn mixed_newline_conventions_across_files_and_existing_keyword_only() {
    let api = OWNER
        .replace("reason=None", "*, reason")
        .replace('\n', "\r\n");
    let (a, b) = edits(apply(&api, WRITER, TASK));
    assert!(a.contains("*, reason, ceiling=None):\r\n"));
    assert!(!a.replace("\r\n", "").contains('\n'));
    assert!(!b.contains('\r'));
    assert_eq!(apply(&a, &b, TASK).status, "already_satisfied");
}

#[test]
fn no_half_installation_and_no_changing_a_contract_in_place() {
    let (a, b) = edits(apply(OWNER, WRITER, TASK));
    refused(apply(&a, WRITER, TASK));
    refused(apply(OWNER, &b, TASK));
    refused(apply(&a, &b, &TASK.replace("32", "18")));
    refused(apply(&a, &b.replace("end > ", "end >= "), TASK));
    refused(apply(
        &a,
        &b.replace(
            "        self._ceiling = None\n        fcntl",
            "        fcntl",
        ),
        TASK,
    ));
    refused(apply(&a.replace("enter(ceiling)", "enter()"), &b, TASK));
    refused(apply(
        &a,
        &b.replace("pos + memoryview", "0 + memoryview"),
        TASK,
    ));
    refused(apply(
        &a,
        &b.replace("self._check_data_end(pos", "self._check_data_end(-pos"),
        TASK,
    ));
}

#[test]
fn requires_one_import_a_matched_lifetime_and_no_receiver_changes() {
    for (before, after) in [
        (".ledger", ".wrong"),
        ("self.sink.leave()", "self.other.leave()"),
        ("@contextmanager", "@other"),
        (
            "yield self.sink",
            "self.sink = None\n            yield self.sink",
        ),
        ("Ledger(path)", "Other(path)"),
        ("finally:", "except Exception:"),
        ("reason=None", "ceiling=None"),
        ("class Store:", "class Store(Other):"),
        ("self.sink.enter()", "self.sink.enter(1)"),
        ("import Ledger", "import Ledger as Other"),
        ("from .ledger", "type = str\nfrom .ledger"),
    ] {
        refused(apply(&OWNER.replace(before, after), WRITER, TASK));
    }
    let mut sources = inputs(OWNER, WRITER);
    sources.push(Snapshot {
        path: "other.py".into(),
        text: "class \\\n  Ledger:\n    pass\n".into(),
    });
    refused(
        discover(Search {
            ticket: TASK.into(),
            instructions: None,
            sources,
        })
        .unwrap()
        .proposal,
    );
}

#[test]
fn unknown_uses_or_missing_cleanup_withhold_even_the_valid_file() {
    for (before, after) in [
        ("self.leave()", "pass"),
        ("except BaseException", "except ValueError"),
        ("raise\n", "return\n"),
        ("fcntl.LOCK_UN", "fcntl.LOCK_EX"),
        ("self.data.truncate(self.size)", "pass"),
        ("self.data.fileno()", "self.data.raw.fileno()"),
        (
            "return os.pwrite",
            "escape(number)\n        return os.pwrite",
        ),
        ("return os.pwrite", "number = 3\n        return os.pwrite"),
        ("number, buf, pos)", "number, buf, advance())"),
        (
            "return self.data.write(block)",
            "if block and self.data.write(block):\n            return 1",
        ),
        (
            "return self.data.write(block)",
            "alias = self.data\n        return alias.write(block)",
        ),
        ("self.size = 0", "self._ceiling = 3"),
        ("import os", "import os\nmemoryview = bytes"),
        ("import os", "import os\nfrom other import os"),
        ("self.data.write(block)", "self.data.writelines(block)"),
        (
            "self.size = 0",
            "self.saved = self.data\n        self.size = 0",
        ),
        (
            "self.data.truncate(self.size)",
            "self.data.write(b'X')\n            self.data.truncate(self.size)",
        ),
    ] {
        refused(apply(OWNER, &WRITER.replace(before, after), TASK));
    }
}

#[test]
fn reader_contract_is_positional_and_prohibitions_must_bind() {
    let transfer = format!(
        "{WRITER}\n    def transfer(self, dest):\n        send(self.data.fileno(), dest)\n"
    );
    refused(apply(OWNER, &transfer, TASK));
    let read = TASK.replace('}', r#","readers":["send"]}"#);
    edits(apply(OWNER, &transfer, &read));
    refused(apply(
        OWNER,
        &transfer.replace(
            "send(self.data.fileno(), dest)",
            "send(dest, self.data.fileno())",
        ),
        &read,
    ));
    refused(apply(OWNER, WRITER, &read));
    let deny = TASK.replace('}', r#","deny":[["transfer","no transfer"]]}"#);
    let (a, b) = edits(apply(OWNER, &transfer, &deny));
    assert!(b.contains("raise ValueError('no transfer')\n        send("));
    assert_eq!(apply(&a, &b, &deny).status, "already_satisfied");
    refused(apply(OWNER, WRITER, &deny));
}

#[test]
fn malformed_instructions_never_release_an_edit() {
    for task in [
        TASK.replace("32", "0"),
        TASK.replace("32", "65"),
        TASK.replace("bits", "bytes"),
        TASK.replace("ceiling", "type"),
        TASK.replace("ceiling", "if"),
        TASK.replace("too long", "don't"),
        TASK.replace("Ledger.data", "Store.data"),
        format!("{TASK}\n{TASK}"),
        TASK.replace("Ledger.data", "Ledger"),
    ] {
        refused(apply(OWNER, WRITER, &task));
    }
}

#[test]
fn guard_counts_copy_bytes_and_refuses_unrelated_loops() {
    let writer=format!("def pump(inp, output, left):\n    while left:\n        chunk = inp.read(min(left, 256))\n        output.write(chunk)\n        left -= len(chunk)\n\n{WRITER}\n    def stream(self, source, wanted):\n        pump(source, self.data, wanted)\n");
    let (api, disk) = edits(apply(OWNER, &writer, TASK));
    assert!(disk.contains("self._check_data_end(self.data.tell() + wanted)"));
    assert_eq!(apply(&api, &disk, TASK).status, "already_satisfied");
    for (original, bad) in [
        ("min(left, 256)", "max(left, 256)"),
        ("left -= len(chunk)", "left -= 1"),
        (
            "output.write(chunk)",
            "output.write(chunk)\n        output.write(chunk)",
        ),
        ("output.write(chunk)", "emit(output, chunk)"),
        (
            "output.write(chunk)",
            "chunk = chunk + b'!'\n        output.write(chunk)",
        ),
        (
            "output.write(chunk)",
            "output.write(chunk)\n        remember(output)",
        ),
        ("while left:", "left += 1\n    while left:"),
        ("    while left:", "    while left:\n        continue"),
    ] {
        refused(apply(OWNER, &writer.replace(original, bad), TASK));
    }
}

#[test]
fn refuse_ambiguous_binding_and_use_real_keyword_separators() {
    let (api, _) = edits(apply(
        &OWNER.replace("reason=None", "reason=2*3"),
        WRITER,
        TASK,
    ));
    assert!(api.contains("reason=2*3, *, ceiling=None"));
    for (a, b) in [
        (
            "class Ledger:",
            "class Ledger:\n    def __len__(self):\n        return 0\n",
        ),
        (
            "self.size = 0",
            "self.size = 0\n        remember(getattr(self, 'data'))",
        ),
        ("\"r+b\"", "\"a+b\""),
        ("import os", "import os\nLedger = None"),
    ] {
        refused(apply(OWNER, &WRITER.replace(a, b), TASK));
    }
    refused(apply(
        OWNER,
        WRITER,
        &TASK.replace("ceiling", "check_data_end"),
    ));
}
