//! Strict bounded canonical admission for the intent-pilot JSONL protocol.
//!
//! The accepted language is a canonical subset of the command stream shared by
//! `node_pilot/worker.js` (with `reducer.js`) and `node_pilot/rust_worker.rs`:
//! compact ASCII JSON, one object per LF-terminated line, fixed field order,
//! no duplicate fields, valid state transitions, and a final shutdown line.
//! Anything outside the bounds or outside the canonical encoding is rejected.

use std::collections::BTreeMap;

pub const MAX_INPUT_BYTES: usize = 1024 * 1024;
pub const MAX_LINE_BYTES: usize = 512;
pub const MAX_LINES: usize = 4096;
pub const MAX_KEY_BYTES: usize = 32;
pub const SAFE_MIN: i64 = -9_007_199_254_740_991;
pub const SAFE_MAX: i64 = 9_007_199_254_740_991;

enum Value<'a> {
    Str(&'a str),
    Int(i64),
}

struct Field<'a> {
    name: &'a str,
    value: Value<'a>,
}

struct Parser<'a> {
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> Parser<'a> {
    fn peek(&self) -> Option<u8> {
        self.bytes.get(self.pos).copied()
    }

    fn string(&mut self) -> Result<&'a str, String> {
        if self.peek() != Some(b'"') {
            return Err("expected string".into());
        }
        self.pos += 1;
        let start = self.pos;
        loop {
            let byte = *self.bytes.get(self.pos).ok_or("unterminated string")?;
            match byte {
                b'"' => {
                    let text = std::str::from_utf8(&self.bytes[start..self.pos])
                        .map_err(|_| "invalid string")?;
                    self.pos += 1;
                    return Ok(text);
                }
                b'\\' => return Err("noncanonical string escape".into()),
                0x20..=0x7e => self.pos += 1,
                _ => return Err("noncanonical string byte".into()),
            }
        }
    }

    fn integer(&mut self) -> Result<i64, String> {
        let start = self.pos;
        let negative = if self.peek() == Some(b'-') {
            self.pos += 1;
            true
        } else {
            false
        };
        match self.peek() {
            Some(b'0') => {
                self.pos += 1;
                if negative {
                    return Err("noncanonical negative zero".into());
                }
                if matches!(self.peek(), Some(b'0'..=b'9')) {
                    return Err("noncanonical leading zero".into());
                }
            }
            Some(b'1'..=b'9') => {
                while matches!(self.peek(), Some(b'0'..=b'9')) {
                    self.pos += 1;
                }
            }
            _ => return Err("invalid integer".into()),
        }
        let text =
            std::str::from_utf8(&self.bytes[start..self.pos]).map_err(|_| "invalid integer")?;
        let value: i64 = text.parse().map_err(|_| "integer out of range")?;
        if !(SAFE_MIN..=SAFE_MAX).contains(&value) {
            return Err("integer outside safe range".into());
        }
        Ok(value)
    }

    fn object(&mut self) -> Result<Vec<Field<'a>>, String> {
        if self.peek() != Some(b'{') {
            return Err("expected object".into());
        }
        self.pos += 1;
        let mut fields: Vec<Field<'a>> = Vec::new();
        if self.peek() == Some(b'}') {
            self.pos += 1;
        } else {
            loop {
                let name = self.string()?;
                if fields.iter().any(|field| field.name == name) {
                    return Err("duplicate field".into());
                }
                if self.peek() != Some(b':') {
                    return Err("expected colon".into());
                }
                self.pos += 1;
                let value = match self.peek() {
                    Some(b'"') => Value::Str(self.string()?),
                    Some(b'-') | Some(b'0'..=b'9') => Value::Int(self.integer()?),
                    _ => return Err("unsupported or noncanonical value".into()),
                };
                fields.push(Field { name, value });
                match self.peek() {
                    Some(b',') => self.pos += 1,
                    Some(b'}') => {
                        self.pos += 1;
                        break;
                    }
                    _ => return Err("expected comma or closing brace".into()),
                }
            }
        }
        if self.pos != self.bytes.len() {
            return Err("trailing bytes after object".into());
        }
        Ok(fields)
    }
}

fn expect_fields(fields: &[Field<'_>], names: &[&str]) -> Result<(), String> {
    if fields.len() != names.len() {
        return Err("wrong field count".into());
    }
    for (field, expected) in fields.iter().zip(names) {
        if field.name != *expected {
            return Err("noncanonical field order or unknown field".into());
        }
    }
    Ok(())
}

fn string_field<'a>(field: &Field<'a>, what: &str) -> Result<&'a str, String> {
    match field.value {
        Value::Str(value) => Ok(value),
        Value::Int(_) => Err(format!("{what} must be a string")),
    }
}

fn int_field(field: &Field<'_>, what: &str) -> Result<i64, String> {
    match field.value {
        Value::Int(value) => Ok(value),
        Value::Str(_) => Err(format!("{what} must be an integer")),
    }
}

fn valid_key(key: &str) -> bool {
    !key.is_empty()
        && key.len() <= MAX_KEY_BYTES
        && key
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'.' || b == b'-')
}

struct State {
    seq: i64,
    rows: BTreeMap<String, i64>,
}

impl State {
    fn new() -> Self {
        State {
            seq: 0,
            rows: BTreeMap::new(),
        }
    }

