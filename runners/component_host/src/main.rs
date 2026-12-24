//! Local, serial worker dispatcher. Each request starts a distinct stream session.
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::fs;
use std::io::{self, BufRead, Read, Write};
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::mpsc;
use std::time::{Duration, Instant};
use substrate_rs::{
    component_aperture, component_cache, component_contract, component_placement,
    component_selection,
};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
fn hash(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

const READY_FRAME: &[u8] = b"{\"ok\":true,\"type\":\"ready\",\"protocol\":1}\n";
const WORKER_TIMEOUT: Duration = Duration::from_secs(10);
const RESPONSE_BUDGET: usize = 16 * 1024 * 1024;
// The generated worker caps a process at 64 sessions; recycle before that cap.
const DIRECT_SESSIONS: u32 = 63;

struct Host {
    candidate: Option<(PathBuf, String)>,
    persistent_candidate: Option<(PathBuf, String)>,
    direct_child: Option<Persistent>,
    root: PathBuf,
    python: PathBuf,
    cache: PathBuf,
    previous: Value,
    revision: String,
    staging: tempfile::TempDir,
}

#[derive(Debug)]
struct Launch(io::Error);
impl std::fmt::Display for Launch {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        self.0.fmt(f)
    }
}
impl std::error::Error for Launch {}

// One persistent direct worker process. The reader thread continuously drains
// stdout so a large request cannot deadlock on a full pipe; deadlines, response
// budgets and ready-frame checks are enforced here before output is returned.
struct Persistent {
    child: std::process::Child,
    stdin: Option<std::process::ChildStdin>,
    lines: mpsc::Receiver<std::result::Result<Vec<u8>, String>>,
    reader: Option<std::thread::JoinHandle<()>>,
    sessions: u32,
    closed: bool,
}

impl Persistent {
    fn spawn(path: &Path) -> Result<Self> {
        let mut child = Command::new(path)
            .arg("--persistent")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .map_err(Launch)?;
        let stdout = child.stdout.take().ok_or("missing worker stdout")?;
        let stdin = child.stdin.take().ok_or("missing worker stdin")?;
        let (sender, lines) = mpsc::sync_channel(256);
        let reader = std::thread::spawn(move || {
            let mut reader = io::BufReader::new(stdout);
            loop {
                let mut line = Vec::new();
                match reader
                    .by_ref()
                    // The domain has at most 32 bounded keys per snapshot.
                    .take(65537)
                    .read_until(b'\n', &mut line)
                {
                    Ok(0) => break,
                    Ok(_) => {
                        if line.len() > 65536 {
                            let _ = sender.send(Err("response budget".into()));
                            break;
                        }
                        if sender.send(Ok(line)).is_err() {
                            break;
                        }
                    }
                    Err(error) => {
                        let _ = sender.send(Err(error.to_string()));
                        break;
                    }
                }
            }
        });
        let mut worker = Self {
            child,
            stdin: Some(stdin),
            lines,
            reader: Some(reader),
            sessions: 0,
            closed: false,
        };
        let deadline = Instant::now() + WORKER_TIMEOUT;
        match worker.read_line(deadline) {
            Ok(line) if line == READY_FRAME => Ok(worker),
            Ok(_) => {
                worker.close();
                Err("direct ready mismatch; no replay".into())
            }
            Err(error) => {
                worker.close();
                Err(error)
            }
        }
    }

    fn read_line(&self, deadline: Instant) -> Result<Vec<u8>> {
        let remaining = deadline
            .checked_duration_since(Instant::now())
            .ok_or("worker timeout; no replay")?;
        match self.lines.recv_timeout(remaining) {
            Ok(Ok(line)) => Ok(line),
            Ok(Err(error)) => Err(error.into()),
            Err(mpsc::RecvTimeoutError::Timeout) => Err("worker timeout; no replay".into()),
            Err(mpsc::RecvTimeoutError::Disconnected) => Err("child ended; no replay".into()),
        }
    }

    fn close(&mut self) {
        if self.closed {
            return;
        }
        self.closed = true;
        self.stdin.take();
        // Release a blocked bounded sender before joining the reader.
        self.lines = mpsc::channel().1;
        let _ = self.child.kill();
        let _ = self.child.wait();
        if let Some(reader) = self.reader.take() {
            let _ = reader.join();
        }
    }

