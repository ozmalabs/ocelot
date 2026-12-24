//! Bounded component-trace transfer over moved positions (stdin JSON -> stdout JSON).
use std::io::Read;
use substrate_rs::component_transfer;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    const LIMIT: u64 = 2 * 1024 * 1024;
    let mut bytes = Vec::new();
    std::io::stdin().take(LIMIT + 1).read_to_end(&mut bytes)?;
    if bytes.len() as u64 > LIMIT {
        return Err("request budget exceeded".into());
    }
    let request: serde_json::Value = serde_json::from_slice(&bytes)?;
    let response = component_transfer::decide(&request)?;
    println!("{}", response);
    Ok(())
}
