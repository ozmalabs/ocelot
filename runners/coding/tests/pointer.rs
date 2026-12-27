//! Compose pointer ownership with earlier selection and rollback instructions.
use ocelot_code::{propose, Proposal, Request, Snapshot};

const PALETTE: &str = include_str!("fixtures/palette.mjs");
const OWN: &str = "Bind stroke on board to the first pointer as finger and cancel on lost capture.";
const PREVIEW:&str="Restore preview fields for stroke.tone on board cancellation using stroke.inputs unless edited.";

fn palette() -> String {
    PALETTE.replace(
        "stroke={};",
        "board.setPointerCapture(event.pointerId);\n  stroke={};",
    )
}

fn solve(plan: &str, original: &str) -> Proposal {
    propose(&Request {
        instructions: format!("In matching file\n{plan}"),
        sources: vec![Snapshot {
            path: "palette.mjs".into(),
            text: original.into(),
        }],
    })
}

fn apply(plan: &str, original: &str) -> String {
    let reply = solve(plan, original);
    assert_eq!(reply.status, "proposed", "{:?}", reply.reason);
    let changed = reply.revisions[0].updated.as_ref().unwrap();
    let second = solve(plan, changed);
    assert_eq!(second.status, "already_satisfied", "{:?}", second.reason);
    assert!(second.patch.is_empty());
    changed.clone()
}

fn decline(code: &str) {
    let reply = solve(OWN, code);
    assert_eq!(reply.status, "needs_clarification", "{}", reply.patch);
    assert!(reply.patch.is_empty() && reply.revisions.is_empty());
}

#[test]
fn owner_and_reversible_preview_commute() {
    for ending in ["\n", "\r\n"] {
        let before = palette().replace('\n', ending);
        let a = apply(&format!("{OWN}\n{PREVIEW}"), &before);
        let b = apply(&format!("{PREVIEW}\n{OWN}"), &before);
        assert_eq!(a, b);
        assert_eq!(a.matches("stroke.finger!==event.pointerId").count(), 3);
        assert_eq!(a.matches("if(stroke)return;").count(), 1);
        assert!(a.contains("stroke={finger:event.pointerId};"));
        assert!(a.contains("board.onpointercancel=board.onlostpointercapture=event=>"));
        assert!(a.contains("stroke.inputs??="));
        assert_eq!(a.replace(ending, "").matches('\n').count(), 0);
    }
}

#[test]
fn parameters_are_local_and_a_new_one_does_not_hide_an_existing_read() {
    let before = palette()
        .replace("board.onpointermove=event", "board.onpointermove=(sample)")
        .replace("event.color", "sample.color")
        .replace("onpointerup=()=>{", "onpointerup=()=>{log(event);")
        .replace("onpointercancel=()=>", "onpointercancel=cancelled=>");
    let after = apply(OWN, &before);
    for arg in ["sample", "cancelled", "event_"] {
        assert!(
            after.contains(&format!("stroke.finger!=={arg}.pointerId")),
            "{after}"
        );
    }
    assert!(after.contains("onpointerup=event_=>") && after.contains("log(event);"));
}

#[test]
fn refuse_indirect_hidden_or_ambiguous_handlers() {
    let original = palette();
    decline(PALETTE);
    for code in [
        original.replace("event.pointerId", "9"),
        original.replace("board.setPointerCapture", "other.setPointerCapture"),
        original.replace(
            "board.setPointerCapture",
            "if(active)board.setPointerCapture",
        ),
        original.replace("stroke={};", "notify();stroke={};"),
        original.replace("stroke={};", "stroke={finger:other};"),
        original.replace("stroke={};", "stroke={...another};"),
        original.replace("stroke={};", "stroke={};stroke.finger=other;"),
        original.replace("event.color", "(event=previous).color"),
        original.replace("onpointermove=event", "onpointermove=async event"),
        original.replace("onpointerup=()=>{", "onpointerup=()=>{if(wait)return;"),
        original.replace(
            "onpointerup=()=>{stroke=undefined;",
            "onpointerup=()=>{commit();",
        ),
        original.replace("stroke.saved=", "let current=stroke;stroke.saved="),
        format!("{original}\nboard.onlostpointercapture=drop;"),
        format!("{original}\nboard.addEventListener('pointercancel',cancel);"),
        format!("{original}\nboard.onpointerdown=restart;"),
        format!("{original}\nboard['onpointerup']=commit;"),
    ] {
        decline(&code);
    }
}

#[test]
fn only_one_canvas_can_own_the_slot_and_its_original_handler() {
    let original = palette();
    for property in ["constructor", "__proto__", "toString", "saved", "tone"] {
        let reply = solve(&OWN.replace("finger", property), &original);
        assert_eq!(reply.status, "needs_clarification", "{}", reply.patch);
        assert!(reply.patch.is_empty());
    }
    let after = apply(OWN, &original);
    decline(&after.replace("board.onlostpointercapture=", ""));
    decline(&after.replace(
        "stroke.finger!==event.pointerId",
        "stroke.finger!==event.id",
    ));
    decline(&after.replace("finger:event.pointerId", "finger:event.id"));
    decline(&after.replace("stroke.finger!==", "stroke.button!=="));
}
