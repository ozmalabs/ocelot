//! Component build cache. Snapshots describe immutable component sources and
//! their dependency topology; the cache reuses prior results when the
//! extractor, source digests, and topology are unchanged. Cache hits may omit
//! `aperture` and `qualified`, which are then recovered from the prior state.
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet, VecDeque};
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::Path;
use std::sync::atomic::{AtomicU64, Ordering};

#[derive(Clone)]
struct Component {
    id: String,
    digest: String,
    requires: Vec<String>,
    canonical_requires: Vec<String>,
    aperture: Option<Value>,
    qualified: Option<bool>,
}

struct Snapshot {
    extractor: String,
    components: Vec<Component>,
}

fn parse_components(value: &Value) -> Result<Vec<Component>, String> {
    let items = value
        .as_array()
        .ok_or_else(|| "missing components".to_string())?;
    let mut components = Vec::with_capacity(items.len());
    let mut ids = HashSet::new();
    for item in items {
        let object = item
            .as_object()
            .ok_or_else(|| "invalid component".to_string())?;
        let id = object
            .get("id")
            .and_then(Value::as_str)
            .filter(|id| !id.is_empty())
            .ok_or_else(|| "missing component id".to_string())?
            .to_owned();
        if !ids.insert(id.clone()) {
            return Err(format!("duplicate component id: {id}"));
        }
        let digest = object
            .get("digest")
            .and_then(Value::as_str)
            .ok_or_else(|| format!("missing digest for component {id}"))?
            .to_owned();
        let requires_values = object
            .get("requires")
            .and_then(Value::as_array)
            .ok_or_else(|| format!("missing requires for component {id}"))?;
        let mut requires = Vec::with_capacity(requires_values.len());
        let mut seen_requires = HashSet::new();
        for requirement in requires_values {
            let dep = requirement
                .as_str()
                .ok_or_else(|| format!("invalid requirement for component {id}"))?;
            if dep == id {
                return Err(format!("component {id} requires itself"));
            }
            if !seen_requires.insert(dep.to_owned()) {
                return Err(format!("duplicate requirement {dep} for component {id}"));
            }
            requires.push(dep.to_owned());
        }
        let qualified = match object.get("qualified") {
            Some(value) => Some(
                value
                    .as_bool()
                    .ok_or_else(|| format!("invalid qualified flag for component {id}"))?,
            ),
            None => None,
        };
        let aperture = object.get("aperture").cloned();
        let mut canonical_requires = requires.clone();
        canonical_requires.sort();
        components.push(Component {
            id,
            digest,
            requires,
            canonical_requires,
            aperture,
            qualified,
        });
    }

    let topology: HashMap<&str, Vec<&str>> = components
        .iter()
        .map(|c| {
            (
                c.id.as_str(),
                c.requires.iter().map(String::as_str).collect(),
            )
        })
        .collect();
    for component in &components {
        for dep in &component.requires {
            if !topology.contains_key(dep.as_str()) {
                return Err(format!(
                    "component {} requires missing component {dep}",
                    component.id
                ));
            }
        }
    }

    let mut color: HashMap<&str, u8> = HashMap::new();
    fn visit<'a>(
        id: &'a str,
        topology: &HashMap<&'a str, Vec<&'a str>>,
        color: &mut HashMap<&'a str, u8>,
    ) -> Result<(), String> {
        match color.get(id).copied().unwrap_or(0) {
            1 => return Err("cyclic component requirements".to_string()),
            2 => return Ok(()),
            _ => {}
        }
        color.insert(id, 1);
        if let Some(deps) = topology.get(id) {
            for &dep in deps {
                visit(dep, topology, color)?;
            }
        }
        color.insert(id, 2);
        Ok(())
    }
    for component in &components {
        visit(component.id.as_str(), &topology, &mut color)?;
    }
    Ok(components)
}

fn parse_snapshot(snapshot: &Value) -> Result<Snapshot, String> {
    let object = snapshot
        .as_object()
        .ok_or_else(|| "snapshot must be an object".to_string())?;
    let extractor = object
        .get("extractor")
        .and_then(Value::as_str)
        .ok_or_else(|| "missing extractor".to_string())?
        .to_owned();
    let components = parse_components(
        object
            .get("components")
            .ok_or_else(|| "missing components".to_string())?,
    )?;
    Ok(Snapshot {
        extractor,
        components,
    })
}

