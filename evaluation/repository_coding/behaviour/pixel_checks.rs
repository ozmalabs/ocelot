//! Post-review comparison. Both modules receive the same ordered updates.
//! The observer also exposes each retained buffer inside this guest only.
use crate::{published, tiles};

type Bounds = (usize, usize, usize, usize);

fn check(
    candidate: &mut tiles::LocalTiles,
    reference: &mut published::LocalTiles,
    pixels: &[u32],
    hint: Bounds,
) {
    let a = candidate.update(pixels, hint);
    let b = reference.update(pixels, hint);
    assert_eq!(
        a.map(|v| v.map(|r| (r.region, r.tiles, r.seed_bytes))),
        b.map(|v| v.map(|r| (r.region, r.tiles, r.seed_bytes))),
        "aggregate {hint:?}"
    );
    assert_eq!(candidate.regions(), reference.regions(), "regions {hint:?}");
    assert_eq!(
        candidate.retained(),
        reference.retained(),
        "pixels {hint:?}"
    );
}

#[test]
fn compare_masks() {
    for side in 1..=4 {
        let mut local = tiles::LocalTiles::new(4, 3, side).unwrap();
        let mut other = published::LocalTiles::new(4, 3, side).unwrap();
        let mut pixels = [0; 12];
        let full = (0, 0, 4, 3);
        check(&mut local, &mut other, &pixels, full);
        for mask in 0..4096 {
            for (i, value) in pixels.iter_mut().enumerate() {
                if mask & (1 << i) != 0 {
                    *value ^= 1;
                }
            }
            check(&mut local, &mut other, &pixels, full);
        }
    }
}

#[test]
fn compare_clipped_sequences() {
    let mut state = 7919usize;
    let mut sample = |n: usize| {
        state = (state * 16807) % 2147483647;
        state % n
    };
    for (w, h, side) in [
        (1, 1, 1),
        (5, 7, 2),
        (9, 9, 3),
        (16, 14, 8),
        (19, 13, 3),
        (37, 21, 1),
        (42, 27, 5),
        (40, 26, 64),
    ] {
        let mut local = tiles::LocalTiles::new(w as u32, h as u32, side).unwrap();
        let mut other = published::LocalTiles::new(w as u32, h as u32, side).unwrap();
        let mut pixels = vec![0; w * h];
        for turn in 0..2048 {
            for _ in 0..sample(1 + w * h / 4) {
                pixels[sample(w * h)] ^= 1;
            }
            let x = sample(w);
            let y = sample(h);
            let hint = match turn % 17 {
                0 | 1 => (0, 0, w, h),
                2 => (w, 0, usize::MAX, 1),
                3 => (0, 0, 1, 0),
                4 => (x, y, 1, 1),
                _ => (x, y, 1 + sample(w - x), 1 + sample(h - y)),
            };
            let len = w * h - usize::from(turn % 17 == 5);
            check(&mut local, &mut other, &pixels[..len], hint);
        }
    }
}

#[test]
fn compare_runs_and_overflow_recovery() {
    let mut local = tiles::LocalTiles::new(72, 6, 2).unwrap();
    let mut other = published::LocalTiles::new(72, 6, 2).unwrap();
    let mut pixels = [0; 432];
    let full = (0, 0, 72, 6);
    check(&mut local, &mut other, &pixels, full);
    for columns in [16, 17, 3] {
        for row in 0..6 {
            for x in 0..columns {
                pixels[row * 72 + 4 * x + 1] ^= 1;
            }
        }
        check(&mut local, &mut other, &pixels, full);
        assert_eq!(
            local.regions().len(),
            if columns == 17 { 1 } else { columns }
        );
    }
    for i in [3, 4, 75, 76, 147, 148, 219, 220] {
        pixels[i] ^= 1;
    }
    check(&mut local, &mut other, &pixels, full);
    assert_eq!(local.regions(), &[(3, 0, 2, 4)]);
    check(&mut local, &mut other, &[], full);
    assert!(local.regions().is_empty());
}
