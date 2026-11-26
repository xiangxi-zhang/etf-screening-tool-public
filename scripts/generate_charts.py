"""Validate the accepted Stage 3 workbook and publish the eight Stage 4 images."""

import math
import os
import shutil
import sys
from collections import Counter
from contextlib import contextmanager
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

import numpy as np
import pandas as pd
import yaml
from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
WORKBOOK = ROOT / "output/excel/ETF_Suitability_Output.xlsx"
ORIGINAL = ROOT / "data/client_holdings.xlsx"
CONFIG = ROOT / "config/project_config.yaml"
OUTPUT = ROOT / "output/charts"
METRICS = "Risk Metrics"
CLASS = "Risk Classification"
FLAGS = "Suitability Flags"
SOURCE = "Sheet1"
KEY = ["client_id", "ticker"]
NUM_METRICS = ("cumulative_return", "annualized_return", "annualized_volatility", "max_drawdown",
               "sharpe_ratio", "beta", "annualized_excess_return")
COMMON_METRICS = ("annualized_volatility", "max_drawdown")
BOOL_FIELDS = ("risk_mismatch_flag", "single_etf_concentration_flag", "high_risk_exposure_flag")
SCHEMA = {
    METRICS: ("entity_type", "entity_id", "entity_name", *NUM_METRICS),
    CLASS: ("etf_code", "etf_name", *COMMON_METRICS, "volatility_rating", "drawdown_rating",
            "final_risk_rating", "risk_driver"),
    FLAGS: ("client_id", "client_name", "client_risk_level", "max_allowed_risk", "ticker",
            "etf_name", "holding_weight", "etf_risk_level", "risk_mismatch_flag", "risk_match_reason",
            "single_etf_concentration_flag", "single_etf_concentration_reason", "high_risk_exposure",
            "high_risk_exposure_flag", "high_risk_exposure_reason", "portfolio_weighted_risk_score",
            "risk_comment"),
    SOURCE: ("client_id", "client_name", "client_risk_level", "ticker", "holding_weight"),
}
NUMERIC = {METRICS: NUM_METRICS, CLASS: COMMON_METRICS,
           FLAGS: ("holding_weight", "high_risk_exposure", "portfolio_weighted_risk_score"),
           SOURCE: ("holding_weight",)}


class WorkbookSnapshot(NamedTuple):
    sha256: str
    start: date
    end: date


# V1: Stage 4.3 corroborated this configured window from the accepted Stage 3B
# notebook and methodology. The first observed trading date was 2023-01-03.
ACCEPTED_V1 = WorkbookSnapshot(
    sha256="fb5527052e902e3941ede15985ba2e3e010e990f9f5f3290676bf5a33f41905c",
    start=date(2023, 1, 1),
    end=date(2026, 6, 18),
)

ACCEPTED_V2 = WorkbookSnapshot(
    sha256="5cb3ef113b65e9dce8b66e6bb95ce59b834e3900f80bd0b29d062284a65d83ae",
    start=date(2023, 1, 1),
    end=date(2026, 6, 18),
)


def _analysis_date(config, key):
    if key not in config:
        raise ValueError(f"Missing configuration key {key}")
    value = config[key]
    if type(value) is date:  # Unquoted YAML date; exclude timestamps with a time component.
        return value
    message = f"{key}: expected a calendar date in YYYY-MM-DD form, observed {value!r}"
    if not isinstance(value, str):
        raise ValueError(message)
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(message) from error
    if parsed.isoformat() != value:
        raise ValueError(message)
    return parsed


def _verified_snapshot(workbook_bytes):
    observed_hash = sha256(workbook_bytes).hexdigest()
    for snapshot in (ACCEPTED_V1, ACCEPTED_V2):
        if observed_hash == snapshot.sha256:
            break
    else:
        raise ValueError(f"Unrecognized workbook SHA-256 {observed_hash}")
    with CONFIG.open(encoding="utf-8") as stream:
        try:
            config = yaml.safe_load(stream)
        except (yaml.YAMLError, ValueError) as error:
            raise ValueError(f"Invalid project configuration: {error}") from error
    if not isinstance(config, dict):
        raise ValueError("Expected a configuration mapping with analysis_start_date and analysis_end_date")
    start = _analysis_date(config, "analysis_start_date")
    end = _analysis_date(config, "analysis_end_date")
    if (start, end) != (snapshot.start, snapshot.end):
        issue = "Reversed analysis period" if start > end else "Analysis period mismatch"
        raise ValueError(f"{issue}: expected {snapshot.start} to {snapshot.end} for workbook {snapshot.sha256}; "
                         f"observed {start} to {end} in configuration")
    return snapshot


def _headers(columns, sheet):
    missing = sorted(set(SCHEMA[sheet]) - set(columns))
    duplicates = [col for col, n in Counter(columns).items() if n > 1]
    if missing or duplicates:
        raise ValueError(f"{sheet}: missing fields {missing}, duplicate headers {duplicates}")


