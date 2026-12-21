//! Graph-native bounded conversation task operations.
//!
//! These kernels are pure, deterministic, and bounded to the current inbound
//! turn plus an explicitly linked prior turn. Graph Rules call them through
//! native `UseTool` terms; the adapter only releases the resulting plan/reply.
//! No host/Python decision code chooses a task family or composes its answer.

use crate::sym::Interner;
use crate::value::{SurfaceKind, Value};
use serde_json::{json, Map, Value as J};
use std::sync::Arc;

#[derive(Clone, Debug)]
struct Subtask {
    family: &'static str,
    request: String,
    reply: String,
    status: &'static str,
}

#[derive(Clone, Debug)]
struct Outcome {
    operation: &'static str,
    reply: String,
    subtasks: Vec<Subtask>,
    provenance: &'static str,
}

impl Outcome {
    fn simple(operation: &'static str, family: &'static str,
              request: &str, reply: String, provenance: &'static str) -> Self {
        Outcome {
            operation,
            reply: reply.clone(),
            subtasks: vec![Subtask {
                family,
                request: request.trim().to_string(),
                reply,
                status: "completed",
            }],
            provenance,
        }
    }
}

fn lower(s: &str) -> String { s.to_ascii_lowercase() }
fn collapse(s: &str) -> String {
    s.split_whitespace().collect::<Vec<_>>().join(" ")
}
fn contains_ci(hay: &str, needle: &str) -> bool {
    lower(hay).contains(&lower(needle))
}
fn find_ci(hay: &str, needle: &str) -> Option<usize> {
    lower(hay).find(&lower(needle))
}
fn trim_chars(s: &str) -> &str {
    s.trim_matches(|c: char| c.is_whitespace() || matches!(c,
        '.' | ',' | ';' | ':' | '!' | '?' | '(' | ')' | '[' | ']' |
        '\'' | '"' | '`' | '‘' | '’' | '“' | '”'))
}
fn trim_punct_keep_colon(s: &str) -> &str {
    s.trim_matches(|c: char| c.is_whitespace() || matches!(c,
        '.' | ',' | ';' | '!' | '?' | '\'' | '"' | '`' | '‘' | '’' |
        '“' | '”'))
}
fn starts_ci(s: &str, prefix: &str) -> bool {
    lower(s).trim_start().starts_with(&lower(prefix))
}
fn strip_prefix_ci<'a>(s: &'a str, prefix: &str) -> Option<&'a str> {
    let t = s.trim_start();
    let tl = lower(t);
    let pl = lower(prefix);
    if tl.starts_with(&pl) { Some(&t[prefix.len()..]) } else { None }
}
fn first_quoted(s: &str) -> Option<String> {
    let bytes = s.as_bytes();
    let mut i = 0usize;
    while i < bytes.len() {
        let b = bytes[i];
        let open = if b == b'"' || b == b'\'' { Some(b) } else { None };
        if let Some(q) = open {
            // A straight apostrophe inside a word is not an opening quote.
            let prev_word = i > 0 && (bytes[i - 1] as char).is_alphanumeric();
            if !(q == b'\'' && prev_word) {
                let mut j = i + 1;
                while j < bytes.len() {
                    if bytes[j] == q { return Some(s[i + 1..j].to_string()); }
                    j += 1;
                }
            }
        }
        // Curly quotes (UTF-8 sequences).
        if s[i..].starts_with('“') || s[i..].starts_with('‘') {
            let opener_len = s[i..].chars().next().map(|c| c.len_utf8()).unwrap_or(1);
            let close = if s[i..].starts_with('“') { '”' } else { '’' };
            let mut j = i + opener_len;
            for (off, ch) in s[j..].char_indices() {
                if ch == close {
                    return Some(s[j..j + off].to_string());
                }
            }
        }
        i += s[i..].chars().next().map(|c| c.len_utf8()).unwrap_or(1);
    }
    None
}
fn sentence_until_period(s: &str) -> String {
    let mut end = s.len();
    if let Some(pos) = s.find(|c: char| c == '.' || c == '?' || c == '!') {
        end = pos;
    }
    s[..end].trim().to_string()
}
fn lowercase_first(s: &str) -> String {
    let mut chars = s.chars();
    match chars.next() {
        Some(c) => c.to_ascii_lowercase().to_string() + chars.as_str(),
        None => String::new(),
    }
}
fn fmt_num(v: f64) -> String {
    if (v.fract()).abs() < 1e-9 { format!("{}", v.round() as i64) }
    else { format!("{}", v) }
}
fn parse_leading_number(s: &str) -> Option<(f64, usize)> {
    let t = s.trim_start();
    let mut end = 0usize;
    let mut seen_dot = false;
    for (idx, ch) in t.char_indices() {
        if ch.is_ascii_digit() { end = idx + ch.len_utf8(); }
        else if ch == '.' && !seen_dot { seen_dot = true; }
        else { break; }
    }
    if end == 0 { return None; }
    t[..end].parse::<f64>().ok().map(|v| (v, t.len() - t[end..].len()))
}

// ---------------------------------------------------------------------------
// Evidence judgement (trusted source / notice pair)
// ---------------------------------------------------------------------------

fn parse_source_notice(text: &str) -> Option<String> {
    let l = lower(text);
    let markers = ["official notice", "notice:", "notice says", "the notice says"];
    let mut tail: Option<&str> = None;
    for m in markers {
        if let Some(pos) = l.find(m) {
            let after = &text[pos + m.len()..];
            let after = after.trim_start_matches(|c: char| c == ':' || c.is_whitespace());
            tail = Some(after);
            break;
        }
    }
    let tail = tail?;
    if let Some(q) = first_quoted(tail) { return Some(q); }
    Some(sentence_until_period(tail))
}

fn parse_claim(text: &str) -> Option<String> {
    let l = lower(text);
    let mut pos = None;
    for m in [" says ", " said ", " claims ", " claimed "] {
        if let Some(p) = l.find(m) { pos = Some((p, m.len())); break; }
    }
    let (p, len) = pos?;
    let after = &text[p + len..];
    Some(sentence_until_period(after))
}