    fn request(&mut self, input: &[u8]) -> Result<Vec<u8>> {
        let stdin = self.stdin.take().ok_or("direct stdin unavailable")?;
        let data = input.to_vec();
        let (done, completion) = mpsc::channel();
        let writer = std::thread::spawn(move || {
            let mut stdin = stdin;
            let outcome = stdin.write_all(&data).and_then(|_| stdin.flush());
            let _ = done.send((stdin, outcome.map_err(|error| error.to_string())));
        });
        let deadline = Instant::now() + WORKER_TIMEOUT;
        let lines = input.iter().filter(|&&byte| byte == b'\n').count();
        let mut output = Vec::with_capacity(READY_FRAME.len().saturating_add(input.len()));
        output.extend_from_slice(READY_FRAME);
        let mut failure: Option<String> = None;
        for _ in 0..lines {
            match self.read_line(deadline) {
                Ok(line) => {
                    if output.len().saturating_add(line.len()) > RESPONSE_BUDGET {
                        failure = Some("response budget".into());
                        break;
                    }
                    output.extend_from_slice(&line);
                }
                Err(error) => {
                    failure = Some(error.to_string());
                    break;
                }
            }
        }
        if failure.is_none() {
            match self.read_line(deadline) {
                Ok(line) if line == READY_FRAME => {}
                Ok(_) => failure = Some("next ready mismatch; no replay".into()),
                Err(error) => failure = Some(error.to_string()),
            }
        }
        if let Some(reason) = failure {
            self.close();
            let _ = writer.join();
            return Err(reason.into());
        }
        let (stdin, written) =
            match completion.recv_timeout(deadline.saturating_duration_since(Instant::now())) {
                Ok(pair) => pair,
                Err(_) => {
                    self.close();
                    let _ = writer.join();
                    return Err("direct writer failed; no replay".into());
                }
            };
        let _ = writer.join();
        if let Err(error) = written {
            self.close();
            return Err(error.into());
        }
        self.stdin = Some(stdin);
        self.sessions += 1;
        Ok(output)
    }
}

impl Drop for Persistent {
    fn drop(&mut self) {
        self.close();
    }
}

// Use regular files for bidirectional streams: no full stdout pipe can block
// a writer feeding stdin. Never retry a child after a successful spawn.
fn execute(cmd: &mut Command, input: &[u8]) -> Result<Vec<u8>> {
    use std::io::Seek;
    let mut stream = tempfile::tempfile()?;
    stream.write_all(input)?;
    stream.rewind()?;
    let mut output = tempfile::tempfile()?;
    let mut child = cmd
        .stdin(stream)
        .stdout(output.try_clone()?)
        .spawn()
        .map_err(Launch)?;
    let deadline = Instant::now() + WORKER_TIMEOUT;
    loop {
        if let Some(status) = child.try_wait()? {
            if !status.success() {
                return Err("child failed; no replay".into());
            }
            break;
        }
        if std::time::Instant::now() >= deadline {
            let _ = child.kill();
            let _ = child.wait();
            return Err("worker timeout; no replay".into());
        }
        std::thread::sleep(std::time::Duration::from_micros(250));
    }
    if output.metadata()?.len() > RESPONSE_BUDGET as u64 {
        return Err("response budget".into());
    }
    output.rewind()?;
    let mut bytes = vec![];
    output.read_to_end(&mut bytes)?;
    Ok(bytes)
}

fn stage(path: &Path, bytes: &[u8], mode: u32) -> Result<()> {
    if fs::read(path).is_ok_and(|existing| existing == bytes) {
        return Ok(());
    }
    let mut file = tempfile::NamedTempFile::new_in(path.parent().unwrap())?;
    file.write_all(bytes)?;
    file.as_file()
        .set_permissions(fs::Permissions::from_mode(mode))?;
    file.persist(path)?;
    Ok(())
}

