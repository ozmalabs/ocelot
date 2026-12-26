use ocelot_code::assessment::{compare, File, Observation, Trial};
use std::collections::BTreeMap;

fn observation(digit: &str, passed: &[&str], failed: &[&str]) -> Observation {
    Observation {
        suite_sha256: "e".repeat(64),
        sources: BTreeMap::from([("src/a.rs".into(), digit.repeat(64))]),
        passed: passed.iter().map(|s| s.to_string()).collect(),
        failed: failed.iter().map(|s| s.to_string()).collect(),
    }
}

fn trial() -> Trial {
    Trial {
        patch_sha256: "c".repeat(64),
        revisions: vec![File {
            path: "src/a.rs".into(),
            before: "a".repeat(64),
            after: "b".repeat(64),
        }],
        parent: observation("a", &["stable"], &["fixed", "unsolved"]),
        candidate: observation("b", &["stable", "fixed", "unsolved"], &[]),
    }
}

#[test]
fn improvement_requires_change_and_all_controls() {
    let result = compare(trial()).unwrap();
    assert_eq!(result.status, "improved");
    assert_eq!(result.preserved, 1);
    assert_eq!(result.fixed, ["fixed", "unsolved"]);
    let mut regression = trial();
    regression.candidate = observation("b", &["fixed"], &["unsolved", "stable"]);
    let mixed = compare(regression).unwrap();
    assert_eq!(mixed.status, "regressed");
    assert_eq!(mixed.fixed, ["fixed"]);
    assert_eq!(mixed.regressed, ["stable"]);
    assert_eq!(mixed.still_failing, ["unsolved"]);
    let mut unchanged = trial();
    unchanged.parent = observation("a", &["unsolved", "fixed", "stable"], &[]);
    let preserved = compare(unchanged).unwrap();
    assert_eq!(preserved.status, "preservation_only");
    assert!(preserved.fixed.is_empty());
    assert_eq!(preserved.preserved, 3);
}

#[test]
fn no_credit_for_stale_mislabeled_or_truncated_checks() {
    for invalid in [
        observation("a", &["fixed", "unsolved", "stable"], &[]),
        observation("b", &["fixed"], &[]),
        observation("b", &["stable", "fixed", "unsolved"], &["stable"]),
        observation("b", &["stable", "fixed", "renamed"], &[]),
    ] {
        let mut request = trial();
        request.candidate = invalid;
        assert!(compare(request).is_err());
    }
    let mut request = trial();
    request.candidate.suite_sha256 = "d".repeat(64);
    assert!(compare(request).is_err());
}