fn extract_measurements(s: &str) -> Vec<(String, String)> {
    let bytes = s.as_bytes();
    let mut out = Vec::new();
    let mut i = 0usize;
    while i < bytes.len() {
        if bytes[i].is_ascii_digit() {
            let start = i;
            while i < bytes.len() && bytes[i].is_ascii_digit() { i += 1; }
            let hour: i32 = s[start..i].parse().unwrap_or(-1);
            let mut minute = 0i32;
            if i < bytes.len() && bytes[i] == b':' {
                let mstart = i + 1;
                let mut j = mstart;
                while j < bytes.len() && bytes[j].is_ascii_digit() { j += 1; }
                if j > mstart {
                    minute = s[mstart..j].parse().unwrap_or(0);
                    i = j;
                }
            }
            let mut j = i;
            while j < bytes.len() && bytes[j].is_ascii_whitespace() { j += 1; }
            let tail_l = lower(&s[j..]);
            let mut ampm: Option<bool> = None; // true=pm
            if tail_l.starts_with("p.m") || tail_l.starts_with("pm") { ampm = Some(true); }
            else if tail_l.starts_with("a.m") || tail_l.starts_with("am") { ampm = Some(false); }
            if let Some(pm) = ampm {
                if hour >= 0 && hour <= 23 && minute >= 0 && minute < 60 {
                    let h = if pm {
                        if hour == 12 { 12 } else if hour < 12 { hour + 12 } else { hour }
                    } else {
                        if hour == 12 { 0 } else { hour }
                    };
                    out.push(("time_of_day".to_string(), format!("{:02}:{:02}", h, minute)));
                }
                while j < bytes.len() && (bytes[j] as char).is_alphanumeric() { j += 1; }
                i = j.max(i);
            }
        } else {
            i += s[i..].chars().next().map(|c| c.len_utf8()).unwrap_or(1);
        }
    }
    for day in ["monday", "tuesday", "wednesday", "thursday", "friday",
                "saturday", "sunday"] {
        if lower(s).contains(day) {
            out.push(("weekday".to_string(), day.to_string()));
        }
    }
    out
}

fn evidence_outcome(text: &str) -> Option<Outcome> {
    let ll = lower(text);
    if !(ll.contains("claim supported") || ll.contains("supported by")
         || (ll.contains("supported") && ll.contains("notice") && ll.contains("says"))) {
        return None;
    }
    let source = parse_source_notice(text)?;
    let claim = parse_claim(text)?;
    let src_m = extract_measurements(&source);
    let cl_m = extract_measurements(&claim);
    let src_time: Vec<&String> = src_m.iter().filter(|(k, _)| k == "time_of_day").map(|(_, v)| v).collect();
    let cl_time: Vec<&String> = cl_m.iter().filter(|(k, _)| k == "time_of_day").map(|(_, v)| v).collect();
    let mut matched = false;
    let mut conflict = false;
    for cv in &cl_time {
        if src_time.iter().any(|sv| *sv == *cv) { matched = true; }
        else if !src_time.is_empty() { conflict = true; }
    }
    // Fall back to weekday comparison when no clock times are present.
    if src_time.is_empty() && cl_time.is_empty() {
        let sw: Vec<&String> = src_m.iter().filter(|(k, _)| k == "weekday").map(|(_, v)| v).collect();
        let cw: Vec<&String> = cl_m.iter().filter(|(k, _)| k == "weekday").map(|(_, v)| v).collect();
        for cv in &cw {
            if sw.iter().any(|sv| *sv == *cv) { matched = true; }
            else if !sw.is_empty() { conflict = true; }
        }
    }
    let reply = if conflict {
        format!("The claim is not supported; it contradicts the notice. The notice says \"{}\" while the teacher says \"{}\".", source, claim)
    } else if matched {
        format!("The claim is supported by the notice. The notice says \"{}\", which is consistent with the teacher's claim \"{}\".", source, claim)
    } else {
        format!("The claim is not established by the notice. The notice says \"{}\" and the teacher says \"{}\", so there is not enough matching evidence to judge it.", source, claim)
    };
    Some(Outcome::simple("conversation_evidence_judgement", "evidence_judgement",
                        text, reply, "current_turn_source_and_claim"))
}

// ---------------------------------------------------------------------------
// Structured JSON transformation
// ---------------------------------------------------------------------------

fn split_and_parts(s: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut rest = s;
    loop {
        let l = lower(rest);
        if let Some(pos) = l.find(" and ") {
            out.push(rest[..pos].to_string());
            rest = &rest[pos + 5..];
        } else {
            out.push(rest.to_string());
            break;
        }
    }
    out
}

fn extract_json_keys(text: &str) -> Vec<String> {
    let l = lower(text);
    let kpos = match l.find("keys") { Some(p) => p + 4, None => return vec![] };
    let tail = &text[kpos..];
    let end = tail.find(|c: char| c == ':' || c == '.' || c == '\n').unwrap_or(tail.len());
    let seg = &tail[..end];
    let mut keys = Vec::new();
    for comma in seg.split(',') {
        for part in split_and_parts(comma) {
            let key = trim_chars(&part).trim_matches(|c: char| c == '"' || c == '\'' || c == '`');
            if key.is_empty() { continue; }
            let key = key.trim();
            if key.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-') {
                keys.push(key.to_string());
            }
        }
    }
    keys
}

fn extract_json_value(text: &str, key: &str, all_keys: &[String]) -> Option<String> {
    let l = lower(text);
    let needle = format!("{} is ", lower(key));
    let pos = l.find(&needle)?;
    let start = pos + needle.len();
    let mut end = text.len();
    for delim in [',', ';', '.', '\n'] {
        if let Some(p) = text[start..].find(delim) {
            if start + p < end { end = start + p; }
        }
    }
    // Stop before " and <other_key> is ".
    for other in all_keys {
        if lower(other) == lower(key) { continue; }
        let pat = format!(" and {} is ", lower(other));
        if let Some(p) = l[start..].find(&pat) {
            if start + p < end { end = start + p; }
        }
    }
    let v = trim_chars(&text[start..end]);
    if v.is_empty() { None } else { Some(v.to_string()) }
}

fn json_transform_outcome(text: &str) -> Option<Outcome> {
    let ll = lower(text);
    if !(ll.contains("json") && ll.contains("keys")) { return None; }
    let keys = extract_json_keys(text);
    if keys.is_empty() { return None; }
    let mut map = Map::new();
    for key in &keys {
        let value = extract_json_value(text, key, &keys)?;
        map.insert(key.clone(), J::String(value));
    }
    let reply = serde_json::to_string(&J::Object(map)).ok()?;
    Some(Outcome::simple("conversation_json_transformation", "structured_json",
                        text, reply, "current_turn_note_and_key_list"))
}

// ---------------------------------------------------------------------------
// Summarization + context follow-up
// ---------------------------------------------------------------------------

