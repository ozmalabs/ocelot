//! Transfer accounting from another method without touching its implementation.
use ocelot_code::{propose, Proposal, Request, Snapshot};

const PLAN: &str = include_str!("fixtures/thumbnails.txt");
const TILES: &str = include_str!("fixtures/thumbnails.py");

fn issue(text: &str, plan: &str) -> Proposal {
    propose(&Request {
        instructions: format!("In matching file\n{plan}"),
        sources: vec![Snapshot {
            path: "storage.py".into(),
            text: text.into(),
        }],
    })
}

fn apply(text: &str) -> String {
    let proposal = issue(text, PLAN);
    assert_eq!(proposal.status, "proposed", "{:?}", proposal.reason);
    let new = proposal.revisions[0].updated.as_ref().unwrap();
    let replay = issue(new, PLAN);
    assert_eq!(replay.status, "already_satisfied", "{:?}", replay.reason);
    assert!(replay.patch.is_empty());
    new.clone()
}

fn refuse(text: &str, plan: &str) {
    let reply = issue(text, plan);
    assert_eq!(
        reply.status, "needs_clarification",
        "{plan}\n{}\n{}",
        text, reply.patch
    );
    assert!(reply.revisions.is_empty() && reply.patch.is_empty());
}

#[test]
fn template_and_interface_are_retained_with_a_shared_worker() {
    for newline in ["\n", "\r\n"] {
        let source = TILES.replace('\n', newline);
        let result = apply(&source);
        assert_eq!(
            result.split_once("def show").unwrap().1,
            source.split_once("def show").unwrap().1
        );
        assert!(result.contains("def enroll(self, name, length, *, detailed=False):"));
        assert!(result
            .contains("def reserve(self, name, length, *, tiles, bytes_left, detailed=False):"));
        assert!(result.contains("min(6, tiles), precise=True"));
        assert!(result.contains("tiles -= inspection_cost"));
        assert_eq!(
            result.matches("read_source(level, name, length)").count(),
            2
        );
        assert_eq!(
            result
                .matches("self._draw(name, length, detailed=detailed")
                .count(),
            2
        );
        assert!(result.contains("if not layer:") && result.contains("bytes_left -= weight"));
        assert!(!result.replace(newline, "").contains('\n'));
    }
}

#[test]
fn unambiguous_one_based_positions_labels_and_fresh_names_are_required() {
    for (old, new) in [
        ("\"cost\":2", "\"cost\":0"),
        ("\"limit\":2", "\"limit\":1"),
        ("\"cost\":2", "\"cost\":1"),
        ("\"size\":3", "\"size\":4"),
        ("\"height\":1", "\"height\":3"),
        ("\"tiles\"", "\"name\""),
        ("\"tiles\"", "\"bytes_left\""),
        ("\"tiles\"", "\"class\""),
        ("\"tiles\"", "\"min\""),
        ("\"tiles\"", "\"source_limits\""),
        ("\"tiles\"", "\"self.attr\""),
        ("\"tiles\"", "\"tiles\",\"edges\":\"extra\""),
        ("_draw", "__init__"),
        ("_draw", "show"),
        ("_draw", "public"),
        ("available", "enroll"),
        ("[\"name\"]", "[\"unknown\"]"),
        ("local image required", "other message"),
        ("bad allowance", "won't do"),
        (
            "\"inspection\":",
            "\"local_error\":\"won't do\",\"inspection\":",
        ),
        ("tile allowance", "tile\\nallowance"),
        ("show.gather", "show.unknown"),
        ("\"limit\":2", "\"fixed\":2"),
        ("\"limit\":2", "\"limit\":-1"),
    ] {
        let plan = PLAN.replace(old, new);
        assert_ne!(plan, PLAN);
        refuse(TILES, &plan);
    }
}

