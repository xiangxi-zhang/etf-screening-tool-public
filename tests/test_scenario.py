"""Independent workbook oracles, adversarial input checks, and scenario transitions."""

from contextlib import closing
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook
import pytest

from scripts import generate_charts as registry
from scripts.scenario import (
    alert_ids, compare_alerts, evaluate_allocation, load_snapshot, transfer,
)
from scripts.suitability import evaluate_client_holdings


ROOT = Path(__file__).resolve().parents[1]
M, C, H = "Mismatch", "Concentration", "High-risk exposure"
BASE = {
    "C001": {(M, "C001", k) for k in ("512480", "510880", "510300")},
    "C002": {(M, "C002", "515050"), (M, "C002", "512010"), (C, "C002", "510500"), (H, "C002")},
    "C003": {(H, "C003")},
}


@pytest.fixture(scope="module")
def snapshot():
    return load_snapshot()


def test_classifications(snapshot):
    assert {k: v.level for k, v in snapshot.etfs.items()} == {
        "510300": 3, "510500": 4, "159915": 5, "588000": 5, "510880": 3,
        "512800": 3, "512480": 5, "515050": 5, "512010": 5, "159928": 5,
    }


@pytest.mark.parametrize("cid", BASE)
def test_zero_transfer_matches_original_and_published(snapshot, cid):
    client = snapshot.clients[cid]
    with closing(load_workbook(ROOT / "data/client_holdings.xlsx", read_only=True)) as source:
        original = [r for r in list(source.active.values)[1:] if r[0] == cid]
    with closing(load_workbook(registry.WORKBOOK, read_only=True)) as book:
        flags = [r for r in list(book["Suitability Flags"].values)[1:] if r[0] == cid]
    weights = transfer(client, original[0][3], original[1][3], 0)
    result = evaluate_allocation(client.profile, weights, snapshot.etfs)
    assert result == client.baseline
    assert alert_ids(cid, result) == BASE[cid]
    assert sum(weights.values()) == 10000
    for src, row, published in zip(original, result.active, flags, strict=True):
        assert (client.id, client.name, client.profile, row.ticker, row.weight) == src
        assert (row.ticker, row.weight, f"R{row.level}", f"R{result.ceiling}") == (
            published[4], published[6], published[7], published[3])
        assert type(published[8]) is type(published[10]) is type(published[13]) is bool
        assert (row.mismatch, row.concentration, result.exposure, result.exposure_flag) == (
            published[8], published[10], published[12], published[13])


@pytest.mark.parametrize("cid,src,dst,bp,exposure,added,removed,phrase", [
    ("C002","515050","510300",1000,.9,(),(),"still held, and its R5 rating exceeds the R4 ceiling"),
    ("C002","515050","510300",2000,.8,(),((M,"515050"),),"no longer held"),
    ("C002","515050","588000",2000,1,((M,"588000"),),((M,"515050"),),"now held"),
    ("C002","510500","510300",1000,.9,(),((C,"510500"),),"at or below the 40%"),
    ("C001","510880","515050",500,.30,((M,"515050"),),(),"now held"),
    ("C001","510880","515050",600,.31,((M,"515050"),(H,)),(),"above the 30%"),
    ("C001","512480","510880",1000,.15,((C,"510880"),),(),"above the 40%"),
])
def test_audited_transfers(snapshot, cid, src, dst, bp, exposure, added, removed, phrase):
    client = snapshot.clients[cid]
    initial = dict(client.weights)
    weights = transfer(client, src, dst, bp)
    assert weights[src] == initial[src] - bp and weights[dst] == initial[dst] + bp
    assert sum(weights.values()) == 10000 and min(weights.values()) >= 0
    assert dict(client.weights) == initial
    result = evaluate_allocation(client.profile, weights, snapshot.etfs)
    assert result.exposure == exposure
    changes = compare_alerts(cid, client.baseline, result)
    new_keys = {(rule, cid, *ticker) for rule, *ticker in added}
    gone_keys = {(rule, cid, *ticker) for rule, *ticker in removed}
    assert alert_ids(cid, result) == (BASE[cid] - gone_keys) | new_keys
    for status, keys in [("Newly triggered", new_keys), ("Resolved", gone_keys),
                         ("Unchanged", BASE[cid] - gone_keys)]:
        assert {c.key for c in changes if c.status == status} == keys
    assert any(phrase in c.explanation for c in changes)
    assert changes == compare_alerts(cid, client.baseline, result)
    if bp == 1000 and src == "515050":
        mismatch = next(c for c in changes if c.key == (M, cid, src))
        assert (mismatch.before, mismatch.after, mismatch.limit) == (.2, .1, 4)
        assert mismatch.explanation == "515050 fell from 20% to 10%. It is still held, and its R5 rating exceeds the R4 ceiling."


@pytest.mark.parametrize("src,dst,amount,error", [
    ("000000","510300",0,ValueError), ("510300","515050",0,ValueError),
    ("515050","515050",0,ValueError), ("515050","000000",0,ValueError),
    ("515050","510300",-1,ValueError), ("515050","510300",2001,ValueError),
    ("515050","510300",True,TypeError), ("515050","510300",1.,TypeError),
    ("515050","510300",Decimal("1"),TypeError),
])
def test_invalid_transfer(snapshot, src, dst, amount, error):
    with pytest.raises(error):
        transfer(snapshot.clients["C002"], src, dst, amount)


