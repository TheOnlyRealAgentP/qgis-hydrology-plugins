//! Terrain and river-bed algorithms behind the plugins, with a plain C interface.
//!
//! Rasters are row-major. Elevations are `f32` with NaN for "no data". Flow directions are 0..7,
//! clockwise from east; `OUT` leaves the map and `NONE` has no data.
//! `hydro/core.py` has the same algorithms in numpy; the tests compare the two cell by cell.

use std::cmp::Reverse;
use std::collections::{BinaryHeap, VecDeque};
use std::slice::{from_raw_parts, from_raw_parts_mut};

const STEP: [(i64, i64); 8] = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]; // row, column
pub const OUT: u8 = 255;
pub const NONE: u8 = 254;

#[derive(Clone, Copy)]
pub struct Shape {
    pub rows: i64,
    pub cols: i64,
}

impl Shape {
    fn len(self) -> usize {
        (self.rows * self.cols) as usize
    }
    /// The cell one step away, or None beyond the edge.
    fn next(self, c: usize, d: usize) -> Option<usize> {
        let (r, k) = (c as i64 / self.cols + STEP[d].0, c as i64 % self.cols + STEP[d].1);
        (r >= 0 && k >= 0 && r < self.rows && k < self.cols).then(|| (r * self.cols + k) as usize)
    }
    fn down(self, c: usize, dir: &[u8]) -> Option<usize> {
        if dir[c] < 8 { self.next(c, dir[c] as usize) } else { None }
    }
}

fn step_length(d: usize, dx: f64, dy: f64) -> f64 {
    match d {
        0 | 4 => dx,
        2 | 6 => dy,
        _ => dx.hypot(dy),
    }
}

/// f32 as an integer that sorts the same way.
fn key(z: f32) -> u32 {
    let b = z.to_bits();
    if b >> 31 == 1 { !b } else { b | 1 << 31 }
}

fn threads() -> usize {
    std::thread::available_parallelism().map_or(4, |n| n.get()).min(16)
}

/// Fill the hollows and give every cell a way out (Priority-Flood; Barnes et al. 2014, algorithm 2).
///
/// Water starts at the edge of the data and rises inward, always from the lowest open cell. A cell that is
/// lower than the water around it is raised to that level. Each cell then drains to its steepest neighbor,
/// or, on flat ground, back the way the water came, so no cell is ever stuck.
pub fn flow(dem: &[f32], s: Shape, dx: f64, dy: f64, filled: &mut [f32], dir: &mut [u8]) {
    filled.copy_from_slice(dem);
    let mut seen = vec![false; s.len()];
    let mut open = BinaryHeap::new();
    let mut pit: VecDeque<usize> = VecDeque::new();
    let mut n = 0u64;
    for c in 0..s.len() {
        dir[c] = NONE;
        if dem[c].is_nan() {
            seen[c] = true;
        } else if (0..8).any(|d| s.next(c, d).map_or(true, |m| dem[m].is_nan())) {
            seen[c] = true;
            dir[c] = OUT;
            open.push(Reverse((key(dem[c]), n, c)));
            n += 1;
        }
    }
    while let Some(c) = pit.pop_front().or_else(|| open.pop().map(|Reverse((_, _, c))| c)) {
        for d in 0..8 {
            let Some(m) = s.next(c, d) else { continue };
            if seen[m] {
                continue;
            }
            seen[m] = true;
            dir[m] = ((d + 4) % 8) as u8;
            if dem[m] <= filled[c] {
                filled[m] = filled[c];
                pit.push_back(m);
            } else {
                open.push(Reverse((key(dem[m]), n, m)));
                n += 1;
            }
        }
    }
    let filled = &*filled;
    let rows_each = (s.rows as usize).div_ceil(threads()).max(1);
    std::thread::scope(|t| {
        for (i, part) in dir.chunks_mut(rows_each * s.cols as usize).enumerate() {
            t.spawn(move || {
                let start = i * rows_each * s.cols as usize;
                for (j, out) in part.iter_mut().enumerate() {
                    if *out == NONE {
                        continue;
                    }
                    let (c, mut best) = (start + j, 0.0);
                    for d in 0..8 {
                        let Some(m) = s.next(c, d) else { continue };
                        let slope = (filled[c] as f64 - filled[m] as f64) / step_length(d, dx, dy); // NaN compares false
                        if slope > best {
                            best = slope;
                            *out = d as u8;
                        }
                    }
                }
            });
        }
    });
}

