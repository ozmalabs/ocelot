//! One-shot stdin/stdout CLI for the offline component-index evidence protocol.

use std::io::{Read, Write};
use substrate_rs::component_index::evaluate_request;

fn main() {
    if let Err(error) = run() {
        eprintln!("component_index: {error}");
        std::process::exit(1);
    }
}

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let mut input = String::new();
    const LIMIT: u64 = 32 * 1024 * 1024;
    std::io::stdin()
        .take(LIMIT + 1)
        .read_to_string(&mut input)?;
    if input.len() as u64 > LIMIT {
        return Err("component input exceeds 32 MiB".into());
    }
    let request: serde_json::Value = serde_json::from_str(&input)?;
    let response = evaluate_request(&request)?;
    let output = serde_json::to_string(&response)?;
    let stdout = std::io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(output.as_bytes())?;
    lock.write_all(b"\n")?;
    lock.flush()?;
    Ok(())
}
