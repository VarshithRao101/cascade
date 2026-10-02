"""Token pricing from the versioned prices.yaml (docs/12 §2). Unknown model -> refuse."""

from __future__ import annotations

from certcascade.config.schema import PricesConfig
from certcascade.core.errors import UnknownPriceError


class Pricer:
    def __init__(self, prices: PricesConfig) -> None:
        self.prices = prices
        self.version = prices.version

    def cost(self, model_id: str, tokens_in: int, tokens_out: int, cached: int = 0) -> float:
        p = self.prices.models.get(model_id)
        if p is None:
            raise UnknownPriceError(f"no price for '{model_id}' in prices.yaml {self.version}")
        uncached = max(0, tokens_in - cached)
        return (
            uncached * p.input_per_mtok
            + cached * p.cached_input_per_mtok
            + tokens_out * p.output_per_mtok
        ) / 1_000_000

    def cpu_cost(self, seconds: float) -> float:
        return seconds * self.prices.cpu_per_second
