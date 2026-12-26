use std::io::{self, Read};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut input = Vec::new();
    io::stdin()
        .take(16 * 1024 * 1024 + 1)
        .read_to_end(&mut input)?;
    if input.len() > 16 * 1024 * 1024 {
        return Err("request exceeds 16 MiB".into());
    }
    let request = serde_json::from_slice(&input)?;
    serde_json::to_writer(io::stdout().lock(), &ocelot_code::propose(&request))?;
    Ok(())
}
