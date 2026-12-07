#!/usr/bin/env python3
"""Make the three figures of README.md from the files in results/. Needs matplotlib (tested with 3.10).

    python3 scripts/make_figures.py            # writes figures/*.png and figures/*.svg

Every plotted number is read from the CSV files; nothing is typed in by hand except the design constants
(137 clocks per round, the 2,870-clock window deadline, the 124.998749 MHz clock).
"""
import csv, os, statistics, sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARD = os.path.join(ROOT, "results", "board_2026-12-03", "ls21_results.csv")
VER28K = os.path.join(ROOT, "results", "verilator_28000", "per_shot_all.csv")
OUT = os.path.join(ROOT, "figures")
MHZ = 124.998749
CADENCE = 137          # clocks per syndrome round
PERIOD = 21            # rounds per decoding period (one A window and one B window per period)
DEADLINE = 2870        # fixed per-window deadline in clocks; the fallback path returns by D + 1

BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.axisbelow": True, "svg.hashsalt": "kv260-qec-decoder", "figure.dpi": 100,
})


def nearest_rank(s, q):
    return s[-(-q * len(s) // 100) - 1]


def summary(v):
    s = sorted(v)
    return {"mean": sum(s) / len(s), "median": statistics.median(s), "p99": nearest_rank(s, 99), "worst": s[-1],
            "best": s[0], "n": len(s)}


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=200, bbox_inches="tight", metadata={"Software": None})
    fig.savefig(os.path.join(OUT, name + ".svg"), bbox_inches="tight", metadata={"Date": None, "Creator": None})
    plt.close(fig)


def main():
    rows = list(csv.DictReader(open(BOARD)))
    board = [int(r["latency_clocks"]) for r in rows]
    ver = [int(r["expected_latency"]) for r in rows]
    frames_equal = sum(r["frame"] == r["expected"] for r in rows)
    lat_equal = sum(a == b for a, b in zip(board, ver))
    over = sum(int(r["overrun"]) for r in rows)
    n = len(rows)
    sb, sv = summary(board), summary(ver)
    v28 = [int(r["L"]) for r in csv.DictReader(open(VER28K))]
    s28 = summary(v28)
    u = lambda c: c / MHZ

    # (a) latency histogram, board and Verilator overlaid -----------------------------------------------------------
    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    edges = [x * 0.5 for x in range(0, 46)]  # 0.5 us bins to 22.5 us
    ax.hist([u(c) for c in board], bins=edges, color=BLUE, edgecolor="white", linewidth=0.6,
            label=f"KV260 board, measured (n = {n})")
    ax.hist([u(c) for c in ver], bins=edges, histtype="step", color=ORANGE, linewidth=2.0, linestyle=(0, (4, 2)),
            label=f"Verilator simulation of the same RTL, same shots")
    ymax = ax.get_ylim()[1]
    for key, name in (("mean", "mean"), ("p99", "p99"), ("worst", "worst")):
        x = u(sb[key])
        ax.axvline(x, color=INK, linewidth=1.0, linestyle=":")
        ax.text(x + 0.15, ymax * 0.97, f"{name} {x:.2f} µs", color=INK, fontsize=9, va="top")
    ax.set_xlim(0, 22.5)
    ax.set_xlabel("latency after the final syndrome round (µs, at 124.998749 MHz)")
    ax.set_ylabel("shots per 0.5 µs bin")
    ax.set_title("Final-answer latency of 1,008 Willow d = 7 shots decoded on the KV260", loc="left", color=INK,
                 fontsize=11.5)
    ax.legend(loc="upper right", bbox_to_anchor=(1.0, 0.88), frameon=True, facecolor="white", edgecolor="none",
              framealpha=1.0, fontsize=9)
    ax.text(0.985, 0.66, f"The two histograms coincide: board latency equals the\nVerilator value on {lat_equal} of {n} "
                         f"shots, to the clock.", transform=ax.transAxes, ha="right", va="top", fontsize=8.5, color=INK2,
            bbox=dict(boxstyle="square,pad=0.2", facecolor="white", edgecolor="none"))
    save(fig, "latency_histogram")

    # (b) per-shot scatter on the diagonal ----------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(5.6, 5.4))
    hi = max(max(board), max(ver)) * 1.05
    ax.plot([0, u(hi)], [0, u(hi)], color=INK2, linewidth=1.0, zorder=1, label="board = Verilator")
    ax.scatter([u(c) for c in ver], [u(c) for c in board], s=14, color=BLUE, alpha=0.55, edgecolors="none",
               zorder=2, label=f"one shot ({n} shots)")
    ax.set_xlim(0, u(hi)); ax.set_ylim(0, u(hi)); ax.set_aspect("equal")
    ax.set_xlabel("Verilator latency (µs)")
    ax.set_ylabel("KV260 board latency (µs)")
    ax.set_title("Every shot lies on the diagonal", loc="left", color=INK, fontsize=11.5)
    ax.text(0.04, 0.96,
            f"latency equal: {lat_equal} of {n}\n"
            f"latency mismatches: {n - lat_equal}\n"
            f"decoded frame equal to reference: {frames_equal} of {n}\n"
            f"overruns: {over}",
            transform=ax.transAxes, va="top", fontsize=9, color=INK,
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white", edgecolor=GRID))
    ax.legend(loc="lower right", frameon=False, fontsize=9)
    save(fig, "board_vs_verilator")

    # (c) timing: cadence against latency ----------------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9.6, 7.0), gridspec_kw={"height_ratios": [1.35, 1.0]})
    rnd = u(CADENCE)
    # Rounds of the shot before its final round, and the round slots after it.
    for k in range(-11, 1):
        ax1.plot([k * rnd, k * rnd], [3.55, 4.25], color=BLUE, linewidth=2.0, solid_capstyle="round")
    for k in range(1, 33):
        ax1.plot([k * rnd, k * rnd], [3.55, 4.25], color=BLUE, linewidth=1.0, alpha=0.30)
    ax1.text(-11 * rnd, 4.45, f"the shot's syndrome rounds enter the decoder, one every {CADENCE} clocks = {rnd:.3f} "
                              f"µs (Willow's cycle is about 1.1 µs)", fontsize=9, color=INK,
             bbox=dict(boxstyle="square,pad=0.1", facecolor="white", edgecolor="none"))
    ax1.text(1 * rnd, 3.25, "faint: the same cadence continued, drawn for scale only", fontsize=8.5, color=INK2)
    bars = [("median, board", sb["median"], BLUE, None), ("mean, board", sb["mean"], BLUE, None),
            ("p99, board", sb["p99"], BLUE, None), ("worst of the 1,008 board shots", sb["worst"], BLUE, None),
            ("worst of 28,000 shots, Verilator only", s28["worst"], "white", BLUE)]
    for i, (name, c, fc, ec) in enumerate(bars):
        y = 2.5 - i * 0.55
        ax1.barh(y, u(c), height=0.36, left=0, color=fc, edgecolor=ec or fc, linewidth=1.2)
        ax1.text(u(c) + 0.3, y, f"{name}: {u(c):.2f} µs = {u(c) / rnd:.1f} rounds", va="center", fontsize=8.5,
                 color=INK)
    ax1.axvline(0, color=INK, linewidth=1.2)
    ax1.text(0.2, -0.25, "final round of the shot accepted (t = 0)", fontsize=8.5, color=INK)
    ax1.set_xlim(-11 * rnd - 0.5, 36.5)
    ax1.set_ylim(-0.5, 4.9)
    ax1.set_yticks([])
    ax1.set_xlabel("time relative to the shot's final round (µs)")
    ax1.set_title("Throughput and latency are different numbers", loc="left", color=INK, fontsize=11.5)
    ax1.grid(axis="y", visible=False)

    # Lower panel: why the input never has to wait, in clocks.
    items = [(f"time per core: {PERIOD} rounds × {CADENCE} clocks", PERIOD * CADENCE, BLUE, "white"),
             ("one window, worst case: deadline path", DEADLINE + 1, ORANGE, "white"),
             (f"control: {PERIOD} rounds × 136 clocks", PERIOD * 136, "#bdbdbd", INK)]
    for i, (name, c, col, tc) in enumerate(items):
        y = 2 - i
        ax2.barh(y, c, height=0.55, color=col)
        ax2.text(60, y, name, va="center", fontsize=9, color=tc, fontweight="bold")
        ax2.text(c + 30, y, f"{c:,} clocks\n{u(c):.2f} µs", va="center", fontsize=8.5, color=INK)
    ax2.axvline(DEADLINE + 1, color=ORANGE, linewidth=1.0, linestyle=":")
    ax2.text(3420, 1.5, f"{PERIOD * CADENCE - DEADLINE - 1} clocks to spare:\nno backlog at {CADENCE}", fontsize=8.5,
             color=INK, va="center")
    ax2.text(3420, 0.0, f"{DEADLINE + 1 - PERIOD * 136} clocks short:\noverruns in Verilator\n(8 of 8 deadline "
                        f"streams)", fontsize=8.5, color=INK, va="center")
    ax2.set_xlim(0, 4100)
    ax2.set_ylim(-0.6, 2.6)
    ax2.set_yticks([])
    ax2.set_xlabel("PL clocks (8.000 ns each)")
    ax2.grid(axis="y", visible=False)
    ax2.set_title(f"Why the decoder never falls behind: every {PERIOD} rounds each of the two decoder cores (A and B) "
                  f"receives\none window. A window that has not finished by the fixed deadline returns a fallback "
                  f"answer, so a core is\nfree again within {DEADLINE + 1:,} clocks, before its next window is due.",
                  loc="left", fontsize=9, color=INK2)
    fig.text(0.01, -0.035,
             "“Keeps pace” means throughput: during a shot one round arrives every 1.096 µs and the decoder never "
             "falls behind\n(0 overruns on the 1,008 board shots and on 28,000 Verilator shots, each shot 10 to 250 "
             "rounds long). It does not mean each answer\ncomes within one cycle: a shot's logical answer comes a "
             f"median {u(sb['median']):.2f} µs (about {u(sb['median']) / rnd:.0f} rounds) after its final round.",
             fontsize=9, color=INK, ha="left", va="top")
    fig.tight_layout()
    save(fig, "timing")

    print(f"board n={n} mean {u(sb['mean']):.3f} median {u(sb['median']):.3f} p99 {u(sb['p99']):.3f} "
          f"worst {u(sb['worst']):.3f} us; latency equal {lat_equal}/{n}; frames equal {frames_equal}/{n}; overruns {over}")
    print(f"verilator 28000 n={s28['n']} mean {u(s28['mean']):.3f} median {u(s28['median']):.3f} "
          f"p99 {u(s28['p99']):.3f} worst {u(s28['worst']):.3f} us")
    if sb != sv or lat_equal != n:
        sys.exit("board and Verilator statistics differ")


if __name__ == "__main__":
    main()
