//! Predicates over two observed parameters. Neither the magnitude of
//! a number nor any example-specific threshold can enter the proposal.
use super::{Shape, Visit};
use std::cmp::Ordering;

fn sign(shape: Shape) -> Option<i8> {
    match shape {
        Shape::Negative => Some(-1),
        Shape::Zero => Some(0),
        Shape::Positive => Some(1),
        _ => None,
    }
}

pub(super) fn consistent(visit: &Visit) -> bool {
    let count = visit.shapes.iter().filter(|&&s| sign(s).is_some()).count();
    if count < 2 {
        return visit.ranks.is_none();
    }
    let Some(ranks) = &visit.ranks else {
        return false;
    };
    if ranks.len() != visit.shapes.len() {
        return false;
    }
    let mut order = vec![None; count];
    for (&rank, &shape) in ranks.iter().zip(&visit.shapes) {
        match (rank, sign(shape)) {
            (None, None) => {}
            (Some(i), Some(s)) if usize::from(i) < count => {
                if order[usize::from(i)]
                    .replace(s)
                    .is_some_and(|prior| prior != s)
                {
                    return false;
                }
            }
            _ => return false,
        }
    }
    // Ranks start at zero without gaps. Zero has only one possible rank.
    let used = order.iter().take_while(|n| n.is_some()).count();
    order[used..].iter().all(Option::is_none)
        && order[..used]
            .windows(2)
            .all(|p| p[0] <= p[1] && !(p[0] == Some(0) && p[1] == Some(0)))
}

type Decisions<'a> = &'a [(&'a Visit, bool)];

/// Each factor must be necessary. Otherwise a pass may be explained
/// just as well by an irrelevant parameter that happens to co-vary.
fn boolean(
    names: &[String],
    left: usize,
    right: usize,
    rows: Decisions<'_>,
    out: &mut Vec<String>,
) {
    use Shape::{No, Yes};
    for column in [left, right] {
        if !rows
            .iter()
            .all(|(v, _)| matches!(v.shapes[column], No | Yes))
            || [true, false].into_iter().any(|positive| {
                rows.iter()
                    .all(|(v, y)| ((v.shapes[column] == Yes) == positive) == *y)
            })
        {
            return;
        }
    }
    for a in [true, false] {
        for b in [true, false] {
            for both in [true, false] {
                if rows.iter().all(|(v, y)| {
                    let x = (v.shapes[left] == Yes) == a;
                    let z = (v.shapes[right] == Yes) == b;
                    (if both { x && z } else { x || z }) == *y
                }) {
                    let literal = |i: usize, positive: bool| {
                        if positive {
                            names[i].clone()
                        } else {
                            format!("not {}", names[i])
                        }
                    };
                    out.push(format!(
                        "({} {} {})",
                        literal(left, a),
                        if both { "and" } else { "or" },
                        literal(right, b)
                    ));
                }
            }
        }
    }
}

pub(super) fn extend(names: &[String], rows: Decisions<'_>, out: &mut Vec<String>) {
    use Ordering::*;
    for (i, a) in names.iter().enumerate() {
        for (j, b) in names.iter().enumerate().skip(i + 1) {
            if out.len() > 16 {
                return;
            }
            if !rows
                .iter()
                .all(|(v, _)| sign(v.shapes[i]).is_some() && sign(v.shapes[j]).is_some())
            {
                boolean(names, i, j, rows, out);
                continue;
            }
            for (op, order, positive) in [
                ("<", Less, true),
                ("==", Equal, true),
                (">", Greater, true),
                (">=", Less, false),
                ("!=", Equal, false),
                ("<=", Greater, false),
            ] {
                if rows.iter().all(|(v, y)| {
                    v.ranks
                        .as_ref()
                        .is_some_and(|r| (r[i].cmp(&r[j]) == order) == (*y == positive))
                }) {
                    out.push(format!("{a} {op} {b}"));
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use Shape::*;

    #[test]
    fn slot_order_must_be_total_only_on_numeric_parameters() {
        let check = |shapes: Vec<Shape>, ranks: Vec<Option<u8>>| {
            consistent(&Visit {
                line: 4,
                after: 5,
                shapes,
                ranks: Some(ranks),
            })
        };
        assert!(check(
            vec![Zero, Negative, Other, Positive, Zero],
            vec![Some(1), Some(0), Option::None, Some(2), Some(1)]
        ));
        assert!(check(vec![Positive, Positive], vec![Some(0), Some(0)]));
        for (shapes, ranks) in [
            (vec![Positive, Positive], vec![Some(1), Some(1)]),
            (vec![Zero, Zero], vec![Some(0), Some(1)]),
            (vec![Positive, Negative], vec![Some(0), Some(1)]),
            (vec![Positive, Zero], vec![Some(0), Some(0)]),
            (vec![Positive, Positive], vec![Some(0), Option::None]),
            (vec![Negative, Zero], vec![Some(0)]),
            (vec![Negative, Zero], vec![Some(0), Some(255)]),
            (
                vec![Other, Positive, Positive],
                vec![Some(0), Some(1), Some(1)],
            ),
            (vec![Negative, Other], vec![Some(0), Option::None]),
        ] {
            assert!(!check(shapes, ranks));
        }
    }
}
