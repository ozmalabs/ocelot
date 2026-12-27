use ocelot_code::{propose, Proposal, Request, Snapshot};

const CART: &str = include_str!("fixtures/basket.py");
const MAP: &str = "Index prices like names using cost in assemble.";
const PAIR: &str = "Pair block with prices via names in assemble.";
const CHOICE: &str =
    "Choose receipt by confirmed else `save('quote', {'keys': keys})` in assemble.";

fn run(plan: &str, text: &str) -> Proposal {
    propose(&Request {
        instructions: plan.into(),
        sources: vec![Snapshot {
            path: "basket.py".into(),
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
    assert!(again.patch.is_empty());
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

#[test]
fn independent_projector_consumer_and_choice_combine_without_a_template() {
    let plan = format!("{MAP}\n{PAIR}\n{CHOICE}");
    let text = apply(&plan, CART);
    assert_eq!(text, apply(CHOICE, &apply(PAIR, &apply(MAP, CART))));
    assert!(text.contains("prices = {item.code: cost(item) for item in stock}"));
    assert!(text.contains("prepare([block, [prices[k] for k in keys]])"));
    assert!(text.contains("receipt = (save('sale', content) if confirmed else\n               save('quote', {'keys': keys}))"));
    assert_eq!(
        apply(&plan, &CART.replace('\n', "\r\n")),
        text.replace('\n', "\r\n")
    );
    let graph = run(&plan, CART).native_graph;
    for kind in ["CodeParallelIndex", "CodeOrderedLookup", "CodeCallChoice"] {
        let nodes: Vec<_> = graph["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|n| n["type"] == kind)
            .collect();
        assert_eq!(nodes.len(), 2);
        assert_eq!(nodes[0]["attrs"], nodes[1]["attrs"]);
    }
}

#[test]
fn refuses_ambiguous_or_effectful_traversals_and_nonlocal_projectors() {
    for (before, after) in [
        ("item.code:", "item.code():"),
        ("item.title for", "lookup(item) for"),
        ("in stock}", "in stream()}"),
        ("in stock}", "in stock if item}"),
        ("in stock}", "in stock for n in more}"),
        ("names =", "prices = 0\n    names ="),
        ("names =", "cost = prepare\n    names ="),
        ("names =", "if stock:\n        names ="),
        ("cost(product)", "cost(product, other)"),
        ("cost(product)", "total(product)"),
        ("def cost", "@property\ndef cost"),
        ("def cost", "def cost(x): return 0\n\ndef cost"),
    ] {
        refuse(MAP, &CART.replace(before, after));
    }
    for invalid in [
        MAP.replace("prices", "names"),
        MAP.replace("prices", "cost"),
        MAP.replace("prices", "item"),
        MAP.replace("prices", "lambda"),
    ] {
        refuse(&invalid, CART);
    }
}

#[test]
fn both_indexes_must_still_agree_at_the_only_record_consumer() {
    refuse(PAIR, CART);
    let mapped = apply(MAP, CART);
    for (before, after) in [
        ("item.code: cost", "item.title: cost"),
        (
            "cost(item) for item in stock",
            "cost(item) for item in more",
        ),
        ("block =", "names.clear()\n    block ="),
        ("block =", "other = prices\n    block ="),
        ("block =", "prices[k] = None\n    block ="),
        ("block =", "prices[k] += 1\n    block ="),
        ("k: names[k]", "k: names[0]"),
        ("k: names[k]", "1: names[k]"),
        ("k in keys", "k in sorted(keys)"),
        ("k in keys", "k in keys if k"),
        ("prepare(block)", "prepare(block) + prepare(block)"),
        ("prepare(block)", "prepare([block, [0]])"),
        ("prepare(block)", "prepare(block, keys)"),
    ] {
        let changed = mapped.replace(before, after);
        assert_ne!(changed, mapped);
        refuse(PAIR, &changed);
    }
    let text = apply(PAIR, &mapped);
    refuse(PAIR, &text.replace("prices[k]", "prices[0]"));
}

#[test]
fn alternatives_reuse_the_same_function_and_existing_locals_only() {
    for alternate in [
        "save('sale', content)",
        "save('quote')",
        "other('quote', content)",
        "save('quote', missing)",
        "save('quote', receipt)",
        "save('quote', prepare(block))",
        "save('quote', *keys)",
        "save('quote', body=keys)",
        "save('quote', {'k': 1, 'k': 2})",
        "save('quote', content) or confirmed",
        "save(f'{keys}', content)",
    ] {
        refuse(
            &CHOICE.replace("save('quote', {'keys': keys})", alternate),
            CART,
        );
    }
    refuse(&CHOICE.replace("by confirmed", "by unknown"), CART);
    for (before, after) in [
        ("receipt =", "confirmed = False\n    receipt ="),
        ("receipt =", "save = prepare\n    receipt ="),
        ("def assemble", "save = prepare\n\ndef assemble"),
        ("save('sale', content)", "save('sale', body=content)"),
        (
            "save('sale', content)",
            "save('sale', content) if confirmed else None",
        ),
    ] {
        refuse(CHOICE, &CART.replace(before, after));
    }
    let edited = apply(CHOICE, CART);
    refuse(CHOICE, &edited.replace("if confirmed", "if keys"));
    assert!(apply(
        &CHOICE.replace("{'keys': keys}", "[keys, 1, None, True]"),
        CART
    )
    .contains("save('quote', [keys, 1, None, True])"));
}
