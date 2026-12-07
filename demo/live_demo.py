#!/usr/bin/env python3
"""Live terminal view of the KV260 decoder run, for screen recording.

Two modes, Python 3 standard library only:

  On the KV260 (needs root for /dev/mem, the bitstream must be loaded, see board/README.md):
      sudo python3 demo/live_demo.py --board [--display-rate 60]

  On any machine, from a saved results CSV of an earlier run:
      python3 demo/live_demo.py --replay results/board_2026-12-03/ls21_results.csv \
          --log results/board_2026-12-03/ls21_bench.log [--display-rate 60]

Board mode does not drive the hardware itself. It runs the unchanged bench (board/bench_ls21.py) once, at full speed,
which writes every shot to the PL, reads RESULT_FRAME and RESULT_LATENCY back and writes a CSV. That takes about
1.2 s for 1,008 shots. The demo then shows the measured rows at a readable pace (--display-rate lines per second).
Only the display is paced; every number on screen is a value the PL returned, or a statistic computed from them.
The PASS/FAIL banner uses the bench's own verdict line and an independent recount from the CSV, and says so if they
differ.

Columns of a shot line: shot number, basis (X or Z), rounds in the shot, decoded frame bit, the board's
RESULT_LATENCY (clocks and microseconds after the final round), the Verilator value of the same RTL for the same
shot, and a tick when the frame and the latency both equal the reference.
"""
import argparse, bisect, csv, hashlib, os, re, shutil, subprocess, sys, tempfile, time

MHZ = 124.998749  # pl_clk0 of this bitstream: IOPLL 1499.985 MHz / 12 (8.000 ns); same constant as the bench
CADENCE = 137     # clocks per syndrome round, set by the bench
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


# ---------------------------------------------------------------------------------------------- terminal helpers
class Term:
    def __init__(self, color, ascii_only, panel):
        self.tty = sys.stdout.isatty()
        self.color = color and self.tty
        self.panel = panel and self.tty
        self.ok = "ok" if ascii_only else "✓"
        self.bad = "XX" if ascii_only else "✗"
        self.block = "#" if ascii_only else "█"
        self.w, self.h = shutil.get_terminal_size((100, 40))

    def c(self, code, s):
        return f"\x1b[{code}m{s}\x1b[0m" if self.color else s

    def out(self, s):
        sys.stdout.write(s)


