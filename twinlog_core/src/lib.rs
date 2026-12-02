//! # twinlog_core: the native half of twinlog
//!
//! Python imports this crate as `twinlog._core`.
//!
//! | File        | Status                                                  |
//! |-------------|---------------------------------------------------------|
//! | `lib.rs`    | **done**: the PyO3 surface (conversion, errors)          |
//! | `hlc.rs`    | **`todo!()`**: Hybrid Logical Clock                      |
//! | `merkle.rs` | **`todo!()`**: anti-entropy Merkle tree                  |
//!
//! ## Layering rule
//!
//! Only this file touches Python. `hlc.rs` and `merkle.rs` are plain Rust,
//! testable with `cargo test` and free of `Python<'py>` tokens.
//!
//! ## Python-visible API (mirrored in `twinlog/_core.pyi`)
//!
//! ```python
//! hlc_tick(node, last, now_ms) -> (wall_ms, logical, node)
//! hlc_receive(node, last, remote, now_ms) -> (wall_ms, logical, node)
//! hlc_to_bytes(hlc) -> bytes            # 16 bytes
//! hlc_from_bytes(data) -> (wall_ms, logical, node)
//! bucket_of(hlc, epoch_ms=EPOCH_MS) -> int
//! leaf_digest(op_ids) -> bytes          # 32 bytes
//! merkle_build(leaves) -> list[list[bytes]]
//! merkle_diff(a, b) -> list[int]
//! ```
//!
//! A timestamp crosses the boundary as a `(wall_ms, logical, node)` tuple.

use pyo3::create_exception;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

pub mod hlc;
pub mod merkle;

use hlc::{Clock, ClockError, Hlc};
use merkle::Digest;

type HlcTuple = (u64, u32, u32);

create_exception!(
    _core,
    ClockSkewError,
    PyValueError,
    "A remote timestamp is too far ahead of local time."
);
create_exception!(
    _core,
    ClockOverflowError,
    PyValueError,
    "The logical counter would overflow."
);

fn to_hlc((wall_ms, logical, node): HlcTuple) -> Hlc {
    Hlc {
        wall_ms,
        logical,
        node,
    }
}

fn from_hlc(h: Hlc) -> HlcTuple {
    (h.wall_ms, h.logical, h.node)
}

fn clock_err(err: ClockError) -> PyErr {
    match err {
        ClockError::Skew {
            remote_wall_ms,
            now_ms,
        } => ClockSkewError::new_err(format!(
            "remote wall clock {remote_wall_ms} ms is more than {} ms ahead of local {now_ms} ms",
            hlc::MAX_OFFSET_MS
        )),
        ClockError::LogicalOverflow => ClockOverflowError::new_err("logical counter overflow"),
    }
}

fn to_digest(bytes: &Bound<'_, PyBytes>) -> PyResult<Digest> {
    bytes
        .as_bytes()
        .try_into()
        .map_err(|_| PyValueError::new_err("a digest is exactly 32 bytes"))
}

fn to_levels(levels: Vec<Vec<Bound<'_, PyBytes>>>) -> PyResult<Vec<Vec<Digest>>> {
    levels
        .iter()
        .map(|level| level.iter().map(to_digest).collect())
        .collect()
}

fn py_levels<'py>(py: Python<'py>, levels: &[Vec<Digest>]) -> Vec<Vec<Bound<'py, PyBytes>>> {
    levels
        .iter()
        .map(|level| level.iter().map(|d| PyBytes::new(py, d)).collect())
        .collect()
}

/// Issue a timestamp for a local event.
#[pyfunction]
fn hlc_tick(node: u32, last: HlcTuple, now_ms: u64) -> PyResult<HlcTuple> {
    let mut clock = Clock::restore(node, to_hlc(last));
    clock.tick(now_ms).map(from_hlc).map_err(clock_err)
}