def read_tables(path, sheets):
    """Check Excel cell types before pandas can infer or promote their values."""
    book = load_workbook(path, read_only=True, data_only=False)
    try:
        tables = {}
        for sheet in sheets:
            if sheet not in book.sheetnames:
                raise ValueError(f"{path}: missing sheet {sheet}")
            rows = iter(book[sheet].rows)
            headers = [cell.value for cell in next(rows, ())]
            _headers(headers, sheet)
            fields = SCHEMA[sheet]
            indices = [headers.index(field) for field in fields]
            expected = ["n" if field in NUMERIC[sheet] else "b" if field in BOOL_FIELDS else "s"
                        for field in fields]
            values = []
            for row_number, row in enumerate(rows, start=2):
                record = []
                for field, index, kind in zip(fields, indices, expected):
                    cell = row[index]
                    if cell.value is None or cell.data_type != kind:
                        raise ValueError(f"{sheet} row {row_number}, {field}: expected native Excel {kind}, "
                                         f"found {cell.value!r} ({cell.data_type})")
                    record.append(cell.value)
                values.append(record)
            tables[sheet] = pd.DataFrame(values, columns=fields)
        return tables
    finally:
        book.close()


def _check_rows(frame, invalid, message):
    if invalid.any():
        raise ValueError(f"{message}: {frame.loc[invalid].to_dict('records')}")


def _validate_fields(frame, sheet):
    _headers(frame.columns, sheet)
    if frame.empty:
        raise ValueError(f"{sheet}: empty table")
    for field in SCHEMA[sheet]:
        s = frame[field]
        label = f"{sheet}.{field}"
        _check_rows(frame, s.isna(), f"{label} missing")
        if field in BOOL_FIELDS:
            if not pd.api.types.is_bool_dtype(s) or not all(isinstance(v, (bool, np.bool_)) for v in s):
                raise ValueError(f"{label}: expected Boolean dtype and values")
        elif field in NUMERIC[sheet]:
            if not (pd.api.types.is_integer_dtype(s) or pd.api.types.is_float_dtype(s)):
                raise ValueError(f"{label}: expected numeric values")
            _check_rows(frame, ~np.isfinite(s), f"{label} non-finite")
        elif not pd.api.types.is_string_dtype(s) or not all(isinstance(v, str) and v.strip() for v in s):
            raise ValueError(f"{label}: expected nonempty strings")


def _labels(frame, column, pattern):
    _check_rows(frame, ~frame[column].str.fullmatch(pattern), f"invalid {column}, expected {pattern}")


def _unique(frame, columns, label):
    _check_rows(frame, frame.duplicated(columns, keep=False), f"{label} duplicate key {columns}")


def _client_identity(frame):
    for field in ["client_name", "client_risk_level", *(["max_allowed_risk"] if "max_allowed_risk" in frame else [])]:
        _check_rows(frame, frame.groupby("client_id")[field].transform("nunique") != 1,
                    f"inconsistent {field} within client")


def _same_keys(expected, actual, label):
    missing, unexpected = sorted(expected - actual), sorted(actual - expected)
    if missing or unexpected:
        raise ValueError(f"{label}: expected {len(expected)}, actual {len(actual)}, "
                         f"missing {missing}, unexpected {unexpected}")


