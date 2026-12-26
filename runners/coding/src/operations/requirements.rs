//! Narrow a single pinned or unpinned distribution by interpreter platform.
//! Leave the existing version, extras, spelling and adjacent comments intact.
use crate::{evidence::Evidence, source::*};
use tree_sitter::Node;

fn normalized(package: &str) -> Result<String> {
    if !package.starts_with(|c: char| c.is_ascii_alphanumeric())
        || !package.ends_with(|c: char| c.is_ascii_alphanumeric())
    {
        return Err("expected a distribution name".into());
    }
    let mut name = String::new();
    for c in package.chars() {
        if c.is_ascii_alphanumeric() {
            name.push(c.to_ascii_lowercase());
        } else if matches!(c, '_' | '-' | '.') {
            if !name.ends_with('-') {
                name.push('-');
            }
        } else {
            return Err("unexpected character in distribution name".into());
        }
    }
    Ok(name)
}

pub(super) fn find<'a>(s: &'a Source<'_>, package: &str) -> Result<impl Iterator<Item = Node<'a>>> {
    let target = normalized(package)?;
    Ok(nodes(s.root(), "requirement").filter(move |node| {
        node.named_child(0).is_some_and(|name| {
            name.kind() == "package" && normalized(s.get(name)).is_ok_and(|p| p == target)
        })
    }))
}

pub(super) fn limit(s: &Source<'_>, g: &mut Evidence, name: &str, os: &str) -> Result<Vec<Edit>> {
    let platform = match os.to_ascii_lowercase().as_str() {
        "linux" => "linux",
        "windows" | "win32" => "win32",
        "macos" | "darwin" => "darwin",
        _ => return Err("expected Linux, Windows or macOS".into()),
    };
    let site = g.one("distribution requirement", find(s, name)?)?;
    if s.get(site).contains('\n') {
        return Err("expected a single-line requirement".into());
    }
    let marker = format!("; sys_platform == \"{platform}\"");
    for child in children(site) {
        match child.kind() {
            "package" | "extras" | "version_spec" => {}
            "marker_spec" if s.get(child).trim() == marker => return Ok(vec![]),
            "marker_spec" => return Err("existing platform or version marker needs review".into()),
            _ => return Err("expected a simple package requirement".into()),
        }
    }
    Ok(vec![Edit::insert(site.end_byte(), marker)])
}
