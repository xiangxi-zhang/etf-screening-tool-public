"""
Rule-based ETF risk classification and suitability screening.

This module converts quantitative risk measures into
project-defined risk ratings and suitability flags.
"""

import math
from numbers import Integral, Real
from typing import NamedTuple


SINGLE_WEIGHT_LIMIT = 0.40
HIGH_RISK_LIMIT = 0.30


def _snap_to_boundary(value, boundaries):
    """Snap values within an absolute tolerance of 1e-12
    to the corresponding boundary.
    """
    # Use the same precision for isclose and the caller's final comparison.
    value = float(value)
    for boundary in boundaries:
        if math.isclose(
            value,
            boundary,
            rel_tol=0.0,
            abs_tol=1e-12
        ):
            return boundary

    return value


def classify_volatility(volatility):
    """Classify annualized volatility into risk levels 1-5.

    Input:
        Annualized volatility expressed as a decimal.

    Returns:
        int: Risk level from 1 to 5.

    Rating boundaries:
        R1: [0, 0.05)
        R2: [0.05, 0.10)
        R3: [0.10, 0.20)
        R4: [0.20, 0.30]
        R5: (0.30, infinity)

    Raises:
        ValueError: If volatility is non-finite or negative.
        TypeError: If the input is not a supported numeric type.
    """
    if isinstance(volatility, bool) or not isinstance(volatility, Real):
        raise TypeError("Volatility must be a real number.")

    if not math.isfinite(volatility) or volatility < 0:
        raise ValueError(
            "Volatility must be finite and non-negative."
        )

    volatility = _snap_to_boundary(
        volatility,
        [0.05, 0.10, 0.20, 0.30]
    )

    if volatility < 0.05:
        return 1
    elif volatility < 0.10:
        return 2
    elif volatility < 0.20:
        return 3
    elif volatility <= 0.30:
        return 4
    else:
        return 5


def classify_drawdown(max_drawdown):
    """Classify maximum drawdown into risk levels 1-5.

    Input:
        Maximum drawdown expressed as a decimal.
        Its absolute magnitude is used for classification.

    Returns:
        int: Risk level from 1 to 5.

    Rating boundaries:
        R1: [0, 0.05)
        R2: [0.05, 0.10)
        R3: [0.10, 0.20)
        R4: [0.20, 0.35]
        R5: (0.35, 1.0]

    Raises:
        ValueError: If drawdown is non-finite or exceeds
            100% in absolute magnitude.
        TypeError: If the input is not a supported numeric type.
    """
    if isinstance(max_drawdown, bool) or not isinstance(max_drawdown, Real):
        raise TypeError("Maximum drawdown must be a real number.")

    # Integers are finite, including values too large to convert to float.
    if not isinstance(max_drawdown, Integral) and not math.isfinite(max_drawdown):
        raise ValueError("Maximum drawdown must be finite.")

    if not -1 <= max_drawdown <= 1:
        raise ValueError("Maximum drawdown cannot exceed 100%.")

    drawdown = _snap_to_boundary(
        abs(max_drawdown),
        [0.05, 0.10, 0.20, 0.35]
    )

    if drawdown < 0.05:
        return 1
    elif drawdown < 0.10:
        return 2
    elif drawdown < 0.20:
        return 3
    elif drawdown <= 0.35:
        return 4
    else:
        return 5


def classify_etf_risk(volatility, max_drawdown):
    """Return the higher of the two risk ratings.

    Inputs:
        volatility: Annualized volatility as a decimal.
        max_drawdown: Maximum drawdown as a decimal.

    Returns:
        int: Final ETF risk level from 1 to 5.

    Invalid inputs are rejected by the individual
    classification functions.
    """
    volatility_rating = classify_volatility(volatility)
    drawdown_rating = classify_drawdown(max_drawdown)

    return max(volatility_rating, drawdown_rating)


def parse_client_risk_level(client_risk_level):
    """Convert a client risk label into an integer level.

    Inputs:
        client_risk_level: String label from C1 to C5.

    Returns:
        int: Maximum acceptable product risk level.

    Raises:
        TypeError: If the input is not a string.
        ValueError: If the label is not C1-C5.
    """
    if not isinstance(client_risk_level, str):
        raise TypeError("Client risk level must be a string.")

    risk_mapping = {
        "C1": 1,
        "C2": 2,
        "C3": 3,
        "C4": 4,
        "C5": 5
    }

    if client_risk_level not in risk_mapping:
        raise ValueError("Client risk level must be C1-C5.")

    return risk_mapping[client_risk_level]


def check_risk_mismatch(product_risk_level, client_risk_level):
    """Check whether product risk exceeds client risk tolerance.

    Both inputs must be integer risk levels from 1 to 5.

    Returns:
        bool: True if product risk exceeds client risk tolerance.

    Raises:
        TypeError: If either risk level is not an integer.
        ValueError: If either risk level is outside 1-5.
    """
    if isinstance(product_risk_level, bool) or not isinstance(
        product_risk_level, Integral
    ):
        raise TypeError("Product risk level must be an integer.")

    if isinstance(client_risk_level, bool) or not isinstance(
        client_risk_level, Integral
    ):
        raise TypeError("Client risk level must be an integer.")

    if product_risk_level not in (1, 2, 3, 4, 5):
        raise ValueError("Product risk level must be between 1 and 5.")

    if client_risk_level not in (1, 2, 3, 4, 5):
        raise ValueError("Client risk level must be between 1 and 5.")

    return bool(product_risk_level > client_risk_level)