def prepare_data(metrics, classifications, flags, original):
    """Return joined ETF metrics, classifications, and validated display-ready holdings."""
    for frame, sheet in [(metrics, METRICS), (classifications, CLASS), (flags, FLAGS), (original, SOURCE)]:
        _validate_fields(frame, sheet)

    _labels(metrics, "entity_type", "ETF|Portfolio")
    _unique(metrics, ["entity_type", "entity_id"], METRICS)
    etfs = metrics.loc[metrics.entity_type == "ETF"]
    for frame, key in [(etfs, "entity_id"), (classifications, "etf_code")]:
        _labels(frame, key, "[0-9]{6}")
        _unique(frame, [key], key)
        if len(frame) != 10:
            raise ValueError(f"{key}: expected 10 ETFs, found {len(frame)}")
    for frame in (metrics, classifications):
        _check_rows(frame, frame.annualized_volatility < 0, "negative annualized_volatility")
        _check_rows(frame, ~frame.max_drawdown.between(-1, 0), "max_drawdown outside [-1, 0]")
    for field in ("volatility_rating", "drawdown_rating", "final_risk_rating"):
        _labels(classifications, field, "R[1-5]")
    codes = set(classifications.etf_code)
    _same_keys(set(etfs.entity_id), codes, "ETF join")
    joined = etfs.merge(classifications, left_on="entity_id", right_on="etf_code",
                        validate="one_to_one", suffixes=("", "_classified"))
    if len(joined) != len(etfs):
        raise ValueError("ETF join lost records")
    for field in COMMON_METRICS:
        _check_rows(joined, joined[field] != joined[field + "_classified"], f"{field} disagrees across sheets")

    for frame, sheet in [(original, SOURCE), (flags, FLAGS)]:
        _unique(frame, KEY, sheet)
        _check_rows(frame, frame.client_id != frame.client_id.str.strip(), f"{sheet} padded client_id")
        _labels(frame, "ticker", "[0-9]{6}")
        _labels(frame, "client_risk_level", "C[1-5]")
        _client_identity(frame)
        _check_rows(frame, ~frame.holding_weight.between(0, 1), f"{sheet} invalid holding_weight")
    _check_rows(original, ~original.ticker.isin(codes), "original ticker outside ETF universe")
    for client, group in original.groupby("client_id"):
        if not math.isclose(math.fsum(group.holding_weight), 1, rel_tol=0, abs_tol=1e-12):
            raise ValueError(f"{client}: original holding_weight total differs from one")
    _check_rows(flags, flags.holding_weight <= 0, "output holding_weight must be positive")
    active = original.loc[original.holding_weight > 0].set_index(KEY)
    saved = flags.set_index(KEY)
    _same_keys(set(active.index), set(saved.index), "active holding identities")
    for field in ("client_name", "client_risk_level"):
        unequal = saved[field] != active[field].reindex(saved.index)
        if unequal.any():
            raise ValueError(f"original and output {field} differ for {saved.index[unequal].tolist()}")

    for field in ("etf_risk_level", "max_allowed_risk"):
        _labels(flags, field, "R[1-5]")
    accepted_ratings = classifications.set_index("etf_code").final_risk_rating
    _check_rows(flags, flags.etf_risk_level != flags.ticker.map(accepted_ratings), "holding ETF rating disagrees")
    holdings = flags.assign(etf_risk_level_numeric=flags.etf_risk_level.str[1].astype(int),
                            max_allowed_risk_numeric=flags.max_allowed_risk.str[1].astype(int))
    holdings["risk_gap"] = holdings.etf_risk_level_numeric - holdings.max_allowed_risk_numeric
    conflict = holdings.risk_mismatch_flag != (holdings.risk_gap > 0)
    _check_rows(holdings[KEY + ["etf_risk_level", "max_allowed_risk", "risk_gap", "risk_mismatch_flag"]],
                conflict, "stored risk_mismatch_flag conflicts with risk_gap")
    return joined, classifications, holdings


@contextmanager
def _publication_lock(directory):
    """Serialize competing publishers on the project POSIX filesystem without a lock file."""
    if os.name != "posix":
        yield
        return
    import fcntl
    fd = os.open(directory, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _publish(staged, directory, names):
    with _publication_lock(directory):
        previous = staged / "previous"
        previous.mkdir()
        replaced = []
        for name in names:
            target = directory / name
            if target.exists():
                shutil.copy2(target, previous / name)
        try:
            for name in names:
                (staged / name).replace(directory / name)
                replaced.append(name)
        except OSError:
            for name in reversed(replaced):
                backup = previous / name
                if backup.exists():
                    backup.replace(directory / name)
                else:
                    (directory / name).unlink()
            raise


def generate_charts(workbook=WORKBOOK, original_path=ORIGINAL, output=OUTPUT):
    workbook_bytes = Path(workbook).read_bytes()
    snapshot = _verified_snapshot(workbook_bytes)
    with BytesIO(workbook_bytes) as stream:
        tables = read_tables(stream, (METRICS, CLASS, FLAGS))
    original = read_tables(original_path, (SOURCE,))[SOURCE]
    joined, classifications, holdings = prepare_data(tables[METRICS], tables[CLASS], tables[FLAGS], original)
    source_note = (f"Source: accepted ETF suitability workbook  ·  Historical analysis period: "
                   f"{snapshot.start} to {snapshot.end}")
    if __package__:
        from . import visualization as viz
    else:
        import visualization as viz

    figures = [(viz.risk_return_scatter, joined), (viz.max_drawdown_bar, joined),
               (viz.risk_level_distribution, classifications), (viz.client_holdings_vs_ceiling, holdings)]
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    names = []
    with TemporaryDirectory(dir=directory, prefix=".export-") as temp, viz.chart_style():
        staged = Path(temp)
        for plot, data in figures:
            figure = plot(data, source_note)
            try:
                for extension in ("png", "svg"):
                    name = f"{plot.__name__}.{extension}"
                    metadata = {"Date": None} if extension == "svg" else {}
                    figure.savefig(staged / name, dpi=300, facecolor=viz.WHITE, metadata=metadata)
                    names.append(name)
            finally:
                # Direct Figure + Agg canvases have no pyplot manager to close.
                figure.clear()
                figure.set_canvas(None)
        _publish(staged, directory, names)
    print(f"{len(joined)} ETF metrics matched {len(classifications)} classifications. "
          f"Source holdings: {len(original)} original, {(original.holding_weight > 0).sum()} active; "
          f"{len(holdings)} matched, 0 missing, 0 unexpected.")
    print(f"{holdings.client_id.nunique()} clients; {holdings.risk_mismatch_flag.sum()} stored rating mismatches. "
          f"Font: {viz.FONT}. Published {len(names)} files to {directory}.")
    return [directory / name for name in names]


if __name__ == "__main__":
    try:
        generate_charts()
    except Exception as error:
        print(f"Chart generation failed: {error}", file=sys.stderr)
        sys.exit(1)