impl Host {
    // A caller cannot nominate an executable via the stream. The local operator
    // supplies the reviewed directory and an independent manifest digest at boot.
    fn candidate(
        &self,
        worker: &[u8],
        reducer: &[u8],
        catalog: &Value,
    ) -> Result<(Vec<u8>, Value)> {
        let (folder, pin) = self.candidate.as_ref().ok_or("candidate unavailable")?;
        let raw = fs::read(folder.join("manifest.json"))?;
        if &hash(&raw) != pin {
            return Err("candidate manifest changed".into());
        }
        let m: Value = serde_json::from_slice(&raw)?;
        if m["schema"] != "ozma.specialized/1"
            || m["domain"] != "bounded-stream/1"
            || m["domain"] != catalog["domain"]
            || m["extractor"] != catalog["extractor"]
            || m["pins"]["worker.js"] != hash(worker)
            || m["pins"]["reducer.js"] != hash(reducer)
            || m["saved_input"] != catalog["pins"]["workload"]
            || m["saved_output"] != catalog["stdout_sha256"]
            || m["qualified"] != true
        {
            return Err("candidate scope mismatch".into());
        }
        for file in [
            "worker.js",
            "reducer.js",
            "typed.rs",
            "typed_runtime.rs",
            "stream.rs",
            "contract.json",
            "inference.json",
            "graph.json",
            "build.json",
            "qualification.json",
        ] {
            let bytes = fs::read(folder.join(file))?;
            if hash(&bytes) != m["pins"][file] {
                return Err(format!("candidate drift: {file}").into());
            }
            if file == "qualification.json" {
                let proof: Value = serde_json::from_slice(&bytes)?;
                if proof["saved"]["input"] != m["saved_input"]
                    || proof["saved"]["output"] != m["saved_output"]
                    || proof["bounds"]["lines"].as_u64().unwrap_or_default() == 0
                    || proof["guards"]["lines"].as_u64().unwrap_or_default() == 0
                {
                    return Err("missing qualification traces".into());
                }
            }
            if file == "build.json" {
                let build: Value = serde_json::from_slice(&bytes)?;
                if build["persistent"]["executable_sha256"] != m["pins"]["worker"]
                    || build["persistent"]["pins"]["application_artifact"] != m["pins"]["worker"]
                {
                    return Err("candidate does not match build".into());
                }
            }
        }
        let artifact = fs::read(folder.join("worker"))?;
        if hash(&artifact) != m["pins"]["worker"] {
            return Err("candidate executable drift".into());
        }
        Ok((artifact, m["costs"].clone()))
    }
    // The L direct worker has a separate manifest schema and package. Any
    // validation failure invalidates an existing persistent child before the
    // request falls back to the engine.
    fn direct_candidate(
        &mut self,
        worker: &[u8],
        reducer: &[u8],
        catalog: &Value,
    ) -> Result<Value> {
        let outcome = (|| -> Result<Value> {
            let (folder, pin) = self
                .persistent_candidate
                .as_ref()
                .ok_or("direct candidate unavailable")?;
            let raw = fs::read(folder.join("manifest.json"))?;
            if &hash(&raw) != pin {
                return Err("direct manifest changed".into());
            }
            let manifest: Value = serde_json::from_slice(&raw)?;
            if manifest["schema"] != "ozma.direct-resident/1"
                || manifest["domain"] != "bounded-stream/1"
                || manifest["domain"] != catalog["domain"]
                || manifest["extractor"] != catalog["extractor"]
                || manifest["pins"]["worker.js"] != hash(worker)
                || manifest["pins"]["reducer.js"] != hash(reducer)
                || manifest["saved_input"] != catalog["pins"]["workload"]
                || manifest["saved_output"] != catalog["stdout_sha256"]
                || manifest["qualified"] != true
            {
                return Err("direct candidate scope mismatch".into());
            }
            for file in [
                "worker.js",
                "reducer.js",
                "main.rs",
                "kernel_key.rs",
                "kernel_checksum.rs",
                "report.json",
            ] {
                let bytes = fs::read(folder.join(file))?;
                if hash(&bytes) != manifest["pins"][file] {
                    return Err(format!("direct candidate drift: {file}").into());
                }
                if file == "report.json" {
                    let report: Value = serde_json::from_slice(&bytes)?;
                    if report["sources"]["main.rs"] != manifest["pins"]["main.rs"]
                        || report["sources"]["kernel_key.rs"] != manifest["pins"]["kernel_key.rs"]
                        || report["sources"]["kernel_checksum.rs"]
                            != manifest["pins"]["kernel_checksum.rs"]
                        || report["local"]["pins"]["main"] != manifest["pins"]["worker"]
                        || report["graph"] != manifest["graph"]
                        || report["generator"] != manifest["generator"]
                        || report["builder"] != manifest["builder"]
                        || report["qualification"]["saved"]["input"] != manifest["saved_input"]
                        || report["qualification"]["saved"]["output"] != manifest["saved_output"]
                        || report["sessions"]["reset_checks"]["empty_snapshot_checked"] != true
                        || report["sessions"]["reset_checks"]["count"]
                            .as_u64()
                            .unwrap_or_default()
                            == 0
                    {
                        return Err("direct report mismatch".into());
                    }
                }
            }
            let artifact = fs::read(folder.join("worker"))?;
            if hash(&artifact) != manifest["pins"]["worker"] {
                return Err("direct executable drift".into());
            }
            stage(&self.staging.path().join("direct"), &artifact, 0o500)?;
            Ok(manifest["costs"].clone())
        })();
        if outcome.is_err() {
            self.direct_child = None;
        }
        outcome
    }

