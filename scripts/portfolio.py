"""The V1 model allocations and Stage 3B fixed-weight return/NAV calculation."""

import math
from collections.abc import Sequence
from numbers import Real
from types import MappingProxyType

import numpy as np
import pandas as pd


# Keep source pairs until uniqueness is checked. A ticker-keyed dict would lose duplicates.
MODEL_ALLOCATIONS = MappingProxyType({
    "Conservative": (("510880", 0.50), ("510300", 0.30), ("512800", 0.20)),
    "Balanced": (("510300", 0.40), ("510500", 0.30), ("512010", 0.30)),
    "Aggressive": (("588000", 0.30), ("512480", 0.30), ("515050", 0.20), ("159915", 0.20)),
})


def allocation_weights(entries: Sequence[tuple[str, Real]]) -> pd.Series:
    """Build a weight vector without discarding duplicate source entries or coercing booleans."""
    tickers = pd.Index([ticker for ticker, _ in entries])
    if not tickers.is_unique:
        raise ValueError("Duplicate ticker in allocation")
    return pd.Series([weight for _, weight in entries], index=tickers,
                     dtype=object, name="holding_weight")


def build_portfolio_returns_and_nav(
    return_matrix: pd.DataFrame, weights: pd.Series, price_index: pd.DatetimeIndex
) -> tuple[pd.Series, pd.Series]:
    """Apply fixed weights to each return row, starting NAV at the first validated price date."""
    if not isinstance(price_index, pd.DatetimeIndex) or len(price_index) < 2:
        raise ValueError("Expected an opening price date and at least one subsequent date")
    if price_index.hasnans or not price_index.is_unique or not price_index.is_monotonic_increasing:
        raise ValueError("Price dates must be complete, unique and increasing")
    if not return_matrix.index.equals(price_index[1:]):
        raise ValueError("Return dates must equal the price dates after the opening observation")
    if not return_matrix.columns.is_unique or not weights.index.is_unique:
        raise ValueError("Duplicate ticker")
    if not all(isinstance(ticker, str) and ticker for ticker in weights.index):
        raise ValueError("Ticker identifiers must be nonempty strings")
    unknown = weights.index.difference(return_matrix.columns)
    if len(unknown):
        raise ValueError(f"Unknown tickers: {list(unknown)}")
    for ticker, weight in weights.items():
        if (isinstance(weight, (bool, np.bool_)) or not isinstance(weight, Real)
                or not math.isfinite(weight) or not 0 <= weight <= 1):
            raise ValueError(f"Invalid weight for {ticker}: {weight!r}")
    if not math.isclose(math.fsum(weights), 1.0, abs_tol=1e-12, rel_tol=0):
        raise ValueError("Portfolio weights must sum to one")

    selected = return_matrix.loc[:, weights.index]
    if not selected.columns.equals(weights.index):
        raise ValueError("ETF weight alignment failed")
    if any(dtype.kind not in "fiu" for dtype in selected.dtypes):
        raise ValueError("Expected real numeric ETF returns")
    values = selected.to_numpy(dtype=float, na_value=np.nan)
    if not np.isfinite(values).all() or (values <= -1).any():
        raise ValueError("Invalid ETF returns")
    daily_returns = selected @ weights.astype(float)
    if not np.isfinite(daily_returns).all() or (daily_returns <= -1).any():
        raise ValueError("Invalid portfolio returns")
    initial = pd.Series([1.0], index=price_index[:1])
    nav = pd.concat([initial, (1 + daily_returns).cumprod()])
    if not np.isfinite(nav).all() or (nav <= 0).any():
        raise ValueError("Invalid portfolio NAV")
    return daily_returns, nav
