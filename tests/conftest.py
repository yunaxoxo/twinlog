from __future__ import annotations

import pytest


@pytest.fixture(scope="session")
def native():
    """The Rust extension, or skip: tests that need it cannot run before `maturin develop`."""
    return pytest.importorskip("twinlog._core", reason="twinlog._core not built (maturin develop)")
