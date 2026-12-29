//! Recover the method interface and the independent validator's argument
//! binding. The projected value must come from the same keyed collection
//! used by the selector, before any reviewer-provided filtering.
use super::*;
use select::{Projection, Selection};

pub(super) struct Preview<'s> {
    pub signature: Signature<'s>,
    pub mapping: BTreeMap<&'s str, &'s str>,
    pub projection: Projection<'s>,
    pub collection: &'s str,
}

fn collection<'s>(
    s: &Source<'s>,
    picker: Node<'_>,
    pick: &Selection<'s>,
    p: &Projection<'s>,
) -> Result<&'s str> {
    let output = returned(s, picker)?;
    let entries = statements(output);
    let row = entries
        .into_iter()
        .find(|&n| fields::key(s, n) == Ok(p.items))
        .ok_or("missing output rows")?;
    let rows = public(s.get(field(row, "value")?))?;
    let initial = assigned(s, picker, output, rows)?;
    if s.get(initial) != "[]" {
        return Err("expected an initially empty selection".into());
    }
    let mut results = vec![];
    for call in nodes(picker, "call").filter(|&n| s.is(n, "function", &format!("{rows}.append"))) {
        let [item] = statements(field(call, "arguments")?)[..] else {
            continue;
        };
        if item.kind() != "dictionary" || item.start_byte() < initial.end_byte() {
            continue;
        }
        let mut data = BTreeMap::new();
        for pair in statements(item) {
            if data
                .insert(fields::key(s, pair)?, s.get(field(pair, "value")?))
                .is_some()
            {
                return Err("duplicate item key".into());
            }
        }
        let Some((&id, &value)) = data.get(p.key).zip(data.get(p.value)) else {
            continue;
        };
        public(id)?;
        public(value)?;
        let Some(block) = enclosing(call, "for_statement") else {
            continue;
        };
        for (target, source) in assignments(block)? {
            if source.end_byte() < item.start_byte()
                && s.get(target) == value
                && !nodes(block, "identifier").any(|n| {
                    n != target
                        && (s.get(n) == value
                            || (s.get(n) == id && n.start_byte() > source.end_byte()))
                        && tail::declares(n)
                })
                && source.kind() == "subscript"
                && s.is(source, "subscript", id)
            {
                let items = s.get(field(source, "value")?);
                if pick.signature.keys.contains(&items)
                    && !pick.signature.defaults.contains_key(items)
                {
                    s.check_reachable(call)?;
                    results.push(items);
                }
            }
        }
    }
    if results.len() != 1 {
        return Err("expected one keyed source for the selected values".into());
    }
    Ok(results[0])
}

pub(super) fn preview<'s>(
    s: &Source<'s>,
    g: &mut Evidence,
    f: Node<'_>,
    pick: &Selection<'s>,
    gate: &Gate<'_>,
) -> Result<Preview<'s>> {
    let sig = Signature::read(s, f)?;
    let ["self", resource] = sig.positional[..] else {
        return Err("expected one positional resource for preview".into());
    };
    if sig.keys.contains(&pick.pins)
        || !sig.keys.contains(&gate.input)
        || sig.defaults != pick.signature.defaults
    {
        return Err("unexpected preview inputs or defaults".into());
    }
    let result = returned(s, f)?;
    let call = assigned(s, f, result, public(s.get(result))?)?;
    let validator = public(s.get(field(call, "function")?))?;
    let checker = local(s, g, validator)?;
    let check_sig = Signature::read(s, checker)?;
    let args = arguments(s, f, call)?;
    if check_sig.positional != [gate.store, gate.subject, resource]
        || args.positional
            != [
                format!("self.{}", gate.store),
                format!("self.{}", gate.subject),
                resource.to_owned(),
            ]
        || args.named.len() != check_sig.keys.len()
        || check_sig.keys.iter().any(|k| !args.named.contains_key(k))
        || check_sig.defaults != sig.defaults
    {
        return Err("unexpected validator interface".into());
    }
    let projection = select::validated(s, checker, &check_sig, pick)?;
    if !sig.keys.contains(&projection.argument)
        || args.named[projection.argument] != projection.argument
        || sig.defaults.contains_key(projection.argument)
        || projection.argument == gate.input
    {
        return Err("expected the approved mapping to be a required preview input".into());
    }
    let picker = local(s, g, pick.name)?;
    let collection = collection(s, picker, pick, &projection)?;
    let mut mapping = BTreeMap::new();
    for &key in &pick.signature.keys {
        let &value = args.named.get(key).ok_or("missing common parameter")?;
        if sig.keys.contains(&key) && key != projection.argument && key != collection {
            if key != value {
                return Err(format!("preview is not forwarding {key}"));
            }
        } else if value != format!("self.{key}") {
            return Err(format!("expected an unfiltered instance value for {key}"));
        }
        mapping.insert(key, value);
    }
    Ok(Preview {
        signature: sig,
        mapping,
        projection,
        collection,
    })
}
