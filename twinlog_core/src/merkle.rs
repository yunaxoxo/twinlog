//! Merkle anti-entropy tree over the committed log. **Yours to implement.**
//!
//! Every peer hashes its committed op ids into the same fixed array of
//! [`LEAVES`] buckets, so two peers' trees always have the same shape and can
//! be compared top-down: equal roots mean equal logs, and a differing leaf
//! names the bucket whose ops must be exchanged.
//!
//! Acceptance tests: `tests/test_merkle.py`.

// TODO(you): delete once every stub here is implemented.
#![allow(unused_variables, dead_code)]

use crate::hlc::Hlc;

/// A BLAKE3 digest.
pub type Digest = [u8; 32];

/// Tree depth: the tree has `2^DEPTH` leaves.
pub const DEPTH: u32 = 8;

/// Number of leaf buckets.
pub const LEAVES: usize = 1 << DEPTH;

/// Width of one time epoch, in milliseconds.
pub const EPOCH_MS: u64 = 60_000;

/// The leaf bucket an op belongs to: its epoch (`wall_ms / epoch_ms`) folded
/// into `0..LEAVES`.
///
/// Every peer must compute the same bucket for the same op, from the op's own
/// timestamp alone.
pub fn bucket_of(hlc: Hlc, epoch_ms: u64) -> usize {
    todo!("merkle::bucket_of")
}

/// Digest of the *set* of op ids in one bucket.
///
/// Contract: independent of the order of `op_ids`, and of duplicates in it.
/// The empty set's digest is 32 zero bytes.
///
/// Hint: a set has no order, but a hash input does. How do you make two peers
/// that received the same ops in different orders feed identical bytes to BLAKE3?
/// And how do you stop `["ab", "c"]` and `["a", "bc"]` from colliding?
pub fn leaf_digest(op_ids: &[String]) -> Digest {
    todo!("merkle::leaf_digest")
}

/// Build every level of the tree, leaves first, root last.
///
/// `leaves.len()` is [`LEAVES`]. Level `i + 1` has half the nodes of level
/// `i`; an internal node is `blake3(left || right)`. The last level holds
/// exactly one digest: the root.
pub fn build(leaves: &[Digest]) -> Vec<Vec<Digest>> {
    todo!("merkle::build")
}

/// Indices of the leaves where two trees differ, ascending.
///
/// Contract: equal to comparing every leaf, but descends only into subtrees
/// whose digests differ, so two trees that differ in one leaf cost
/// `O(DEPTH)` comparisons, not `O(LEAVES)`.
pub fn diff(a: &[Vec<Digest>], b: &[Vec<Digest>]) -> Vec<usize> {
    todo!("merkle::diff")
}

/// The root of a tree built by [`build`].
pub fn root(levels: &[Vec<Digest>]) -> Option<Digest> {
    levels.last().and_then(|level| level.first()).copied()
}
