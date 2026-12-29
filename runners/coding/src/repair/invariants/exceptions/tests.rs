use super::*;

const SOURCE:&str="import price as p\n\ndef quote(sku):\n    if sku is None:\n        raise p.BadOrder('missing')\n    return sku\n";
const API: &str = "from .definitions import *\n";
const TYPES:&str="__all__=['BadOrder', 'MissingSku']\nclass BadOrder(ValueError): pass\nclass MissingSku(BadOrder): pass\n";
const PATH: &str = "orders.py";
const INIT: &str = "price/__init__.py";
const LIB: &str = "price/definitions.py";

fn context<'a>() -> Context<'a> {
    Context {
        ticket: "Raise MissingSku for an absent key.",
        files: [(PATH, SOURCE), (INIT, API), (LIB, TYPES)].into(),
        corpus: "",
        protected: Default::default(),
        referenced_tests: Default::default(),
        records: None,
        assertions: None,
    }
}

fn proposal(ctx: &Context<'_>) -> Option<Change> {
    let s = Source::snapshot(PATH, ctx.files[PATH]).unwrap();
    let site = nodes(s.root(), "raise_statement").next()?;
    derive(ctx, PATH, &s, site, 121)
}

#[test]
fn replay_requires_the_original_class_route_and_question() {
    let mut ctx = context();
    let candidate = proposal(&ctx).unwrap();
    let update =
        |c: &Context<'_>, edit: &Change| c.update(Source::snapshot(PATH, SOURCE).unwrap(), edit);
    assert_eq!(
        update(&ctx, &candidate).unwrap(),
        SOURCE.replace("p.BadOrder", "p.MissingSku")
    );
    let mut different = candidate.clone();
    different.replacement = "RuntimeError".into();
    assert!(update(&ctx, &different).is_err());
    for (name, value) in [(LIB, TYPES), (INIT, API)] {
        let changed = format!("{value}# changed parent\n");
        let mut ctx = context();
        ctx.files.insert(name, &changed);
        assert!(update(&ctx, &candidate).is_err());
    }
    ctx.ticket = "Do not raise MissingSku";
    assert!(update(&ctx, &candidate).is_err());
}

#[test]
fn wildcard_requires_one_explicit_complete_export() {
    for replacement in [
        "",
        "__all__ = ['BadOrder']",
        "__all__ = [missing]",
        "__all__ = ['MissingSku','MissingSku']",
        "__all__ = names",
        "__all__ = ['MissingSku']\n__all__.clear()",
    ] {
        let changed = format!("{replacement}\n{}", TYPES.split_once('\n').unwrap().1);
        let mut ctx = context();
        ctx.files.insert(LIB, &changed);
        assert!(proposal(&ctx).is_none(), "{replacement}");
    }
}
