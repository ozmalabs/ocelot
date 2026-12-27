//! Moving an instance method boundary and sharing a checked state writer.
use ocelot_code::{propose, Proposal, Request, Snapshot};

fn run(plan: &str, text: &str) -> Proposal {
    propose(&Request {
        instructions: plan.into(),
        sources: vec![Snapshot {
            path: "warehouse.py".into(),
            text: text.into(),
        }],
    })
}

fn apply(plan: &str, text: &str) -> String {
    let out = run(plan, text);
    assert_eq!(out.status, "proposed", "{:?}", out.reason);
    let new = out.revisions[0].updated.as_ref().unwrap();
    let again = run(plan, new);
    assert_eq!(again.status, "already_satisfied", "{:?}", again.reason);
    assert!(
        again.patch.is_empty()
            && again
                .revisions
                .iter()
                .all(|r| r.before == r.after && r.updated.is_none())
    );
    new.clone()
}

fn refuse(plan: &str, text: &str) {
    let out = run(plan, text);
    assert_eq!(
        out.status, "needs_clarification",
        "{plan}\n{text}\n{}",
        out.patch
    );
    assert!(out.patch.is_empty() && out.revisions.is_empty());
}

const PACK: &str = "class Packing:
    def ship(self, items, *, factor=1):
        rate = factor + 1
        total = sum(items) * rate
        return self.format(total, factor=rate)
";
const MOVE: &str = "Extract tail at total as _price in Packing.ship.";

#[test]
fn captures_only_live_locals_and_keeps_the_body_verbatim() {
    let edited = apply(MOVE, PACK);
    assert_eq!(edited, PACK.replace(
        "total =",
        "return self._price(items, rate)\n\n    def _price(self, items, rate):\n        total ="
    ));
    let order = MOVE.replace(" in ", " taking rate,items in ");
    assert!(apply(&order, PACK).contains("def _price(self, rate, items)"));
    assert_eq!(
        apply(MOVE, &PACK.replace('\n', "\r\n")),
        edited.replace('\n', "\r\n")
    );
    let closure = PACK.replace("return self.format(total, factor=rate)",
        "with self.session() as stream:\n            def write():\n                return stream.write(total)\n            return write()");
    assert!(apply(MOVE, &closure).contains("return self._price(items, rate)"));
}

#[test]
fn refuses_wrong_parameters_even_if_the_file_would_parse() {
    for option in [
        "taking items",
        "taking items,rate,other",
        "taking rate,rate",
        "taking self,items,rate",
        "repeating rate",
        "with rate new",
        "with total hot",
        "with sum yes",
        "with else yes",
        "with extra 42",
    ] {
        refuse(&MOVE.replace(" in ", &format!(" {option} in ")), PACK);
    }
    for name in ["self", "ship", "__repr__", "class", "self.price"] {
        refuse(&MOVE.replace("_price", name), PACK);
    }
    let edited = apply(MOVE, PACK);
    for changed in [
        edited.replace("price(items, rate)", "price(rate, items)"),
        edited.replace("self, items, rate", "self, items, rate, mode=None"),
        edited.replace("def _price", "def other"),
        edited.replace("total =", "print(rate)\n        total ="),
    ] {
        refuse(MOVE, &changed);
    }
}

#[test]
fn requires_a_unique_ordinary_method_and_an_unconditional_boundary() {
    for changed in [
        PACK.repeat(2),
        PACK.replace("Packing:", "Packing(Base):"),
        PACK.replace("def ship", "async def ship"),
        PACK.replace("def ship", "@property\n    def ship"),
        PACK.replace(
            "def ship",
            "def __getattr__(self, name): return None\n    def ship",
        ),
        PACK.replace("def ship", "def _price(self): return 0\n    def ship"),
        PACK.replace("rate =", "if items:\n            rate ="),
        PACK.replace("rate =", "total = rate ="),
        PACK.replace("total =", "if items:\n            total ="),
        PACK.replace("return self", "self"),
        PACK.replace("total =", "total = 1\n        total ="),
        PACK.replace("def ship", "def ship(self): return\n    def ship"),
    ] {
        refuse(MOVE, &changed);
    }
}

#[test]
fn refuses_crossing_bindings_and_frame_dependent_operations() {
    for line in [
        "global discount",
        "import store",
        "yield rate",
        "rate += 1",
        "self = rate",
        "del rate",
        "total = locals()",
        "x = super().cost()",
        "rate, count = items",
        "if (price := rate): pass",
        "with self.session() as rate: pass",
        "for items in range(3): pass",
        "def adjust(rate): return 1",
    ] {
        refuse(
            MOVE,
            &PACK.replace("return self", &format!("{line}\n        return self")),
        );
    }
}