fn parse_previous(previous: &Value) -> Result<Option<Snapshot>, String> {
    if previous.is_null() {
        return Ok(None);
    }
    let object = previous
        .as_object()
        .ok_or_else(|| "previous state must be an object or null".to_string())?;
    let extractor = object
        .get("extractor")
        .and_then(Value::as_str)
        .ok_or_else(|| "previous state missing extractor".to_string())?
        .to_owned();
    let components = parse_components(
        object
            .get("components")
            .ok_or_else(|| "previous state missing components".to_string())?,
    )?;
    Ok(Some(Snapshot {
        extractor,
        components,
    }))
}

fn entry_value(component: &Component, aperture: Value, qualified: bool) -> Value {
    json!({
        "id": component.id,
        "digest": component.digest,
        "requires": component.requires,
        "aperture": aperture,
        "qualified": qualified,
    })
}

/// Update cached component results from a snapshot.
///
/// `previous` is `Value::Null` on the first run, otherwise the `state` value
/// returned by an earlier call. Returns `{"state": ..., "invalidated": [...],
/// "reused": [...]}`.
pub fn update(previous: &Value, snapshot: &Value) -> Result<Value, String> {
    let current = parse_snapshot(snapshot)?;
    let prior = parse_previous(previous)?;

    let previous_entries: HashMap<&str, &Component> = prior
        .as_ref()
        .map(|state| {
            state
                .components
                .iter()
                .map(|component| (component.id.as_str(), component))
                .collect()
        })
        .unwrap_or_default();

    let mut invalidated_ids: HashSet<String> = HashSet::new();
    let mut dependents: HashMap<&str, Vec<&str>> = HashMap::new();
    for component in &current.components {
        for dep in &component.requires {
            dependents
                .entry(dep.as_str())
                .or_default()
                .push(component.id.as_str());
        }
    }

    let extractor_changed = prior
        .as_ref()
        .is_some_and(|state| state.extractor != current.extractor);
    for component in &current.components {
        let changed = prior.is_none()
            || extractor_changed
            || match previous_entries.get(component.id.as_str()) {
                None => true,
                Some(old) => {
                    old.digest != component.digest
                        || old.canonical_requires != component.canonical_requires
                }
            };
        if changed {
            invalidated_ids.insert(component.id.clone());
        }
    }

    let mut queue: VecDeque<String> = invalidated_ids.iter().cloned().collect();
    while let Some(id) = queue.pop_front() {
        if let Some(children) = dependents.get(id.as_str()) {
            for &child in children {
                if invalidated_ids.insert(child.to_owned()) {
                    queue.push_back(child.to_owned());
                }
            }
        }
    }

    let mut components = Vec::with_capacity(current.components.len());
    let mut invalidated = Vec::new();
    let mut reused = Vec::new();
    for component in &current.components {
        let is_hit = !invalidated_ids.contains(&component.id);
        let (aperture, qualified) = if is_hit {
            let old = previous_entries
                .get(component.id.as_str())
                .ok_or_else(|| format!("missing prior state for component {}", component.id))?;
            let aperture = match component.aperture.clone() {
                Some(value) => value,
                None => old.aperture.clone().ok_or_else(|| {
                    format!(
                        "missing aperture for reused component {} in prior state",
                        component.id
                    )
                })?,
            };
            let qualified = match component.qualified {
                Some(value) => value,
                None => old.qualified.ok_or_else(|| {
                    format!(
                        "missing qualified flag for reused component {} in prior state",
                        component.id
                    )
                })?,
            };
            reused.push(component.id.clone());
            (aperture, qualified)
        } else {
            let aperture = component.aperture.clone().ok_or_else(|| {
                format!(
                    "missing aperture for invalidated component {}",
                    component.id
                )
            })?;
            let qualified = component.qualified.ok_or_else(|| {
                format!(
                    "missing qualified flag for invalidated component {}",
                    component.id
                )
            })?;
            invalidated.push(component.id.clone());
            (aperture, qualified)
        };
        components.push(entry_value(component, aperture, qualified));
    }

    let state = json!({
        "extractor": current.extractor,
        "components": components,
    });
    Ok(json!({
        "state": state,
        "invalidated": invalidated,
        "reused": reused,
    }))
}

static TEMP_COUNTER: AtomicU64 = AtomicU64::new(0);

