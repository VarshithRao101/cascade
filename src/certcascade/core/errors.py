"""Project-wide exception types."""


class CascadeError(Exception):
    """Base class for all CASCADE errors."""


class ConfigError(CascadeError):
    """Configuration is missing or invalid."""


class UnknownPriceError(CascadeError):
    """A model has no entry in prices.yaml; we refuse to invent prices."""


class ExecutorError(CascadeError):
    """An executor failed (timeout, provider error, crash)."""


class LedgerMismatchError(CascadeError):
    """SQLite and JSONL ledgers disagree."""