def stats(v):
    """mean, median, p99 (nearest rank), worst, best; the same rule as board/bench_ls21.py."""
    s = sorted(v); n = len(s)
    return sum(s) / n, (s[(n - 1) // 2] + s[n // 2]) / 2, s[-(-99 * n // 100) - 1], s[-1], s[0]


def us(c):
    return c / MHZ


# ---------------------------------------------------------------------------------------------- inputs
def read_rows(path):
    rows = list(csv.DictReader(open(path)))
    need = {"n", "basis", "r", "shot", "expected", "frame", "latency_clocks", "expected_latency", "overrun", "ok"}
    missing = need - set(rows[0]) if rows else need
    if missing:
        sys.exit(f"{path}: missing columns {sorted(missing)}")
    return rows


def parse_log(text):
    """Pull the facts the bench printed: shot count and vector sha256, verdict line, wall time."""
    info = {}
    m = re.search(r"vectors \S+ shots=(\d+) sha256=([0-9a-f]{64})", text)
    if m:
        info["file_shots"], info["vec_sha"] = int(m.group(1)), m.group(2)
    for line in text.splitlines():
        if line.startswith("LS21 shots="):
            info["verdict_line"] = line.strip()
            info["verdict"] = "PASS" if line.rstrip().endswith("PASS") else "FAIL"
            w = re.search(r"wall=([\d.]+) s", line)
            if w:
                info["wall"] = float(w.group(1))
            t = re.search(r"shots=(\d+)/(\d+)", line)
            if t:
                info["file_shots"] = int(t.group(2))
    m = re.search(r"ls21 sha256 ([0-9a-f]{64})", text)
    if m:
        info["bit_sha"] = m.group(1)
    m = re.search(r"ls21 pl0 (\d+) Hz", text)
    if m:
        info["pl0_hz"] = int(m.group(1))
    return info


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def board_model():
    for p in ("/sys/firmware/devicetree/base/model", "/proc/device-tree/model"):
        try:
            return open(p, "rb").read().rstrip(b"\0").decode(errors="replace").strip()
        except OSError:
            pass
    return "unknown (device-tree model not readable)"


def pl0_rate():
    """pl0_ref rate from the common clock framework (needs root). None if not readable."""
    try:
        for line in open("/sys/kernel/debug/clk/clk_summary"):
            f = line.split()
            if f and f[0] == "pl0_ref" and len(f) > 4:
                return int(f[4])
    except (OSError, ValueError):
        pass
    return None


def run_board(a):
    bench = a.bench or os.path.join(ROOT, "board", "bench_ls21.py")
    vectors = a.vectors or os.path.join(os.path.dirname(bench), "bench_vectors.txt.gz")
    for p in (bench, vectors, a.bitstream):
        if not os.path.exists(p):
            sys.exit(f"not found: {p}")
    if os.geteuid() != 0:
        sys.exit("board mode reads /dev/mem through the bench: run with sudo")
    header = {
        "source": "live run on this board",
        "board": board_model(),
        "pl0_hz": pl0_rate(),
        "bit_sha": sha256_file(a.bitstream),
        "bit_name": a.bitstream,
    }
    out_csv = a.out or os.path.join(tempfile.mkdtemp(prefix="ls21demo_"), "results_live.csv")
    cmd = [sys.executable, bench, vectors, "--afi-fs", a.afi_fs, "--out", out_csv]
    if a.inject >= 0:
        cmd += ["--inject", str(a.inject)]
    print(f"measuring: {' '.join(cmd)}", flush=True)
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True)
    header["measure_s"] = time.time() - t0
    log_path = os.path.splitext(out_csv)[0] + ".log"
    with open(log_path, "w") as f:
        f.write(p.stdout + p.stderr)
    if p.returncode != 0 or not os.path.exists(out_csv):
        sys.stdout.write(p.stdout + p.stderr)
        sys.exit(f"bench exited with {p.returncode}; nothing to show")
    header.update(parse_log(p.stdout))
    header["csv"], header["log"] = out_csv, log_path
    return read_rows(out_csv), header


def run_replay(a):
    header = {"source": f"replay of {a.replay}", "board": "(replay: no hardware access on this machine)"}
    if a.log:
        header.update(parse_log(open(a.log).read()))
    if a.run_log:
        header.update({k: v for k, v in parse_log(open(a.run_log).read()).items() if k in ("bit_sha", "pl0_hz")})
    if "bit_sha" not in header and a.bitstream and os.path.exists(a.bitstream):
        header["bit_sha"] = sha256_file(a.bitstream)
        header["bit_note"] = "sha256 of the bitstream file on this machine, not read from the run"
    header["csv"] = a.replay
    return read_rows(a.replay), header


# ---------------------------------------------------------------------------------------------- display
def draw_header(t, h, n_rows):
    lines = []
    title = " KV260 real-time surface-code decoder: Google Willow d = 7 shots, final-answer latency "
    lines.append(t.c("1;7", title.ljust(min(t.w, 118))))
    hz = h.get("pl0_hz")
    clk = f"PL clock 124.998749 MHz (8.000 ns), us = clocks / 124.998749" + (f"; pl0_ref reads {hz} Hz" if hz else "")
    lines.append(f" board     {h['board']}")
    lines.append(f" clock     {clk}")
    bs = h.get("bit_sha")
    lines.append(f" bitstream sha256 {bs if bs else 'not available'}" + (f"  ({h['bit_note']})" if h.get("bit_note") else ""))
    shots = h.get("file_shots", n_rows)
    vs = h.get("vec_sha", "")
    lines.append(f" shots     {n_rows} of {shots} in the vector file" + (f", sha256 {vs[:16]}..." if vs else "")
                 + f"; one syndrome round every {CADENCE} clocks = {CADENCE / MHZ:.3f} us")
    wall = h.get("wall")
    meas = f"{wall:.1f} s" if wall is not None else "see log"
    lines.append(t.c("33", f" source    {h['source']}. Measurement ran at full speed ({meas} for all shots); "
                           f"only this display is paced."))
    lines.append(t.c("2", "  shot  basis rounds frame |  board latency      | Verilator  | match"))
    return lines


def hist_lines(t, lat_us, counts_final, lo, hi, nb, marks, rows_avail):
    width = max(10, min(t.w, 118) - 30)
    edges = [lo + (hi - lo) * i / nb for i in range(nb + 1)]
    counts = [0] * nb
    for x in lat_us:
        counts[min(nb - 1, int((x - lo) / (hi - lo) * nb))] += 1
    top = max(counts_final) or 1
    out = []
    for i in range(nb):
        bar = t.block * int(round(counts[i] / top * width))
        tag = "".join(f" <{name}" for name, v in marks if edges[i] <= v < edges[i + 1] or (i == nb - 1 and v == hi))
        out.append(f" {edges[i]:5.1f}-{edges[i + 1]:5.1f} us |{t.c('36', bar)} {counts[i]}{t.c('1', tag)}")
    return out[:rows_avail]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--board", action="store_true", help="measure on this KV260 now (sudo), then show the run")
    g.add_argument("--replay", metavar="CSV", help="show a saved results CSV (any machine)")
    ap.add_argument("--log", help="replay: the bench log of the same run (adds verdict, vector sha256, wall time)")
    ap.add_argument("--run-log", help="replay: a loader log with the 'ls21 sha256' and 'ls21 pl0' lines")
    ap.add_argument("--display-rate", type=float, default=60.0, help="shot lines per second on screen (default 60)")
    ap.add_argument("--bitstream", default="/lib/firmware/xilinx/ls21/ls21.bit.bin",
                    help="bitstream file whose sha256 the header shows (board mode: the loaded one)")
    ap.add_argument("--bench", help="board: path to bench_ls21.py (default: ../board/bench_ls21.py)")
    ap.add_argument("--vectors", help="board: vector file (default: bench_vectors.txt.gz next to the bench)")
    ap.add_argument("--afi-fs", default="128", help="board: passed to the bench (default 128)")
    ap.add_argument("--inject", type=int, default=-1, metavar="N",
                    help="board: negative control, flip the expected frame of shot N (run must end in FAIL)")
    ap.add_argument("--out", help="board: where the bench writes its CSV (log goes next to it)")
    ap.add_argument("--no-color", action="store_true"); ap.add_argument("--ascii", action="store_true")
    ap.add_argument("--plain", action="store_true", help="no fixed panel: print the histogram every 200 shots")
    a = ap.parse_args()
    if a.replay and a.bitstream == "/lib/firmware/xilinx/ls21/ls21.bit.bin":
        a.bitstream = os.path.join(ROOT, "board", "ls21.bit.bin")

    rows, h = run_board(a) if a.board else run_replay(a)
    t = Term(not a.no_color, a.ascii, not a.plain)
    n_all = len(rows)
    L_all = [int(r["latency_clocks"]) for r in rows]
    lat_all_us = [us(x) for x in L_all]
    nb = 11
    lo, hi = 0.0, max(2.0, 2.0 * -(-max(lat_all_us) // 2.0))
    final_counts = [0] * nb
    for x in lat_all_us:
        final_counts[min(nb - 1, int((x - lo) / (hi - lo) * nb))] += 1

    head = draw_header(t, h, n_all)
    panel_h = nb + 3
    delay = 1.0 / a.display_rate if a.display_rate > 0 else 0.0
    use_panel = t.panel and t.h >= len(head) + panel_h + 6
    if use_panel:
        top, bottom = len(head) + 1, t.h - panel_h - 1
        t.out("\x1b[2J\x1b[H" + "\n".join(head) + "\n")
        t.out(f"\x1b[{top};{bottom}r\x1b[{bottom};1H")
    else:
        print("\n".join(head))

    seen, seen_sorted = [], []
    good = mism = lat_diff = over = 0
    try:
        for i, r in enumerate(rows):
            L, Le = int(r["latency_clocks"]), int(r["expected_latency"])
            fr, fe = int(r["frame"]), int(r["expected"])
            ov = int(r["overrun"]); er = int(r.get("error", "0") or 0)
            ok = fr == fe and L == Le and ov == 0 and er == 0 and r["ok"] == "1"
            good += ok; mism += fr != fe; lat_diff += L != Le; over += ov
            seen.append(L); bisect.insort(seen_sorted, L)
            tick = t.c("32", t.ok) if ok else t.c("1;31", t.bad)
            line = (f"  {int(r['n']):4d}    {r['basis']}    {int(r['r']):4d}    {fr}   | {L:5d} clk {us(L):7.3f} us | "
                    f"{Le:5d} clk  |  {tick}")
            t.out(("\n" if use_panel else "") + line + ("" if use_panel else "\n"))
            if use_panel:
                mean, med, p99, worst, best = stats(seen)
                hl = hist_lines(t, [us(x) for x in seen], final_counts, lo, hi, nb,
                                [("mean", us(mean)), ("p99", us(p99)), ("worst", us(worst))], nb)
                st = (f" n {len(seen):4d}/{n_all}  mean {us(mean):6.3f} us  median {us(med):6.3f}  p99 {us(p99):6.3f}  "
                      f"worst {us(worst):6.3f}  matches {good}/{len(seen)}  overruns {over}")
                panel = [t.c("2", " latency after the final round, histogram so far:")] + hl + [t.c("1", st)]
                t.out("\x1b7")
                for k, pl in enumerate(panel):
                    t.out(f"\x1b[{t.h - panel_h + k};1H\x1b[2K{pl}")
                t.out("\x1b8")
            elif a.plain and (i + 1) % 200 == 0:
                mean, med, p99, worst, best = stats(seen)
                print("\n".join(hist_lines(t, [us(x) for x in seen], final_counts, lo, hi, nb,
                                           [("mean", us(mean)), ("p99", us(p99)), ("worst", us(worst))], nb)))
            sys.stdout.flush()
            if delay:
                time.sleep(delay)
    finally:
        if use_panel:
            t.out(f"\x1b[r\x1b[{t.h};1H\n")
            sys.stdout.flush()

    mean, med, p99, worst, best = stats(L_all)
    shots_in_file = h.get("file_shots", n_all)
    recount = "PASS" if (good == n_all == shots_in_file) else "FAIL"
    bench = h.get("verdict")
    verdict = recount if bench in (None, recount) else "FAIL"
    color = "1;42;30" if verdict == "PASS" else "1;41;37"
    print()
    print(t.c(color, f"  {verdict}  ".center(min(t.w, 118))))
    print(f" {n_all} of {shots_in_file} shots: {good} with frame and latency equal to the Verilator reference, "
          f"frame mismatches {mism}, latency differences {lat_diff}, overruns {over}")
    print(f" latency after the final round: mean {mean:.1f} clk ({us(mean):.3f} us)  median {med:.1f} clk ({us(med):.3f} us)"
          f"  p99 {p99} clk ({us(p99):.3f} us)  worst {worst} clk ({us(worst):.3f} us)  best {best} clk ({us(best):.3f} us)")
    print(f" input cadence: one round every {CADENCE} clocks = {CADENCE / MHZ:.3f} us (Willow cycle about 1.1 us), "
          f"{over} overruns")
    if bench:
        print(f" bench verdict line: {h['verdict_line']}")
        if bench != recount:
            print(t.c("1;31", f" the bench says {bench} but the recount from the CSV says {recount}: treat as FAIL"))
    else:
        print(" bench verdict line: not given (use --log); verdict from the CSV recount only")
    if h.get("csv"):
        print(f" data: {h['csv']}" + (f", log {h['log']}" if h.get("log") else ""))
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