def test_reevaluation(snapshot):
    client = snapshot.clients["C002"]
    with pytest.raises(TypeError):
        client.weights["515050"] = 0
    for amount in (1000, 1500, 0):
        trial = transfer(client, "515050", "510300", amount)
        assert trial["515050"] == 2000 - amount and trial["510300"] == amount


@pytest.mark.parametrize("bp,flag", [(3999, False), (4000, False), (4001, True)])
def test_concentration_boundary(bp, flag):
    result = evaluate_client_holdings("C5", [("000001",3,bp/10000), ("000002",3,(10000-bp)/10000)])
    assert result.active[0].concentration is flag


@pytest.mark.parametrize("bp,flag", [(2999,False), (3000,False), (3001,True)])
def test_split_exposure(bp, flag):
    result = evaluate_client_holdings("C2", [
        ("000001",4,.1), ("000002",5,(bp-1000)/10000), ("000003",2,(10000-bp)/10000),
        ("000004",5,0)])
    assert result.exposure_flag is flag
    assert len(result.active) == 3
    if bp == 3000:
        assert result.exposure == .30000000000000004


def test_otherwise_unreachable_exposure_resolution():
    def screen(high):
        return evaluate_client_holdings("C5", [("000001",4,high), ("000002",3,1-high)])
    change = next(c for c in compare_alerts("simulated", screen(.31), screen(.30)) if c.key[0] == H)
    assert (change.status, change.before, change.after, change.limit) == ("Resolved", .31, .30, .3)
    assert "at or below the 30%" in change.explanation


@pytest.mark.parametrize("inactive", [("000001",4,0), ("XYZ",4,0), ("000002",0,0), ("000002",True,0)])
def test_validate_even_inactive(inactive):
    with pytest.raises((ValueError,TypeError)):
        evaluate_client_holdings("C5", [("000001",3,1), inactive])


def test_reject_other_registration_and_unknown_bytes(tmp_path):
    with pytest.raises(ValueError, match="six-sheet"):
        load_snapshot(ROOT / "tests/fixtures/accepted_stage3b_workbook.xlsx")
    path = tmp_path / "unrecognized.xlsx"
    path.write_bytes(registry.WORKBOOK.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="SHA-256"):
        load_snapshot(path)


@pytest.mark.parametrize("sheet,cell,value,match", [
    ("ETF Pool","A2",510300,"native"), ("ETF Pool","A3","510300","duplicate"),
    ("Risk Classification","A2","000000","classification"),
    ("Risk Classification","G2","R0","rating"), ("Risk Classification","G2",3,"native"),
    ("Client Suitability","C3","R5","suitability reference"),
    ("Suitability Flags","A2","invalid","identifier"),
    ("Suitability Flags","E2","000000","unknown or duplicate"),
    ("Suitability Flags","E3","512480","duplicate"), ("Suitability Flags","C2","C6","profile"),
    ("Suitability Flags","G2","0.25","native"), ("Suitability Flags","I2",1,"native"),
    ("Suitability Flags","M3",.26,"repeated portfolio"), ("Suitability Flags","N3",True,"repeated portfolio"),
    ("Suitability Flags","G2",.25001,"basis-point grid"), ("Suitability Flags","G2",.24,"10,000 bp"),
    ("Suitability Flags","I2",False,"saved flags"), ("Suitability Flags","H2","R2","rating"),
])
def test_invalid_content_after_authentication(tmp_path, monkeypatch, sheet, cell, value, match):
    # Isolate schema and reconciliation failures. The independent guard test uses the real registry.
    with closing(load_workbook(registry.WORKBOOK)) as book:
        book[sheet][cell] = value
        path = tmp_path / "malformed.xlsx"
        book.save(path)
    monkeypatch.setattr(registry, "_verified_snapshot", lambda _: registry.ACCEPTED_V2)
    with pytest.raises(ValueError, match=match):
        load_snapshot(path)


@pytest.mark.parametrize("column,value,reason", [
    ("A", "C999", "identifier"),
    ("A", "C002 ", "identifier"),
    ("B", " Client B ", "accepted identity"),
    ("B", "Client A", "accepted identity"),
    ("C", "C2", "accepted identity"),
])
def test_consistently_substituted_client_identity(tmp_path, monkeypatch, column, value, reason):
    path = tmp_path / "substituted.xlsx"
    with closing(load_workbook(registry.WORKBOOK)) as book:
        sheet = book["Suitability Flags"]
        for row in sheet.iter_rows(min_row=2):
            if row[0].value == "C002":
                sheet[f"{column}{row[0].row}"] = value
        book.save(path)

    # First exercise the public byte guard, then isolate downstream validation.
    with pytest.raises(ValueError, match="SHA-256"):
        load_snapshot(path)
    monkeypatch.setattr(registry, "_verified_snapshot", lambda _: registry.ACCEPTED_V2)
    with pytest.raises(ValueError, match=reason):
        load_snapshot(path)
