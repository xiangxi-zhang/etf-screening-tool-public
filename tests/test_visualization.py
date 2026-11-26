"""Stage 4 contract, artist and publication regressions on accepted and controlled inputs."""

from hashlib import sha256
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd
import pytest
import yaml
from matplotlib.colors import to_hex
from matplotlib.figure import Figure
from matplotlib.markers import MarkerStyle
from openpyxl import load_workbook
from PIL import Image

from scripts import generate_charts as charts
from scripts import visualization as viz


@pytest.fixture
def inputs():
    sheets = charts.read_tables(charts.WORKBOOK, [charts.METRICS, charts.CLASS, charts.FLAGS])
    source = charts.read_tables(charts.ORIGINAL, [charts.SOURCE])
    return [sheets[charts.METRICS], sheets[charts.CLASS], sheets[charts.FLAGS], source[charts.SOURCE]]


@pytest.fixture
def frames(inputs):
    return charts.prepare_data(*inputs)


def test_accepted_business_records(inputs, frames):
    metrics, _, _, _ = inputs
    etfs, classifications, holdings = frames
    assert metrics.entity_type.value_counts().to_dict() == {"ETF": 10, "Portfolio": 3}
    assert etfs.entity_type.eq("ETF").all()
    assert len(etfs) == len(classifications) == etfs.entity_id.nunique() == classifications.etf_code.nunique() == 10
    assert set(etfs.entity_id) == set(classifications.etf_code)
    assert len(holdings) == 10
    assert holdings.groupby("client_id").size().to_dict() == {"C001": 3, "C002": 3, "C003": 4}
    assert holdings.groupby("client_id").risk_mismatch_flag.sum().to_dict() == {"C001": 3, "C002": 2, "C003": 0}
    assert holdings.groupby("client_id").max_allowed_risk.first().tolist() == ["R2", "R4", "R5"]
    mismatches = holdings[holdings.risk_mismatch_flag]
    assert sorted(mismatches.loc[mismatches.client_id == "C001", "risk_gap"]) == [1, 1, 3]
    assert mismatches.loc[mismatches.client_id == "C002", "risk_gap"].tolist() == [1, 1]
    c = holdings.loc[holdings.client_id == "C003"]
    assert c.etf_risk_level.eq("R5").all() and c.high_risk_exposure_flag.all()


def test_string_and_nullable_boolean_dtypes(inputs):
    inputs[0]["entity_id"] = inputs[0].entity_id.astype("string")
    inputs[1]["etf_code"] = inputs[1].etf_code.astype(object)
    inputs[2]["risk_mismatch_flag"] = inputs[2].risk_mismatch_flag.astype("boolean")
    assert len(charts.prepare_data(*inputs)[0]) == 10


@pytest.mark.parametrize("index,field,value,error", [
    (0, "entity_id", 510300, "entity_id"),
    (0, "entity_id", " 510300", "entity_id"),
    (0, "entity_id", "５１０３００", "entity_id"),
    (0, "entity_id", None, "missing"),
    (0, "entity_type", "etf", "entity_type"),
    (0, "annualized_return", np.inf, "non-finite"),
    (0, "annualized_volatility", -0.01, "negative"),
    (0, "max_drawdown", -1.001, "max_drawdown"),
    (1, "max_drawdown", 0.01, "max_drawdown"),
    (1, "annualized_volatility", 0.123456, "disagrees"),
    (1, "max_drawdown", -0.123456, "disagrees"),
    (1, "etf_code", "999999", "ETF join.*missing.*unexpected"),
    (1, "etf_code", None, "missing"),
    (1, "final_risk_rating", "R6", "final_risk_rating"),
    (2, "etf_risk_level", "R4", "ETF rating disagrees"),
    (2, "etf_risk_level", "r5", "etf_risk_level"),
    (2, "max_allowed_risk", "R3", "inconsistent max_allowed_risk"),
    (2, "client_risk_level", "C6", "client_risk_level"),
    (2, "holding_weight", 0.0, "positive"),
    (2, "holding_weight", np.nan, "missing"),
    (2, "risk_mismatch_flag", False, "C001.*512480.*R5.*R2.*3.*False"),
    (3, "client_id", None, "missing"),
    (3, "ticker", "999999", "original ticker"),
    (3, "holding_weight", -0.01, "invalid holding_weight"),
    (3, "holding_weight", 0.1, "total differs"),
    (3, "client_name", "Other", "inconsistent client_name"),
])
def test_invalid_fields(inputs, index, field, value, error):
    frame = inputs[index]
    if isinstance(value, int) and not isinstance(value, bool):
        frame[field] = frame[field].astype(object)
    frame.at[0, field] = value
    with pytest.raises(ValueError, match=error):
        charts.prepare_data(*inputs)


