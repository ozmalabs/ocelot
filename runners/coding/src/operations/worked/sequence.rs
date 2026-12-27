//! The surrounding statement may vary, but an ordered literal prefix
//! and the demonstrated list position must agree. Always ask before
//! relaxing the complete-line requirement.
use super::Line;
use crate::{
    evidence::Evidence,
    operations::methods::reference,
    sha,
    source::{nodes, Edit, Result, Source},
};
use tree_sitter::Node;

fn quoted(text: &str) -> bool {
    text.len() > 2
        && text.starts_with(['\'', '"'])
        && text.as_bytes()[0] == text.as_bytes()[text.len() - 1]
        && !text[1..text.len() - 1].contains(['\'', '"', '\\', '\n', '\r'])
}

pub(super) struct Sequence {
    position: usize,
    sites: Vec<String>,
    proof: String,
    edits: Vec<Edit>,
}

impl Sequence {
    pub fn question(&self) -> String {
        format!("the complete lines differ, but {} lists share the prefix before item {}. Add 'in matching lists at {} matches' to select that position",
            self.sites.len(), self.position, self.sites.len())
    }

    pub fn apply(self, graph: &mut Evidence, number: &str, count: usize) -> Result<Vec<Edit>> {
        if self.sites.len() != count {
            return Err(format!(
                "found {} matching lists, check the prefix and scope",
                self.sites.len()
            ));
        }
        graph.operands(&self.proof, None)?;
        graph.observe(
            "CodeListPosition",
            &[
                ("line", number),
                ("position", &self.position.to_string()),
                ("sites", &self.sites.join(", ")),
                ("pending", &self.edits.len().to_string()),
            ],
        )?;
        Ok(self.edits)
    }
}

fn prefix<'s>(s: &Source<'s>, array: Node<'_>, pos: usize) -> Option<Vec<&'s str>> {
    let mut values = Vec::new();
    let mut previous = array.start_byte() + 1;
    for i in 0..=pos {
        let item = array.named_child(i)?;
        // Reject comments, holes, spreads and computed operands before
        // the slot, even if the number of named children happens to fit.
        if s.text.get(previous..item.start_byte())?.trim() != if i == 0 { "" } else { "," } {
            return None;
        }
        if i == pos {
            break;
        }
        let text = s.get(item);
        match item.kind() {
            "identifier" | "attribute" | "member_expression" | "field_expression" => {
                reference(text).ok()?;
            }
            "string" | "string_literal" if quoted(text) => {}
            _ => return None,
        }
        values.push(text);
        previous = item.end_byte();
    }
    values.iter().any(|t| quoted(t)).then_some(values)
}

pub(super) fn find(
    s: &Source<'_>,
    current: &Line<'_>,
    old: &Line<'_>,
    new: &Line<'_>,
    complete: bool,
) -> Option<Sequence> {
    if old.tokens.len() != new.tokens.len() {
        return None;
    }
    let mut changes = old
        .tokens
        .iter()
        .zip(&new.tokens)
        .filter(|(a, b)| a.text != b.text);
    let (left, right) = changes.next()?;
    if changes.next().is_some()
        || left.role != right.role
        || !matches!(left.role.kind, "string" | "string_literal")
        || !matches!(left.role.parent, "list" | "array" | "array_expression")
        || !quoted(left.text)
        || !quoted(right.text)
        || old.code[..left.column] != new.code[..right.column]
        || old.code[left.column + left.text.len()..] != new.code[right.column + right.text.len()..]
    {
        return None;
    }
    let token = if complete { right } else { left };
    let start = current.offset + token.column;
    let item = s
        .root()
        .named_descendant_for_byte_range(start, start + token.text.len())?;
    let list = item.parent()?;
    if list.kind() != left.role.parent || s.get(item) != token.text {
        return None;
    }
    let pos = (2..=8).find(|i| list.named_child(*i) == Some(item))?;
    let original = prefix(s, list, pos)?;
    let mut sites = Vec::new();
    let mut edits = Vec::new();
    let mut seen = false;
    let mut proof = format!("{original:?}\0{}", right.text);
    for candidate in nodes(s.root(), list.kind()) {
        let Some(target) = candidate.named_child(pos) else {
            continue;
        };
        if target.kind() != left.role.kind
            || ![left.text, right.text].contains(&s.get(target))
            || prefix(s, candidate, pos).as_ref() != Some(&original)
        {
            continue;
        }
        if s.get(target) == left.text {
            edits.push(Edit::replace(target, right.text));
        }
        seen |= target == item;
        sites.push((target.start_position().row + 1).to_string());
        proof.push_str(&format!(
            "\0{}:{}",
            candidate.start_position().row,
            target.start_position().row
        ));
        if sites.len() > 64 {
            return None;
        }
    }
    (seen && sites.len() >= 2 && (complete || edits.len() >= 2)).then(|| Sequence {
        position: pos + 1,
        sites,
        edits,
        proof: sha(&proof),
    })
}
