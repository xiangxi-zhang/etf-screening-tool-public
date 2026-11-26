"""Stage 3A contracts. Known violations intentionally run as ordinary tests."""

import copy
import math
from itertools import permutations

import numpy as np
import pandas as pd
import pytest

from scripts import suitability as rules


# Each row specifies the rating below the snap region, at the boundary,
# and above the snap region. One machine step and 5e-13 are inside it.
@pytest.mark.parametrize("classify,edge,below,on,above", [
    (rules.classify_volatility, .05, 1, 2, 2),
    (rules.classify_volatility, .10, 2, 3, 3),
    (rules.classify_volatility, .20, 3, 4, 4),
    (rules.classify_volatility, .30, 4, 4, 5),
    (rules.classify_drawdown, .05, 1, 2, 2),
    (rules.classify_drawdown, .10, 2, 3, 3),
    (rules.classify_drawdown, .20, 3, 4, 4),
    (rules.classify_drawdown, .35, 4, 4, 5),
])
def test_rating_boundary(classify, edge, below, on, above):
    samples = [
        (edge - 2e-12, below), (edge - 5e-13, on),
        (math.nextafter(edge, 0), on), (edge, on),
        (math.nextafter(edge, 1), on), (edge + 5e-13, on),
        (edge + 2e-12, above),
    ]
    for value, expected in samples:
        result = classify(value)
        assert type(result) is int and result == expected
        if classify is rules.classify_drawdown:
            assert classify(-value) == expected


def test_snap_uses_absolute_tolerance_only():
    assert rules._snap_to_boundary(.10 - 5e-13, [.05, .10]) == .10
    outside = 1000 + 1e-8
    assert rules._snap_to_boundary(outside, [1000]) == outside


@pytest.mark.parametrize("classify", [rules.classify_volatility, rules.classify_drawdown])
@pytest.mark.parametrize("value", [True, False, np.bool_(True), np.bool_(False)],
                         ids=["bool-true", "bool-false", "numpy-true", "numpy-false"])
def test_rating_rejects_boolean(classify, value):
    with pytest.raises(TypeError):
        classify(value)


@pytest.mark.parametrize("classify", [rules.classify_volatility, rules.classify_drawdown])
@pytest.mark.parametrize("value", [None, "0.20", pd.NA, np.complex128(.12 + .16j), np.array(.20)],
                         ids=["none", "string", "pandas-NA", "complex", "0d-array"])
def test_rating_requires_real_scalar(classify, value):
    with pytest.raises(TypeError):
        classify(value)


@pytest.mark.parametrize("classify", [rules.classify_volatility, rules.classify_drawdown])
@pytest.mark.parametrize("value", [np.nan, math.inf, -math.inf])
def test_rating_rejects_nonfinite(classify, value):
    with pytest.raises(ValueError):
        classify(value)


@pytest.mark.parametrize("value", [-.01, -5e-13])
def test_negative_volatility(value):
    with pytest.raises(ValueError):
        rules.classify_volatility(value)


@pytest.mark.parametrize("value", [-1.01, 1.01, np.int64(np.iinfo(np.int64).min)])
def test_drawdown_magnitude_cannot_exceed_one(value):
    with pytest.raises(ValueError):
        rules.classify_drawdown(value)


def test_float32_volatility_honors_actual_value_outside_tolerance():
    value = np.float32(.30)
    assert float(value) > .30 + 1e-12
    assert rules.classify_volatility(value) == 5


def test_float32_weight_honors_actual_value_outside_tolerance():
    weight = np.float32(.40)
    assert float(weight) > .40 + 1e-12
    assert rules.check_single_concentration(weight) is True


@pytest.mark.parametrize("vol,dd,expected", [
    (0, 0, 1), (.25, -.28, 4), (.15, -.40, 5), (.31, .15, 5),
    (np.float64(.09), np.int64(-1), 5), (np.int32(1), .02, 5),
    (pd.Series([.05], dtype="Float64").iat[0], -.01, 2),
])
def test_combined_rating(vol, dd, expected):
    result = rules.classify_etf_risk(vol, dd)
    assert type(result) is int and result == expected


@pytest.mark.parametrize("vol,dd,error", [
    (None, .1, TypeError), (.1, None, TypeError),
    (-.1, .1, ValueError), (.1, -1.01, ValueError),
])
def test_combined_propagates_component_error(vol, dd, error):
    with pytest.raises(error):
        rules.classify_etf_risk(vol, dd)


@pytest.mark.parametrize("label,expected", [
    ("C1", 1), ("C2", 2), ("C3", 3), ("C4", 4), ("C5", 5), (np.str_("C3"), 3),
])
def test_client_label(label, expected):
    result = rules.parse_client_risk_level(label)
    assert type(result) is int and result == expected


@pytest.mark.parametrize("label", ["C0", "C6", "R2", "X2", "C02", "c2", " C2", "C2 ", ""])
def test_unknown_label(label):
    with pytest.raises(ValueError):
        rules.parse_client_risk_level(label)


@pytest.mark.parametrize("value", [None, 2, 2., np.nan, True, np.bool_(False), pd.NA])
def test_nonstring_label(value):
    with pytest.raises(TypeError):
        rules.parse_client_risk_level(value)