    fn direct_request(&mut self, input: &[u8]) -> Result<Vec<u8>> {
        if self
            .direct_child
            .as_ref()
            .is_some_and(|child| child.sessions >= DIRECT_SESSIONS)
        {
            self.direct_child = None;
        }
        if self.direct_child.is_none() {
            let child = Persistent::spawn(&self.staging.path().join("direct"))?;
            self.direct_child = Some(child);
        }
        let result = self
            .direct_child
            .as_mut()
            .ok_or("direct child unavailable")?
            .request(input);
        if result.is_err() {
            self.direct_child = None;
        }
        result
    }

    fn refresh(&mut self, worker: &[u8], reducer: &[u8], catalog: &Value) -> Result<Value> {
        let adapter = self.root.join("extract_snapshot.py");
        let mut snapshot = json!({"extractor":format!("{}:{}:{}",self.revision,hash(&fs::read(&adapter)?),hash(&serde_json::to_vec(catalog)?)),
            "components":[{"id":"reducer","digest":hash(reducer),"requires":[]},
                          {"id":"worker","digest":hash(worker),"requires":["reducer"]}]});
        // The first pass discovers the dirty closure; placeholders are never persisted.
        let mut probe = snapshot.clone();
        for entry in probe["components"].as_array_mut().unwrap() {
            entry["aperture"] = json!({});
            entry["qualified"] = json!(false);
        }
        let delta = component_cache::update(&self.previous, &probe).or_else(|_| {
            self.previous = Value::Null;
            component_cache::update(&Value::Null, &probe)
        })?;
        let dirty = delta["invalidated"].as_array().ok_or("missing delta")?;
        let mut sources = json!({});
        for (id, source) in [("worker", worker), ("reducer", reducer)] {
            if dirty.iter().any(|key| key == id) {
                sources[id] = json!(std::str::from_utf8(source)?);
            }
        }
        let graphs: Value = if dirty.is_empty() {
            Value::Null
        } else {
            serde_json::from_slice(&execute(
                Command::new(&self.python).arg(adapter),
                &serde_json::to_vec(&sources)?,
            )?)?
        };
        for entry in snapshot["components"].as_array_mut().unwrap() {
            if !dirty.contains(&entry["id"]) {
                continue;
            }
            let id = entry["id"].as_str().unwrap().to_owned();
            let graph = &graphs[&id];
            if graph["nodes"][0]["attrs"]["extractor"] != catalog["extractor"] {
                return Err("extractor drift".into());
            }
            let view = if id == "worker" {
                json!(component_selection::imports(graph)?)
            } else {
                component_aperture::project(graph, true)?
            };
            entry["qualified"] = json!(
                entry["digest"] == catalog["pins"][&id]
                    && if id == "worker" {
                        view == catalog["imports"]
                    } else {
                        hash(&serde_json::to_vec(&view)?) == catalog["reducer_view_sha256"]
                    }
            );
            entry["aperture"] = view;
        }
        if !dirty.is_empty() {
            let mut update = component_cache::update(&self.previous, &snapshot)?;
            self.previous = update["state"].take();
            component_cache::save(&self.cache, &self.previous)?;
        }
        // Treat the disk cache as a hint. Verify identities and projected content
        // against the trusted catalog even on hits, never grant from a cached bit.
        let entries = self.previous["components"].as_array().ok_or("cache")?;
        let valid = entries.len() == 2
            && entries.iter().all(|e| {
                let Some(id) = e["id"].as_str() else {
                    return false;
                };
                e["qualified"] == true
                    && e["digest"] == catalog["pins"][id]
                    && match id {
                        "worker" => e["aperture"] == catalog["imports"],
                        "reducer" => {
                            hash(e["aperture"].to_string().as_bytes())
                                == catalog["reducer_view_sha256"]
                        }
                        _ => false,
                    }
            });
        Ok(json!({"invalidated":dirty,"reused":delta["reused"],"qualified":valid}))
    }

