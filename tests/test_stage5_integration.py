"""Isolated candidate serialization and historical checks against independent records."""
from contextlib import closing
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sqlite3
import statistics
from zipfile import ZipFile

import numpy as np
import openpyxl
import pandas as pd
from PIL import Image
import pytest

from scripts import generate_charts as charts


ROOT = Path(__file__).resolve().parents[1]
NB = ROOT / "notebooks/02_analysis_and_output.ipynb"
HISTORICAL_WORKBOOK = ROOT / "tests/fixtures/accepted_stage3b_workbook.xlsx"
HISTORICAL_SHA256 = "fb5527052e902e3941ede15985ba2e3e010e990f9f5f3290676bf5a33f41905c"
SHEETS = ["ETF Pool", "Risk Metrics", "Risk Classification", "Client Suitability", "Suitability Flags",
          "Portfolio Backtest"]
MODELS = ["Conservative", "Balanced", "Aggressive"]
METRICS = ["cumulative_return", "annualized_return", "annualized_volatility", "max_drawdown",
           "sharpe_ratio", "beta", "annualized_excess_return"]


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """Replay current cell sources for inspecting intermediate frames without modifying the notebook."""
    directory = tmp_path_factory.mktemp("stage5-first")
    cells = json.loads(NB.read_text())["cells"]
    namespace = {}
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(ROOT)
        patch.setenv("ETF_STAGE5_OUTPUT_DIR", str(directory))
        for cell in cells:
            if cell["cell_type"] == "code":
                exec(compile("".join(cell["source"]), f"notebook/{cell['id']}", "exec"), namespace)
    return namespace


def report_rows(filename):
    for line in (ROOT / "reports/stage3b" / filename).read_text().splitlines():
        if line.startswith("| "):
            yield [field.strip() for field in line.strip("|").split("|")]


def assert_delta(label, actual, expected):
    diff = float(np.max(np.abs(np.asarray(actual) - np.asarray(expected))))
    print(f"Stage5 delta {label}: {diff:.17g}")
    assert diff <= 1e-12, (label, diff)


def test_archived_results(run):
    rows = list(report_rows("stage3b4-6_final_audit.md"))
    dated = [r for r in rows if r[0] in ("C001", "C002", "C003") and re.fullmatch(r"\d{4}-\d\d-\d\d", r[1])]
    for client in ("C001", "C002", "C003"):
        group = [r for r in dated if r[0] == client]
        dates = pd.to_datetime([r[1] for r in group])
        assert len(dates) == 836 and dates.equals(run["portfolio_nav"].index)
        assert dates[1:].equals(run["portfolio_returns"].index)
        assert_delta(client + " returns", run["portfolio_returns"][client], [float(r[2]) for r in group[1:]])
        assert_delta(client + " NAV", run["portfolio_nav"][client], [float(r[5]) for r in group])
    for label, archive, table in [
        ("client metrics", rows, run["portfolio_metrics"]),
        ("ETF metrics", list(report_rows("stage3b1-3_cross_validation.md")), run["etf_metrics"]),
    ]:
        actual = table.set_index("entity_id")[METRICS]
        # The ETF archive also contains later short-window checks. Use the first full-window table.
        refs = {}
        for row in archive:
            if row[0] in actual.index and row[1] in METRICS:
                refs.setdefault((row[0], row[1]), float(row[2]))
        assert len(refs) == actual.size
        assert_delta(label, [actual.loc[k, m] for k, m in refs], list(refs.values()))


def test_aggressive_c003(run):
    models = run["model_metrics"].set_index("model_portfolio")
    daily = run["model_returns"]["Aggressive"]
    nav = run["comparison_nav"]["Aggressive"]
    clients = run["portfolio_metrics"].set_index("entity_id")
    assert daily.index.equals(run["portfolio_returns"].index) and nav.index.equals(run["portfolio_nav"].index)
    assert daily.iloc[0] == pytest.approx(-.008600320642502013, abs=1e-15, rel=0)
    assert nav.iloc[1] == pytest.approx(.991399679357498, abs=1e-15, rel=0)
    assert_delta("Aggressive/C003 returns", daily, run["portfolio_returns"]["C003"])
    assert_delta("Aggressive/C003 NAV", nav, run["portfolio_nav"]["C003"])
    assert_delta("Aggressive/C003 metrics", models.loc["Aggressive", METRICS].to_numpy(float),
                 clients.loc["C003", METRICS].to_numpy(float))
    assert nav.iloc[-1] - 1 == models.loc["Aggressive", "cumulative_return"]


