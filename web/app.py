"""Single-page scenario workspace. Launch with python -m streamlit run web/app.py."""

from html import escape
import logging
from pathlib import Path
import sys

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.scenario import TOTAL_BP, alert_ids, compare_alerts, evaluate_allocation, load_snapshot, percent, transfer


# Descriptive English display aliases for the workbook's Chinese labels.
# Codes and classifications always come from the authenticated workbook.
ALIASES = {
    "510300": "CSI 300", "510500": "CSI 500", "159915": "ChiNext",
    "588000": "STAR 50", "510880": "Dividend", "512800": "Banking",
    "512480": "Semiconductor", "515050": "5G Communications",
    "512010": "Healthcare", "159928": "Consumer",
}

# Styles are scoped to markup owned by this page. Widgets use the native theme.
STYLE = """
<style>
.etf-header {border-top:4px solid #705F72;border-bottom:1px solid #E1E5E9;margin-top:-1rem;padding:.6rem 0 .65rem}
.etf-header h1 {font-size:clamp(1.65rem,3.2vw,3.1rem);line-height:1.1;letter-spacing:-.045em;
    color:#18212B;margin:0;padding:0}
.etf-subtitle {font-size:1.12rem;color:#705F72;margin:.3rem 0}
.etf-note,.etf-detail {color:#68727D;font-size:.9rem;line-height:1.5}
.etf-counts {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border:1px solid #E1E5E9;
    border-radius:.6rem;background:#F5F2F6;padding:.75rem 0}
.etf-counts div {padding:0 clamp(.6rem,3vw,2rem);border-left:1px solid #E1E5E9}
.etf-counts div:first-child {border:0}
.etf-counts span {display:block;font-size:.85rem;color:#18212B}
.etf-counts strong {font-size:1.9rem;line-height:1.3;font-variant-numeric:tabular-nums}
.etf-counts div:nth-child(2) strong {color:#705F72}
.etf-transitions {display:flex;flex-wrap:wrap;gap:.25rem 1.25rem;font-variant-numeric:tabular-nums}
.etf-rule {border-top:1px solid #E1E5E9;padding:.8rem 0}
.etf-status {font-size:.84rem;font-weight:650;white-space:nowrap}
.etf-flag {color:#AC3030}.etf-clear {color:#116C55}
.etf-flag::before,.etf-clear::before {content:"";display:inline-block;width:.45rem;height:.45rem;
    border-radius:50%;margin-right:.4rem;background:#D14343}
.etf-clear::before {background:#168568}
.etf-table {width:100%;border-collapse:collapse;font-size:.92rem;font-variant-numeric:tabular-nums}
.etf-table th,.etf-table td {text-align:left;padding:.65rem .45rem;border-bottom:1px solid #E1E5E9}
.etf-table th {color:#56636F;background:#F7F8F9;font-size:.82rem}
.etf-bar {width:100%;height:3px;display:block;background:#F7F8F9;margin-top:.3rem}
.etf-bar i {display:block;height:3px}
.etf-table td small {display:block;color:#68727D}
@media(max-width:760px){
.etf-table,.etf-table tbody,.etf-table tr {display:block}
.etf-table thead {position:absolute;clip-path:inset(50%);height:1px;width:1px;overflow:hidden}
.etf-table tr {border-top:1px solid #E1E5E9;padding:.5rem .2rem}
.etf-table td {display:grid;grid-template-columns:7.2rem 1fr;border:0;padding:.12rem 0;gap:.3rem}
.etf-table td::before {content:attr(data-label);font-size:.8rem;color:#56636F}
.etf-table td small {display:inline}.etf-bar {display:none}
}
</style>
"""


def held_sources(client):
    return [code for code, weight in client.weights.items() if weight]


def reset_controls(snapshot):
    state = st.session_state
    client = snapshot.clients[state.client]
    state.source = "515050" if client.id == "C002" else held_sources(client)[0]
    state.destination = ("510300" if client.id == "C002" else
                         next(code for code in snapshot.etfs if code != state.source))
    state.amount = 0


def source_changed(snapshot):
    state = st.session_state
    state.amount = 0
    if state.destination not in snapshot.etfs or state.destination == state.source:
        state.destination = next(code for code in snapshot.etfs if code != state.source)


def holding_status(row):
    if row is None:
        return "Not held"
    labels = []
    if row.mismatch:
        labels.append("Mismatch")
    if row.concentration:
        labels.append("Concentration")
    return " + ".join(labels) or "Clear"


def status_label(flagged):
    return ('<span class="etf-status etf-flag">Flagged</span>' if flagged else
            '<span class="etf-status etf-clear">Clear</span>')


def assessment(before, after):
    for title, field in [("Suitability mismatch", "mismatch"), ("Single-ETF concentration", "concentration")]:
        old, new = [sum(getattr(row, field) for row in result.active) for result in (before, after)]
        detail = (f"Client ceiling R{after.ceiling}" if field == "mismatch" else
                  f"Single-holding threshold {percent(after.concentration_limit)}")
        st.html(f'<div class="etf-rule"><strong>{title}</strong> · {status_label(new > 0)}'
                f'<div class="etf-detail">{detail} · Flagged holdings: {old} → {new}</div></div>')
    st.html(f'<div class="etf-rule"><strong>High-risk exposure</strong> · {status_label(after.exposure_flag)}'
            f'<div class="etf-detail">R4/R5 allocation: {percent(before.exposure)} → {percent(after.exposure)}'
            f' · Threshold {percent(after.exposure_limit)}</div></div>')