@pytest.mark.parametrize("value", ["R2 ", "r2", "C2", "R02", None])
def test_strict_ceiling_even_when_consistent_within_client(inputs, value):
    flags = inputs[2]
    flags.loc[flags.client_id == "C001", "max_allowed_risk"] = value
    with pytest.raises(ValueError, match="max_allowed_risk"):
        charts.prepare_data(*inputs)


@pytest.mark.parametrize("field", charts.BOOL_FIELDS)
@pytest.mark.parametrize("representation", ["text", "integer", "null", "object"])
def test_flag_values_and_dtype_are_strict(inputs, field, representation):
    flags = inputs[2]
    if representation == "null":
        flags[field] = flags[field].astype("boolean")
        flags.at[0, field] = pd.NA
    else:
        dtype = {"text": "string", "integer": int, "object": object}[representation]
        flags[field] = flags[field].astype(dtype)
    with pytest.raises(ValueError, match=field):
        charts.prepare_data(*inputs)


@pytest.mark.parametrize("index,field", [(0, "entity_type"), (1, "etf_code"),
                                         (2, "max_allowed_risk"), (3, "ticker")])
def test_missing_schema(inputs, index, field):
    inputs[index] = inputs[index].drop(columns=field)
    with pytest.raises(ValueError, match=f"missing fields.*{field}"):
        charts.prepare_data(*inputs)


@pytest.mark.parametrize("index", [0, 1, 2, 3])
def test_duplicate_keys_including_duplicates_on_either_side_of_join(inputs, index):
    frame = inputs[index]
    inputs[index] = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate key"):
        charts.prepare_data(*inputs)


def test_missing_etf_row(inputs):
    inputs[1] = inputs[1].iloc[1:]
    with pytest.raises(ValueError, match="expected 10 ETFs, found 9"):
        charts.prepare_data(*inputs)


def test_changed_holding_identity_reports_both_directions(inputs):
    inputs[3].at[0, "ticker"] = "510500"
    with pytest.raises(ValueError, match=r"missing.*C001.*510500.*unexpected.*C001.*512480"):
        charts.prepare_data(*inputs)


def test_zero_weight_exclusion_occurs_after_key_validation(inputs):
    zero = inputs[3].iloc[[0]].assign(ticker="510500", holding_weight=0.0)
    inputs[3] = pd.concat([inputs[3], zero], ignore_index=True)
    assert len(charts.prepare_data(*inputs)[2]) == 10
    inputs[3].at[10, "ticker"] = "512480"
    with pytest.raises(ValueError, match="Sheet1 duplicate key"):
        charts.prepare_data(*inputs)


@pytest.mark.parametrize("cell,value", [("I2", "TRUE"), ("K2", 1), ("N2", None),
                                        ("E2", 512480), ("G2", "=1/4")])
def test_native_excel_representations_fail_before_publication(tmp_path, monkeypatch, cell, value):
    path = tmp_path / "invalid.xlsx"
    book = load_workbook(charts.WORKBOOK)
    book[charts.FLAGS][cell].value = value
    book.save(path)
    book.close()
    # Give only this test's malformed workbook a known identity so its native cells reach the reader.
    fixture_snapshot = charts.ACCEPTED_V1._replace(sha256=sha256(path.read_bytes()).hexdigest())
    monkeypatch.setattr(charts, "ACCEPTED_V1", fixture_snapshot)
    out = tmp_path / "charts"
    with pytest.raises(ValueError, match="expected native Excel"):
        charts.generate_charts(workbook=path, output=out)
    assert not out.exists()


def marker_vertices(symbol):
    marker = MarkerStyle(symbol)
    return marker.get_path().transformed(marker.get_transform()).vertices