const SHELF: &str = include_str!("fixtures/warehouse.py");

const EXTRACT: &str = "Extract tail at before as _store taking old,payload,label,sheet repeating stamp with state live in Shelf.publish.";
const EXPOSE: &str = "Expose state as state after size in _store.";
const PAUSE: &str = r#"Add transition pause in Shelf using `{"from":"publish","keep":["payload"],"clear":["label"],"empty":{"sheet":"tags"},"error":"bad"}`."#;

#[test]
fn new_route_shares_the_version_guard_and_writer_after_restart() {
    let staged = apply(&format!("{EXTRACT}\n{EXPOSE}"), SHELF);
    let final_text = apply(PAUSE, &staged);
    let plan = format!("{EXTRACT}\n{EXPOSE}\n{PAUSE}");
    assert_eq!(apply(&plan, SHELF), final_text);
    assert_eq!(
        final_text.matches("stamp = old and old['serial']").count(),
        2
    );
    assert!(final_text.contains("return self._store(old, payload, label, sheet, 'live')"));
    assert!(final_text.contains(
        "def pause(self, state, *, base):
        old = self.latest()
        if not old or old['serial'] != base or not state:
            raise ValueError('bad')
        if old.get('state') == state:
            return old
        return self._store(old, old['payload'], None, {'tags': []}, state)"
    ));
}

#[test]
fn a_repeated_lookup_cannot_be_reassigned_aliased_or_modified() {
    for line in [
        "old = self.latest()",
        "old['serial'] += 1",
        "old.update(payload)",
        "copy = old",
        "observe(old)",
        "stamp = None",
        "if observe(old): return old",
        "if old: old['serial'] = 7",
    ] {
        refuse(
            EXTRACT,
            &SHELF.replace("label =", &format!("{line}\n        label =")),
        );
    }
    for expr in [
        "old or old['serial']",
        "old and old[stamp]",
        "old and self.latest()",
        "old['serial']",
    ] {
        refuse(EXTRACT, &SHELF.replace("old and old['serial']", expr));
    }
}

#[test]
fn refuses_incomplete_or_inconsistent_transition_specs_atomically() {
    for part in [
        PAUSE.replace("pause", "publish"),
        PAUSE.replace("pause", "latest"),
        PAUSE.replace("Shelf", "Warehouse"),
        PAUSE.replace("tags", "parts"),
        PAUSE.replace("payload", "base"),
        PAUSE.replace("label", "payload"),
        PAUSE.replace(r#""label""#, r#""label","label""#),
        PAUSE.replace("keep", "copy"),
        PAUSE.replace(r#""keep":["payload"],"#, ""),
        PAUSE.replace("bad", "bad'"),
        PAUSE.replace("bad", ""),
        PAUSE.replace("bad", r#"bad\nvalue"#),
    ] {
        refuse(&format!("{EXTRACT}\n{EXPOSE}\n{part}"), SHELF);
    }
    refuse(&format!("{EXTRACT}\n{PAUSE}"), SHELF);
}

#[test]
fn validates_the_entire_read_call_record_and_version_path() {
    let text = apply(&format!("{EXTRACT}\n{EXPOSE}"), SHELF);
    for (old, new) in [
        ("self.latest()", "self.latest(3)"),
        ("'serial': self.serial", "'total': self.serial"),
        ("*, base=None", "base=None"),
        ("base is not None", "base"),
        ("stamp != base", "stamp == base"),
        ("label =", "old = self.latest()\n        label ="),
        ("_store(old, payload", "_store(old, label"),
        ("'state': state", "'state': 'live'"),
        ("'size': size", "'state': label, 'size': size"),
        ("size = len", "size = label.upper() or len"),
        ("size = len", "x = sheet['other']\n        size = len"),
        ("size = len", "x = sheet['tags'][0]\n        size = len"),
        ("serial = self.serial + 1", "serial = serial + 1"),
        (
            "self.saved = item",
            "item.clear()\n        self.saved = item",
        ),
        (
            "self.saved = item",
            "item['state'] = None\n        self.saved = item",
        ),
        ("serial = self.serial + 1", "other = self.serial + 1"),
        ("self.saved = item", "item = {}\n        self.saved = item"),
        ("'serial': serial", "'serial': 0"),
    ] {
        let changed = text.replace(old, new);
        assert_ne!(text, changed);
        refuse(PAUSE, &changed);
    }
    let complete = apply(PAUSE, &text);
    refuse(PAUSE, &complete.replace("!= base or", "== base or"));
}