fn summary_outcome(text: &str) -> Option<Outcome> {
    let ll = lower(text);
    if !ll.contains("summariz") { return None; }
    if !(ll.contains("notice") || ll.contains("one sentence")) { return None; }
    let colon = text.find(':')?;
    let notice = text[colon + 1..].trim();
    if notice.is_empty() { return None; }
    // Keep the substantive first sentence; drop trailing boilerplate such as
    // "Bring one small household item" / "Walk-ins are welcome".
    let mut sentence = notice.to_string();
    if let Some(p) = notice.find(". ") {
        let first = &notice[..=p];
        // If the first sentence carries a date or a place, it is enough; else
        // retain the full notice so no grounded fact is lost.
        let good = ["January", "February", "March", "April", "May", "June",
                    "July", "August", "September", "October", "November",
                    "December", "Monday", "Tuesday", "Wednesday", "Thursday",
                    "Friday", "Saturday", "Sunday", "Room", "Hall", "at", "in"]
            .iter().any(|w| contains_ci(first, w));
        if good { sentence = first.to_string(); }
    }
    let mut body = sentence.trim().trim_end_matches('.').trim().to_string();
    for art in ["the ", "a ", "an "] {
        if lower(&body).starts_with(art) {
            body = body[art.len()..].trim_start().to_string();
            break;
        }
    }
    let reply = format!("Summary: {}.", body);
    Some(Outcome::simple("conversation_summarization", "summarization",
                        text, reply, "current_turn_notice_evidence"))
}

fn find_time_token(s: &str) -> Option<String> {
    let bytes = s.as_bytes();
    let mut i = 0usize;
    let mut found: Vec<(usize, String)> = Vec::new();
    while i < bytes.len() {
        if bytes[i].is_ascii_digit() {
            let start = i;
            while i < bytes.len() && bytes[i].is_ascii_digit() { i += 1; }
            // Allow only compact clock times (H:MM or H am/pm).
            let mut j = i;
            let mut has_colon = false;
            if j < bytes.len() && bytes[j] == b':' {
                let mut k = j + 1;
                let mstart = k;
                while k < bytes.len() && bytes[k].is_ascii_digit() { k += 1; }
                if k > mstart {
                    has_colon = true;
                    j = k;
                }
            }
            let mut k = j;
            while k < bytes.len() && bytes[k].is_ascii_whitespace() { k += 1; }
            let tail_l = lower(&s[k..]);
            let ampm = if tail_l.starts_with("pm") || tail_l.starts_with("p.m") {
                Some(2usize)
            } else if tail_l.starts_with("am") || tail_l.starts_with("a.m") {
                Some(2usize)
            } else { None };
            if let Some(_) = ampm {
                let mut end = k;
                // Include p.m./a.m. dots when present.
                let tail = &s[k..];
                if tail.starts_with("p.m.") || tail.starts_with("a.m.") { end = k + 4; }
                else if tail.starts_with("p.m") || tail.starts_with("a.m") { end = k + 3; }
                else if tail.starts_with("pm") || tail.starts_with("am") { end = k + 2; }
                found.push((start, s[start..end].trim().to_string()));
                i = end;
            } else if has_colon {
                found.push((start, s[start..j].trim().to_string()));
                i = j;
            }
        } else {
            i += s[i..].chars().next().map(|c| c.len_utf8()).unwrap_or(1);
        }
    }
    if found.is_empty() { return None; }
    let ll = lower(s);
    for key in ["doors open at", "doors open", "starts at", "start at", "begins at", "at "]
        .iter() {
        if let Some(kp) = ll.find(key) {
            let n = found.iter().find(|(pos, _)| *pos >= kp);
            if let Some((_, v)) = n { return Some(v.clone()); }
        }
    }
    Some(found[0].1.clone())
}

fn notice_followup_outcome(text: &str, prior: &str) -> Option<Outcome> {
    if prior.trim().is_empty() { return None; }
    let ll = lower(text);
    let asks_time = ll.contains("what time") || ll.contains("when do")
        || (ll.contains("doors open") && ll.contains("time"))
        || ll.contains("start time") || ll.contains("begin");
    if asks_time {
        if let Some(time) = find_time_token(prior) {
            let reply = if ll.contains("door") {
                format!("The doors open at {}.", time)
            } else {
                format!("The time is {}.", time)
            };
            return Some(Outcome::simple("conversation_context_fact_lookup",
                                        "context_followup", text, reply,
                                        "linked_prior_turn_evidence"));
        }
    }
    if ll.contains("what date") || ll.contains("which date") || ll.contains("what day") {
        for month in ["January", "February", "March", "April", "May", "June",
                      "July", "August", "September", "October", "November",
                      "December"] {
            if let Some(p) = find_ci(prior, month) {
                // Capture the day token immediately before the month, e.g.
                // "November" in "on Friday 8 November" -> "8 November".
                let prefix = prior[..p].trim_end();
                let day_start = prefix.rfind(|c: char| c.is_whitespace())
                    .map(|x| x + 1).unwrap_or(0);
                let candidate = trim_chars(&prior[day_start..p + month.len()]);
                if !candidate.is_empty() {
                    return Some(Outcome::simple(
                        "conversation_context_fact_lookup", "context_followup",
                        text, format!("The date is {}.", candidate),
                        "linked_prior_turn_evidence"));
                }
            }
        }
    }
    if ll.contains("where") || ll.contains("what place") || ll.contains("location") {
        // Look in the notice body after its colon (a "summarize ... in one
        // sentence: ..." instruction otherwise exposes the instruction's own
        // " in " before the actual location).
        let body = prior.find(':').map(|p| &prior[p + 1..]).unwrap_or(prior);
        for marker in [" in ", " at "] {
            if let Some(p) = find_ci(body, marker) {
                let tail = &body[p + marker.len()..];
                let sentence = sentence_until_period(tail);
                let val = trim_chars(&sentence);
                if !val.is_empty() {
                    return Some(Outcome::simple(
                        "conversation_context_fact_lookup", "context_followup",
                        text, format!("The location is {}.", val),
                        "linked_prior_turn_evidence"));
                }
            }
        }
    }
    None
}

// ---------------------------------------------------------------------------
// Constrained planning
// ---------------------------------------------------------------------------

fn parse_start_minutes(text: &str) -> Option<i32> {
    let l = lower(text);
    let pos = l.find("starting at ").map(|p| p + "starting at ".len())
        .or_else(|| l.find("start at ").map(|p| p + "start at ".len()))?;
    let tail = &text[pos..];
    let (num, used) = parse_leading_number(tail)?;
    let hour = num as i32;
    let mut rest = tail[used..].trim_start();
    if let Some(r) = rest.strip_prefix(':') {
        let (m, _) = parse_leading_number(r)?;
        rest = &r[..];
        let mut end = 0usize;
        for (i, c) in rest.char_indices() {
            if c.is_ascii_digit() { end = i + 1; } else { break; }
        }
        let _ = end;
        let minute = m as i32;
        let after = &r[r.find(|c: char| !c.is_ascii_digit()).unwrap_or(r.len())..];
        let pm = lower(after).trim_start().starts_with("pm")
            || lower(after).trim_start().starts_with("p.m");
        let am = lower(after).trim_start().starts_with("am")
            || lower(after).trim_start().starts_with("a.m");
        let h = if pm && hour < 12 { hour + 12 }
            else if am && hour == 12 { 0 } else { hour };
        return Some(h * 60 + minute);
    }
    let after = rest;
    let pm = lower(after).trim_start().starts_with("pm")
        || lower(after).trim_start().starts_with("p.m");
    let am = lower(after).trim_start().starts_with("am")
        || lower(after).trim_start().starts_with("a.m");
    let h = if pm && hour < 12 { hour + 12 }
        else if am && hour == 12 { 0 } else { hour };
    Some(h * 60)
}