/// Every cell, upstream before downstream.
fn order(dir: &[u8], s: Shape) -> Vec<u32> {
    let mut above = vec![0u8; s.len()];
    for c in 0..s.len() {
        if let Some(m) = s.down(c, dir) {
            above[m] += 1;
        }
    }
    let mut list: Vec<u32> = (0..s.len()).filter(|&c| dir[c] != NONE && above[c] == 0).map(|c| c as u32).collect();
    let mut i = 0;
    while i < list.len() {
        if let Some(m) = s.down(list[i] as usize, dir) {
            above[m] -= 1;
            if above[m] == 0 {
                list.push(m as u32);
            }
        }
        i += 1;
    }
    list
}

/// How many cells drain through each cell, itself included.
pub fn accumulate(dir: &[u8], s: Shape, out: &mut [u32]) {
    for c in 0..s.len() {
        out[c] = (dir[c] != NONE) as u32;
    }
    for c in order(dir, s) {
        if let Some(m) = s.down(c as usize, dir) {
            out[m] += out[c as usize];
        }
    }
}

/// Number the stream reaches 1..n. A reach starts at a spring, at a junction, or after `longest` cells.
pub fn reaches(dir: &[u8], s: Shape, stream: &[u8], longest: i64, out: &mut [i32]) -> i32 {
    let mut on: Vec<bool> = stream.iter().zip(dir).map(|(&v, &d)| v != 0 && d != NONE).collect();
    let list = order(dir, s);
    let mut above = vec![0u8; s.len()];
    for &c in &list {
        if let (true, Some(m)) = (on[c as usize], s.down(c as usize, dir)) {
            on[m] = true; // a stream never stops halfway
            above[m] += 1;
        }
    }
    out.fill(0);
    let (mut from, mut heads) = (vec![0i32; s.len()], Vec::new());
    let mut cells: Vec<i64> = Vec::new();
    for &c in &list {
        let c = c as usize;
        if !on[c] {
            continue;
        }
        let up = from[c];
        out[c] = if above[c] == 1 && (longest <= 0 || cells[up as usize - 1] < longest) {
            up
        } else {
            heads.push(c);
            cells.push(0);
            heads.len() as i32
        };
        cells[out[c] as usize - 1] += 1;
        if let Some(m) = s.down(c, dir) {
            from[m] = out[c];
        }
    }
    // the same numbers however the work was ordered: by the place of each reach's first cell
    let mut rank: Vec<usize> = (0..heads.len()).collect();
    rank.sort_by_key(|&i| heads[i]);
    let mut name = vec![0i32; heads.len()];
    for (new, &old) in rank.iter().enumerate() {
        name[old] = new as i32 + 1;
    }
    for v in out.iter_mut().filter(|v| **v > 0) {
        *v = name[*v as usize - 1];
    }
    heads.len() as i32
}

/// Height above the nearest drainage: how far each cell stands above the stream cell it drains to.
///
/// The stream's own profile is first carved so that it never rises downstream, which takes out bridge decks
/// and culverts. `base` is the elevation of that stream cell, `catch` its reach, `dist` the way down to it.
pub fn hand(dem: &[f32], dir: &[u8], reach: &[i32], s: Shape, dx: f64, dy: f64, out: &mut [f32], base: &mut [f32], catch: &mut [i32], dist: &mut [f32]) {
    let list = order(dir, s);
    base.copy_from_slice(dem);
    catch.copy_from_slice(reach);
    for &c in &list {
        let c = c as usize;
        if let (true, Some(m)) = (reach[c] > 0, s.down(c, dir)) {
            base[m] = base[m].min(base[c]);
        }
    }
    for c in 0..s.len() {
        dist[c] = if reach[c] > 0 { 0.0 } else { f32::NAN };
        if reach[c] <= 0 {
            base[c] = f32::NAN;
        }
    }
    for &c in list.iter().rev() {
        let c = c as usize;
        if reach[c] > 0 {
            continue;
        }
        if let Some(m) = s.down(c, dir) {
            catch[c] = catch[m];
            base[c] = base[m];
            dist[c] = dist[m] + step_length(dir[c] as usize, dx, dy) as f32;
        }
    }
    for c in 0..s.len() {
        out[c] = if base[c].is_nan() { f32::NAN } else { (dem[c] - base[c]).max(0.0) };
    }
}