    fn choose(
        &mut self,
        request: &Value,
        worker: &[u8],
        reducer: &[u8],
        input: &[u8],
    ) -> Result<Value> {
        let root = self.root.join("node_pilot");
        let catalog: Value = serde_json::from_slice(&fs::read(root.join("catalog.json"))?)?;
        if catalog["schema"] != "ozma.worker/1"
            || catalog["packs"]
                != json!([
            {"id":"worker","requires":["reducer"],"pins":["worker","binary","native_source","workload"]},
            {"id":"reducer","requires":[],"pins":["reducer"]}])
        {
            return Err("unknown catalog".into());
        }
        let exact = hash(input) == catalog["pins"]["workload"];
        if !exact
            && (catalog["domain"] != "bounded-stream/1"
                || component_contract::validate(input).is_err())
        {
            return Err("outside contract".into());
        }
        let cache = self.refresh(worker, reducer, &catalog)?;
        if cache["qualified"] != true {
            if self.persistent_candidate.is_some() {
                self.direct_child = None;
            }
            return Ok(json!({"mode":"engine","reason":"component drift","cache":cache}));
        }
        let (binary, summary, implementation) = if self.candidate.is_some() {
            let (binary, costs) = self.candidate(worker, reducer, &catalog)?;
            (Some(binary), costs, "specialized")
        } else if self.persistent_candidate.is_some() {
            let costs = self.direct_candidate(worker, reducer, &catalog)?;
            (None, costs, "direct")
        } else {
            let binary = fs::read(root.join("build/node_pilot_rust_worker"))?;
            if hash(&binary) != catalog["pins"]["binary"]
                || hash(&fs::read(root.join("rust_worker.rs"))?) != catalog["pins"]["native_source"]
            {
                return Err("native drift".into());
            }
            let mut measurements: Value =
                serde_json::from_slice(&fs::read(root.join("results/measure.json"))?)?;
            (Some(binary), measurements["summary"].take(), "manual")
        };
        let metric = |name: &str, key: &str, scale: f64| -> Result<u64> {
            let n = summary[name][key].as_f64().ok_or("missing cost")? * scale;
            if !(0.0..1e12).contains(&n) {
                return Err("invalid cost".into());
            }
            Ok(n.round() as u64)
        };
        let latency = |name: &str| -> Result<u64> {
            Ok(metric(name, "ready_ms_median", 1000.)?
                + if exact {
                    metric(name, "workload_ms_median", 1000.)?
                } else {
                    0
                })
        };
        let plan = component_placement::plan(
            &json!({"hosts":[{"id":"node","kib":metric("node","steady_pss_kib_median",1.)?,"retained":false}],"components":[
            {"id":"worker","host":"node","requires":["reducer"],"eligible":true,"native_kib":metric("rust","steady_pss_kib_median",1.)?,"calls":1,"js_us":latency("node")?,"native_us":latency("rust")?,"bridge_us":request.get("bridge_us").cloned().unwrap_or(json!(0))},
            {"id":"reducer","host":"node","requires":[],"eligible":true,"native_kib":0,"calls":1,"js_us":0,"native_us":0,"bridge_us":0}]}),
        )?;
        if plan["released"] != json!(["node"]) {
            return Ok(json!({"mode":"engine","reason":"placement","plan":plan,"cache":cache}));
        }
        if let Some(binary) = binary {
            stage(&self.staging.path().join("native"), &binary, 0o500)?;
        }
        Ok(
            json!({"mode":"native","implementation":implementation,"cache":cache,"plan":plan,"qualification":if exact{"exact"}else{"contract"},"expected":if exact{catalog["stdout_sha256"].clone()}else{Value::Null}}),
        )
    }