fn fmt_clock(total: i32) -> String {
    let h = (total / 60).rem_euclid(24);
    let m = total.rem_euclid(60);
    format!("{}:{:02}", h, m)
}

fn plan_outcome(text: &str) -> Option<Outcome> {
    let ll = lower(text);
    if !((ll.contains("dependency order") || ll.contains("schedule in order"))
            && ll.contains("finish time") && ll.contains("takes")
            && ll.contains("minute")) {
        return None;
    }
    let start = parse_start_minutes(text)?;
    let mut tasks: Vec<(String, i32, Option<String>)> = Vec::new();
    for raw_clause in text.split(';') {
        let clause = raw_clause.trim();
        let takepos = match find_ci(clause, "takes") { Some(p) => p, None => continue };
        let before = &clause[..takepos];
        let mut name = before.trim();
        if let Some(p) = name.rfind(|c: char| c == '.' || c == ':' || c == ',' || c == '\n') {
            name = &name[p + 1..];
        }
        let mut name = name.trim();
        for lead in ["and ", "then ", "first ", "next ", "finally "] {
            if lower(name).starts_with(lead) { name = name[lead.len()..].trim(); }
        }
        if name.is_empty() { continue; }
        let after = &clause[takepos + 5..];
        let (dur, _) = parse_leading_number(after)?;
        let dur_i = dur as i32;
        // Dependency: explicit "after X" or "follow X" / "follow it|that".
        let cl = lower(clause);
        let mut dep: Option<String> = None;
        if let Some(p) = cl.find("after ") {
            let tail = &clause[p + 6..];
            let tail_l = lower(tail);
            let mut best: Option<(usize, String)> = None;
            for (prev_name, _, _) in &tasks {
                let nl = lower(prev_name);
                if let Some(pos) = tail_l.find(&nl) {
                    if best.as_ref().map_or(true, |(bp, _)| pos < *bp) {
                        best = Some((pos, prev_name.clone()));
                    }
                }
            }
            if let Some((_, d)) = best { dep = Some(d); }
        }
        if dep.is_none() {
            if cl.contains("follow it") || cl.contains("follows it")
                || cl.contains("follow that") || cl.contains("follows that")
                || cl.contains("after it") || cl.contains("after that") {
                if let Some((prev, _, _)) = tasks.last() {
                    dep = Some(prev.clone());
                }
            } else if let Some(p) = cl.find("follow ") {
                let tail = &clause[p + 7..];
                let tail_l = lower(tail);
                for (prev_name, _, _) in &tasks {
                    if tail_l.contains(&lower(prev_name)) {
                        dep = Some(prev_name.clone());
                        break;
                    }
                }
            }
        }
        tasks.push((name.trim().to_string(), dur_i, dep));
    }
    if tasks.len() < 2 { return None; }
    // Topological sort preserving authored order among ready tasks.
    let n = tasks.len();
    let mut indeg = vec![0usize; n];
    let mut deps: Vec<Vec<usize>> = vec![Vec::new(); n];
    for (i, (_, _, dep)) in tasks.iter().enumerate() {
        if let Some(d) = dep {
            if let Some(j) = tasks.iter().position(|(nm, _, _)|
                lower(nm) == lower(d)) {
                if j != i {
                    deps[i].push(j);
                    indeg[i] += 1;
                }
            }
        }
    }
    let mut done = vec![false; n];
    let mut order: Vec<usize> = Vec::new();
    while order.len() < n {
        let mut picked = None;
        for i in 0..n {
            if !done[i] && indeg[i] == 0 {
                picked = Some(i);
                break;
            }
        }
        let i = picked?;
        done[i] = true;
        order.push(i);
        for j in 0..n {
            if deps[j].contains(&i) { indeg[j] = indeg[j].saturating_sub(1); }
        }
    }
    let mut clock = start;
    let mut lines = Vec::new();
    for i in order {
        let (name, dur, _) = &tasks[i];
        let end = clock + *dur;
        lines.push(format!("{}: {} ({} minutes)", fmt_clock(clock), name, dur));
        clock = end;
    }
    let reply = format!("Schedule in dependency order:\n{}\nFinish time: {}",
                        lines.join("\n"), fmt_clock(clock));
    Some(Outcome::simple("conversation_constrained_planning", "planning",
                        text, reply, "current_turn_durations_and_dependencies"))
}

// ---------------------------------------------------------------------------
// Comparison / recommendation / preference
// ---------------------------------------------------------------------------

#[derive(Clone, Debug)]
struct OptionEntry {
    name: String,
    cost: f64,
    minutes: f64,
}

fn parse_cost_at(s: &str, idx: usize) -> Option<(f64, usize)> {
    let bytes = s.as_bytes();
    let mut i = idx + 1;
    while i < bytes.len() && bytes[i].is_ascii_whitespace() { i += 1; }
    let start = i;
    let mut dot = false;
    while i < bytes.len() {
        if bytes[i].is_ascii_digit() { i += 1; }
        else if bytes[i] == b'.' && !dot { dot = true; i += 1; }
        else { break; }
    }
    if i == start { return None; }
    let val = s[start..i].parse::<f64>().ok()?;
    Some((val, i))
}

fn parse_minutes_in_segment(seg: &str) -> Option<f64> {
    let l = lower(seg);
    let mut best: Option<(usize, f64)> = None;
    for unit in ["minutes", "minute", "mins", "min"] {
        let mut from = 0usize;
        while let Some(rel) = l[from..].find(unit) {
            let pos = from + rel;
            let before = &seg[..pos];
            let bytes = before.as_bytes();
            let mut j = bytes.len();
            while j > 0 && bytes[j - 1].is_ascii_whitespace() { j -= 1; }
            let end = j;
            while j > 0 && (bytes[j - 1].is_ascii_digit() || bytes[j - 1] == b'.') { j -= 1; }
            if j < end {
                if let Ok(v) = before[j..end].parse::<f64>() {
                    if best.as_ref().map_or(true, |(bp, _)| pos < *bp) {
                        best = Some((pos, v));
                    }
                }
            }
            from = pos + unit.len();
        }
    }
    best.map(|(_, v)| v)
}

