"""Stage 5 allocation and shared arithmetic contracts."""
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from scripts.metrics import calculate_cumulative_return, calculate_max_drawdown
from scripts.portfolio import MODEL_ALLOCATIONS, allocation_weights, build_portfolio_returns_and_nav


def sample():
    dates = pd.to_datetime(["2024-01-05", "2024-01-08", "2024-01-09"])
    matrix = pd.DataFrame({"510300": [-0.1, 0.2], "510880": [0.02, -0.04]}, index=dates[1:])
    weights = allocation_weights([("510880", 0.25), ("510300", 0.75)])
    return matrix, weights, dates


def test_locked_allocations():
    assert dict(MODEL_ALLOCATIONS) == {
        "Conservative": (("510880", .5), ("510300", .3), ("512800", .2)),
        "Balanced": (("510300", .4), ("510500", .3), ("512010", .3)),
        "Aggressive": (("588000", .3), ("512480", .3), ("515050", .2), ("159915", .2)),
    }


def test_duplicate_source_entries():
    with pytest.raises(ValueError, match="Duplicate"):
        allocation_weights([("510300", .3), ("510300", .7)])


def test_returns_nav_reordering_and_immutability():
    matrix, weights, dates = sample()
    original = matrix.copy(), weights.copy()
    for frame, vector in [(matrix, weights), (matrix.iloc[:, ::-1], weights.iloc[::-1])]:
        daily, nav = build_portfolio_returns_and_nav(frame, vector, dates)
        assert daily.index.equals(dates[1:]) and nav.index.equals(dates)
        assert nav.iloc[0] == 1
        np.testing.assert_allclose(daily, [-.07, .14], rtol=0, atol=1e-15)
        np.testing.assert_allclose(nav, [1., .93, .93 * 1.14], rtol=0, atol=1e-15)
        assert calculate_max_drawdown(nav) == pytest.approx(-.07)
        assert calculate_cumulative_return(nav) == nav.iloc[-1] - 1
    pd.testing.assert_frame_equal(matrix, original[0])
    pd.testing.assert_series_equal(weights, original[1])


@pytest.mark.parametrize("entries", [
    [("unknown", 1)], [("510300", .99)], [("510300", True)], [("510300", np.bool_(True))],
    [("510300", np.nan)], [("510300", np.inf)], [("510300", "1")],
    [("510300", 1.1), ("510880", -.1)], [(510300, 1)], [],
])
def test_invalid_weights(entries):
    matrix, _, dates = sample()
    with pytest.raises(ValueError):
        build_portfolio_returns_and_nav(matrix, allocation_weights(entries), dates)


@pytest.mark.parametrize("fault", ["duplicate_column", "duplicate_weight", "missing_date", "duplicate_date",
                                   "reversed", "wrong_start", "gap", "nan", "boolean", "loss"])
def test_invalid_matrix_or_price_grid(fault):
    matrix, weights, dates = sample()
    if fault == "duplicate_column":
        matrix.columns = ["510300", "510300"]
    elif fault == "duplicate_weight":
        weights.index = ["510300", "510300"]
    elif fault == "missing_date":
        matrix = matrix.iloc[1:]
    elif fault == "duplicate_date":
        dates = dates.insert(1, dates[1])
    elif fault == "reversed":
        dates = dates[::-1]
    elif fault == "wrong_start":
        dates = dates[1:]
    elif fault == "gap":
        matrix.index = matrix.index + pd.Timedelta(days=1)
    elif fault == "boolean":
        matrix["510300"] = True
    else:
        matrix.iloc[0, 0] = np.nan if fault == "nan" else -1.
    with pytest.raises(ValueError):
        build_portfolio_returns_and_nav(matrix, weights, dates)


def test_import_has_no_project_io(tmp_path):
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, "-B", "-c", "import scripts.portfolio"], cwd=tmp_path,
                            env={**os.environ, "PYTHONPATH": str(root)}, capture_output=True, check=True)
    assert not result.stdout and not result.stderr and not list(tmp_path.iterdir())
