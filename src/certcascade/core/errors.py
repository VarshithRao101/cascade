"""Project-wide exception types."""


class CascadeError(Exception):
    """Base class for all CASCADE errors."""


class ConfigError(CascadeError):
    """Configuration is missing or invalid."""


class UnknownPriceError(CascadeError):
    """A model has no entry in prices.yaml; we refuse to invent prices."""


class ExecutorError(CascadeError):
    """An executor failed (timeout, provider error, crash)."""


class QuotaExhaustedError(ExecutorError):
    """The provider refuses the key for quota/balance reasons (daily/monthly limit, no
    credit). Never retried: retrying only burns requests. `key_env` names the key."""

    def __init__(self, msg: str, key_env: str | None = None) -> None:
        super().__init__(msg)
        self.key_env = key_env


class LedgerMismatchError(CascadeError):
    """SQLite and JSONL ledgers disagree."""
