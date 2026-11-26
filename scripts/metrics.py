"""Reusable quantitative risk-return metric functions for Stage 3A.

The functions in this module operate on pandas Series inputs and do not read
from or write to any project data files.
"""

import numpy as np
import pandas as pd


TRADING_DAYS_PER_YEAR = 252
DEFAULT_RISK_FREE_RATE = 0.02


def calculate_cumulative_return(prices):
    """Calculate total return from the first valid price to the last valid price.

    Parameters
    ----------
    prices : pandas.Series
        Price series ordered by date.

    Returns
    -------
    float
        Last valid price divided by first valid price minus 1. Returns np.nan
        when fewer than two valid prices are available.
    """
    valid_prices = prices.dropna()

    if len(valid_prices) < 2:
        return np.nan

    return valid_prices.iloc[-1] / valid_prices.iloc[0] - 1


def calculate_annualized_return(prices, trading_days_per_year=TRADING_DAYS_PER_YEAR):
    """Calculate annualized return from a price series.

    The formula uses the cumulative return and scales it by the number of
    observed return periods.
    """
    valid_prices = prices.dropna()

    if len(valid_prices) < 2:
        return np.nan

    cumulative_return = calculate_cumulative_return(valid_prices)
    number_of_periods = len(valid_prices) - 1

    return (1 + cumulative_return) ** (trading_days_per_year / number_of_periods) - 1


def calculate_annualized_volatility(
    daily_returns, trading_days_per_year=TRADING_DAYS_PER_YEAR
):
    """Calculate annualized volatility from daily returns.

    Parameters
    ----------
    daily_returns : pandas.Series
        Series of daily percentage returns, not prices.
    """
    valid_returns = daily_returns.dropna()

    if len(valid_returns) < 2:
        return np.nan

    daily_standard_deviation = valid_returns.std()

    return daily_standard_deviation * np.sqrt(trading_days_per_year)


def calculate_max_drawdown(prices):
    """Calculate the largest peak-to-trough decline in a price series."""
    valid_prices = prices.dropna()

    if len(valid_prices) < 2:
        return np.nan

    running_max = valid_prices.cummax()
    drawdown = valid_prices / running_max - 1

    return drawdown.min()


def calculate_sharpe_ratio(prices, risk_free_rate=DEFAULT_RISK_FREE_RATE):
    """Calculate Sharpe Ratio using a fixed annual risk-free rate.

    The default risk-free rate is 2% per year. Volatility is calculated from
    daily returns derived from the input prices.
    """
    valid_prices = prices.dropna()

    if len(valid_prices) < 2:
        return np.nan

    annualized_return = calculate_annualized_return(valid_prices)
    daily_returns = valid_prices.pct_change().dropna()
    annualized_volatility = calculate_annualized_volatility(daily_returns)

    if pd.isna(annualized_volatility) or annualized_volatility == 0:
        return np.nan

    return (annualized_return - risk_free_rate) / annualized_volatility


def calculate_beta(etf_returns, benchmark_returns):
    """Calculate beta of ETF daily returns versus benchmark daily returns."""
    aligned_returns = pd.concat(
        [etf_returns.rename("etf"), benchmark_returns.rename("benchmark")],
        axis=1,
    ).dropna()

    if len(aligned_returns) < 2:
        return np.nan

    benchmark = aligned_returns["benchmark"]
    # Identical decimal returns can produce a tiny nonzero sample variance.
    if benchmark.nunique() == 1:
        return np.nan

    benchmark_variance = benchmark.var()

    if benchmark_variance == 0:
        return np.nan

    covariance = aligned_returns["etf"].cov(benchmark)

    return covariance / benchmark_variance


def calculate_annualized_excess_return(etf_prices, benchmark_prices):
    """Calculate annualized ETF return minus annualized benchmark return."""
    aligned_prices = pd.concat(
        [etf_prices.rename("etf"), benchmark_prices.rename("benchmark")],
        axis=1,
    ).dropna()

    if len(aligned_prices) < 2:
        return np.nan

    etf_annualized_return = calculate_annualized_return(aligned_prices["etf"])
    benchmark_annualized_return = calculate_annualized_return(
        aligned_prices["benchmark"]
    )

    return etf_annualized_return - benchmark_annualized_return


if __name__ == "__main__":
    sample_dates = pd.date_range("2026-01-01", periods=5, freq="D")
    sample_etf_prices = pd.Series([100, 102, 101, 105, 103], index=sample_dates)
    sample_benchmark_prices = pd.Series([100, 101, 100, 103, 102], index=sample_dates)

    sample_etf_returns = sample_etf_prices.pct_change().dropna()
    sample_benchmark_returns = sample_benchmark_prices.pct_change().dropna()

    print("cumulative_return:", calculate_cumulative_return(sample_etf_prices))
    print("annualized_return:", calculate_annualized_return(sample_etf_prices))
    print(
        "annualized_volatility:",
        calculate_annualized_volatility(sample_etf_returns),
    )
    print("max_drawdown:", calculate_max_drawdown(sample_etf_prices))
    print("sharpe_ratio:", calculate_sharpe_ratio(sample_etf_prices))
    print("beta:", calculate_beta(sample_etf_returns, sample_benchmark_returns))
    print(
        "annualized_excess_return:",
        calculate_annualized_excess_return(
            sample_etf_prices,
            sample_benchmark_prices,
        ),
    )
