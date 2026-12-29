use super::*;

const PATH: &str = "ledger/replay.py";
const LIB: &str = "ledger/events.py";
const TICKET: &str = "Keep positions on backward traversal";
const SOURCE: &str = r#"from collections.abc import Mapping as Table
from .events import items as scan

def sum_up(items, step, initial):
    entries = iter(scan(items))
    current = initial
    for key, val in entries:
        current = step(current, val, key)
    return current

def last_first(records, apply, start):
    if isinstance(records, Table):
        records = dict(reversed(list(records.items())))
    else:
        records = list(records)[::-1]
    return sum_up(records, apply, start)
"#;
const HELPER: &str = r#"from collections.abc import Mapping

def items(series):
    if isinstance(series, Mapping):
        return series.items()
    return enumerate(series)
"#;

fn context<'a>(src: &'a str, helper: &'a str) -> Context<'a> {
    Context {
        ticket: TICKET,
        files: [(PATH, src), (LIB, helper)].into(),
        corpus: "",
        protected: Default::default(),
        referenced_tests: Default::default(),
        records: None,
        assertions: None,
    }
}
fn candidate(ctx: &Context<'_>) -> Option<Change> {
    let s = Source::snapshot(PATH, ctx.files[PATH]).unwrap();
    let n = nodes(s.root(), "if_statement").last()?;
    derive(ctx, PATH, &s, n, 99)
}

#[test]
fn bind_import_and_reconstruct_the_edit() {
    let mut ctx = context(SOURCE, HELPER);
    let step = candidate(&ctx).unwrap();
    assert_eq!(
        step.replacement,
        "records = dict(reversed(list(scan(records))))"
    );
    let update = |ctx: &Context<'_>, step: &Change| {
        ctx.update(Source::snapshot(PATH, SOURCE).unwrap(), step)
    };
    assert!(update(&ctx, &step).unwrap().contains(&step.replacement));
    let mut forged = step.clone();
    forged.replacement = forged.replacement.replace("scan(", "enumerate(");
    assert!(update(&ctx, &forged).is_err());
    let mut forged = step.clone();
    let Some(Binding::Invariant { dependencies, .. }) = forged.binding.as_deref_mut() else {
        panic!()
    };
    dependencies[0].supports[1].1 += 1;
    assert!(update(&ctx, &forged).is_err());
    let changed = format!("{HELPER}\n# new snapshot\n");
    ctx.files.insert(LIB, &changed);
    assert!(update(&ctx, &step).is_err());
    ctx.files.insert(LIB, HELPER);
    ctx.ticket = "Never keep positions on backward traversal";
    assert!(update(&ctx, &step).is_err());
    ctx.ticket = TICKET;
    ctx.files.insert("ledger/events/__init__.py", HELPER);
    assert!(candidate(&ctx).is_none());
    ctx.files.remove("ledger/events/__init__.py");
    ctx.protected.insert(LIB);
    assert!(candidate(&ctx).is_none());
}

#[test]
fn reject_other_key_conventions_and_ambiguous_bindings() {
    for bad in [
        HELPER.replace("enumerate(series)", "enumerate(series, 1)"),
        HELPER.replace("series.items()", "series.values()"),
        HELPER.replace("collections.abc", "alternate"),
        format!("{HELPER}\nitems = tuple\n"),
        format!("{HELPER}\ndef items(x): return x\n"),
        format!("{HELPER}\nenumerate = zip\n"),
    ] {
        assert!(candidate(&context(SOURCE, &bad)).is_none(), "{bad}");
    }
    for bad in [
        SOURCE.replace("val, key)", "key, val)"),
        SOURCE.replace("current, val, key", "current, val"),
        SOURCE.replace("apply, start)", "apply, scan)"),
        SOURCE.replace("scan(items)", "scan(sorted(items))"),
        SOURCE.replace("entries = iter", "items = []\n    entries = iter"),
        SOURCE.replace("else:", "else:  # do not remove"),
        SOURCE.replace("list(records)[::-1]", "list(records)[1::-1]"),
        SOURCE.replace("from .events", "from ..events"),
        format!("{SOURCE}\nscan = lambda data: data\n"),
        format!("{SOURCE}\nfrom plugins import *\n"),
        format!("{SOURCE}\nlist = tuple\n"),
    ] {
        assert!(candidate(&context(&bad, HELPER)).is_none(), "{bad}");
    }
}
