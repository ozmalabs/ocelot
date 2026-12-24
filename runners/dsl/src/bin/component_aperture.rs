//! Offline, read-only projection of an Ozagia component snapshot.
use std::io::Read;
use substrate_rs::{component_aperture, component_flow, component_links, component_ownership};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    const LIMIT: u64 = 8 * 1024 * 1024;
    let mut bytes = Vec::new();
    std::io::stdin().take(LIMIT + 1).read_to_end(&mut bytes)?;
    if bytes.len() as u64 > LIMIT {
        return Err("graph budget exceeded".into());
    }
    let graph: serde_json::Value = serde_json::from_slice(&bytes)?;
    let reference = &graph["reference"];
    let candidate = &graph["candidate"];
    let commonjs = match graph.get("host") {
        None => false,
        Some(host) if host == "commonjs" => true,
        _ => return Err("unknown host".into()),
    };
    let left = component_aperture::project(reference, commonjs)?;
    let right = component_aperture::project(candidate, commonjs)?;
    let flow = component_flow::analyze(candidate)?;
    let ownership = component_ownership::analyze(candidate)?;
    let links = component_links::links(candidate)?;
    println!(
        "{}",
        serde_json::json!({"same_aperture":left==right,"flow":flow,"ownership":ownership,"links":links,
        "reference_view":left,"candidate_view":right})
    );
    Ok(())
}
