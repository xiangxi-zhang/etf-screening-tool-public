"""Authenticate the accepted workbook and compare one hypothetical allocation transfer."""

from contextlib import closing
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from io import BytesIO
import math
from numbers import Integral
import re
from types import MappingProxyType
from typing import Mapping

from openpyxl import load_workbook

from scripts import generate_charts as registry
from scripts.suitability import ClientEvaluation, evaluate_client_holdings, parse_client_risk_level


TOTAL_BP = 10_000
# Identity contract for the three simulated clients in the published ACCEPTED_V2 snapshot.
ACCEPTED_CLIENTS = {
    "C001": ("Client A", "C2"),
    "C002": ("Client B", "C4"),
    "C003": ("Client C", "C5"),
}


@dataclass(frozen=True)
class ETF:
    name: str
    level: int


@dataclass(frozen=True)
class Client:
    id: str
    name: str
    profile: str
    weights: Mapping[str, int]  # Original active order, followed by the unheld universe.
    baseline: ClientEvaluation


@dataclass(frozen=True)
class Snapshot:
    etfs: Mapping[str, ETF]
    clients: Mapping[str, Client]
    start: date
    end: date


def _basis_points(weight):
    if isinstance(weight, bool) or not isinstance(weight, (int, float)):
        raise TypeError("Expected a native numeric allocation.")
    if not math.isfinite(weight) or not 0 <= weight <= 1:
        raise ValueError("Allocation must be finite and in [0, 1].")
    scaled = Decimal(str(weight)) * TOTAL_BP
    if scaled != scaled.to_integral_value():
        raise ValueError("Allocation is off the basis-point grid.")
    return int(scaled)


def _reference_rows(book, sheet, fields):
    rows = iter(book[sheet].rows)
    headers = tuple(cell.value for cell in next(rows, ()))
    if headers != fields:
        raise ValueError(f"{sheet}: unexpected headers.")
    for row in rows:
        if any(cell.data_type != "s" or not cell.value or cell.value != cell.value.strip()
               for cell in row):
            raise ValueError(f"{sheet}: expected native, nonempty text.")
        yield tuple(cell.value for cell in row)


def _read_reference(book):
    pool = {}
    for code, name, _, _ in _reference_rows(
        book, "ETF Pool", ("etf_code", "etf_name", "category", "role")
    ):
        if not re.fullmatch(r"[0-9]{6}", code) or code in pool:
            raise ValueError(f"Invalid or duplicate ETF Pool code: {code}")
        pool[code] = name
    ceilings = {}
    for profile, _, ceiling, allowed in _reference_rows(
        book, "Client Suitability",
        ("client_risk_level", "client_type", "max_allowed_risk", "allowed_product_risks"),
    ):
        level = parse_client_risk_level(profile)
        if (profile in ceilings or ceiling != f"R{level}"
                or allowed != ", ".join(f"R{i}" for i in range(1, level + 1))):
            raise ValueError(f"Inconsistent suitability reference for {profile}.")
        ceilings[profile] = ceiling
    if len(pool) != 10 or len(ceilings) != 5:
        raise ValueError("Incomplete ETF or client suitability reference.")
    return pool, ceilings


def evaluate_allocation(profile, weights, etfs):
    if weights.keys() != etfs.keys() or sum(weights.values()) != TOTAL_BP:
        raise ValueError("Expected the complete ETF universe and exactly 10,000 bp.")
    records = []
    for code, bp in weights.items():
        if isinstance(bp, bool) or not isinstance(bp, Integral) or bp < 0:
            raise ValueError(f"{code}: expected a nonnegative integer allocation.")
        records.append((code, etfs[code].level, int(bp) / TOTAL_BP))
    return evaluate_client_holdings(profile, records)


def _read_client(client_id, rows, etfs, ceilings):
    if client_id not in ACCEPTED_CLIENTS:
        raise ValueError("Invalid client identifier.")
    first = rows[0]
    profile = first.client_risk_level
    if profile not in ceilings:
        raise ValueError(f"{client_id}: unknown client profile.")
    if (first.client_name, profile) != ACCEPTED_CLIENTS[client_id]:
        raise ValueError(f"{client_id}: client name or profile differs from the accepted identity.")
    weights = {}
    for row in rows:
        code = row.ticker
        if code not in etfs or code in weights:
            raise ValueError(f"{client_id}: unknown or duplicate holding {code}.")
        if (row.client_name != first.client_name or row.client_risk_level != profile
                or row.max_allowed_risk != ceilings[profile] or row.etf_name != etfs[code].name
                or row.etf_risk_level != f"R{etfs[code].level}"):
            raise ValueError(f"{client_id}/{code}: inconsistent holding identity or rating.")
        if (row.high_risk_exposure, row.high_risk_exposure_flag) != (
            first.high_risk_exposure, first.high_risk_exposure_flag
        ):
            raise ValueError(f"{client_id}: inconsistent repeated portfolio result.")
        weights[code] = _basis_points(row.holding_weight)
        if not weights[code]:
            raise ValueError(f"{client_id}/{code}: expected an active workbook holding.")
    weights.update(dict.fromkeys((code for code in etfs if code not in weights), 0))
    baseline = evaluate_allocation(profile, weights, etfs)
    if (baseline.exposure, baseline.exposure_flag) != (
        first.high_risk_exposure, first.high_risk_exposure_flag
    ):
        raise ValueError(f"{client_id}: saved exposure differs from baseline.")
    for active, row in zip(baseline.active, rows, strict=True):
        if (active.ticker, active.mismatch, active.concentration) != (
            row.ticker, row.risk_mismatch_flag, row.single_etf_concentration_flag
        ):
            raise ValueError(f"{client_id}/{row.ticker}: saved flags differ from baseline.")
    return Client(client_id, first.client_name, profile, MappingProxyType(weights), baseline)