    fn run(&mut self, request: Value) -> Result<Value> {
        if let Some(problem) = request.get("problem") {
            return Ok(component_placement::plan(problem)?);
        }
        let input = request["input"]
            .as_str()
            .ok_or("missing stream")?
            .as_bytes();
        if input.len() > 131072 {
            return Err("stream budget".into());
        }
        let root = self.root.join("node_pilot");
        let worker = fs::read(root.join("worker.js"))?;
        let reducer = fs::read(root.join("reducer.js"))?;
        let mut decision = if request["enabled"] != true || request["retained"] != false {
            json!({"mode":"engine","reason":"disabled or retained"})
        } else {
            self.choose(&request, &worker, &reducer, input)
                .unwrap_or_else(|e| json!({"mode":"engine","reason":e.to_string()}))
        };
        let stage_dir = self.staging.path().to_path_buf();
        let engine = || -> Result<Vec<u8>> {
            stage(&stage_dir.join("worker.js"), &worker, 0o400)?;
            stage(&stage_dir.join("reducer.js"), &reducer, 0o400)?;
            execute(
                Command::new("node")
                    .arg("worker.js")
                    .current_dir(&stage_dir),
                input,
            )
        };
        let result = if decision["mode"] == "native" {
            if decision["implementation"] == "direct" {
                match self.direct_request(input) {
                    Ok(bytes) => bytes,
                    Err(e) if e.is::<Launch>() => {
                        decision = json!({"mode":"engine","reason":"native launch failed"});
                        engine()?
                    }
                    Err(e) => return Err(e),
                }
            } else {
                match execute(&mut Command::new(stage_dir.join("native")), input) {
                    Err(e) if e.is::<Launch>() => {
                        decision = json!({"mode":"engine","reason":"native launch failed"});
                        engine()?
                    }
                    other => other?,
                }
            }
        } else {
            engine()?
        };
        let checked = (|| -> Result<()> {
            if decision["qualification"] == "exact" && hash(&result) != decision["expected"] {
                return Err("native output mismatch".into());
            }
            if decision["qualification"] == "contract" {
                let frames = std::str::from_utf8(&result)?.lines();
                let count = input.iter().filter(|&&b| b == b'\n').count();
                if !result.ends_with(b"\n") || frames.clone().count() != count + 1 {
                    return Err("native frame mismatch".into());
                }
                for (index, line) in frames.enumerate() {
                    let frame: Value = serde_json::from_str(line)?;
                    if frame["ok"] != true
                        || (index == 0 && (frame["type"] != "ready" || frame["protocol"] != 1))
                        || (frame["type"] == "shutdown") != (index == count)
                    {
                        return Err("native protocol mismatch".into());
                    }
                }
            }
            Ok(())
        })();
        if let Err(error) = checked {
            if decision["implementation"] == "direct" {
                self.direct_child = None;
            }
            return Err(error);
        }
        let text = match String::from_utf8(result) {
            Ok(text) => text,
            Err(error) => {
                if decision["implementation"] == "direct" {
                    self.direct_child = None;
                }
                return Err(error.into());
            }
        };
        decision["output"] = Value::String(text);
        Ok(decision)
    }
}

fn main() -> Result<()> {
    let mut args = std::env::args_os().skip(1).map(PathBuf::from);
    let root = args.next().ok_or("pilot directory")?.canonicalize()?;
    let python = args.next().ok_or("Ozagia interpreter")?;
    let cache = args.next().ok_or("cache path")?;
    let mut candidate = None;
    let mut persistent_candidate = None;
    while let Some(flag) = args.next() {
        let (slot, label) = if flag == Path::new("--candidate") {
            (&mut candidate, "candidate")
        } else if flag == Path::new("--persistent-candidate") {
            (&mut persistent_candidate, "persistent candidate")
        } else {
            return Err("unknown option".into());
        };
        if slot.is_some() {
            return Err("duplicate candidate option".into());
        }
        let dir = args
            .next()
            .ok_or_else(|| format!("{label} directory"))?
            .canonicalize()?;
        let digest = args
            .next()
            .ok_or("reviewed manifest SHA-256")?
            .into_os_string()
            .into_string()
            .map_err(|_| "digest encoding")?;
        if digest.len() != 64 || !digest.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err("invalid candidate arguments".into());
        }
        *slot = Some((dir, digest));
    }
    if candidate.is_some() && persistent_candidate.is_some() {
        return Err("only one candidate mode".into());
    }
    let previous = component_cache::load(&cache).unwrap_or(Value::Null);
    let revision = hash(&fs::read(std::env::current_exe()?)?);
    let mut host = Host {
        candidate,
        persistent_candidate,
        direct_child: None,
        root,
        python,
        cache,
        previous,
        revision,
        staging: tempfile::tempdir()?,
    };
    let mut stdin = io::stdin().lock();
    let mut stdout = io::stdout().lock();
    loop {
        let mut line = vec![];
        if stdin
            .by_ref()
            .take(2_097_153)
            .read_until(b'\n', &mut line)?
            == 0
        {
            break;
        }
        if line.len() > 2_097_152 {
            return Err("request too large".into());
        }
        let reply = serde_json::from_slice(&line)
            .map_err(Into::into)
            .and_then(|request| host.run(request))
            .unwrap_or_else(|e| json!({"mode":"abort","error":e.to_string()}));
        writeln!(stdout, "{reply}")?;
        stdout.flush()?;
    }
    Ok(())
}