def test_independent_models_and_benchmark(run):
    # Separate read of persisted closes, scalar weighted sums and scalar NAV recurrence.
    db = ROOT / "data/db/etf_prices.db"
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        prices = pd.read_sql_query("SELECT date,etf_code,close FROM etf_price", conn).pivot(
            index="date", columns="etf_code", values="close").sort_index()
    dates = pd.to_datetime(prices.index)
    nav_frame, returns, results = run["comparison_nav"], run["model_returns"], run["model_metrics"]
    assert nav_frame.index.equals(dates) and returns.index.equals(dates[1:])
    assert nav_frame.shape == (836, 4) and returns.shape == (835, 3)
    assert list(nav_frame) == MODELS + ["Benchmark (510300)"] and list(results.model_portfolio) == MODELS
    assert list(dates[[0, 1, -1]]) == list(pd.to_datetime(["2023-01-03", "2023-01-04", "2026-06-18"]))
    assert nav_frame.iloc[0].eq(1.0).all()
    bench = prices["510300"].tolist()
    bench_returns = [(b - a) / a for a, b in zip(bench, bench[1:])]
    compounded = [1.]
    for daily in bench_returns:
        compounded.append(compounded[-1] * (1 + daily))
    assert_delta("benchmark independently compounded", nav_frame.iloc[:, -1], compounded)
    alt = np.r_[1., (1 + run["benchmark_returns"]).cumprod().to_numpy()]
    assert_delta("benchmark compound same returns", nav_frame.iloc[:, -1], alt)
    print("Stage5 benchmark cumulative:", bench[-1] / bench[0] - 1)
    for model, holdings in run["MODEL_ALLOCATIONS"].items():
        history = [(prices[t].tolist(), w) for t, w in holdings]
        daily = [math.fsum(w * (p[i] - p[i-1]) / p[i-1] for p, w in history) for i in range(1, len(dates))]
        levels = [1.]
        for change in daily:
            levels.append(levels[-1] * (1 + change))
        assert_delta(model + " independent returns", returns[model], daily)
        assert_delta(model + " independent NAV", nav_frame[model], levels)
        annual = levels[-1] ** (252 / len(daily)) - 1
        vol = statistics.stdev(daily) * math.sqrt(252)
        peak = 1.
        drawdown = 0.
        for value in levels:
            peak = max(peak, value)
            drawdown = min(drawdown, value / peak - 1)
        expected = [levels[-1] - 1, annual, vol, drawdown, (annual - .02) / vol,
                    statistics.covariance(daily, bench_returns) / statistics.variance(bench_returns),
                    annual - ((bench[-1] / bench[0]) ** (252 / len(daily)) - 1)]
        assert_delta(model + " independent metrics", results.set_index("model_portfolio").loc[model], expected)
        assert results.set_index("model_portfolio").loc[model, "cumulative_return"] == nav_frame[model].iloc[-1] - 1


def test_benchmark_rejects_mismatched_dates(run):
    nav, daily = run["portfolio_nav"]["C003"], run["portfolio_returns"]["C003"]
    for levels, changes in [(nav.iloc[1:], daily), (nav, daily.iloc[:-1])]:
        with pytest.raises(ValueError, match="dates"):
            run["portfolio_measures"](levels, changes)


def test_active_workbook_matches_registered_snapshot():
    active = charts.WORKBOOK.read_bytes()
    assert charts._verified_snapshot(active).sha256 == sha256(active).hexdigest()


def test_six_sheet_workbook_preserves_historical_results(run):
    path = run["export_path"]
    assert path.name == charts.WORKBOOK.name and path.parent != charts.WORKBOOK.parent
    assert sha256(HISTORICAL_WORKBOOK.read_bytes()).hexdigest() == HISTORICAL_SHA256
    with closing(openpyxl.load_workbook(HISTORICAL_WORKBOOK, read_only=True)) as historical:
        assert historical.sheetnames == SHEETS[:5]
    # Worksheet XML equality covers every old cell, style index, pane, filter, width, height and key.
    with ZipFile(HISTORICAL_WORKBOOK) as old, ZipFile(path) as new:
        for number in range(1, 6):
            part = f"xl/worksheets/sheet{number}.xml"
            assert new.read(part) == old.read(part)
        assert new.read("xl/styles.xml") == old.read("xl/styles.xml")
    with closing(openpyxl.load_workbook(path)) as book:
        assert book.sheetnames == SHEETS
        assert [(book[s].max_row, book[s].max_column) for s in SHEETS] == [
            (11, 4), (14, 10), (11, 8), (6, 4), (11, 17), (4, 8)]
        sheet = book[SHEETS[-1]]
        assert sheet.freeze_panes == "A2" and sheet.auto_filter.ref == "A1:H4"
        assert [c.value for c in sheet[1]] == ["model_portfolio", *METRICS]
        assert all(c.font.bold and c.font.name == "Arial" and c.font.sz == 11 for c in sheet[1])
        saved = []
        for row, model in zip(list(sheet.rows)[1:], MODELS, strict=True):
            assert row[0].value == model and row[0].data_type == "s"
            for key, cell in zip(METRICS, row[1:], strict=True):
                assert cell.data_type == "n" and cell.font.name == "Arial" and cell.font.sz == 11
                assert cell.number_format == ("0.0000" if key in ("beta", "sharpe_ratio") else "0.00%")
            assert row[4].value < 0
            saved.append([c.value for c in row[1:]])
        assert_delta("Excel round-trip", saved, run["model_metrics"][METRICS])


