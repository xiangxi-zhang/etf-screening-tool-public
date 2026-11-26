"""Institutional Research figures built from validated Stage 4 DataFrames."""

from contextlib import contextmanager

import matplotlib as mpl
from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator, PercentFormatter
from matplotlib.transforms import Bbox


WHITE = "#FFFFFF"
CHARCOAL = "#252D35"
BLUE = "#365B7D"
STEEL = "#829EB6"
SILVER = "#A7ADB3"
ROSE = "#C48D8C"
BURGUNDY = "#79464B"
ALERT = "#A84E50"
GRID = "#E4E6E8"
SECONDARY = "#747980"
RISK_COLORS = dict(zip(("R1", "R2", "R3", "R4", "R5"), (BLUE, STEEL, SILVER, ROSE, BURGUNDY)))
FONT_CHAIN = ("Helvetica", "Arial", "Liberation Sans", "DejaVu Sans")
FONT = next(f for f in FONT_CHAIN if f in font_manager.fontManager.get_font_names())


@contextmanager
def chart_style():
    with mpl.rc_context({
        "font.family": FONT, "font.size": 11, "text.color": CHARCOAL,
        "axes.labelcolor": CHARCOAL, "xtick.color": CHARCOAL, "ytick.color": CHARCOAL,
        "axes.edgecolor": SILVER, "axes.linewidth": 0.7,
        "figure.facecolor": WHITE, "axes.facecolor": WHITE, "savefig.facecolor": WHITE,
    }):
        mpl.rcParams["svg.fonttype"] = "path"
        mpl.rcParams["svg.hashsalt"] = "etf-suitability-v1"
        yield


def _layout(title, subtitle, source_note, *, legend=(), notes=(), height=6.7, left=0.105):
    """Reserve physical space for the header, legend and notes even on tall figures."""
    fig = Figure(figsize=(10.6, height), dpi=100)
    FigureCanvasAgg(fig)
    top = 1.52 if legend else 1.1
    bottom = 0.98 + 0.21 * len(notes)
    ax = fig.add_axes((left, bottom / height, 0.96 - left, 1 - (top + bottom) / height))
    fig.text(0.055, 1 - 0.26 / height, title, fontsize=22, weight="bold", va="top")
    fig.text(0.056, 1 - 0.67 / height, subtitle, fontsize=11, va="top", color=SECONDARY)
    if legend:
        fig.legend(handles=legend, loc="upper left", bbox_to_anchor=(0.055, 1 - 0.96 / height),
                   ncol=len(legend), frameon=False, fontsize=10, handlelength=1.35,
                   columnspacing=1.65, borderaxespad=0, borderpad=0)
    for i, note in enumerate((*notes, source_note)):
        fig.text(0.056, (0.16 + 0.21 * (len(notes) - i)) / height,
                 note, fontsize=9, color=SECONDARY, va="bottom")
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(length=0, pad=7)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, linewidth=0.7)
    ax.xaxis.labelpad = 10
    ax.yaxis.labelpad = 10
    return fig, ax


def _rating_legend():
    return [Patch(facecolor=color, label=rating) for rating, color in RISK_COLORS.items()]