/// Atomically write cache state as private JSON (mode 0600 on Unix).
pub fn save(path: impl AsRef<Path>, state: &Value) -> Result<(), String> {
    let path = path.as_ref();
    let file_name = path
        .file_name()
        .ok_or_else(|| "invalid state path".to_string())?
        .to_string_lossy()
        .into_owned();
    let parent = path
        .parent()
        .filter(|parent| !parent.as_os_str().is_empty())
        .unwrap_or_else(|| Path::new("."));
    if !parent.exists() {
        fs::create_dir_all(parent).map_err(|error| format!("create state directory: {error}"))?;
    }
    let mut serialized =
        serde_json::to_vec_pretty(state).map_err(|error| format!("serialize state: {error}"))?;
    serialized.push(b'\n');

    for _ in 0..64 {
        let nonce = TEMP_COUNTER.fetch_add(1, Ordering::Relaxed);
        let temp_path = parent.join(format!(".{file_name}.tmp-{}-{nonce}", std::process::id()));
        let mut options = OpenOptions::new();
        options.write(true).create_new(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            options.mode(0o600);
        }
        let mut file = match options.open(&temp_path) {
            Ok(file) => file,
            Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => continue,
            Err(error) => return Err(format!("create temporary state file: {error}")),
        };
        if let Err(error) = file
            .write_all(&serialized)
            .map_err(|error| format!("write state: {error}"))
            .and_then(|()| {
                file.sync_all()
                    .map_err(|error| format!("sync state: {error}"))
            })
        {
            drop(file);
            let _ = fs::remove_file(&temp_path);
            return Err(error);
        }
        drop(file);
        if let Err(error) = fs::rename(&temp_path, path) {
            let _ = fs::remove_file(&temp_path);
            return Err(format!("replace state file: {error}"));
        }
        #[cfg(unix)]
        if let Ok(directory) = fs::File::open(parent) {
            let _ = directory.sync_all();
        }
        return Ok(());
    }
    Err("could not allocate temporary state file".to_string())
}

/// Load cache state JSON. A missing file is the first-run state (`null`).
pub fn load(path: impl AsRef<Path>) -> Result<Value, String> {
    match fs::read(path.as_ref()) {
        Ok(bytes) => {
            serde_json::from_slice(&bytes).map_err(|error| format!("parse state file: {error}"))
        }
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(Value::Null),
        Err(error) => Err(format!("read state file: {error}")),
    }
}

/// Alias for [`save`].
pub fn save_state(path: impl AsRef<Path>, state: &Value) -> Result<(), String> {
    save(path, state)
}