/// Adds up what each cell costs along the whole way from there to the outlet, for example seconds.
pub fn travel(dir: &[u8], cost: &[f32], s: Shape, out: &mut [f32]) {
    out.fill(f32::NAN);
    for &c in order(dir, s).iter().rev() {
        let c = c as usize;
        out[c] = cost[c] + s.down(c, dir).map_or(0.0, |m| out[m]);
    }
}

/// Where each point lies along a river: `along` its center line, and `across` from it (left is positive).
pub fn channel_coords(px: &[f64], py: &[f64], lx: &[f64], ly: &[f64], along: &mut [f64], across: &mut [f64]) {
    let mut start = vec![0.0; lx.len()];
    for i in 1..lx.len() {
        start[i] = start[i - 1] + (lx[i] - lx[i - 1]).hypot(ly[i] - ly[i - 1]);
    }
    let start = &start;
    let each = px.len().div_ceil(threads()).max(1);
    std::thread::scope(|t| {
        for (i, (a, x)) in along.chunks_mut(each).zip(across.chunks_mut(each)).enumerate() {
            t.spawn(move || {
                for j in 0..a.len() {
                    let (p, q, mut best) = (px[i * each + j], py[i * each + j], f64::INFINITY);
                    for k in 0..lx.len() - 1 {
                        let (vx, vy) = (lx[k + 1] - lx[k], ly[k + 1] - ly[k]);
                        let len2 = vx * vx + vy * vy;
                        if len2 == 0.0 {
                            continue;
                        }
                        let f = (((p - lx[k]) * vx + (q - ly[k]) * vy) / len2).clamp(0.0, 1.0);
                        let (ex, ey) = (p - lx[k] - f * vx, q - ly[k] - f * vy);
                        let d2 = ex * ex + ey * ey;
                        if d2 < best {
                            best = d2;
                            a[j] = start[k] + f * len2.sqrt();
                            x[j] = if vx * ey - vy * ex >= 0.0 { d2.sqrt() } else { -d2.sqrt() };
                        }
                    }
                }
            });
        }
    });
}

/// Inverse distance weighting from the `k` nearest points, found with a grid of buckets.
pub fn idw(px: &[f64], py: &[f64], pz: &[f64], qx: &[f64], qy: &[f64], k: usize, power: f64, out: &mut [f64]) {
    let n = px.len();
    let k = k.clamp(1, n);
    let low = |v: &[f64]| v.iter().copied().fold(f64::INFINITY, f64::min);
    let high = |v: &[f64]| v.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let (x0, y0, w, h) = (low(px), low(py), high(px) - low(px), high(py) - low(py));
    let size = ((w * h / n as f64 * 2.0).sqrt()).max(w.max(h) / 2000.0).max(1e-9);
    let (nx, ny) = ((w / size) as i64 + 1, (h / size) as i64 + 1);
    let mut bucket = vec![Vec::new(); (nx * ny) as usize];
    for i in 0..n {
        let (a, b) = ((((px[i] - x0) / size) as i64).min(nx - 1), (((py[i] - y0) / size) as i64).min(ny - 1));
        bucket[(b * nx + a) as usize].push(i as u32);
    }
    let bucket = &bucket;
    let each = qx.len().div_ceil(threads()).max(1);
    std::thread::scope(|t| {
        for (i, part) in out.chunks_mut(each).enumerate() {
            t.spawn(move || {
                let mut near: Vec<(f64, u32)> = Vec::with_capacity(k + 1);
                for (j, z) in part.iter_mut().enumerate() {
                    let (x, y) = (qx[i * each + j], qy[i * each + j]);
                    let (a, b) = (((x - x0) / size).floor() as i64, ((y - y0) / size).floor() as i64);
                    let (a, b) = (a.clamp(-1, nx), b.clamp(-1, ny)); // points outside start at the rim
                    near.clear();
                    for ring in 0..=nx.max(ny) + 1 {
                        for v in b - ring..=b + ring {
                            let whole = v == b - ring || v == b + ring;
                            let mut u = a - ring;
                            while u <= a + ring {
                                if u >= 0 && v >= 0 && u < nx && v < ny {
                                    for &p in &bucket[(v * nx + u) as usize] {
                                        let d = (px[p as usize] - x).powi(2) + (py[p as usize] - y).powi(2);
                                        let e = (d, p);
                                        if near.len() < k || e < near[near.len() - 1] {
                                            let at = near.partition_point(|o| *o < e);
                                            near.insert(at, e);
                                            near.truncate(k);
                                        }
                                    }
                                }
                                u += if whole || ring == 0 { 1 } else { 2 * ring };
                            }
                        }
                        // everything within this many meters has been looked at
                        let (ex, ey) = (x - (x0 + a as f64 * size), y - (y0 + b as f64 * size));
                        let clear = ring as f64 * size + ex.min(size - ex).min(ey).min(size - ey);
                        if near.len() == k && clear > 0.0 && near[k - 1].0 <= clear * clear {
                            break;
                        }
                    }
                    if near[0].0 < 1e-12 {
                        *z = pz[near[0].1 as usize];
                        continue;
                    }
                    let (mut sum, mut all) = (0.0, 0.0);
                    for &(d, p) in &near {
                        let w = d.powf(-power / 2.0);
                        sum += w * pz[p as usize];
                        all += w;
                    }
                    *z = sum / all;
                }
            });
        }
    });
}

