"""Regression tests for ordered adjusted prices and decimal daily returns."""

import math
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from scripts import metrics as m


ROOT = Path(__file__).resolve().parents[1]


def approximately(expected):
    # Allow rounding in sample covariance and exponentiation, well below 1e-6 reporting.
    return pytest.approx(expected, rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("prices,total,annual,drawdown", [
    ([100, 110, 120], .20, .20, 0.0),
    ([100, 80, 90], -.10, -.10, -.20),
    ([100, 100, 100], 0., 0., 0.),
    ([100, np.nan, 80, 90], -.10, -.10, -.20),
])
def test_price_metrics(prices, total, annual, drawdown):
    series = pd.Series(prices)
    assert m.calculate_cumulative_return(series) == approximately(total)
    # Two valid intervals at two intervals/year span exactly one year.
    assert m.calculate_annualized_return(series, 2) == approximately(annual)
    assert m.calculate_max_drawdown(series) == approximately(drawdown)


def test_annualization_exponent():
    assert m.calculate_annualized_return(pd.Series([100, 101]), 2) == approximately(.0201)


@pytest.mark.parametrize("returns,expected", [
    ([-.01, .01], math.sqrt(.0002 * 252)),
    ([-.01, np.nan, .01], math.sqrt(.0002 * 252)), ([0., 0.], 0.),
])
def test_annualized_sample_volatility(returns, expected):
    assert m.calculate_annualized_volatility(pd.Series(returns)) == approximately(expected)


@pytest.mark.parametrize("rf", [.02, .01])
def test_sharpe(rf):
    # Returns 25%, -20%; final price equals the initial price.
    expected = -rf / (.45 / math.sqrt(2) * math.sqrt(252))
    assert m.calculate_sharpe_ratio(pd.Series([100, 125, 100]), rf) == approximately(expected)


def test_zero_volatility_sharpe():
    assert math.isnan(m.calculate_sharpe_ratio(pd.Series([10., 10., 10.])))


def test_beta_aligns_dates():
    dates = pd.date_range("2025-01-01", periods=5)
    etf = pd.Series([9., -.02, .02, .06], index=dates[:4])
    benchmark = pd.Series([-.01, .01, .03, -9.], index=dates[1:])
    assert m.calculate_beta(etf, benchmark) == approximately(2)


@pytest.mark.parametrize("constant", [0., .1], ids=["zeros", "repeated-decimal"])
def test_beta_undefined_for_constant_benchmark(constant):
    benchmark = pd.Series([constant] * 3)
    assert math.isnan(m.calculate_beta(pd.Series([.1, .2, .3]), benchmark))


def test_annualized_excess_uses_common_prices():
    # Only two dates overlap. Benchmark is flat; ETF grows from 1000 to 1001.
    dates = pd.date_range("2025-01-01", periods=4)
    etf = pd.Series([500, 1000, 1001], index=dates[:3])
    benchmark = pd.Series([100, 100, 110], index=dates[1:])
    expected = (1001 / 1000) ** 252 - 1
    assert m.calculate_annualized_excess_return(etf, benchmark) == approximately(expected)


@pytest.mark.parametrize("function", [m.calculate_cumulative_return, m.calculate_annualized_return,
                                     m.calculate_annualized_volatility, m.calculate_max_drawdown,
                                     m.calculate_sharpe_ratio])
@pytest.mark.parametrize("values", [[], [np.nan], [np.nan, 100]])
def test_insufficient_valid_observations(function, values):
    assert math.isnan(function(pd.Series(values, dtype=float)))


@pytest.mark.parametrize("function", [m.calculate_beta, m.calculate_annualized_excess_return])
def test_insufficient_pair_overlap(function):
    assert math.isnan(function(pd.Series([1., 2.], index=[1, 2]),
                               pd.Series([2., 3.], index=[2, 3])))


def test_non_numeric_prices():
    with pytest.raises(TypeError):
        m.calculate_cumulative_return(pd.Series(["bad", "prices"]))


def test_stored_benchmark_self_comparison():
    with (ROOT / "config/project_config.yaml").open() as f:
        cfg = yaml.safe_load(f)
    assert cfg["benchmark_etf"] == "510300"
    uri = (ROOT / "data/db/etf_prices.db").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        prices = pd.read_sql_query(
            "SELECT date,close FROM etf_price WHERE etf_code=? "
            "AND date BETWEEN ? AND ? ORDER BY date", db,
            params=(cfg["benchmark_etf"], cfg["analysis_start_date"], cfg["analysis_end_date"]),
            parse_dates=["date"], index_col="date",
        )["close"]
    assert len(prices) == 836 and prices.index.is_unique and prices.notna().all()
    returns = prices.pct_change().dropna()
    assert len(returns) == 835
    assert format(m.calculate_beta(returns, returns), ".6f") == "1.000000"
    assert format(m.calculate_annualized_excess_return(prices, prices), ".6f") == "0.000000"


def test_beta_on_small_nonzero_benchmark_variance():
    # These binary fractions are exact. Scaling the returns by three gives beta 3.
    step = 2.0 ** -42
    benchmark = pd.Series([-step, 0.0, step])
    assert m.calculate_beta(3 * benchmark, benchmark) == approximately(3.0)


def test_beta_uses_only_aligned_valid_rows_to_detect_constant_benchmark():
    # The only variable benchmark observations have a missing ETF return or no ETF date.
    benchmark = pd.Series([.1, .1, .1, .2, .3])
    etf = pd.Series([.1, .2, .3, np.nan])
    assert math.isnan(m.calculate_beta(etf, benchmark))