def load_snapshot(path=registry.WORKBOOK):
    """Read once, authenticate against the published registration, then decode those bytes."""
    data = path.read_bytes()
    registration = registry._verified_snapshot(data)
    if registration != registry.ACCEPTED_V2:
        raise ValueError("The scenario application requires the published six-sheet workbook.")
    tables = registry.read_tables(BytesIO(data), (registry.CLASS, registry.FLAGS))
    for sheet, frame in tables.items():
        registry._validate_fields(frame, sheet)
    with closing(load_workbook(BytesIO(data), read_only=True)) as book:
        pool, ceilings = _read_reference(book)
    ratings = {}
    for row in tables[registry.CLASS].itertuples(index=False):
        if row.etf_code in ratings or pool.get(row.etf_code) != row.etf_name:
            raise ValueError(f"Unknown, duplicate or inconsistent classification: {row.etf_code}")
        for label in (row.final_risk_rating, row.volatility_rating, row.drawdown_rating):
            if not re.fullmatch(r"R[1-5]", label):
                raise ValueError(f"Invalid ETF rating: {label}")
        ratings[row.etf_code] = ETF(row.etf_name, int(row.final_risk_rating[1:]))
    if ratings.keys() != pool.keys():
        raise ValueError("Missing ETF classification.")
    etfs = MappingProxyType({code: ratings[code] for code in pool})
    clients = {}
    for client_id, group in tables[registry.FLAGS].groupby("client_id", sort=False):
        clients[client_id] = _read_client(client_id, list(group.itertuples(index=False)), etfs, ceilings)
    if clients.keys() != ACCEPTED_CLIENTS.keys():
        raise ValueError("Incomplete simulated client universe.")
    return Snapshot(etfs, MappingProxyType(clients), registration.start, registration.end)


def transfer(client, source, destination, amount_bp):
    """Derive a new allocation from original weights, even on repeated calls."""
    if isinstance(amount_bp, bool) or not isinstance(amount_bp, Integral):
        raise TypeError("Transfer amount must be an integer number of basis points.")
    if source not in client.weights or client.weights[source] <= 0:
        raise ValueError("Select an originally held source ETF.")
    if destination not in client.weights or destination == source:
        raise ValueError("Select a different destination in the ETF universe.")
    if not 0 <= amount_bp <= client.weights[source]:
        raise ValueError("Transfer must be between zero and the original source allocation.")
    weights = dict(client.weights)
    weights[source] -= int(amount_bp)
    weights[destination] += int(amount_bp)
    return weights


def alert_ids(client_id, result):
    identities = set()
    for row in result.active:
        if row.mismatch:
            identities.add(("Mismatch", client_id, row.ticker))
        if row.concentration:
            identities.add(("Concentration", client_id, row.ticker))
    if result.exposure_flag:
        identities.add(("High-risk exposure", client_id))
    return identities


@dataclass(frozen=True)
class AlertChange:
    key: tuple[str, ...]
    status: str
    before: float
    after: float
    limit: float
    explanation: str


def percent(value):
    return f"{value * 100:.2f}".rstrip("0").rstrip(".") + "%"


def _movement(before, after):
    if before == after:
        return f"remained at {percent(after)}"
    verb = "rose" if after > before else "fell"
    return f"{verb} from {percent(before)} to {percent(after)}"


def compare_alerts(client_id, baseline, scenario):
    old = alert_ids(client_id, baseline)
    new = alert_ids(client_id, scenario)
    previous = {r.ticker: r for r in baseline.active}
    current = {r.ticker: r for r in scenario.active}
    changes = []
    groups = (("Newly triggered", new - old), ("Resolved", old - new), ("Unchanged", old & new))
    for status, keys in groups:
        for key in sorted(keys):
            rule = key[0]
            if rule == "High-risk exposure":
                before, after, limit = baseline.exposure, scenario.exposure, scenario.exposure_limit
                outcome = "above" if scenario.exposure_flag else "at or below"
                text = (f"{client_id} R4/R5 exposure {_movement(before, after)}. "
                        f"It is {outcome} the {percent(limit)} portfolio threshold.")
            else:
                code = key[2]
                left, right = previous.get(code), current.get(code)
                before = left.weight if left else 0.0
                after = right.weight if right else 0.0
                text = f"{code} {_movement(before, after)}. "
                if rule == "Mismatch":
                    limit = scenario.ceiling
                    rating = (right or left).level
                    if right is None:
                        text += f"The R{rating} ETF is no longer held, resolving its mismatch with the R{limit} ceiling."
                    else:
                        held = "now held" if left is None else "still held"
                        text += f"It is {held}, and its R{rating} rating exceeds the R{limit} ceiling."
                else:
                    limit = scenario.concentration_limit
                    outcome = "above" if right and right.concentration else "at or below"
                    text += f"The allocation is {outcome} the {percent(limit)} single-ETF threshold."
            changes.append(AlertChange(key, status, before, after, limit, text))
    return changes
