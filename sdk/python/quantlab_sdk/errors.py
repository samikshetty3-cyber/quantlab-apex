"""Typed errors raised by the QuantLab SDK."""

from __future__ import annotations


class QuantLabError(Exception):
    """Base error for all SDK failures."""


class QuantLabConnectionError(QuantLabError):
    """The API could not be reached or returned an unreadable response."""


class QuantLabAPIError(QuantLabError):
    """The API returned a non-success HTTP status."""

    def __init__(self, message: str, *, status: int, payload: object | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.payload = payload


class QuantLabValidationError(QuantLabAPIError):
    """The API rejected request parameters (HTTP 422)."""