def _scatter_labels(fig, ax, etfs):
    """Choose the first offset fitting the plot and clearing point and prior label bounds."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    points = list(zip(etfs.entity_id, etfs.annualized_volatility, etfs.annualized_return))
    occupied = []
    for _, x, y in points:
        px, py = ax.transData.transform((x, y))
        occupied.append(Bbox.from_extents(px - 7, py - 7, px + 7, py + 7))
    offsets = [(8, 7), (8, -8), (-8, 7), (-8, -8), (0, 14), (0, -14)]
    for code, x, y in points:
        label = ax.annotate(code, (x, y), xytext=offsets[0], textcoords="offset points", fontsize=10, zorder=4)
        for dx, dy in offsets:
            label.set_position((dx, dy))
            label.set_ha("left" if dx > 0 else "right" if dx < 0 else "center")
            label.set_va("bottom" if dy > 0 else "top")
            box = label.get_window_extent(renderer).padded(2)
            if all(ax.bbox.contains(*corner) for corner in box.get_points()) and not any(
                box.overlaps(other) for other in occupied
            ):
                break
        occupied.append(box)


@chart_style()
def risk_return_scatter(etfs, source_note):
    benchmark = Line2D([], [], linestyle="none", marker="D", markerfacecolor=WHITE,
                       markeredgecolor=CHARCOAL, markersize=7, label="Benchmark (510300)")
    fig, ax = _layout("Annualized Risk–Return Profile", "Historical returns and volatility of the selected ETFs",
                      source_note, legend=[*_rating_legend(), benchmark])
    points = etfs.sort_values("entity_id", kind="stable")
    ax.axhline(0, color=SECONDARY, linewidth=0.9, zorder=1)
    for row in points.itertuples():
        is_benchmark = row.entity_id == "510300"
        ax.scatter(row.annualized_volatility, row.annualized_return,
                   marker="D" if is_benchmark else "o", s=88 if is_benchmark else 76,
                   color=RISK_COLORS[row.final_risk_rating],
                   edgecolor=CHARCOAL if is_benchmark else WHITE, linewidth=1.2, zorder=3)
    ax.margins(x=0.12, y=0.17)
    ax.set_xlabel("Annualized Volatility (%)")
    ax.set_ylabel("Annualized Return (%)")
    ax.xaxis.set_major_formatter(PercentFormatter(xmax=1.0, decimals=0))
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=1.0, decimals=0))
    _scatter_labels(fig, ax, points)
    return fig


@chart_style()
def max_drawdown_bar(etfs, source_note):
    ordered = etfs.assign(magnitude=etfs["max_drawdown"].abs()).sort_values(
        ["magnitude", "entity_id"], ascending=[False, True], kind="stable")
    fig, ax = _layout("Maximum Drawdown Magnitude", "Selected ETFs ordered by historical peak-to-trough decline",
                      source_note, legend=_rating_legend(), notes=(
                          "Shown as magnitude; stored as negative values.",
                          "Final risk ratings reflect the higher of the volatility-based and drawdown-based risk classifications.",
                      ))
    bars = ax.bar(ordered.entity_id, ordered.magnitude, width=0.66,
                  color=ordered.final_risk_rating.map(RISK_COLORS))
    ax.bar_label(bars, labels=[f"{value:.1%}" for value in ordered.magnitude], padding=5, fontsize=10)
    ax.set_ylim(0, ordered.magnitude.max() * 1.18 or 0.05)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=1.0, decimals=0))
    ax.set_xlabel("ETF Code")
    ax.set_ylabel("Maximum Drawdown Magnitude (%)")
    return fig


@chart_style()
def risk_level_distribution(classifications, source_note):
    counts = classifications.final_risk_rating.value_counts().reindex(RISK_COLORS, fill_value=0)
    fig, ax = _layout("ETF Risk Rating Distribution", "Final ratings in the selected ETF universe",
                      source_note)
    bars = ax.bar(counts.index, counts, width=0.54, color=list(RISK_COLORS.values()))
    ax.bar_label(bars, labels=[str(n) for n in counts], padding=6, fontsize=12)
    ax.set_ylim(0, counts.max() + 1)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True, nbins=8))
    ax.set_xlabel("Risk Rating")
    ax.set_ylabel("ETF Count")
    return fig


@chart_style()
def client_holdings_vs_ceiling(holdings, source_note):
    legend = [
        Line2D([], [], marker="o", color=BLUE, linestyle="none", label="Within ceiling"),
        Line2D([], [], marker="x", color=ALERT, markeredgewidth=2, linestyle="none", label="Exceeds ceiling"),
        Line2D([], [], marker="o", markerfacecolor="none", markeredgecolor=SECONDARY,
               markersize=10, linestyle="none", label="Client ceiling"),
    ]
    ordered = holdings.sort_values(["client_id", "ticker"], kind="stable")
    height = 3.15 + 0.35 * len(ordered) + 0.36 * ordered.client_id.nunique()
    fig, ax = _layout("Holding Risk Ratings vs. Client Risk Ceilings", "Rating mismatch monitoring",
                      source_note, height=height, left=0.18, legend=legend, notes=(
                          "Red markers indicate holdings whose risk ratings exceed the client's permitted risk ceiling.",
                          "Concentration alerts not shown; see Suitability Flags sheet.",
                      ))
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color=GRID, linewidth=0.7)
    ticks, labels = [], []
    y = 0
    for client_id, group in ordered.groupby("client_id", sort=False):
        if y:
            ax.axhline(y - 0.6, color=GRID, linewidth=0.8)
        ax.text(-0.02, y, f"{client_id}  ·  {group.client_risk_level.iloc[0]}",
                transform=ax.get_yaxis_transform(), ha="right", va="center", weight="bold", fontsize=11)
        y += 1
        for row in group.itertuples():
            level, ceiling = row.etf_risk_level_numeric, row.max_allowed_risk_numeric
            mismatch = row.risk_mismatch_flag
            ax.plot([level, ceiling], [y, y], color=ALERT if mismatch else SILVER, lw=1.5, zorder=2)
            ax.scatter(ceiling, y, s=142, facecolors="none", edgecolors=SECONDARY, linewidths=1.5, zorder=3)
            ax.scatter(level, y, s=80 if mismatch else 44, marker="x" if mismatch else "o",
                       color=ALERT if mismatch else BLUE, linewidths=2 if mismatch else 0, zorder=4)
            if mismatch:
                ax.annotate(f"+{row.risk_gap}", (level, y), xytext=(12, 0), textcoords="offset points",
                            va="center", color=ALERT, weight="bold", fontsize=10)
            ticks.append(y)
            labels.append(row.ticker)
            y += 1
    ax.set_yticks(ticks, labels)
    ax.set_ylim(y - 0.45, -0.55)
    ax.set_xticks(range(1, 6), list(RISK_COLORS))
    ax.set_xlim(0.78, 5.48)
    ax.set_xlabel("Risk Rating")
    return fig


@chart_style()
def portfolio_nav_curve(nav, source_note):
    """Render the notebook's validated model and benchmark NAV observations."""
    from matplotlib.dates import DateFormatter, MonthLocator

    styles = (
        ("Conservative", SILVER, "-.", 1.8),
        ("Balanced", BLUE, "-", 1.8),
        ("Aggressive", BURGUNDY, ":", 2.1),
        ("Benchmark (510300)", "#333333", "--", 1.5),
    )
    period = f"{nav.index[0]:%Y-%m-%d} to {nav.index[-1]:%Y-%m-%d}"
    fig, ax = _layout("Historical Model Portfolio NAV", f"Hypothetical daily fixed weights · {period}",
                      source_note)
    height = fig.get_figheight()
    bounds = ax.get_position()
    ax.set_position((bounds.x0, bounds.y0, bounds.width, 1 - 1.42 / height - bounds.y0))
    for name, color, style, width in styles:
        ax.plot(nav.index, nav[name], label=name, color=color, linestyle=style, linewidth=width)
    fig.legend(handles=ax.lines, loc="upper left", bbox_to_anchor=(0.055, 1 - 0.96 / height),
               ncol=len(styles), frameon=False, fontsize=10, handlelength=2.5,
               columnspacing=1.65, borderaxespad=0, borderpad=0)
    ax.set_xlabel("Trading date")
    ax.set_ylabel("Normalized NAV (opening = 1.0)")
    ax.xaxis.set_major_locator(MonthLocator(bymonth=(1, 7)))
    ax.xaxis.set_major_formatter(DateFormatter("%b %Y"))
    ax.margins(x=0.015)
    return fig