#[test]
fn decline_unproved_or_incomplete_reader_patterns() {
    for (old, new) in [
        ("spare > 0", "spare >= 0"),
        ("spare -= len(pieces)", "spare -= 1"),
        ("fits(raw, spare,", "fits(raw, cap,"),
        (
            "layer, key, weight, check_size",
            "layer, weight, key, check_size",
        ),
        (
            "self.store.load(level, name, length)",
            "self.store.load(*parts)",
        ),
        ("tile = self.store.load", "tile = proxy.load"),
        (
            "self.store.load(level, name, length)",
            "self.store.load(level, name)",
        ),
        (
            "self.store.load(level, name, length)",
            "(lambda: self.store.load(level, name, length))()",
        ),
        (
            "tile = self.store.load",
            "load = self.store.load\n        tile = self.store.load",
        ),
        ("survey(self.store, 6)", "survey(self.store, limit)"),
        ("valid, _ =", "valid, used ="),
        ("check(self.store.local,", "check(self.store.local(),"),
        ("return self.decode", "return helper"),
        ("self.decode(name, length)", "self.decode(name)"),
        ("def available(self, name)", "def available(self, *, name)"),
        (
            "def decode(self, name, length)",
            "def decode(self, name, *, length)",
        ),
        (
            "def decode(self, name, length)",
            "def decode(self, fits, length)",
        ),
        (
            "def decode(self, name, length)",
            "def decode(self, spare, length)",
        ),
        ("if detailed:", "name = 'other'\n        if detailed:"),
        (
            "if detailed:",
            "if not name:\n            return 0\n        if detailed:",
        ),
        (
            "if detailed:",
            "self.store.load(level, name, length)\n        if detailed:",
        ),
        ("level = 1", "fits = check\n        level = 1"),
        ("level = 1", "self = other\n        level = 1"),
        ("level = 1", "alias = self.store\n        level = 1"),
        ("gather = self.store.load", "gather = self.other.load"),
        ("if cap is not None:", "if False:"),
        ("spare = cap", "spare = missing"),
        ("def enroll(self", "@special\n    def enroll(self"),
        ("detailed=False", "detailed=pick()"),
        ("level = 1", "spare = 3\n        level = 1"),
        ("level = 1", "read_source = loader\n        level = 1"),
        ("local image required", "must be connected"),
        ("class Thumbnails:", "class Thumbnails(Unresolved):"),
        ("class Thumbnails:", "class Thumbnails:\n    _draw = other"),
    ] {
        let source = TILES.replace(old, new);
        assert_ne!(source, TILES);
        refuse(&source, PLAN);
    }
}

#[test]
fn one_direct_read_and_an_independent_diagnostic() {
    let source = TILES
        .replace("data = self.store.load(level, name, length)", "data = b''")
        .replace("self.store.load(level, mask, length)", "pass");
    assert_eq!(apply(&source).matches("read_source(level, ").count(), 1);
    let plan = PLAN.replace(
        "\"inspection\":",
        "\"local_error\":\"offline only\",\"inspection\":",
    );
    let one = issue(TILES, &plan);
    assert_eq!(one.status, "proposed", "{:?}", one.reason);
    let changed = one.revisions[0].updated.as_ref().unwrap();
    assert_eq!(
        changed
            .matches("check(self.store.local, 'offline only')")
            .count(),
        1
    );
    assert_eq!(
        changed
            .matches("check(self.store.local, 'local image required')")
            .count(),
        1
    );
    assert_eq!(issue(changed, &plan).status, "already_satisfied");
    refuse(changed, PLAN);
}

#[test]
fn partial_or_changed_generated_guards_cannot_earn_a_noop() {
    let after = apply(TILES);
    for (old, new) in [
        ("min(6, tiles)", "6"),
        ("tiles -= inspection_cost", "tiles -= 0"),
        ("self.available(name)", "self.available('bad')"),
        ("precise=True", "precise=False"),
        ("bytes_left -= weight", "bytes_left += weight"),
        ("if not layer:", "if layer:"),
        ("tiles=tiles", "tiles=None"),
        ("source_limits=(tiles, bytes_left)", "source_limits=None"),
        ("check(valid,", "tiles = None\n            check(valid,"),
        ("level = 1", "bytes_left = 999\n        level = 1"),
        ("type(tiles) is int", "isinstance(tiles, int)"),
        (
            "read_source(level, name, length)",
            "self.store.load(level, name, length)",
        ),
    ] {
        let damaged = after.replace(old, new);
        assert_ne!(after, damaged);
        refuse(&damaged, PLAN);
    }
}
