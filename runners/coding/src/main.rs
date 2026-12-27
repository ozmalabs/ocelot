use std::io::{self, BufRead, Read, Write};

fn exchange() -> Result<(), Box<dyn std::error::Error>> {
    fn line(input: &mut impl BufRead, limit: u64) -> Result<Vec<u8>, String> {
        let mut bytes = Vec::new();
        input
            .take(limit + 1)
            .read_until(b'\n', &mut bytes)
            .map_err(|e| e.to_string())?;
        if bytes.is_empty() || bytes.len() as u64 > limit {
            return Err("missing or oversized repair message".into());
        }
        Ok(bytes)
    }
    let mut input = io::stdin().lock();
    let mut output = io::stdout().lock();
    let request = serde_json::from_slice(&line(&mut input, 256 << 20)?)?;
    let result = ocelot_code::repair::repair(request, |probe| {
        serde_json::to_writer(&mut output, &probe).map_err(|e| e.to_string())?;
        output
            .write_all(b"\n")
            .and_then(|()| output.flush())
            .map_err(|e| e.to_string())?;
        serde_json::from_slice(&line(&mut input, 8 << 20)?).map_err(|e| e.to_string())
    })?;
    serde_json::to_writer(&mut output, &result)?;
    output.write_all(b"\n")?;
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    if args == ["--repair"] {
        return exchange();
    }
    let limit = if args == ["--discover"] { 256 } else { 16 } * 1024 * 1024;
    let mut input = Vec::new();
    io::stdin().take(limit + 1).read_to_end(&mut input)?;
    if input.len() as u64 > limit {
        return Err(format!("request exceeds {} MiB", limit >> 20).into());
    }
    match args.as_slice() {
        [mode] if mode == "--line-example" => {
            let request = serde_json::from_slice(&input)?;
            let result = ocelot_code::example::instruction(request)?;
            serde_json::to_writer(io::stdout().lock(), &result)?;
        }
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
        _ => {
            return Err(
                "expected no arguments, --discover, --line-example, --repair or --compare".into(),
            )
        }
    }
    Ok(())
}
