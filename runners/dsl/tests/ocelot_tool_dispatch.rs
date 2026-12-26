//! Exercise the public dispatcher with and without Cargo's `python` feature.
//! Calling the kernels directly would miss registration in one of the builds.

use serde_json::{json, Value as Json};
use std::sync::Arc;
use substrate_rs::{
    sym::Interner,
    tools::call_tool,
    value::{SurfaceKind, Value},
};

fn text(value: Value) -> String {
    let Value::Surface(SurfaceKind::Text, bytes) = value else {
        panic!("expected a native text surface");
    };
    String::from_utf8(bytes.to_vec()).unwrap()
}

#[test]
fn curriculum_dispatch_projects_then_ranks_replayable_evidence() {
    let interner = Interner::new();
    let select = |input: &Json| -> Json {
        let bytes = Value::Surface(
            SurfaceKind::Bytes,
            Arc::from(serde_json::to_vec(input).unwrap()),
        );
        serde_json::from_str(&text(call_tool("curriculum_select", &[bytes], &interner))).unwrap()
    };
    let row = |id, priority| {
        json!({"id": id, "attrs": {
            "status": "noted", "kind": "reply_quality", "source": "human_feedback",
            "content": "Explain dependencies", "priority": priority
        }})
    };
    let mut input = json!({"rows": [row(1, 1), row(2, 10), row(3, 100)], "limit": 1});
    assert_eq!(select(&input)["ids"], json!([1, 2, 3]));
    input["evidence"] = json!({
        "1": {"replayable": true},
        "2": {"replayable": true},
        "3": {"replayable": false}
    });
    let result = select(&input);
    assert_eq!(result[0]["concern_id"], 2);
    assert_eq!(result[0]["equivalent_count"], 2);
}

#[test]
fn conversation_dispatch_agrees_on_match_plan_and_blocked_reply() {
    let interner = Interner::new();
    let prompt = "Plan these tasks in dependency order and give the finish time. \
                  Start at 9:00. A takes 5 minutes after A.";
    let args = [Value::Surface(
        SurfaceKind::Text,
        Arc::from(prompt.as_bytes()),
    )];
    let dispatch = |name| call_tool(name, &args, &interner);
    assert!(matches!(
        dispatch("conversation_task_match"),
        Value::Bool(true)
    ));
    let plan: Json = serde_json::from_str(&text(dispatch("conversation_task_plan"))).unwrap();
    assert_eq!(plan["status"], "unresolved");
    assert_eq!(plan["reply_force"], "request");
    assert_eq!(plan["subtasks"][0]["issue"]["kind"], "cycle");
    assert_eq!(plan["reply"], text(dispatch("conversation_task_reply")));
}
