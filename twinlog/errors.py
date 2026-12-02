"""Errors the CLI and server know how to explain."""

from __future__ import annotations


class TwinlogError(Exception):
    """Base class. The CLI prints the message and exits 1."""


class NativeExtensionMissingError(TwinlogError):
    def __init__(self) -> None:
        super().__init__(
            "twinlog._core is not built. Run `maturin develop` (or `uv pip install -e '.[dev]'`)."
        )


class StubNotImplementedError(TwinlogError):
    """A hand-written piece is still a stub (Python `NotImplementedError` or Rust `todo!()`)."""

    def __init__(self, what: str) -> None:
        self.what = what
        super().__init__(f"not built yet: {what}")


class UnknownOpError(TwinlogError):
    def __init__(self, op_id: str) -> None:
        super().__init__(f"no quarantined op {op_id!r}")


def is_rust_todo(exc: BaseException) -> bool:
    """True for the panic a Rust `todo!()` raises across PyO3."""
    return type(exc).__name__ == "PanicException" and "not yet implemented" in str(exc)


def stub_name(exc: BaseException) -> str | None:
    """The stub an exception names, or None if it is not a stub."""
    if isinstance(exc, NotImplementedError):
        return str(exc) or "unnamed stub"
    if is_rust_todo(exc):
        return str(exc).removeprefix("not yet implemented: ")
    return None