def check_single_concentration(holding_weight):
    """Check whether a single ETF exceeds the 40% weight limit.

    The holding weight must be a finite real number
    expressed as a decimal between 0 and 1.

    Returns:
        bool: True if weight exceeds 0.40 after tolerance handling.

    Raises:
        TypeError: If weight is not a supported real number.
        ValueError: If weight is non-finite or outside [0, 1].
    """
    if isinstance(holding_weight, bool) or not isinstance(
        holding_weight, Real
    ):
        raise TypeError("Holding weight must be a real number.")

    if not math.isfinite(holding_weight):
        raise ValueError("Holding weight must be finite.")

    if not 0 <= holding_weight <= 1:
        raise ValueError("Holding weight must be between 0 and 1.")

    holding_weight = _snap_to_boundary(
        holding_weight,
        [SINGLE_WEIGHT_LIMIT]
    )

    return bool(holding_weight > SINGLE_WEIGHT_LIMIT)


def check_high_risk_concentration(holdings):
    """Check whether combined R4/R5 exposure exceeds 30%.

    Inputs:
        holdings: A list or tuple of (risk_level, weight)
            records belonging to one complete client portfolio.

    Returns:
        bool: True if combined R4/R5 weight exceeds 0.30
            after tolerance handling.

    Raises:
        TypeError: If inputs have unsupported types.
        ValueError: If records, ratings, weights, or total
            portfolio weight are invalid.

    Client grouping and duplicate ETF validation are
    the caller's responsibility.
    """
    return _evaluate_exposure(holdings)[1]


def _evaluate_exposure(holdings):
    """Return raw R4/R5 exposure and the decision after boundary handling."""
    if not isinstance(holdings, (list, tuple)):
        raise TypeError("Holdings must be a list or tuple.")

    if not holdings:
        raise ValueError("Holdings cannot be empty.")

    all_weights = []
    high_risk_weights = []

    for holding in holdings:
        if not isinstance(holding, (list, tuple)):
            raise TypeError("Each holding must be a list or tuple.")

        if len(holding) != 2:
            raise ValueError("Each holding must contain a risk level and weight.")

        risk_level, weight = holding

        if isinstance(risk_level, bool) or not isinstance(
            risk_level, Integral
        ):
            raise TypeError("Product risk level must be an integer.")

        if risk_level not in (1, 2, 3, 4, 5):
            raise ValueError("Product risk level must be between 1 and 5.")

        if isinstance(weight, bool) or not isinstance(weight, Real):
            raise TypeError("Holding weight must be a real number.")

        if not math.isfinite(weight):
            raise ValueError("Holding weight must be finite.")

        if not 0 <= weight <= 1:
            raise ValueError("Holding weight must be between 0 and 1.")

        all_weights.append(weight)

        if risk_level >= 4:
            high_risk_weights.append(weight)

    total_weight = math.fsum(all_weights)

    if not math.isclose(
        total_weight,
        1.0,
        rel_tol=0.0,
        abs_tol=1e-12
    ):
        raise ValueError("Total portfolio weight must equal 1.0.")

    high_risk_weight = math.fsum(high_risk_weights)

    decision_weight = _snap_to_boundary(high_risk_weight, [HIGH_RISK_LIMIT])
    return high_risk_weight, bool(decision_weight > HIGH_RISK_LIMIT)


class HoldingEvaluation(NamedTuple):
    ticker: str
    level: int
    weight: float
    mismatch: bool
    concentration: bool


class ClientEvaluation(NamedTuple):
    ceiling: int
    active: tuple[HoldingEvaluation, ...]
    exposure: float
    exposure_flag: bool
    concentration_limit: float = SINGLE_WEIGHT_LIMIT
    exposure_limit: float = HIGH_RISK_LIMIT


def evaluate_client_holdings(client_risk_level, holdings):
    """Screen one complete allocation of (six-digit ticker, level, weight) records."""
    if not isinstance(holdings, (list, tuple)):
        raise TypeError("Identified holdings must be a list or tuple.")
    seen = set()
    level_weights = []
    for record in holdings:
        if not isinstance(record, (list, tuple)) or len(record) != 3:
            raise ValueError("Expected a (ticker, level, weight) holding.")
        ticker, level, weight = record
        if not isinstance(ticker, str) or not (
            len(ticker) == 6 and ticker.isascii() and ticker.isdigit()
        ):
            raise ValueError(f"Invalid ETF ticker: {ticker!r}")
        if ticker in seen:
            raise ValueError(f"Duplicate ETF ticker: {ticker}")
        seen.add(ticker)
        level_weights.append((level, weight))

    exposure, flagged = _evaluate_exposure(level_weights)
    ceiling = parse_client_risk_level(client_risk_level)
    active = tuple(
        HoldingEvaluation(ticker, level, weight, check_risk_mismatch(level, ceiling),
                          check_single_concentration(weight))
        for ticker, level, weight in holdings if weight > 0
    )
    return ClientEvaluation(ceiling, active, exposure, flagged)