// --- the C interface: one thin function each ---------------------------------------------------------------

macro_rules! arr { ($p:expr, $n:expr) => { from_raw_parts($p, $n as usize) } }
macro_rules! arr_mut { ($p:expr, $n:expr) => { from_raw_parts_mut($p, $n as usize) } }

#[no_mangle]
pub extern "C" fn hc_version() -> i32 { 1 }

/// # Safety
/// Every pointer must hold rows * cols values.
#[no_mangle]
pub unsafe extern "C" fn hc_flow(dem: *const f32, rows: i64, cols: i64, dx: f64, dy: f64, filled: *mut f32, dir: *mut u8) {
    let n = rows * cols;
    flow(arr!(dem, n), Shape { rows, cols }, dx, dy, arr_mut!(filled, n), arr_mut!(dir, n))
}

/// # Safety
/// Every pointer must hold rows * cols values.
#[no_mangle]
pub unsafe extern "C" fn hc_accumulate(dir: *const u8, rows: i64, cols: i64, out: *mut u32) {
    accumulate(arr!(dir, rows * cols), Shape { rows, cols }, arr_mut!(out, rows * cols))
}

/// # Safety
/// Every pointer must hold rows * cols values.
#[no_mangle]
pub unsafe extern "C" fn hc_reaches(dir: *const u8, rows: i64, cols: i64, stream: *const u8, longest: i64, out: *mut i32) -> i32 {
    let n = rows * cols;
    reaches(arr!(dir, n), Shape { rows, cols }, arr!(stream, n), longest, arr_mut!(out, n))
}

/// # Safety
/// Every pointer must hold rows * cols values.
#[no_mangle]
pub unsafe extern "C" fn hc_hand(dem: *const f32, dir: *const u8, reach: *const i32, rows: i64, cols: i64, dx: f64, dy: f64,
                                 out: *mut f32, base: *mut f32, catch: *mut i32, dist: *mut f32) {
    let n = rows * cols;
    hand(arr!(dem, n), arr!(dir, n), arr!(reach, n), Shape { rows, cols }, dx, dy, arr_mut!(out, n), arr_mut!(base, n), arr_mut!(catch, n), arr_mut!(dist, n))
}

/// # Safety
/// Every pointer must hold rows * cols values.
#[no_mangle]
pub unsafe extern "C" fn hc_travel(dir: *const u8, cost: *const f32, rows: i64, cols: i64, out: *mut f32) {
    let n = rows * cols;
    travel(arr!(dir, n), arr!(cost, n), Shape { rows, cols }, arr_mut!(out, n))
}

/// # Safety
/// The p and out pointers must hold `n` values, the line pointers `m` (at least two).
#[no_mangle]
pub unsafe extern "C" fn hc_channel_coords(px: *const f64, py: *const f64, n: i64, lx: *const f64, ly: *const f64, m: i64, along: *mut f64, across: *mut f64) {
    channel_coords(arr!(px, n), arr!(py, n), arr!(lx, m), arr!(ly, m), arr_mut!(along, n), arr_mut!(across, n))
}

/// # Safety
/// The p pointers must hold `n` values (at least one), the q and out pointers `m`.
#[no_mangle]
pub unsafe extern "C" fn hc_idw(px: *const f64, py: *const f64, pz: *const f64, n: i64, qx: *const f64, qy: *const f64, m: i64, k: i64, power: f64, out: *mut f64) {
    idw(arr!(px, n), arr!(py, n), arr!(pz, n), arr!(qx, m), arr!(qy, m), k.max(1) as usize, power, arr_mut!(out, m))
}