    fn line(&mut self, line: &str) -> Result<(), String> {
        let mut parser = Parser {
            bytes: line.as_bytes(),
            pos: 0,
        };
        let fields = parser.object()?;
        let first = fields.first().ok_or("missing op")?;
        if first.name != "op" {
            return Err("missing op".into());
        }
        let op = string_field(first, "op")?;
        match op {
            "ready" | "snapshot" => {
                expect_fields(&fields, &["op"])?;
            }
            "shutdown" => {
                expect_fields(&fields, &["op"])?;
            }
            "get" => {
                expect_fields(&fields, &["op", "key"])?;
                let key = string_field(&fields[1], "key")?;
                if !valid_key(key) {
                    return Err("invalid key".into());
                }
            }
            "del" | "add" | "set" => {
                let names: &[&str] = if op == "del" {
                    &["op", "key", "seq"]
                } else {
                    &["op", "key", "seq", "value"]
                };
                expect_fields(&fields, names)?;
                let key = string_field(&fields[1], "key")?;
                if !valid_key(key) {
                    return Err("invalid key".into());
                }
                let seq = int_field(&fields[2], "seq")?;
                let value = if op == "del" {
                    None
                } else {
                    Some(int_field(&fields[3], "value")?)
                };
                if seq != self.seq + 1 {
                    return Err("seq mismatch".into());
                }
                match op {
                    "add" => {
                        if self.rows.contains_key(key) {
                            return Err("duplicate add key".into());
                        }
                        // Bound repeated snapshot expansion within the host's response budget.
                        if self.rows.len() >= 32 {
                            return Err("active key budget".into());
                        }
                        self.rows.insert(key.to_owned(), 1);
                        self.seq = seq;
                    }
                    "set" => {
                        let version = self.rows.get_mut(key).ok_or("missing key")?;
                        *version += 1;
                        self.seq = seq;
                    }
                    _ => {
                        if self.rows.remove(key).is_none() {
                            return Err("missing key".into());
                        }
                        self.seq = seq;
                    }
                }
                let _ = value;
            }
            _ => return Err("unknown op".into()),
        }
        Ok(())
    }
}

/// Validate a complete canonical JSONL command stream ending in shutdown.
pub fn validate(bytes: &[u8]) -> Result<(), String> {
    if bytes.len() > MAX_INPUT_BYTES {
        return Err("input exceeds byte budget".into());
    }
    if bytes.is_empty() {
        return Err("empty input".into());
    }
    let mut state = State::new();
    let mut rest = bytes;
    let mut lines = 0usize;
    let mut stopped = false;
    while !rest.is_empty() {
        if stopped {
            return Err("input after shutdown".into());
        }
        let newline = rest
            .iter()
            .position(|&b| b == b'\n')
            .ok_or("line missing LF terminator")?;
        let line = &rest[..newline];
        rest = &rest[newline + 1..];
        lines += 1;
        if lines > MAX_LINES {
            return Err("input exceeds line budget".into());
        }
        if line.is_empty() {
            return Err("empty line".into());
        }
        if line.len() > MAX_LINE_BYTES {
            return Err("line exceeds byte budget".into());
        }
        let text = std::str::from_utf8(line).map_err(|_| "line is not UTF-8")?;
        if text.bytes().any(|b| !b.is_ascii() || b == b'\r') {
            return Err("noncanonical line bytes".into());
        }
        state.line(text)?;
        if text == "{\"op\":\"shutdown\"}" {
            stopped = true;
        }
    }
    if lines == 0 {
        return Err("empty input".into());
    }
    if !stopped {
        return Err("missing shutdown".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    const EXAMPLE: &[u8] = b"{\"op\":\"ready\"}\n{\"op\":\"snapshot\"}\n{\"op\":\"add\",\"key\":\"k.01-a\",\"seq\":1,\"value\":-9007199254740991}\n{\"op\":\"set\",\"key\":\"k.01-a\",\"seq\":2,\"value\":9007199254740991}\n{\"op\":\"get\",\"key\":\"k.01-a\"}\n{\"op\":\"del\",\"key\":\"k.01-a\",\"seq\":3}\n{\"op\":\"get\",\"key\":\"k.01-a\"}\n{\"op\":\"shutdown\"}\n";

    #[test]
    fn accepts_canonical_successful_stream() {
        assert!(validate(EXAMPLE).is_ok());
        assert!(validate(b"{\"op\":\"shutdown\"}\n").is_ok());
    }

    #[test]
    fn rejects_contract_violations() {
        for bad in [
            b"".as_slice(),
            b"{\"op\":\"ready\"}\n",
            b"{\"op\":\"shutdown\"}\n{\"op\":\"ready\"}\n",
            b"{\"op\":\"shutdown\"}\n{\"op\":\"shutdown\"}\n",
            b"{\"op\":\"shutdown\"}",
            b"{\"op\":\"shutdown\"}\r\n",
            b"{\"op\":\"shutdown\",\"op\":\"shutdown\"}\n",
            b"{\"op\":\"shutdown\",\"extra\":1}\n",
            b"{\"op\":\"merge\"}\n{\"op\":\"shutdown\"}\n",
            b" { \"op\":\"shutdown\"}\n",
            b"{\"op\":\"get\",\"key\":\"\\u006b\"}\n{\"op\":\"shutdown\"}\n",
            b"{\"op\":\"get\",\"key\":\"bad key\"}\n{\"op\":\"shutdown\"}\n",
            b"{\"op\":\"add\",\"key\":\"k\",\"seq\":0,\"value\":1}\n{\"op\":\"shutdown\"}\n",
            b"{\"op\":\"add\",\"key\":\"k\",\"seq\":1,\"value\":1}\n{\"op\":\"add\",\"key\":\"k\",\"seq\":2,\"value\":2}\n{\"op\":\"shutdown\"}\n",
            b"{\"op\":\"add\",\"key\":\"k\",\"seq\":1,\"value\":9007199254740992}\n{\"op\":\"shutdown\"}\n",
        ] {
            assert!(validate(bad).is_err(), "accepted {:?}", String::from_utf8_lossy(bad));
        }
    }
}
