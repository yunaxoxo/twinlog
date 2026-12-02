//! Hybrid Logical Clock. **Yours to implement.**
//!
//! A timestamp is `(wall_ms, logical, node)`, compared lexicographically in
//! that order; the derived `Ord` below is the specified total order, so you
//! never write a comparator. What you write is how a clock *advances*.
//!
//! Acceptance tests: `tests/test_hlc.py` (each test skips itself until the
//! `todo!()` it calls is gone).

// TODO(you): delete this attribute once every stub here is implemented. It only
// silences the warnings `todo!()` bodies produce, so clippy passes on the scaffold.
#![allow(unused_variables, dead_code)]

/// Largest accepted gap, in milliseconds, between a remote timestamp's wall
/// component and the local physical clock.
pub const MAX_OFFSET_MS: u64 = 60_000;

/// One Hybrid Logical Clock timestamp.
///
/// Field order is the comparison order: physical milliseconds first, then the
/// logical counter, then the node id as the final tie-break. Two distinct
/// nodes therefore never produce equal timestamps.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct Hlc {
    /// Milliseconds since the Unix epoch, as the clock last believed it.
    pub wall_ms: u64,
    /// Counter that orders events sharing one `wall_ms`.
    pub logical: u32,
    /// The node that produced the timestamp.
    pub node: u32,
}

/// Why a clock refused to advance.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ClockError {
    /// A remote timestamp is further ahead of local physical time than
    /// [`MAX_OFFSET_MS`]. The remote event is rejected, and the clock is unchanged.
    Skew { remote_wall_ms: u64, now_ms: u64 },
    /// The logical counter would overflow `u32`. The clock is unchanged.
    LogicalOverflow,
}

/// A node's clock: its id, the last timestamp it issued or observed, and the
/// skew bound. The Python side persists `last` and rebuilds the clock with
/// [`Clock::restore`] on every call, so a `Clock` holds no hidden state.
#[derive(Debug, Clone)]
pub struct Clock {
    node: u32,
    last: Hlc,
    max_offset_ms: u64,
}

impl Clock {
    /// A fresh clock that has issued nothing.
    pub fn new(node: u32) -> Self {
        Self::restore(
            node,
            Hlc {
                wall_ms: 0,
                logical: 0,
                node,
            },
        )
    }

    /// A clock resuming from a persisted `last` timestamp.
    pub fn restore(node: u32, last: Hlc) -> Self {
        Self {
            node,
            last,
            max_offset_ms: MAX_OFFSET_MS,
        }
    }

    /// The last timestamp this clock issued or observed.
    pub fn last(&self) -> Hlc {
        self.last
    }

    /// Issue a timestamp for a local event (a write on this device).
    ///
    /// `now_ms` is the physical clock reading, passed in so tests control time.
    ///
    /// Contract: the result is strictly greater than `self.last()`, carries
    /// this clock's node id, and becomes the new `last`. It stays within a
    /// bounded distance of `now_ms` even if `now_ms` moves backwards.
    ///
    /// Hints, not answers: which two candidate wall values compete for the new
    /// `wall_ms`? In which case does `logical` restart, and in which must it
    /// grow? What happens to `last` when you return `Err`?
    pub fn tick(&mut self, now_ms: u64) -> Result<Hlc, ClockError> {
        todo!("hlc::Clock::tick")
    }

    /// Merge a timestamp received from another node, and issue the timestamp
    /// for the receive event itself.
    ///
    /// Contract: the result is strictly greater than both `self.last()` and
    /// `remote`, carries this clock's node id, and becomes the new `last`.
    /// A `remote` whose `wall_ms` exceeds `now_ms + MAX_OFFSET_MS` is rejected
    /// with [`ClockError::Skew`] and leaves the clock unchanged.
    ///
    /// Hints: there are now three candidate wall values. Enumerate which of
    /// them can tie, and what `logical` must be in each tie case.
    pub fn receive(&mut self, remote: Hlc, now_ms: u64) -> Result<Hlc, ClockError> {
        todo!("hlc::Clock::receive")
    }
}

/// Encode a timestamp as 16 bytes whose byte order sorts exactly like [`Hlc`]'s
/// `Ord` (so SQLite can index the raw bytes and `ORDER BY` them).
///
/// Hint: which endianness makes `memcmp` agree with numeric order?
pub fn to_bytes(hlc: Hlc) -> [u8; 16] {
    todo!("hlc::to_bytes")
}

/// Inverse of [`to_bytes`]. `from_bytes(to_bytes(h)) == h` for every `h`.
pub fn from_bytes(bytes: [u8; 16]) -> Hlc {
    todo!("hlc::from_bytes")
}
