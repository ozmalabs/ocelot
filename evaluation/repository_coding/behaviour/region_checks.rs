//! Independent reviewer checks for the retained rectangles. Compile as
//! a sibling of the tile tests inside a disposable copy of the library.
use super::{LocalTiles, MAX_REGIONS};

#[test]
fn exact_area_for_every_four_by_three_grid() {
    let full = (0, 0, 4, 3);
    for mask in 0..4096u16 {
        let mut grid = LocalTiles::new(4, 3, 1).unwrap();
        let mut frame = [0; 12];
        grid.update(&frame, full).unwrap();
        for (i, px) in frame.iter_mut().enumerate() {
            *px = u32::from(mask >> i & 1);
        }
        let changed = grid.update(&frame, full).unwrap();
        assert_eq!(changed.is_some(), mask != 0);
        let mut covered: u16 = 0;
        for &(x, y, width, height) in grid.regions() {
            assert!(width > 0 && height > 0 && x + width <= 4 && y + height <= 3);
            for row in y..y + height {
                for col in x..x + width {
                    let bit = 1 << (4 * row + col);
                    assert_eq!(covered & bit, 0);
                    covered |= bit;
                }
            }
        }
        assert_eq!(covered, mask, "grid {mask}");
    }
}

#[test]
fn merge_adjacent_rows_even_with_other_spans_between_them() {
    let mut grid = LocalTiles::new(12, 9, 2).unwrap();
    let mut frame = [0; 108];
    grid.update(&frame, (0, 0, 12, 9)).unwrap();
    for row in 1..9 {
        for col in [1, 3, 9, 10] {
            frame[12 * row + col] = 1;
        }
    }
    let totals = grid.update(&frame, (1, 1, 10, 8)).unwrap().unwrap();
    assert_eq!(totals.tiles, 20);
    let mut actual = grid.regions().to_vec();
    actual.sort_unstable();
    assert_eq!(actual, [(1, 1, 3, 8), (8, 1, 3, 8)]);
    assert!(grid.update(&frame, (1, 1, 10, 8)).unwrap().is_none());
    assert!(grid.regions().is_empty());
}

#[test]
fn capacity_is_inclusive_and_fallback_is_clipped() {
    assert_eq!(MAX_REGIONS, 16);
    let mut grid = LocalTiles::new(38, 3, 1).unwrap();
    let mut frame = [0; 114];
    let full = (0, 0, 38, 3);
    grid.update(&frame, full).unwrap();
    for i in 0..16 {
        frame[38 + 2 + 2 * i] = 1;
    }
    grid.update(&frame, full).unwrap();
    assert_eq!(grid.regions().len(), MAX_REGIONS);
    for i in 0..17 {
        frame[38 + 2 + 2 * i] ^= 1;
    }
    grid.update(&frame, full).unwrap();
    assert_eq!(grid.regions(), &[(2, 1, 33, 1)]);
    frame[0] = 1;
    grid.update(&frame, full).unwrap();
    assert_eq!(grid.regions(), &[(0, 0, 1, 1)]);
}

#[test]
fn failed_update_preserves_last_successful_regions() {
    let mut grid = LocalTiles::new(7, 2, 2).unwrap();
    assert!(grid.regions().is_empty());
    let pixels = [0; 14];
    grid.update(&pixels, (1, 0, 1, 1)).unwrap();
    assert_eq!(grid.regions(), &[(0, 0, 7, 2)]);
    assert!(grid.update(&pixels, (4, 0, usize::MAX, 1)).is_err());
    assert_eq!(grid.regions(), &[(0, 0, 7, 2)]);
    assert!(grid.update(&[], (0, 0, 7, 2)).is_err());
    assert_eq!(grid.regions(), &[(0, 0, 7, 2)]);
}
