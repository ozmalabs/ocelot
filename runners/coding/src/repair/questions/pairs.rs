//! Use the reversal in one input as permission to try the same reversal
//! in another. There are no labels or predictions in this operation.
use super::{Args, Json, Serialize};

#[derive(Clone, Serialize)]
pub(crate) struct PairSource {
    pub template: usize,
    pub base: usize,
    pub argument: usize,
    pub fields: [String; 2],
}

pub(super) fn complete(known: &[Args], template: usize, base: usize) -> Option<(Args, PairSource)> {
    let (pattern, example) = (&known[template], &known[base]);
    if pattern.len() != example.len() {
        return None;
    }
    let mut differences = pattern
        .iter()
        .zip(example)
        .enumerate()
        .filter(|(_, (a, b))| a != b);
    let (argument, (pair, singleton)) = differences.next()?;
    if differences.next().is_some() {
        return None;
    }
    let [first, second] = pair.as_array()?.as_slice() else {
        return None;
    };
    let [item] = singleton.as_array()?.as_slice() else {
        return None;
    };
    let (first, second, item) = (first.as_object()?, second.as_object()?, item.as_object()?);
    if first.len() != second.len() {
        return None;
    }
    let mut changed = first
        .keys()
        .filter(|key| second.get(*key) != first.get(*key));
    let (left, right) = (changed.next()?, changed.next()?);
    let (a, b) = (&first[left], &first[right]);
    if changed.next().is_some()
        || second.get(left)? != b
        || second.get(right)? != a
        || !(a.is_string() && b.is_string() || a.is_i64() && b.is_i64())
    {
        return None;
    }
    let (x, y) = (item.get(left)?, item.get(right)?);
    if !((x == a && y == b) || (x == b && y == a)) {
        return None;
    }
    // Keep the example's other fields, including any absent in the pattern.
    let mut reversed = item.clone();
    reversed.insert(left.clone(), y.clone());
    reversed.insert(right.clone(), x.clone());
    let mut call = example.clone();
    call[argument].as_array_mut()?.push(Json::Object(reversed));
    Some((
        call,
        PairSource {
            template,
            base,
            argument,
            fields: [left.clone(), right.clone()],
        },
    ))
}

#[cfg(test)]
mod tests {
    use super::super::{json, valid_args, Contract};
    use super::*;

    fn contract() -> Contract {
        serde_json::from_value(json!({
            "function": "sample.compare",
            "known_sha256": "a".repeat(64),
            "known": [
                [0,[{"x":"A","y":"B","old":true},{"x":"B","y":"A","old":true}]],
                [0,[{"x":"A","y":"B","new":[3]}]]
            ]
        }))
        .unwrap()
    }

    #[test]
    fn only_copy_the_demonstrated_swap_and_keep_other_arguments_and_fields() {
        let mut c = contract();
        assert!(c.pool().inputs.is_empty());
        c.complete_pairs = true;
        let expected = vec![
            json!(0),
            json!([{"x":"A","y":"B","new":[3]},{"x":"B","y":"A","new":[3]}]),
        ];
        let known = c.known.clone();
        for (template, base) in [(0, 1), (1, 0)] {
            let pool = c.pool();
            assert_eq!(pool.inputs.as_slice(), std::slice::from_ref(&expected));
            let source = &pool.sources[&0];
            assert_eq!(
                (source.template, source.base, source.argument),
                (template, base, 1)
            );
            assert_eq!(source.fields, ["x", "y"]);
            c.known.reverse();
        }
        assert_eq!(c.known, known);
        c.known.push(expected);
        assert!(c.pool().inputs.is_empty());
    }

    #[test]
    fn new_names_integers_and_opposite_orientation_are_supported() {
        let pattern = json!([{"cost":-3,"price":9},{"price":-3,"cost":9}]);
        let start = json!([{"cost":9,"price":-3,"sold":4}]);
        let (call, _) = complete(&[vec![pattern], vec![start]], 0, 1).unwrap();
        assert_eq!(
            call,
            [json!([{"cost":9,"price":-3,"sold":4},{"cost":-3,"price":9,"sold":4}])]
        );
    }

    #[test]
    fn reject_mismatched_inputs_or_unproven_exchanges() {
        let c = contract();
        for wrong in [
            vec![c.known[1][1].clone()],
            vec![json!(false), c.known[1][1].clone()],
            vec![json!(0), json!([{"x":"C","y":"A"}])],
            vec![json!(0), json!([{"x":"A","y":"A"}])],
            vec![json!(0), json!([{"x":"A"}])],
            vec![json!(0), json!([{"x":"A","y":"B"},{}])],
            vec![json!(0), json!({"x":"A","y":"B"})],
            vec![json!(0), json!([null])],
        ] {
            assert!(complete(&[c.known[0].clone(), wrong], 0, 1).is_none());
        }
        for pattern in [
            json!([{"x":"A","y":"B"},{"x":"A","y":"B"}]),
            json!([{"x":"A","y":"B"},{"x":"A","y":"A"}]),
            json!([{"x":"A","y":"B"},{"x":"C","y":"A"}]),
            json!([{"x":"A","y":"B"},{"x":"B","z":"A"}]),
            json!([{"x":"A","y":"B"},{"x":"B","y":"A","z":1}]),
            json!([{"x":"A","y":"B","z":0},{"x":"B","y":"A","z":1}]),
        ] {
            assert!(complete(&[vec![json!(0), pattern], c.known[1].clone()], 0, 1).is_none());
        }
        for (a, b) in [
            (json!(false), json!(true)),
            (json!(null), json!("x")),
            (json!(1), json!("1")),
            (json!([1]), json!([2])),
            (json!({"v":0}), json!({"v":1})),
        ] {
            let row = json!({"x":a,"y":b});
            let pair = json!([row,{"x":b,"y":a}]);
            assert!(complete(&[vec![pair], vec![json!([row])]], 0, 1).is_none());
        }
    }

    #[test]
    fn no_oversized_duplicate_or_displaced_questions() {
        let mut c = contract();
        c.complete_pairs = true;
        let generated = c.pool().inputs.remove(0);
        c.known.push(c.known[0].clone());
        c.known[2][1][0]["old"] = json!(0);
        c.known[2][1][1]["old"] = json!(0);
        assert_eq!(c.pool().inputs.len(), 1);
        c.questions = vec![generated.clone()];
        assert!(c.pool().sources.is_empty());
        c.nearby = true;
        c.questions = (0..32).map(|i| vec![json!(i)]).collect();
        let full = c.pool();
        assert_eq!(full.inputs, c.questions);
        assert!(full.sources.is_empty());
        c.questions.pop();
        let pool = c.pool();
        assert_eq!(pool.inputs[31], generated);
        assert_eq!(pool.single(31).sources[&0].base, 1);
        c.questions.clear();
        c.nearby = false;
        c.known[1][1][0]["new"] = json!("z".repeat(2100));
        assert!(valid_args(&c.known[1]));
        assert!(c.pool().inputs.is_empty());
    }
}