def allocation_table(snapshot, client, weights, scenario):
    old = {r.ticker: r for r in client.baseline.active}
    new = {r.ticker: r for r in scenario.active}
    headers = ("ETF", "Rating", "Baseline", "Scenario", "Change", "Holding flags (before → after)")
    rows = []
    for code, etf in snapshot.etfs.items():
        if code not in old and code not in new:
            continue
        original, revised = client.weights[code], weights[code]
        bars = []
        for bp, color in ((original, "#A7ADB3"), (revised, "#705F72")):
            bars.append(f'<span>{bp / 100:g}%<span class="etf-bar"><i style="width:{bp / 100}%;'
                        f'background:{color}"></i></span></span>')
        cells = (f'<span><strong>{code}</strong> <small>{escape(ALIASES[code])}</small></span>',
                 f"R{etf.level}", *bars, f"{(revised - original) / 100:+g} pp" if revised != original else "0 pp",
                 f"{holding_status(old.get(code))} → {holding_status(new.get(code))}")
        rows.append("<tr>" + "".join(f'<td data-label="{label}">{cell}</td>'
                                      for label, cell in zip(headers, cells)) + "</tr>")
    st.html('<table class="etf-table" aria-label="Before and after portfolio allocation"><thead><tr>'
            + "".join(f'<th scope="col">{label}</th>' for label in headers) + "</tr></thead><tbody>"
            + "".join(rows) + "</tbody></table>")


def main():
    st.set_page_config(page_title="ETF Suitability Screening Tool", layout="wide")
    st.html(STYLE)
    try:
        snapshot = load_snapshot()
    except (OSError, ValueError) as error:
        logging.getLogger(__name__).warning("Analytical snapshot loading failed (%s).", type(error).__name__)
        st.error("The analytical data snapshot is unavailable. Portfolio screening cannot be performed.")
        st.stop()

    state = st.session_state
    if state.get("client") not in snapshot.clients:
        state.client = "C002"
        reset_controls(snapshot)
    client = snapshot.clients[state.client]
    if state.get("source") not in held_sources(client):
        reset_controls(snapshot)
    if state.get("destination") not in snapshot.etfs or state.destination == state.source:
        state.destination = next(code for code in snapshot.etfs if code != state.source)
    maximum = client.weights[state.source] // 100
    if type(state.get("amount")) is not int or not 0 <= state.amount <= maximum:
        state.amount = 0

    st.html(f'<header class="etf-header"><h1>ETF Suitability Screening Tool</h1>'
            f'<div class="etf-subtitle">Interactive Portfolio Suitability Analysis</div>'
            f'<div class="etf-note">Simulated clients · Historical classifications from '
            f'{snapshot.start} to {snapshot.end}</div></header>')
    st.selectbox("Client and risk tolerance", list(snapshot.clients), key="client",
                 format_func=lambda k: f"{k} · {snapshot.clients[k].name} · {snapshot.clients[k].profile}",
                 on_change=reset_controls, args=(snapshot,))

    weights = transfer(client, state.source, state.destination, state.amount * 100)
    scenario = evaluate_allocation(client.profile, weights, snapshot.etfs)
    before = client.baseline
    old_count = len(alert_ids(client.id, before))
    new_count = len(alert_ids(client.id, scenario))
    delta = new_count - old_count
    net_change = f"{delta:+d}" if delta else "0"
    st.html('<div class="etf-counts">'
            f'<div><span>Baseline alerts</span><strong>{old_count}</strong></div>'
            f'<div><span>Scenario alerts</span><strong>{new_count}</strong></div>'
            f'<div><span>Net change</span><strong>{net_change}</strong></div></div>')

    controls, results = st.columns(2, gap="large")
    with controls:
        st.subheader("Allocation workspace")
        st.caption("Preview one hypothetical transfer from the original allocation.")

        def option(code):
            return f"{code} · {ALIASES[code]} · R{snapshot.etfs[code].level}"

        st.selectbox("Transfer from", held_sources(client), key="source", format_func=option,
                     on_change=source_changed, args=(snapshot,))
        st.selectbox("Transfer to", [k for k in snapshot.etfs if k != state.source],
                     key="destination", format_func=option)
        st.slider("Transfer amount (percentage points)", 0, maximum, step=1, format="%d pp", key="amount")
        st.caption(f"Total allocation: {percent(sum(weights.values()) / TOTAL_BP)}")
        st.button("Reset scenario", on_click=reset_controls, args=(snapshot,))
    with results:
        st.subheader("Risk assessment")
        st.caption("Original portfolio → hypothetical scenario")
        assessment(before, scenario)

    st.subheader("Before/after portfolio comparison")
    allocation_table(snapshot, client, weights, scenario)
    st.subheader("What changed?")
    changes = compare_alerts(client.id, before, scenario)
    groups = {status: [item for item in changes if item.status == status]
              for status in ("Newly triggered", "Resolved", "Unchanged")}
    counts = "".join(f"<span>{status}: <strong>{len(items)}</strong></span>"
                     for status, items in groups.items())
    st.html(f'<div class="etf-transitions">{counts}</div>')
    if not groups["Newly triggered"] and not groups["Resolved"]:
        st.write("The same alert identities remain active." if changes else "Both allocations are clear of screening alerts.")
    elif old_count == new_count:
        st.write(f"The count remains {new_count}, but the affected alert identities changed.")
    for status, group in groups.items():
        if group:
            st.markdown(f"**{status}**")
            for item in group:
                st.markdown(f"- **{item.key[0]}** — {item.explanation}")

    st.divider()
    st.caption("Methodology · English ETF names are descriptive display aliases. "
               "Rules screen active holdings against the client ceiling and concentration limits. "
               "A single transfer cannot clear the original high-risk exposure alert for C002 or C003. "
               "Hypothetical allocations are for historical analysis only. Not investment advice.")


if __name__ == "__main__":
    main()
