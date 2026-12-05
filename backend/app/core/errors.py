"""Typed errors shared by the quantitative modules."""

from __future__ import annotations


class QuantLabError(Exception):
    """Base class for expected, user-facing failures."""


class DataError(QuantLabError):
    """Dataset is malformed, missing, or invalid."""


class InsufficientDataError(QuantLabError):
    """Not enough observations to compute a statistically meaningful result."""

    def __init__(self, message: str, *, required: int | None = None, available: int | None = None):
        super().__init__(message)
        self.required = required
        self.available = available


class OptimizationError(QuantLabError):
    """Numerical optimization failed to converge."""