def test_chart_artists_and_export(run):
    frame, figure = run["comparison_nav"], run["nav_figure"]
    ax = figure.axes[0]
    assert len(ax.lines) == 4 and ax.get_xlabel() and ax.get_ylabel()
    assert list(frame) == [line.get_label() for line in ax.lines]
    for line, name, color, style, width in zip(ax.lines, frame, ["#A7ADB3", "#365B7D", "#79464B", "#333333"],
                                               ["-.", "-", ":", "--"], [1.8, 1.8, 2.1, 1.5], strict=True):
        assert pd.DatetimeIndex(line.get_xdata()).equals(frame.index)
        np.testing.assert_array_equal(line.get_ydata(), frame[name])
        assert (line.get_color(), line.get_linestyle(), line.get_linewidth()) == (color, style, width)
    text = " ".join(t.get_text() for t in figure.texts)
    assert all(t in text for t in ("Historical Model Portfolio NAV", "2023-01-03", "2026-06-18", "HFQ", "Source"))
    assert [t.get_text() for t in figure.legends[0].texts] == list(frame)
    assert list(figure.get_size_inches()) == [10.6, 6.7]
    with Image.open(run["chart_path"]) as image:
        assert (image.format, image.size) == ("PNG", (3180, 2010))
        assert image.info["dpi"] == pytest.approx((300, 300), abs=.01)
        image.verify()


def export_again(run, directory):
    scope = {**run, "requested_directory": str(directory)}
    export_cell = json.loads(NB.read_text())["cells"][-1]
    exec("".join(export_cell["source"]), scope)
    return scope


def test_repeated_serialization(run, tmp_path):
    second = export_again(run, tmp_path)
    with ZipFile(run["export_path"]) as a, ZipFile(second["export_path"]) as b:
        assert a.namelist() == b.namelist()
        different = [name for name in a.namelist() if a.read(name) != b.read(name)]
        assert set(different) <= {"docProps/core.xml"}
        print("Stage5 repeated XLSX differing members:", different)
        print("Stage5 repeated XLSX zip timestamps changed:", any(
            a.getinfo(name).date_time != b.getinfo(name).date_time for name in a.namelist()))
    assert run["chart_path"].read_bytes() == second["chart_path"].read_bytes()


def test_candidate_path_and_no_overwrite(run, tmp_path):
    guard = run["candidate_paths"]
    default = ROOT / "output/stage5_candidate"
    if any((default / name).exists() for name in (charts.WORKBOOK.name, "portfolio_nav_curve.png")):
        with pytest.raises(FileExistsError):
            guard()
    else:
        assert guard() == (default / charts.WORKBOOK.name, default / "portfolio_nav_curve.png")
    for directory in [ROOT, charts.WORKBOOK.parent, ROOT / "output/charts"]:
        with pytest.raises(ValueError, match="Unsafe"):
            guard(directory)
    (tmp_path / charts.WORKBOOK.name).symlink_to(charts.WORKBOOK)
    with pytest.raises(FileExistsError):
        guard(tmp_path)
    before = [p.read_bytes() for p in (run["export_path"], run["chart_path"])]
    with pytest.raises(FileExistsError):
        export_again(run, run["export_path"].parent)
    assert [p.read_bytes() for p in (run["export_path"], run["chart_path"])] == before


@pytest.mark.parametrize("failure", ["invalid", "corrupt"])
def test_invalid_candidate_never_delivered(run, tmp_path, monkeypatch, failure):
    active = charts.WORKBOOK.read_bytes()
    before_digest = sha256(active).hexdigest()
    assert charts._verified_snapshot(active).sha256 == before_digest
    scope = run.copy()
    if failure == "invalid":
        scope["model_metrics"] = run["model_metrics"].copy()
        scope["model_metrics"].loc[0, "beta"] = np.nan
    else:
        original = openpyxl.load_workbook

        def corrupt(path, **kwargs):
            book = original(path)
            book["Portfolio Backtest"]["B2"] = 42.
            book.save(path)
            book.close()
            return original(path, **kwargs)

        monkeypatch.setattr(openpyxl, "load_workbook", corrupt)
    with pytest.raises(ValueError, match="missing values|numeric value mismatch"):
        export_again(scope, tmp_path)
    assert not list(tmp_path.iterdir())
    assert sha256(charts.WORKBOOK.read_bytes()).hexdigest() == before_digest