def test_scatter_points_labels_limits_and_legend(frames):
    etfs = frames[0]
    fig = viz.risk_return_scatter(etfs, "Source")
    ax = fig.axes[0]
    assert len(ax.collections) == 10
    points = {annotation.get_text(): (annotation, artist) for annotation, artist in zip(ax.texts, ax.collections)}
    assert set(points) == set(etfs.entity_id)
    assert all(line.get_ydata() == [0, 0] for line in ax.lines) and len(ax.lines) == 1
    labels = [t.get_text() for t in fig.legends[0].texts]
    assert labels == ["R1", "R2", "R3", "R4", "R5", "Benchmark (510300)"]
    for row in etfs.itertuples():
        annotation, artist = points[row.entity_id]
        np.testing.assert_array_equal(artist.get_offsets(), [[row.annualized_volatility, row.annualized_return]])
        assert annotation.xy == (row.annualized_volatility, row.annualized_return)
        assert to_hex(artist.get_facecolor()[0]).upper() == viz.RISK_COLORS[row.final_risk_rating]
    np.testing.assert_array_equal(points["510300"][1].get_paths()[0].vertices, marker_vertices("D"))
    assert points["512010"][0].xy[1] < 0 and points["159928"][0].xy[1] < 0
    fig.canvas.draw()
    boxes = [t.get_window_extent(fig.canvas.get_renderer()) for t in ax.texts]
    assert all(ax.bbox.contains(*p) for b in boxes for p in b.get_points())
    assert all(not a.overlaps(b) for a, b in combinations(boxes, 2))


def test_scatter_unknown_ticker_receives_label(frames):
    etfs = frames[0].replace({"entity_id": {"510500": "000007"}})
    fig = viz.risk_return_scatter(etfs, "Source")
    assert "000007" in [text.get_text() for text in fig.axes[0].texts]


def test_drawdown_order_magnitude_and_palette(frames):
    fig = viz.max_drawdown_bar(frames[0], "Source")
    ax = fig.axes[0]
    assert [t.get_text() for t in ax.get_xticklabels()] == [
        "512480", "588000", "159928", "512010", "159915", "515050", "510500", "510300", "512800", "510880"]
    heights = [bar.get_height() for bar in ax.patches]
    assert min(heights) >= 0 and heights == sorted(heights, reverse=True)
    assert heights[1] > heights[2] and [t.get_text() for t in ax.texts][1:3] == ["44.3%", "44.3%"]
    assert [to_hex(bar.get_facecolor()).upper() for bar in ax.patches] == (
        ["#79464B"] * 6 + ["#C48D8C"] + ["#A7ADB3"] * 3)


def test_exact_drawdown_tie_uses_code(frames):
    tied = frames[0].iloc[:3].assign(max_drawdown=-0.16)
    ax = viz.max_drawdown_bar(tied, "Source").axes[0]
    assert [t.get_text() for t in ax.get_xticklabels()] == ["159915", "510300", "510500"]


def test_rating_distribution_counts_labels_and_rendered_ticks(frames):
    fig = viz.risk_level_distribution(frames[1], "Source")
    fig.canvas.draw()
    ax = fig.axes[0]
    assert [t.get_text() for t in ax.get_xticklabels()] == ["R1", "R2", "R3", "R4", "R5"]
    assert [bar.get_height() for bar in ax.patches] == [0, 0, 3, 1, 6]
    assert sum(bar.get_height() for bar in ax.patches) == frames[1].etf_code.nunique()
    assert [t.get_text() for t in ax.texts] == ["0", "0", "3", "1", "6"]
    assert all(float(t.get_text()).is_integer() for t in ax.get_yticklabels())


