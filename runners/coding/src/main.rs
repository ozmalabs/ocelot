use std::io::{self, Read};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    let limit = if args == ["--discover"] { 256 } else { 16 } * 1024 * 1024;
    let mut input = Vec::new();
    io::stdin().take(limit + 1).read_to_end(&mut input)?;
    if input.len() as u64 > limit {
        return Err(format!("request exceeds {} MiB", limit >> 20).into());
    }
    match args.as_slice() {
        [mode] if mode == "--discover" => {
            let request = serde_json::from_slice(&input)?;
            drop(input);
            let result = ocelot_code::discovery::discover(request)?;
            serde_json::to_writer(io::stdout().lock(), &result)?;
        }
        [] => {
            let request = serde_json::from_slice(&input)?;
            serde_json::to_writer(io::stdout().lock(), &ocelot_code::propose(&request))?;
        }
        [mode] if mode == "--compare" => {
            let trial = serde_json::from_slice(&input)?;
            let result = ocelot_code::assessment::compare(trial)?;
            serde_json::to_writer(io::stdout().lock(), &result)?;
        }
        _ => return Err("expected no arguments, --discover or --compare".into()),
    }
    Ok(())
}
