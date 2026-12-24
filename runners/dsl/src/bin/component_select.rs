use std::io::Read;
use substrate_rs::{component_residency, component_selection};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut data = Vec::new();
    std::io::stdin().take(8_388_609).read_to_end(&mut data)?;
    if data.len() > 8_388_608 {
        return Err("request too large".into());
    }
    let input: serde_json::Value = serde_json::from_slice(&data)?;
    let output = if let Some(problem) = input.get("problem") {
        component_residency::plan(problem)?
    } else {
        component_selection::select(&input)?
    };
    println!("{output}");
    Ok(())
}