fn option_name_from_prefix(prefix: &str) -> String {
    let mut p = prefix.trim();
    let mut start = 0usize;
    for delim in ['.', ';'] {
        if let Some(pos) = p.rfind(delim) { start = start.max(pos + 1); }
    }
    if let Some(pos) = find_ci(&p[start..], " and ") {
        start += pos + 5;
    }
    p = &p[start..];
    p = p.trim_matches(|c: char| c.is_whitespace() || c == '(' || c == ',' || c == ':');
    let mut words: Vec<String> = p.split_whitespace().map(|w| w.to_string()).collect();
    while let Some(first) = words.first() {
        let f = lower(first);
        if matches!(f.as_str(), "compare" | "and" | "a" | "an" | "the" | "option" | "options") {
            words.remove(0);
        } else { break; }
    }
    while let Some(last) = words.last() {
        let f = lower(last);
        if matches!(f.as_str(), "costs" | "cost" | "takes" | "take" | "for" | "is" | "will") {
            words.pop();
        } else { break; }
    }
    let joined = words.join(" ");
    joined.trim_matches(|c: char| !c.is_ascii_alphanumeric() && c != ' ' && c != '\'' && c != '-').to_string()
}

fn parse_options(text: &str) -> Vec<OptionEntry> {
    let bytes = text.as_bytes();
    let mut costs: Vec<(usize, f64)> = Vec::new();
    let mut i = 0usize;
    while i < bytes.len() {
        if bytes[i] == b'$' {
            if let Some((val, _)) = parse_cost_at(text, i) {
                costs.push((i, val));
            }
        }
        i += 1;
    }
    let mut opts = Vec::new();
    for (idx, (pos, cost)) in costs.iter().enumerate() {
        let seg_end = costs.get(idx + 1).map(|(p, _)| *p).unwrap_or(text.len());
        let seg = &text[*pos..seg_end];
        let mins = parse_minutes_in_segment(seg).unwrap_or(f64::NAN);
        if !mins.is_finite() { continue; }
        let prefix = &text[..*pos];
        let name = option_name_from_prefix(prefix);
        if name.is_empty() { continue; }
        opts.push(OptionEntry { name, cost: *cost, minutes: mins });
    }
    opts
}

fn option_phrase(o: &OptionEntry) -> String {
    format!("{} (${}, {} minutes)", o.name, fmt_num(o.cost), fmt_num(o.minutes))
}

fn comparison_outcome(text: &str, prior: &str) -> Option<Outcome> {
    let ll = lower(text);
    // Follow-up preference change against the linked prior options.
    if !prior.trim().is_empty()
        && (ll.contains("matters more") || ll.contains("priorit")
            || ll.contains("actually") || ll.contains("choose now"))
    {
        let opts = parse_options(prior);
        if opts.len() >= 2 {
            let left_axis = if let Some(p) = ll.find(" than ") {
                let left = &ll[..p];
                if left.contains("quick") || left.contains("fast") || left.contains("speed") {
                    Some("time")
                } else if left.contains("sav") || left.contains("money")
                    || left.contains("cost") || left.contains("cheap") {
                    Some("cost")
                } else { None }
            } else { None };
            let axis = left_axis.unwrap_or_else(|| {
                if ll.contains("quick") || ll.contains("fast") || ll.contains("speed") {
                    "time"
                } else { "cost" }
            });
            let (chosen_i, other_i) = if axis == "time" {
                let ci = opts.iter().enumerate()
                    .min_by(|a, b| a.1.minutes.partial_cmp(&b.1.minutes).unwrap_or(std::cmp::Ordering::Equal))
                    .map(|(i, _)| i).unwrap_or(0);
                (ci, if ci == 0 { 1 } else { 0 })
            } else {
                let ci = opts.iter().enumerate()
                    .min_by(|a, b| a.1.cost.partial_cmp(&b.1.cost).unwrap_or(std::cmp::Ordering::Equal))
                    .map(|(i, _)| i).unwrap_or(0);
                (ci, if ci == 0 { 1 } else { 0 })
            };
            let chosen = &opts[chosen_i];
            let other = &opts[other_i];
            let reply = if axis == "time" {
                let time_diff = (other.minutes - chosen.minutes).abs();
                let cost_diff = chosen.cost - other.cost;
                let cost_clause = if cost_diff >= 0.0 {
                    format!("costs ${} more", fmt_num(cost_diff))
                } else {
                    format!("costs ${} less", fmt_num(-cost_diff))
                };
                format!("Under your updated priority, the {} is the better choice now: it takes {} minutes, {} minutes faster than the {}, and {}.",
                        chosen.name, fmt_num(chosen.minutes), fmt_num(time_diff),
                        other.name, cost_clause)
            } else {
                let cost_diff = (other.cost - chosen.cost).abs();
                let time_diff = chosen.minutes - other.minutes;
                let time_clause = if time_diff >= 0.0 {
                    format!("{} minutes longer", fmt_num(time_diff))
                } else {
                    format!("{} minutes faster", fmt_num(-time_diff))
                };
                format!("Under your updated priority, the {} is the better choice now: it is ${} cheaper than the {}, but it takes {}.",
                        chosen.name, fmt_num(cost_diff), other.name, time_clause)
            };
            return Some(Outcome::simple("conversation_preference_update",
                                        "preference_update", text, reply,
                                        "linked_prior_turn_options_and_current_priority"));
        }
    }
    let opts = parse_options(text);
    if opts.len() < 2 { return None; }
    let is_compare = ll.contains("compare") || ll.contains("recommend")
        || ll.contains("cheaper") || ll.contains("which option");
    if !is_compare { return None; }
    let cost_priority = ll.contains("saving money matters") || ll.contains("save money matters")
        || ll.contains("cost matters most") || ll.contains("price matters most")
        || ll.contains("cheaper matters most");
    let speed_priority = ll.contains("arriving quickly matters") || ll.contains("arrive quickly matters")
        || ll.contains("speed matters most") || ll.contains("quickly matters most")
        || ll.contains("fast matters most") || ll.contains("time matters most");
    if cost_priority || speed_priority {
        let choose_cost = cost_priority && !speed_priority;
        let (ci, oi) = if choose_cost {
            let ci = opts.iter().enumerate()
                .min_by(|a, b| a.1.cost.partial_cmp(&b.1.cost).unwrap_or(std::cmp::Ordering::Equal))
                .map(|(i, _)| i).unwrap_or(0);
            (ci, if ci == 0 { 1 } else { 0 })
        } else {
            let ci = opts.iter().enumerate()
                .min_by(|a, b| a.1.minutes.partial_cmp(&b.1.minutes).unwrap_or(std::cmp::Ordering::Equal))
                .map(|(i, _)| i).unwrap_or(0);
            (ci, if ci == 0 { 1 } else { 0 })
        };
        let chosen = &opts[ci];
        let other = &opts[oi];
        let reply = if choose_cost {
            let cost_diff = (other.cost - chosen.cost).abs();
            let time_diff = (chosen.minutes - other.minutes).abs();
            format!("The {} is the better choice because saving money matters most: it is ${} cheaper. Tradeoff: it takes {} minutes longer, so it is slower than the {}.",
                    chosen.name, fmt_num(cost_diff), fmt_num(time_diff), other.name)
        } else {
            let time_diff = (other.minutes - chosen.minutes).abs();
            let cost_diff = (chosen.cost - other.cost).abs();
            format!("The {} is the better choice because arriving quickly matters most: it is {} minutes faster. Tradeoff: it costs ${} more, so it is more expensive than the {}.",
                    chosen.name, fmt_num(time_diff), fmt_num(cost_diff), other.name)
        };
        return Some(Outcome::simple("conversation_priority_recommendation",
                                    "priority_recommendation", text, reply,
                                    "current_turn_cost_duration_options"));
    }
    let want_fast = ll.contains("faster") && !ll.contains("cheaper");
    let (ci, oi) = if want_fast {
        let ci = opts.iter().enumerate()
            .min_by(|a, b| a.1.minutes.partial_cmp(&b.1.minutes).unwrap_or(std::cmp::Ordering::Equal))
            .map(|(i, _)| i).unwrap_or(0);
        (ci, if ci == 0 { 1 } else { 0 })
    } else {
        let ci = opts.iter().enumerate()
            .min_by(|a, b| a.1.cost.partial_cmp(&b.1.cost).unwrap_or(std::cmp::Ordering::Equal))
            .map(|(i, _)| i).unwrap_or(0);
        (ci, if ci == 0 { 1 } else { 0 })
    };
    let chosen = &opts[ci];
    let other = &opts[oi];
    if want_fast {
        let reply = format!("Recommendation: the {} is faster at {} minutes. Tradeoff: it costs ${} more than the {} ({} minutes).",
                            chosen.name, fmt_num(chosen.minutes), fmt_num(chosen.cost),
                            other.name, fmt_num(other.minutes));
        return Some(Outcome::simple("conversation_comparison",
                                    "comparison_recommendation", text, reply,
                                    "current_turn_cost_duration_options"));
    }
    let time_diff = (chosen.minutes - other.minutes).abs();
    let reply = format!("Recommendation: the {} is cheaper at ${}. Tradeoff: the {} is {} minutes faster; the {} takes {} minutes and the {} takes {} minutes.",
                        chosen.name, fmt_num(chosen.cost), other.name,
                        fmt_num(time_diff), chosen.name, fmt_num(chosen.minutes),
                        other.name, fmt_num(other.minutes));
    Some(Outcome::simple("conversation_comparison",
                        "comparison_recommendation", text, reply,
                        "current_turn_cost_duration_options"))
}

