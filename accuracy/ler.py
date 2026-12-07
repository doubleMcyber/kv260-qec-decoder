#!/usr/bin/env python3
"""Logical error rate of a board run on real Willow d = 7 shots. Python standard library only.

usage: python3 accuracy/ler.py results/board_2026-12-03/ls21_results.csv [--refs accuracy/ler_refs.tsv]
       [--flip N]   (negative control: invert the board frame of results row N before counting)

The board's RESULT_FRAME is its predicted flip of the logical observable for the shot. A shot is a logical failure
when that frame differs from Google's recorded observable flip (obs_flips_actual, bit 0). ler_refs.tsv holds, for
every bench shot (basis, r, shot), the recorded observable, the software model's frame (bd_frame, the frame
column of bench_vectors.txt) and the failure bits of PyMatching 2.4.0 (pm) and correlated PyMatching (pmc) on the
directory's stored SI1000-prior error model. All four decoders are counted on the identical shot list: the shots
in the results file. Intervals are 95% Wilson score intervals.

Last line: `LER shots=N board=F ... -> CONSISTENT` when the board's failures equal the software model's on
every shot, else `-> DIFFERS`.
"""
import argparse, csv, hashlib, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def wilson(k, n, z=1.959963984540054):
    if n == 0: return (0.0, 1.0)
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def fmt(name, k, n):
    lo, hi = wilson(k, n)
    return f"{name:<22s} {k:5d} / {n:<5d} = {100 * k / n:6.2f}%   95% CI {100 * lo:6.2f} .. {100 * hi:6.2f}%"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results"); ap.add_argument("--refs", default=os.path.join(HERE, "ler_refs.tsv"))
    ap.add_argument("--flip", type=int, action="append", default=[], help="results row (0-based) whose frame is inverted")
    a = ap.parse_args()
    refs = {}
    with open(a.refs) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            refs[row["basis"], int(row["r"]), int(row["shot"])] = {k: int(row[k]) for k in ("obs", "bd_frame", "pm", "pmc")}
    rows = list(csv.DictReader(open(a.results)))
    if not rows: sys.exit("results file has no rows")
    for n in a.flip:
        if not 0 <= n < len(rows): sys.exit(f"--flip {n}: results has {len(rows)} rows")
    tot = {}; seen = set(); bad = []
    for i, row in enumerate(rows):
        key = (row["basis"], int(row["r"]), int(row["shot"]))
        if key not in refs: sys.exit(f"row {i}: shot {key} is not in {a.refs}")
        if key in seen: sys.exit(f"row {i}: shot {key} appears twice")
        seen.add(key); ref = refs[key]
        if "expected" in row and int(row["expected"]) != ref["bd_frame"]:
            sys.exit(f"row {i}: expected frame {row['expected']} differs from ler_refs bd_frame {ref['bd_frame']} for {key}")
        frame = int(row["frame"]) ^ (1 if i in a.flip else 0)
        fails = {"board": int(frame != ref["obs"]), "bench decoder (sw)": int(ref["bd_frame"] != ref["obs"]),
                 "PyMatching": ref["pm"], "correlated PyMatching": ref["pmc"]}
        if fails["board"] != fails["bench decoder (sw)"]: bad.append(i)
        for grp in ("all", key[0]):
            t = tot.setdefault(grp, {"n": 0}); t["n"] += 1
            for k, v in fails.items(): t[k] = t.get(k, 0) + v
    print(f"results {a.results} sha256 {hashlib.sha256(open(a.results, 'rb').read()).hexdigest()[:16]}..., "
          f"refs sha256 {hashlib.sha256(open(a.refs, 'rb').read()).hexdigest()[:16]}...")
    if a.flip: print(f"NEGATIVE CONTROL: board frame inverted on results rows {a.flip}")
    for grp in ["all"] + sorted(g for g in tot if g != "all"):
        t = tot[grp]; print(f"-- {grp} shots ({t['n']}), logical failures:")
        for k in ("board", "bench decoder (sw)", "PyMatching", "correlated PyMatching"): print("  " + fmt(k, t[k], t["n"]))
    t = tot["all"]
    print(f"LER shots={t['n']} board={t['board']} bench_sw={t['bench decoder (sw)']} pm={t['PyMatching']} "
          f"pmc={t['correlated PyMatching']} board_vs_sw_differ={len(bad)} -> {'CONSISTENT' if not bad else 'DIFFERS'}")
    if bad: print(f"rows where board and software differ: {bad[:20]}")


if __name__ == "__main__":
    main()