/// Merge a remote timestamp and issue the receive event's timestamp.
#[pyfunction]
fn hlc_receive(node: u32, last: HlcTuple, remote: HlcTuple, now_ms: u64) -> PyResult<HlcTuple> {
    let mut clock = Clock::restore(node, to_hlc(last));
    clock
        .receive(to_hlc(remote), now_ms)
        .map(from_hlc)
        .map_err(clock_err)
}

/// Order-preserving 16-byte encoding.
#[pyfunction]
fn hlc_to_bytes(py: Python<'_>, hlc: HlcTuple) -> Bound<'_, PyBytes> {
    PyBytes::new(py, &hlc::to_bytes(to_hlc(hlc)))
}

/// Inverse of `hlc_to_bytes`.
#[pyfunction]
fn hlc_from_bytes(data: &Bound<'_, PyBytes>) -> PyResult<HlcTuple> {
    let bytes: [u8; 16] = data
        .as_bytes()
        .try_into()
        .map_err(|_| PyValueError::new_err("an encoded HLC is exactly 16 bytes"))?;
    Ok(from_hlc(hlc::from_bytes(bytes)))
}

/// The leaf bucket of an op.
#[pyfunction]
#[pyo3(signature = (hlc, epoch_ms = merkle::EPOCH_MS))]
fn bucket_of(hlc: HlcTuple, epoch_ms: u64) -> PyResult<usize> {
    if epoch_ms == 0 {
        return Err(PyValueError::new_err("epoch_ms must be greater than 0"));
    }
    Ok(merkle::bucket_of(to_hlc(hlc), epoch_ms))
}

/// Digest of a set of op ids.
#[pyfunction]
fn leaf_digest(py: Python<'_>, op_ids: Vec<String>) -> Bound<'_, PyBytes> {
    PyBytes::new(py, &merkle::leaf_digest(&op_ids))
}

/// Every level of the tree, leaves first.
#[pyfunction]
fn merkle_build<'py>(
    py: Python<'py>,
    leaves: Vec<Bound<'py, PyBytes>>,
) -> PyResult<Vec<Vec<Bound<'py, PyBytes>>>> {
    if leaves.len() != merkle::LEAVES {
        return Err(PyValueError::new_err(format!(
            "expected {} leaves, got {}",
            merkle::LEAVES,
            leaves.len()
        )));
    }
    let leaves: Vec<Digest> = leaves.iter().map(to_digest).collect::<PyResult<_>>()?;
    Ok(py_levels(py, &merkle::build(&leaves)))
}

/// Leaf indices where two trees differ.
#[pyfunction]
fn merkle_diff(
    a: Vec<Vec<Bound<'_, PyBytes>>>,
    b: Vec<Vec<Bound<'_, PyBytes>>>,
) -> PyResult<Vec<usize>> {
    let (a, b) = (to_levels(a)?, to_levels(b)?);
    if a.len() != b.len() {
        return Err(PyValueError::new_err("trees of different depth"));
    }
    Ok(merkle::diff(&a, &b))
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("MAX_OFFSET_MS", hlc::MAX_OFFSET_MS)?;
    m.add("EPOCH_MS", merkle::EPOCH_MS)?;
    m.add("LEAVES", merkle::LEAVES)?;
    m.add("ClockSkewError", m.py().get_type::<ClockSkewError>())?;
    m.add(
        "ClockOverflowError",
        m.py().get_type::<ClockOverflowError>(),
    )?;
    m.add_function(wrap_pyfunction!(hlc_tick, m)?)?;
    m.add_function(wrap_pyfunction!(hlc_receive, m)?)?;
    m.add_function(wrap_pyfunction!(hlc_to_bytes, m)?)?;
    m.add_function(wrap_pyfunction!(hlc_from_bytes, m)?)?;
    m.add_function(wrap_pyfunction!(bucket_of, m)?)?;
    m.add_function(wrap_pyfunction!(leaf_digest, m)?)?;
    m.add_function(wrap_pyfunction!(merkle_build, m)?)?;
    m.add_function(wrap_pyfunction!(merkle_diff, m)?)?;
    Ok(())
}