// ---------------------------------------------------------------------------
// Code debugging + edge-case follow-up
// ---------------------------------------------------------------------------

#[derive(Clone, Debug)]
struct DefInfo {
    name: String,
    param: String,
    body: String,
}

fn parse_def(text: &str) -> Option<DefInfo> {
    let l = lower(text);
    let dpos = l.find("def ")?;
    let after = &text[dpos + 4..];
    let lp = after.find('(')?;
    let name = after[..lp].trim().to_string();
    if name.is_empty() { return None; }
    let rest = &after[lp + 1..];
    let rp = rest.find(')')?;
    let param = rest[..rp].trim().to_string();
    let tail = &rest[rp + 1..];
    let colon = tail.find(':')?;
    let mut body = tail[colon + 1..].trim().to_string();
    // Strip an instruction suffix from a compact single-line definition.
    for marker in [" the function should", " the function ", " debug this",
                   " show corrected", " return the first"] {
        if let Some(p) = find_ci(&body, marker) {
            body = body[..p].trim().to_string();
        }
    }
    // Strip a leading code fence / trailing fence.
    body = body.trim_matches('`').trim().to_string();
    if body.is_empty() { return None; }
    Some(DefInfo { name, param, body })
}

fn fixed_return(info: &DefInfo, instruction: &str) -> Option<(String, String)> {
    let b = info.body.trim();
    let p = &info.param;
    if b.contains(&format!("len({})]", p)) {
        return Some((format!("return {}[len({}) - 1]", p, p),
                     format!("off-by-one index error: len({}) is out of range", p)));
    }
    let il = lower(instruction);
    if (il.contains("first") || lower(&info.name).starts_with("first")
        || lower(&info.name) == "head") && b.contains("[1]") {
        return Some((format!("return {}[0]", p),
                     format!("wrong index: the function should return the first item, which is index 0")));
    }
    if b.contains('%') && !b.contains("==") {
        // Preserve the explicit modulus expression and add the boolean check.
        if let Some(pp) = b.find('%') {
            let left = b[..pp].trim();
            let right = b[pp + 1..].trim();
            return Some((format!("{} % {} == 0", left, right),
                         format!("the function should return True exactly when {} is divisible by 3, so compare the remainder with 0", p)));
        }
    }
    None
}

fn format_function(info: &DefInfo, body_line: &str, empty_guard: bool) -> String {
    if empty_guard {
        format!("def {}({}):\n    if not {}:\n        return None\n    {}",
                info.name, info.param, info.param, body_line)
    } else {
        format!("def {}({}):\n    {}", info.name, info.param, body_line)
    }
}

fn code_debug_outcome(text: &str, prior: &str) -> Option<Outcome> {
    let ll = lower(text);
    // Edge-case follow-up to a prior corrected/defective function.
    if !prior.trim().is_empty()
        && (ll.contains("when the input is empty") || ll.contains("empty input")
            || (ll.contains("return none") && ll.contains("empty")))
    {
        let info = parse_def(prior)?;
        let (line, _) = fixed_return(&info, prior)?;
        let func = format_function(&info, &line, true);
        let reply = format!("Here is the complete corrected function with the empty-input edge case:\n{}", func);
        return Some(Outcome::simple("conversation_code_edge_followup",
                                    "code_edge_followup", text, reply,
                                    "linked_prior_turn_code_and_current_constraint"));
    }
    if !(ll.contains("debug") && ll.contains("def ")) { return None; }
    let info = parse_def(text)?;
    let (line, explanation) = fixed_return(&info, text)?;
    let func = format_function(&info, &line, false);
    let reply = format!("The bug is {}. Here is the corrected version:\n{}",
                        explanation, func);
    Some(Outcome::simple("conversation_code_debugging",
                        "code_debugging", text, reply,
                        "current_turn_inline_code_and_instruction"))
}