def test_dumbbell_dynamic_groups_and_all_three_relations(inputs):
    # A valid alternate holding mix supplies the below-ceiling case absent from V1.
    flags, source = inputs[2:]
    extra = flags.loc[(flags.client_id == "C002") & (flags.ticker == "510500")].copy()
    extra = extra.assign(ticker="510300", etf_risk_level="R3", holding_weight=0.25)
    flags.loc[extra.index, "holding_weight"] = 0.25
    source.loc[extra.index, "holding_weight"] = 0.25
    inputs[2] = pd.concat([flags, extra], ignore_index=True)
    inputs[3] = pd.concat([source, extra[list(charts.SCHEMA[charts.SOURCE])]], ignore_index=True)
    holdings = charts.prepare_data(*inputs)[2]
    fig = viz.client_holdings_vs_ceiling(holdings.iloc[::-1], "Source")
    ax = fig.axes[0]
    labels = [t.get_text() for t in ax.get_yticklabels()]
    assert labels == ["510300", "510880", "512480", "510300", "510500", "512010", "515050",
                      "159915", "512480", "515050", "588000"]
    assert len(ax.collections) == 2 * len(holdings)
    # Independent expected positions for C001/510300, C002/510300, C002/510500.
    for i, level, ceiling, color, marker in [(0, 3, 2, "#a84e50", "x"), (3, 3, 4, "#365b7d", "o"),
                                             (4, 4, 4, "#365b7d", "o")]:
        outer, inner = ax.collections[i * 2:i * 2 + 2]
        y = ax.get_yticks()[i]
        np.testing.assert_array_equal(outer.get_offsets(), [[ceiling, y]])
        np.testing.assert_array_equal(inner.get_offsets(), [[level, y]])
        np.testing.assert_array_equal(inner.get_paths()[0].vertices, marker_vertices(marker))
        assert outer.get_sizes()[0] > inner.get_sizes()[0]
        assert outer.get_zorder() < inner.get_zorder()
        assert to_hex(outer.get_edgecolor()[0]) == "#747980"
        assert to_hex(inner.get_edgecolor()[0] if marker == "x" else inner.get_facecolor()[0]) == color
        connector = next(line for line in ax.lines if list(line.get_ydata()) == [y, y])
        assert connector.get_zorder() < outer.get_zorder()
        assert connector.get_color() == (viz.ALERT if marker == "x" else viz.SILVER)
    assert [t.get_text() for t in ax.texts if t.get_text().startswith("+")] == ["+1", "+1", "+3", "+1", "+1"]
    assert "Concentration alerts not shown; see Suitability Flags sheet." in [t.get_text() for t in fig.texts]
    assert [t.get_text() for t in fig.legends[0].texts] == ["Within ceiling", "Exceeds ceiling", "Client ceiling"]
    assert fig.get_figheight() > viz.client_holdings_vs_ceiling(holdings.iloc[:2], "Source").get_figheight()


def test_figures_preserve_input_frames(frames):
    snapshots = [df.copy(deep=True) for df in frames]
    for plot, frame in zip([viz.risk_return_scatter, viz.max_drawdown_bar, viz.risk_level_distribution,
                            viz.client_holdings_vs_ceiling], [frames[0], *frames]):
        plot(frame, "Source")
    for df, expected in zip(frames, snapshots):
        pd.testing.assert_frame_equal(df, expected)


NAMES = {f"{base}.{ext}" for base in ("risk_return_scatter", "max_drawdown_bar", "risk_level_distribution",
                                      "client_holdings_vs_ceiling") for ext in ("png", "svg")}


def file_hashes(directory):
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in directory.iterdir()}


def use_config(tmp_path, monkeypatch, contents):
    path = tmp_path / "project_config.yaml"
    path.write_text(contents, encoding="utf-8")
    monkeypatch.setattr(charts, "CONFIG", path)


def assert_snapshot_exports(output):
    assert {p.name for p in output.iterdir()} == NAMES
    for svg in output.glob("*.svg"):
        assert "Historical analysis period: 2023-01-01 to 2026-06-18" in svg.read_text(encoding="utf-8")


def test_snapshot_with_original_config(tmp_path):
    actual_config = yaml.safe_load(charts.CONFIG.read_text(encoding="utf-8"))
    assert actual_config["analysis_start_date"] == "2023-01-01"
    assert actual_config["analysis_end_date"] == "2026-06-18"
    charts.generate_charts(output=tmp_path)
    assert_snapshot_exports(tmp_path)


def test_snapshot_normalizes_yaml_date_scalars(tmp_path, monkeypatch):
    use_config(tmp_path, monkeypatch, "analysis_start_date: 2023-01-01\nanalysis_end_date: 2026-06-18\n")
    output = tmp_path / "charts"
    charts.generate_charts(output=output)
    assert_snapshot_exports(output)


@pytest.mark.parametrize("existing", [False, True], ids=["new-output", "previous-output"])
def test_snapshot_rejects_audit_period_before_render(tmp_path, monkeypatch, existing):
    use_config(tmp_path, monkeypatch, 'analysis_start_date: "2025-01-01"\nanalysis_end_date: "2025-05-31"\n')
    output = tmp_path / "charts"
    if existing:
        output.mkdir()
        for name in NAMES:
            (output / name).write_bytes(f"prior output: {name}".encode())
        before = file_hashes(output)
    monkeypatch.setattr(viz, "risk_return_scatter", lambda *args: pytest.fail("unexpected rendering"))
    with pytest.raises(ValueError, match="Analysis period mismatch") as failure:
        charts.generate_charts(output=output)
    assert "expected 2023-01-01 to 2026-06-18" in str(failure.value)
    assert "observed 2025-01-01 to 2025-05-31" in str(failure.value)
    if existing:
        assert file_hashes(output) == before
    else:
        assert not output.exists()