# Columns C1..C5, rows R1..R5. The oracle is a literal business truth table.
MISMATCH = [
    [False, False, False, False, False],
    [True, False, False, False, False],
    [True, True, False, False, False],
    [True, True, True, False, False],
    [True, True, True, True, False],
]


@pytest.mark.parametrize("product", range(1, 6))
@pytest.mark.parametrize("client", range(1, 6))
def test_mismatch_matrix(product, client):
    assert rules.check_risk_mismatch(product, client) is MISMATCH[product-1][client-1]


def test_numpy_integer_mismatch():
    assert rules.check_risk_mismatch(np.int64(5), np.int32(2)) is True


@pytest.mark.parametrize("bad,error", [(0, ValueError), (6, ValueError), ("R2", TypeError),
                                      ("C2", TypeError), (2., TypeError), (True, TypeError),
                                      (np.bool_(True), TypeError), (None, TypeError),
                                      (pd.NA, TypeError), (np.nan, TypeError)])
@pytest.mark.parametrize("side", ["product", "client"])
def test_invalid_mismatch(bad, error, side):
    args = (bad, 2) if side == "product" else (2, bad)
    with pytest.raises(error):
        rules.check_risk_mismatch(*args)


@pytest.mark.parametrize("weight,expected", [
    (0, False), (.25, False), (np.float32(.5), True), (.40, False),
    (math.nextafter(.40, 0), False), (math.nextafter(.40, 1), False),
    (.40 - 2e-12, False), (.40 + 5e-13, False), (.40 + 2e-12, True), (1, True),
])
def test_single_weight(weight, expected):
    assert rules.check_single_concentration(weight) is expected


INVALID_WEIGHTS = [
    (-.01, ValueError), (1.01, ValueError), (np.nan, ValueError),
    (math.inf, ValueError), (-math.inf, ValueError), (None, TypeError),
    ("0.4", TypeError), (True, TypeError), (np.bool_(True), TypeError), (pd.NA, TypeError),
]


@pytest.mark.parametrize("weight,error", INVALID_WEIGHTS)
def test_invalid_single_weight(weight, error):
    with pytest.raises(error):
        rules.check_single_concentration(weight)


@pytest.mark.parametrize("holdings,expected", [
    ([(3, 1)], False), ([(4, .29), (1, .71)], False),
    ([(4, .30), (3, .70)], False), ([(5, .31), (1, .69)], True),
    ([(4, .2), (5, .1), (2, .7)], False),
    ([[4, .20], [5, .15], [2, .65]], True),
    ([(4, .30 + 5e-13), (2, .70 - 5e-13)], False),
    ([(4, .30 + 2e-12), (2, .70 - 2e-12)], True),
    ([(4, .30 - 2e-12), (2, .70 + 2e-12)], False),
    (((np.int64(5), np.float64(1.0)),), True), ([(5, 0), (2, 1)], False),
])
def test_high_risk_exposure(holdings, expected):
    snapshot = copy.deepcopy(holdings)
    assert rules.check_high_risk_concentration(holdings) is expected
    assert holdings == snapshot
    for ordering in permutations(holdings):
        assert rules.check_high_risk_concentration(ordering) is expected


@pytest.mark.parametrize("delta,accepted", [(-2e-12, False), (-5e-13, True),
                                           (5e-13, True), (2e-12, False)])
def test_complete_portfolio_weight(delta, accepted):
    holdings = [(1, .5), (2, .5 + delta)]
    if accepted:
        assert rules.check_high_risk_concentration(holdings) is False
    else:
        with pytest.raises(ValueError):
            rules.check_high_risk_concentration(holdings)


@pytest.mark.parametrize("holdings,error", [
    ([], ValueError), (None, TypeError), ({(1, 1)}, TypeError), ("portfolio", TypeError),
    ([4], TypeError), ([(4,)], ValueError), ([(4, .5, "id")], ValueError),
    ([(0, 1)], ValueError), ([(6, 1)], ValueError), ([(4., 1)], TypeError),
    ([(None, 1)], TypeError), ([(True, 1)], TypeError), ([(np.bool_(True), 1)], TypeError),
    ([(4, .2), (2, .7)], ValueError), ([(4, .5), (2, .6)], ValueError),
])
def test_invalid_portfolio(holdings, error):
    with pytest.raises(error):
        rules.check_high_risk_concentration(holdings)


@pytest.mark.parametrize("level", [2, 5])
@pytest.mark.parametrize("weight,error", INVALID_WEIGHTS)
def test_every_portfolio_weight_is_validated(level, weight, error):
    with pytest.raises(error):
        rules.check_high_risk_concentration([(level, weight)])


def test_integrated_screening():
    product = rules.classify_etf_risk(.25, -.28)
    ceiling = rules.parse_client_risk_level("C2")
    assert (product, ceiling) == (4, 2)
    assert rules.check_risk_mismatch(product, ceiling) is True
    assert rules.check_single_concentration(.50) is True
    assert rules.check_high_risk_concentration([(product, .50), (2, .50)]) is True