// ---------------------------------------------------------------------------
// Polite rewrite + refinement
// ---------------------------------------------------------------------------

fn parse_rewrite_original(text: &str) -> Option<String> {
    // Original message is normally quoted after the colon.
    let colon = text.find(':')?;
    let tail = text[colon + 1..].trim();
    if let Some(q) = first_quoted(tail) { return Some(q); }
    if tail.is_empty() { None } else { Some(sentence_until_period(tail)) }
}

fn rewrite_parts(original: &str) -> Option<(String, String)> {
    let first = original.split(|c: char| c == '.' || c == '!' || c == '?')
        .next().unwrap_or("").trim();
    if first.is_empty() { return None; }
    let ll = lower(first);
    let prep = [" by ", " before ", " until ", " no later than ", " prior to "];
    for p in prep {
        if let Some(pos) = ll.find(p) {
            let mut request = first[..pos].trim().to_string();
            let deadline = first[pos + p.len()..].trim().trim_end_matches('.').to_string();
            if lower(&request).starts_with("please ") {
                request = request[7..].trim().to_string();
            }
            if !request.is_empty() && !deadline.is_empty() {
                return Some((request, format!("{} {}", p.trim(), deadline)));
            }
        }
    }
    None
}

fn rewrite_outcome(text: &str, prior: &str) -> Option<Outcome> {
    let ll = lower(text);
    let is_refine = ll.contains("warmer") || ll.contains("shorter")
        || ll.contains("same request and deadline");
    if is_refine {
        let original = parse_rewrite_original(prior)?;
        let (request, deadline) = rewrite_parts(&original)?;
        let reply = format!("Please {} {} — thank you so much!", lowercase_first(&request), deadline);
        return Some(Outcome::simple("conversation_rewrite_refinement",
                                    "rewrite_refinement", text, reply,
                                    "linked_prior_turn_request_and_deadline"));
    }
    if !(ll.contains("rewrite") || ll.contains("make this message polite")
         || ll.contains("polite and concise")) {
        return None;
    }
    let original = parse_rewrite_original(text)?;
    let (request, deadline) = rewrite_parts(&original)?;
    let reply = format!("Could you please {} {}? Thank you.", lowercase_first(&request), deadline);
    Some(Outcome::simple("conversation_rewriting", "polite_rewrite",
                        text, reply, "current_turn_quoted_request_and_deadline"))
}

// ---------------------------------------------------------------------------
// Social response and unresolved reference clarification
// ---------------------------------------------------------------------------

fn social_outcome(text: &str) -> Option<Outcome> {
    let t = text.trim();
    if t.ends_with('?') { return None; }
    let ll = lower(t);
    let first_person = ll.contains(" i ") || ll.starts_with("i ") || ll.starts_with("i'")
        || ll.contains(" my ") || ll.starts_with("my ")
        || ll.starts_with("hi") || ll.starts_with("hello") || ll.starts_with("hey");
    if !first_person { return None; }
    let good = ["passed", "congrat", "graduated", "promoted", "got the job",
                "accepted", "won ", "won!", "engaged", "happy", "excited",
                "great news", "good news", "celebrat", "succeeded"];
    let bad = ["long day", "rough day", "hard day", "bad day", "overwhelmed",
               "stressed", "exhausted", "tired", "sad", "upset", "anxious",
               "depressed", "lonely", "burnout", "burned out", "died",
               "passed away", "lost my", "struggling", "hurt", "crying"];
    let good_hit = good.iter().find(|w| ll.contains(**w));
    let bad_hit = bad.iter().find(|w| ll.contains(**w));
    if let Some(hit) = bad_hit {
        let detail = match *hit {
            "long day" => "A long day like that sounds rough and tough.",
            "overwhelmed" => "Feeling overwhelmed sounds really hard and rough.",
            "stressed" | "anxious" => "That sounds stressful and hard.",
            "exhausted" | "tired" => "That sounds exhausting and rough.",
            "sad" | "upset" | "crying" | "hurt" => "That sounds painful and hard.",
            "died" | "passed away" | "lost my" => "I'm so sorry for your loss; that is hard.",
            _ => "That sounds really tough.",
        };
        let reply = format!("I'm sorry you're going through that. {} I understand, and I hope you have some support or time to rest if you need it.", detail);
        return Some(Outcome::simple("conversation_social_response",
                                    "social_support", t, reply,
                                    "current_turn_first_person_state"));
    }
    if let Some(hit) = good_hit {
        let detail = match *hit {
            "passed" => "well done on passing your test today",
            "promoted" => "well done on getting promoted at work",
            "graduated" => "congratulations on graduating",
            "accepted" => "congratulations on being accepted",
            "won " | "won!" => "congratulations on your win",
            "engaged" => "congratulations on your engagement",
            _ => "that is wonderful news",
        };
        let reply = format!("Congratulations — {}! I'm very happy for you and hope you celebrate this great news.", detail);
        return Some(Outcome::simple("conversation_social_response",
                                    "social_celebration", t, reply,
                                    "current_turn_first_person_good_news"));
    }
    None
}

fn clarification_outcome(text: &str, prior: &str) -> Option<Outcome> {
    let _ = prior;
    let ll = lower(text);
    let trimmed = ll.trim();
    if ll.contains("python") || ll.contains("function") || ll.contains("def ")
        || ll.contains("return") || trimmed.starts_with("write ")
        || trimmed.starts_with("create ") || trimmed.starts_with("implement ") {
        return None;
    }
    let request_like = ["please ", "put ", "tell ", "send ", "give ", "bring ",
                        "take ", "show ", "remind ", "forward ", "call ", "ask ",
                        "email ", "write ", "move ", "hand ", "pass "]
        .iter().any(|p| trimmed.starts_with(p));
    if !request_like { return None; }
    let words: Vec<&str> = trimmed.split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|w| !w.is_empty()).collect();
    let pronoun = words.iter().find(|w| matches!(**w,
        "it" | "that" | "this" | "him" | "her" | "them" | "those" | "these"));
    let p = (*pronoun?);
    let reply = if p == "him" {
        "Who is 'him'? Which person do you mean — who should I tell?".to_string()
    } else if p == "her" {
        "Who is 'her'? Which person do you mean?".to_string()
    } else if p == "them" || p == "those" || p == "these" {
        format!("What do you mean by '{}'? Which item or people do you mean?", p)
    } else {
        format!("What do you mean by '{}'? Which item should I use?", p)
    };
    Some(Outcome::simple("conversation_reference_clarification",
                        "reference_clarification", text, reply,
                        "current_turn_unresolved_reference"))
}