def test_snapshot_rejects_unknown_workbook_with_accepted_configuration(tmp_path):
    path = tmp_path / "different.xlsx"
    book = load_workbook(charts.WORKBOOK)
    book.properties.title = "Unregistered snapshot with the same analytical cells"
    book.save(path)
    book.close()
    digest = sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match=f"Unrecognized workbook SHA-256 {digest}"):
        charts.generate_charts(workbook=path, output=tmp_path / "charts")
    assert not (tmp_path / "charts").exists()


@pytest.mark.parametrize("contents,message", [
    ("test_start_date: 2023-01-01\nanalysis_end_date: 2026-06-18", "Missing configuration key analysis_start_date"),
    ("analysis_start_date: 2023-01-01\nfull_end_date: 2026-06-18", "Missing configuration key analysis_end_date"),
    ("analysis_start_date: null", "analysis_start_date: expected a calendar date"),
    ("analysis_start_date: true", "analysis_start_date: expected a calendar date"),
    ('analysis_start_date: "2023-02-29"', "analysis_start_date: expected a calendar date"),
    ('analysis_start_date: "20230101"', "analysis_start_date: expected a calendar date"),
    ('analysis_start_date: " 2023-01-01"', "analysis_start_date: expected a calendar date"),
    ("analysis_start_date: 2023-01-01T00:00:00Z", "analysis_start_date: expected a calendar date"),
    ("analysis_start_date: 2026-06-18\nanalysis_end_date: 2023-01-01", "Reversed analysis period"),
    ("analysis_start_date: 2023-01-01\nanalysis_end_date: 2026-06-17", "Analysis period mismatch"),
])
def test_snapshot_invalid_configuration(tmp_path, monkeypatch, contents, message):
    use_config(tmp_path, monkeypatch, contents)
    with pytest.raises(ValueError, match=message):
        charts.generate_charts(output=tmp_path / "charts")
    assert not (tmp_path / "charts").exists()


def test_snapshot_consumes_the_bytes_it_verified(tmp_path, monkeypatch):
    workbook = tmp_path / "accepted.xlsx"
    workbook.write_bytes(charts.WORKBOOK.read_bytes())
    original_verify = charts._verified_snapshot

    def replace_after_verification(data):
        snapshot = original_verify(data)
        workbook.write_bytes(b"different contents now at this path")
        return snapshot

    monkeypatch.setattr(charts, "_verified_snapshot", replace_after_verification)
    output = tmp_path / "charts"
    charts.generate_charts(workbook=workbook, output=output)
    assert_snapshot_exports(output)


def test_export_formats_and_repeated_hashes(tmp_path):
    charts.generate_charts(output=tmp_path)
    first = file_hashes(tmp_path)
    assert set(first) == NAMES
    for path in tmp_path.iterdir():
        if path.suffix == ".png":
            with Image.open(path) as image:
                assert image.format == "PNG" and image.info["dpi"] == pytest.approx((300, 300), abs=0.01)
                image.verify()
        else:
            root = ET.parse(path).getroot()
            assert root.tag == "{http://www.w3.org/2000/svg}svg"
            assert root.findall(".//{http://www.w3.org/2000/svg}path")
            assert not root.findall(".//{http://purl.org/dc/elements/1.1/}date")
    charts.generate_charts(output=tmp_path)
    assert file_hashes(tmp_path) == first


@pytest.mark.parametrize("failure", ["save", "publish"])
def test_failed_export_preserves_previous_set_and_cleans_staging(tmp_path, monkeypatch, failure):
    charts.generate_charts(output=tmp_path)
    original = file_hashes(tmp_path)
    if failure == "save":
        save = Figure.savefig

        def fail_on_third_file(self, path, **kwargs):
            if path.name == "max_drawdown_bar.png":
                raise OSError("injected save failure")
            return save(self, path, **kwargs)

        monkeypatch.setattr(Figure, "savefig", fail_on_third_file)
    else:
        replace = Path.replace

        def fail_after_two_replacements(self, target):
            if self.name == "max_drawdown_bar.png" and self.parent.name.startswith(".export-"):
                raise OSError("injected publish failure")
            return replace(self, target)

        # Distinguish restored bytes from a successful re-export of the same figure.
        with Image.open(tmp_path / "risk_return_scatter.png") as old:
            small = old.resize((160, 100))
        small.save(tmp_path / "risk_return_scatter.png")
        original = file_hashes(tmp_path)
        monkeypatch.setattr(Path, "replace", fail_after_two_replacements)
    with pytest.raises(OSError, match="injected"):
        charts.generate_charts(output=tmp_path)
    assert file_hashes(tmp_path) == original