/// Alias for [`load`].
pub fn load_state(path: impl AsRef<Path>) -> Result<Value, String> {
    load(path)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn comp(id: &str, digest: &str, requires: &[&str], aperture: Value) -> Value {
        json!({
            "id": id,
            "digest": digest,
            "requires": requires,
            "aperture": aperture,
            "qualified": true,
        })
    }

    fn snapshot(extractor: &str, components: Vec<Value>) -> Value {
        json!({"extractor": extractor, "components": components})
    }

    fn base() -> Value {
        snapshot(
            "ext-1",
            vec![
                comp("source", "d1", &[], json!({"lines": 1})),
                comp("reducer", "d2", &["source"], json!(["r"])),
                comp("worker", "d3", &["reducer"], json!({"w": 2})),
            ],
        )
    }

    #[test]
    fn first_run_invalidates_everything() {
        let result = update(&Value::Null, &base()).unwrap();
        assert_eq!(
            result["invalidated"],
            json!(["source", "reducer", "worker"])
        );
        assert_eq!(result["reused"], json!([]));
        assert_eq!(result["state"]["extractor"], json!("ext-1"));
    }

    #[test]
    fn unchanged_components_reuse_with_omitted_payload() {
        let first = update(&Value::Null, &base()).unwrap();
        let state = &first["state"];
        let second = update(
            state,
            &snapshot(
                "ext-1",
                vec![
                    json!({"id": "source", "digest": "d1", "requires": []}),
                    json!({"id": "reducer", "digest": "d2", "requires": ["source"]}),
                    json!({
                        "id": "worker", "digest": "d3", "requires": ["reducer"],
                        "aperture": {"w": 2}, "qualified": true
                    }),
                ],
            ),
        )
        .unwrap();
        assert_eq!(second["invalidated"], json!([]));
        assert_eq!(second["reused"], json!(["source", "reducer", "worker"]));
        assert_eq!(
            second["state"]["components"][0]["aperture"],
            json!({"lines": 1})
        );
        assert_eq!(second["state"], *state);
    }

    #[test]
    fn digest_change_invalidates_transitive_dependents_only() {
        let first = update(&Value::Null, &base()).unwrap();
        let next = snapshot(
            "ext-1",
            vec![
                comp("source", "d1-CHANGED", &[], json!({"lines": 2})),
                comp("reducer", "d2", &["source"], json!(["r"])),
                comp("worker", "d3", &["reducer"], json!({"w": 2})),
                comp("other", "d4", &[], json!({})),
            ],
        );
        let result = update(&first["state"], &next).unwrap();
        assert_eq!(
            result["invalidated"],
            json!(["source", "reducer", "worker", "other"])
        );
        assert_eq!(result["reused"], json!([]));

        let next = snapshot(
            "ext-1",
            vec![
                comp("source", "d1-CHANGED", &[], json!({"lines": 2})),
                comp("reducer", "d2", &["source"], json!(["r"])),
                comp("worker", "d3", &["reducer"], json!({"w": 2})),
            ],
        );
        let second = update(&result["state"], &next).unwrap();
        assert_eq!(second["invalidated"], json!([]));
        assert_eq!(second["reused"], json!(["source", "reducer", "worker"]));
    }

    #[test]
    fn extractor_change_invalidates_all() {
        let first = update(&Value::Null, &base()).unwrap();
        let result = update(
            &first["state"],
            &snapshot("ext-2", base()["components"].as_array().unwrap().clone()),
        )
        .unwrap();
        assert_eq!(
            result["invalidated"],
            json!(["source", "reducer", "worker"])
        );
        assert_eq!(result["reused"], json!([]));
    }

    #[test]
    fn topology_and_new_components_invalidate_dependents() {
        let first = update(&Value::Null, &base()).unwrap();
        let next = snapshot(
            "ext-1",
            vec![
                comp("source", "d1", &[], json!({"lines": 1})),
                comp("reducer", "d2", &["source", "helper"], json!(["r"])),
                comp("worker", "d3", &["reducer"], json!({"w": 2})),
                comp("helper", "dh", &[], json!({})),
                comp("solo", "ds", &[], json!({})),
            ],
        );
        let result = update(&first["state"], &next).unwrap();
        assert_eq!(
            result["invalidated"],
            json!(["reducer", "worker", "helper", "solo"])
        );
        assert_eq!(result["reused"], json!(["source"]));
    }

    #[test]
    fn invalidated_components_require_payload() {
        let first = update(&Value::Null, &base()).unwrap();
        let next = snapshot(
            "ext-1",
            vec![
                json!({"id": "source", "digest": "d1", "requires": []}),
                json!({"id": "reducer", "digest": "d2", "requires": ["source"]}),
                json!({"id": "worker", "digest": "d3-CHANGED", "requires": ["reducer"]}),
            ],
        );
        let error = update(&first["state"], &next).unwrap_err();
        assert!(error.contains("worker"));
    }

    #[test]
    fn rejects_bad_snapshots() {
        let bad_cases = vec![
            json!({"extractor": "e", "components": [
                {"id": "a", "digest": "d", "requires": [], "aperture": 1, "qualified": true},
                {"id": "a", "digest": "d", "requires": [], "aperture": 1, "qualified": true}
            ]}),
            json!({"extractor": "e", "components": [
                {"id": "a", "digest": "d", "requires": ["missing"], "aperture": 1, "qualified": true}
            ]}),
            json!({"extractor": "e", "components": [
                {"id": "a", "digest": "d", "requires": ["b"], "aperture": 1, "qualified": true},
                {"id": "b", "digest": "d", "requires": ["a"], "aperture": 1, "qualified": true}
            ]}),
            json!({"extractor": "e", "components": [
                {"id": "a", "digest": "d", "requires": [], "aperture": 1, "qualified": "yes"}
            ]}),
            json!({"extractor": "e", "components": [
                {"id": "a", "digest": "d", "requires": [], "qualified": true}
            ]}),
        ];
        for case in bad_cases {
            assert!(update(&Value::Null, &case).is_err());
        }
        assert!(update(&json!({"extractor": "e", "components": []}), &base()).is_ok());
    }

    #[test]
    fn disk_roundtrip_is_private_and_missing_is_null() {
        let first = update(&Value::Null, &base()).unwrap();
        let dir = std::env::temp_dir().join(format!(
            "component-cache-test-{}-{}",
            std::process::id(),
            TEMP_COUNTER.fetch_add(1, Ordering::Relaxed)
        ));
        let path = dir.join("state.json");
        assert_eq!(load(&path).unwrap(), Value::Null);
        save(&path, &first["state"]).unwrap();
        assert_eq!(load(&path).unwrap(), first["state"]);
        save(&path, &first["state"]).unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = fs::metadata(&path).unwrap().permissions().mode();
            assert_eq!(mode & 0o077, 0);
        }
        let entries: Vec<_> = fs::read_dir(&dir)
            .unwrap()
            .map(|entry| entry.unwrap().file_name())
            .collect();
        assert_eq!(entries.len(), 1);
        fs::remove_dir_all(&dir).unwrap();
    }
}