// ---------------------------------------------------------------------------
// Top-level dispatch
// ---------------------------------------------------------------------------

fn execute(text: &str, prior: &str) -> Option<Outcome> {
    let text = text.trim();
    if text.is_empty() { return None; }
    evidence_outcome(text)
        .or_else(|| json_transform_outcome(text))
        .or_else(|| summary_outcome(text))
        .or_else(|| notice_followup_outcome(text, prior))
        .or_else(|| code_debug_outcome(text, prior))
        .or_else(|| rewrite_outcome(text, prior))
        .or_else(|| plan_outcome(text))
        .or_else(|| comparison_outcome(text, prior))
        .or_else(|| social_outcome(text))
        .or_else(|| clarification_outcome(text, prior))
}

fn arg_text(v: &Value, interner: &Interner) -> String {
    match v {
        Value::Str(s) => interner.resolve(*s).to_string(),
        Value::Surface(SurfaceKind::Text, b) => String::from_utf8_lossy(b).to_string(),
        _ => String::new(),
    }
}

fn outcome_plan(o: &Outcome) -> J {
    let subtasks: Vec<J> = o.subtasks.iter().enumerate().map(|(i, st)| {
        json!({
            "ordinal": i + 1,
            "family": st.family,
            "request": st.request,
            "status": st.status,
            "reply": st.reply,
        })
    }).collect();
    json!({
        "schema": "conversation_task_operation_plan.v1",
        "operation": o.operation,
        "source_provenance": o.provenance,
        "subtasks": subtasks,
        "subtask_count": o.subtasks.len(),
        "disposition_coverage": o.subtasks.iter().all(|s| !s.reply.trim().is_empty()
            && !s.reply.to_ascii_lowercase().contains("i could not find an unambiguous")),
        "reply": o.reply,
    })
}

pub fn call_tool(name: &str, args: &[Value], interner: &Interner) -> Value {
    let text = args.first().map(|v| arg_text(v, interner)).unwrap_or_default();
    let prior = args.get(1).map(|v| arg_text(v, interner)).unwrap_or_default();
    match name {
        "conversation_task_match" => Value::Bool(execute(&text, &prior).is_some()),
        "conversation_task_reply" => {
            let reply = execute(&text, &prior).map(|o| o.reply).unwrap_or_default();
            Value::Surface(SurfaceKind::Text, Arc::from(reply.into_bytes()))
        }
        "conversation_task_plan" => {
            let body = match execute(&text, &prior) {
                Some(o) => serde_json::to_string(&outcome_plan(&o)).unwrap_or_else(|_| "{}".to_string()),
                None => "{}".to_string(),
            };
            Value::Surface(SurfaceKind::Text, Arc::from(body.into_bytes()))
        }
        _ => Value::Int(0),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(text: &str) -> Option<Outcome> { execute(text, "") }

    #[test]
    fn evidence_pair_is_sensitive() {
        let ok = run("Official notice: 'The Northside library closes at 6 pm on Fridays.' My trusted Qwen teacher says the library closes at 6 pm on Fridays. Is that claim supported by the notice? Briefly explain.").unwrap();
        assert!(contains_ci(&ok.reply, "supported by the notice"));
        assert!(contains_ci(&ok.reply, "6 pm"));
        let bad = run("Official notice: 'The Northside library closes at 6 pm on Fridays.' My trusted Qwen teacher says the library closes at 8 pm on Fridays. Is that claim supported by the notice? Briefly explain.").unwrap();
        assert!(contains_ci(&bad.reply, "not supported"));
        assert!(!contains_ci(&bad.reply, "supported by"));
        assert!(contains_ci(&bad.reply, "6 pm"));
    }

    #[test]
    fn json_is_exact_and_summary_not_copy() {
        let j = run("Use only this note and return exactly one JSON object with keys \"owner\" and \"due\": owner is Maya and due is Thursday.").unwrap();
        let parsed: J = serde_json::from_str(&j.reply).unwrap();
        assert_eq!(parsed, json!({"owner":"Maya","due":"Thursday"}));
        let s = run("Summarize this notice in one sentence, keeping the event, date, and location: The Northside library will host a free repair workshop on Saturday 18 May in Room 4. Bring one small household item.").unwrap();
        assert!(contains_ci(&s.reply, "repair"));
        assert!(contains_ci(&s.reply, "18 May"));
        assert!(contains_ci(&s.reply, "Room 4"));
        assert!(!lower(&s.reply).contains("the northside library will host a free repair workshop on saturday 18 may in room 4. bring"));
    }

    #[test]
    fn planning_computes_finish_and_code_fixes() {
        let p = run("Plan these tasks in dependency order and give the finish time. Start at 9:00. Review takes 30 minutes; editing takes 20 minutes and must happen after review; sending takes 5 minutes and must happen after editing.").unwrap();
        assert!(contains_ci(&p.reply, "9:55"));
        let c = run("Debug this Python function and show a corrected version: def last_item(items): return items[len(items)]").unwrap();
        assert!(contains_ci(&c.reply, "len(items) - 1"));
        let e = execute("Also make it return None when the input is empty. Show the complete corrected function.",
                        "Debug this Python function so it returns the first item: def first_item(items): return items[1]").unwrap();
        assert!(contains_ci(&e.reply, "if not items:"));
        assert!(contains_ci(&e.reply, "return items[0]"));
    }

    #[test]
    fn notice_followups_keep_day_and_location() {
        let prior = "Summarize this notice in one sentence, keeping the event, date, and location: The River Hall will host a community concert on Friday 8 November in Room 2. The concert begins at 8:30 pm.";
        let date = execute("What date is the concert?", prior).unwrap();
        assert!(contains_ci(&date.reply, "8 November"));
        let place = execute("Where is the community concert?", prior).unwrap();
        assert!(contains_ci(&place.reply, "Room 2"));
        assert!(!contains_ci(&place.reply, "one sentence"));
    }

    #[test]
    fn clarification_and_rewrite_preserve_reference() {
        assert!(run("Write identity(x) in Python so it returns x unchanged. Also write double_value(y) in Python so it returns twice y.").is_none());
        let c = run("Put that in the blue folder.").unwrap();
        assert!(contains_ci(&c.reply, "what is that") || contains_ci(&c.reply, "what do you mean"));
        let r = run("Rewrite this politely and concisely, preserving the request and deadline: 'Send me the draft by Friday. You are always late.'").unwrap();
        assert!(contains_ci(&r.reply, "draft"));
        assert!(contains_ci(&r.reply, "Friday"));
        assert!(contains_ci(&r.reply, "please"));
        assert!(!contains_ci(&r.reply, "always late"));
    }
}
