"""Exercise session callbacks and visible results through the real Streamlit entrypoint."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "web/app.py"


def start():
    page = AppTest.from_file(str(APP), default_timeout=15).run()
    assert not page.exception and not page.error
    return page


def assert_counts(page, baseline, scenario):
    assert not page.exception and not page.error
    body = next(x.proto.body for x in page.get("html") if 'class="etf-counts"' in x.proto.body)
    assert f"Baseline alerts</span><strong>{baseline}</strong>" in body
    assert f"Scenario alerts</span><strong>{scenario}</strong>" in body


def assert_transitions(page, newly_triggered, resolved, unchanged):
    body = next(x.proto.body for x in page.get("html") if 'class="etf-transitions"' in x.proto.body)
    for label, number in zip(("Newly triggered", "Resolved", "Unchanged"),
                             (newly_triggered, resolved, unchanged), strict=True):
        assert f"{label}: <strong>{number}</strong>" in body
    assert any(x.value == "Total allocation: 100%" for x in page.caption)


def test_initial_full_transfer_destination_and_reset():
    page = start()
    assert [w.value for w in page.selectbox] == ["C002","515050","510300"]
    assert len(page.selectbox(key="destination").options) == 9
    assert page.slider[0].value == 0 and page.slider[0].max == 20
    assert_counts(page,4,4)
    assert_transitions(page, 0, 0, 4)
    assert "515050 · 5G Communications · R5" in page.selectbox(key="source").options
    assert "510500 · CSI 500 · R4" in page.selectbox(key="source").options
    assert "510300 · CSI 300 · R3" in page.selectbox(key="destination").options
    workspace = page.get("column")[0]
    assert [x.type for x in workspace][-3:] == ["slider", "caption", "button"]
    assert len(page.button) == 1 and workspace.button[0].label == "Reset scenario"
    page.slider[0].set_value(20).run()
    assert_counts(page,4,3)
    assert_transitions(page, 0, 1, 3)
    table = next(x.proto.body for x in page.get("html") if "<table" in x.proto.body)
    assert "Mismatch → Not held" in table and "Not held → Clear" in table
    page.selectbox(key="destination").select("588000").run()
    assert page.slider[0].value == 20
    assert_counts(page,4,4)
    assert_transitions(page, 1, 1, 3)
    assert any("alert identities changed" in x.value for x in page.markdown)
    page.run()
    assert_counts(page,4,4)
    page.button[0].click().run()
    assert [w.value for w in page.selectbox] == ["C002","515050","510300"]
    assert page.slider[0].value == 0
    assert_counts(page,4,4)


@pytest.mark.parametrize("cid,source,destination,maximum,count,n_sources", [
    ("C001","512480","510300",25,3,3), ("C003","588000","510300",30,1,4),
])
def test_client_switch(cid, source, destination, maximum, count, n_sources):
    page = start()
    page.slider[0].set_value(18).run()
    page.selectbox(key="client").select(cid).run()
    assert [w.value for w in page.selectbox] == [cid,source,destination]
    assert len(page.selectbox(key="source").options) == n_sources
    assert page.slider[0].value == 0 and page.slider[0].max == maximum
    assert_counts(page,count,count)
    page.slider[0].set_value(maximum).run()
    page.button[0].click().run()
    assert page.selectbox(key="client").value == cid and page.slider[0].value == 0
    assert_counts(page,count,count)
    page.selectbox(key="client").select("C002").run()
    assert [w.value for w in page.selectbox] == ["C002","515050","510300"]


def test_source_switch_and_session_isolation():
    page, other = start(), start()
    page.selectbox(key="destination").select("510500").run()
    page.slider[0].set_value(19).run()
    page.selectbox(key="source").select("510500").run()
    assert page.slider[0].max == 50 and page.slider[0].value == 0
    assert page.selectbox(key="destination").value == "510300"
    assert all("510500" not in s for s in page.selectbox(key="destination").options)
    page.slider[0].set_value(49).run()
    page.selectbox(key="source").select("512010").run()
    assert page.slider[0].max == 30 and page.slider[0].value == 0
    assert page.selectbox(key="destination").value == "510300"
    assert_counts(page,4,4)
    assert [w.value for w in other.run().selectbox] == ["C002","515050","510300"]
    assert other.slider[0].value == 0
    assert_counts(other,4,4)


def test_unavailable_snapshot(monkeypatch):
    from scripts import scenario
    def reject():
        raise ValueError("Unrecognized workbook SHA-256")
    monkeypatch.setattr(scenario, "load_snapshot", reject)
    page = AppTest.from_file(str(APP)).run()
    assert page.error[0].value == "The analytical data snapshot is unavailable. Portfolio screening cannot be performed."
    assert not page.selectbox and not page.exception


@pytest.mark.parametrize("case", ["missing", "altered", "older-registration", "invalid-period"])
def test_snapshot_failure_hides_diagnostics(case, tmp_path, monkeypatch):
    from scripts import generate_charts as registry, scenario

    path = tmp_path / "private-snapshot.xlsx"
    if case == "altered":
        path.write_bytes(registry.WORKBOOK.read_bytes() + b"altered")
    elif case == "older-registration":
        path.write_bytes((APP.parents[1] / "tests/fixtures/accepted_stage3b_workbook.xlsx").read_bytes())
    elif case == "invalid-period":
        path.write_bytes(registry.WORKBOOK.read_bytes())
        config = tmp_path / "project_config.yaml"
        config.write_text("analysis_start_date: 2026-01-01\nanalysis_end_date: 2026-06-18\n")
        monkeypatch.setattr(registry, "CONFIG", config)

    load = scenario.load_snapshot
    monkeypatch.setattr(scenario, "load_snapshot", lambda: load(path))
    page = AppTest.from_file(str(APP), default_timeout=15).run()
    assert [msg.value for msg in page.error] == [
        "The analytical data snapshot is unavailable. Portfolio screening cannot be performed."
    ]
    assert not page.selectbox and not page.slider and not page.exception
    assert not any('class="etf-counts"' in element.proto.body for element in page.get("html"))


def test_owner_concentration_scenario():
    page = start()
    page.selectbox(key="source").select("510500").run()
    page.slider[0].set_value(21).run()
    assert_counts(page, 4, 3)
    assert_transitions(page, 0, 1, 3)
    assert any("R4/R5 allocation: 100% → 79%" in x.proto.body for x in page.get("html"))
    table = next(x.proto.body for x in page.get("html") if "<table" in x.proto.body)
    rows = table.split("<tr>")
    source = next(row for row in rows if "<strong>510500</strong>" in row)
    destination = next(row for row in rows if "<strong>510300</strong>" in row)
    assert "50%<" in source and "29%<" in source and "Concentration → Clear" in source
    assert "0%<" in destination and "21%<" in destination
