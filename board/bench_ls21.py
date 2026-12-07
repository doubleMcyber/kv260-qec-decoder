#!/usr/bin/env python3
"""KV260 bench for the LS21 bitstream: whole Willow d = 7 shots decoded in the programmable logic (PL), with the
final-answer latency read from the RESULT_LATENCY register on every shot. Python standard library only.

usage: sudo python3 bench_ls21.py bench_vectors.txt.gz [--expected expected_ls21.tsv] [--base 0xA0000000]
       [--afi-fs 128|64|32|keep] [--cadence 137] [--out results_ls21.csv]
       python3 bench_ls21.py bench_vectors.txt.gz --sim PATH_TO_tb_srv   (Verilator model of the PL, no hardware)
       control: --inject N flips the expected frame of shot N (the run must end in FAIL with mismatches=1);
       --shots N runs only the first N shots (a partial run always ends in FAIL).

Vector line: `basis r shot NL NLp frame frame_drop w0 .. w_{NLp-1}`, 48-bit syndrome words as 12 hex digits; frame
is the reference frame of the software model of the decoder, which the PL must reproduce bit for bit. Per shot the
bench writes the words into the shot buffer, sets NLAYERS = NLp, FINAL_IDX = NL - 1, BASIS, SHOT_ID and CADENCE,
starts the shot, polls STATUS until done and reads RESULT_FRAME, RESULT_LATENCY, RESULT_WINDOWS and RESULT_SHOT.
RESULT_LATENCY is the number of PL clocks from the clock on which the final real layer is accepted to the clock on
which the frame bit is set (docs/EVIDENCE.md). The PL paces the layers from its own buffer, so the value does not
depend on the processor; it must equal the Verilator value of the same RTL shot for shot.
PASS: every shot of the file run, 0 frame mismatches, 0 overruns, 0 error flags, 0 bad window counts or shot ids,
0 timeouts and 0 latencies different from expected_ls21.tsv.
"""
import argparse, gzip, hashlib, mmap, os, subprocess, sys, time

CTRL, STATUS, NLAYERS, FINAL_IDX, SHOT_ID, CADENCE, PULSE_WIDTH, BASIS = 0x000, 0x004, 0x008, 0x00C, 0x010, 0x014, 0x018, 0x01C
R_FRAME, R_LAT, R_WIN, R_SHOT, VERSION, LAYER0 = 0x020, 0x024, 0x028, 0x02C, 0x030, 0x1000
VERSION_VALUE = 0xD1F00001
MHZ = 124.998749  # pl_clk0 set by ls21.dtso (IOPLL 1499.985 MHz / 12); 2043114 closes timing at 8.000 ns
AFI_FS = 0xFD615000  # FPD_SLCR.AFI_FS: HPM0/HPM1 FPD data width (bits 9:8 HPM0, 11:10 HPM1; 0 = 32, 1 = 64, 2 = 128)


class Mem:
    """32-bit registers through /dev/mem, one aligned 32-bit load or store per rd or wr."""

    def __init__(self, base, size):
        self.fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
        self.m = mmap.mmap(self.fd, size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=base)
        self.w = memoryview(self.m).cast("I")

    def rd(self, off):
        return self.w[off >> 2]

    def wr(self, off, val):
        self.w[off >> 2] = val & 0xFFFFFFFF

    def now(self):
        return time.monotonic()

    def pause(self):
        pass

    def close(self):
        pass


class Sim:
    """The Verilator register server sim/tb_srv.cpp: one AXI4-Lite access per rd or wr."""

    def __init__(self, path):
        self.p = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.clk = 0

    def cmd(self, line):
        self.p.stdin.write(line + "\n")
        reply = self.p.stdout.readline().split()
        if not reply or reply[0] == "E":
            sys.exit(f"sim: {line!r} -> {reply}")
        self.clk = int(reply[-1], 16)
        return reply

    def rd(self, off):
        return int(self.cmd(f"R {off:x}")[1], 16)

    def wr(self, off, val):
        if int(self.cmd(f"W {off:x} {val & 0xFFFFFFFF:x}")[1]):
            sys.exit(f"sim: SLVERR on write to 0x{off:x}")

    def now(self):
        return self.clk / (MHZ * 1e6)

    def pause(self):
        self.cmd("I 40")  # a /dev/mem read on the board takes a few hundred ns; poll at about that spacing

    def close(self):
        self.p.stdin.write("Q\n"); self.p.stdin.close(); self.p.wait()


def set_afi_fs(width):
    page = AFI_FS & ~0xFFF
    m = Mem(page, 0x1000)
    code = {32: 0, 64: 1, 128: 2}[width]
    old = m.rd(AFI_FS - page)
    m.wr(AFI_FS - page, (old & ~0xF00) | (code << 8) | (code << 10))
    return old, m.rd(AFI_FS - page)


def stats(v):
    """mean, median, p99 (nearest rank), worst, best of a list of clock counts."""
    s = sorted(v); n = len(s)
    med = (s[(n - 1) // 2] + s[n // 2]) / 2
    return sum(s) / n, med, s[-(-99 * n // 100) - 1], s[-1], s[0]


def fmt(c):
    return f"{c:.1f} clk ({c / MHZ:.3f} us)" if isinstance(c, float) else f"{c} clk ({c / MHZ:.3f} us)"


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("vectors")
    ap.add_argument("--expected", default=os.path.join(here, "expected_ls21.tsv"))
    ap.add_argument("--shots", type=int, default=0, help="run only the first N shots (partial run, ends in FAIL)")
    ap.add_argument("--base", type=lambda s: int(s, 0), default=0xA0000000)
    ap.add_argument("--afi-fs", default="keep"); ap.add_argument("--cadence", type=int, default=137)
    ap.add_argument("--inject", type=int, default=-1, metavar="N", help="control: flip the expected frame of shot N")
    ap.add_argument("--out", default="results_ls21.csv")
    ap.add_argument("--sim", metavar="TB_SRV", help="Verilator register server instead of /dev/mem")
    a = ap.parse_args()

    raw = (gzip.open if a.vectors.endswith(".gz") else open)(a.vectors, "rb").read()
    lines = raw.decode().splitlines()
    exp = [l.split() for l in open(a.expected) if not l.startswith("#")]
    print(f"vectors {a.vectors} shots={len(lines)} sha256={hashlib.sha256(raw).hexdigest()} "
          f"expected {a.expected} rows={len(exp)} cadence={a.cadence} backend={'sim' if a.sim else 'devmem'}")
    if len(exp) != len(lines):
        sys.exit("expected file and vector file have different shot counts")
    if a.sim:
        m = Sim(a.sim); timeout = 0.005  # simulated seconds (625,000 clocks; a shot needs at most about 40,000)
    else:
        if a.afi_fs != "keep":
            old, new = set_afi_fs(int(a.afi_fs)); print(f"AFI_FS 0x{old:08x} -> 0x{new:08x}")
        m = Mem(a.base, 0x2000); timeout = 0.5
    ver = m.rd(VERSION)
    if ver != VERSION_VALUE:
        sys.exit(f"VERSION reads 0x{ver:08x}, expected 0x{VERSION_VALUE:08x}: LS21 bitstream not loaded, wrong --base, or wrong --afi-fs")
    m.wr(CTRL, 2); m.wr(CTRL, 0)  # soft reset
    m.wr(CADENCE, a.cadence); m.wr(PULSE_WIDTH, 125)
    todo = len(lines) if a.shots <= 0 else min(a.shots, len(lines))
    n = mism = over = err = bad_win = tout = lat_diff = 0
    lats, lat_exp = [], []
    t0 = time.time()
    with open(a.out, "w") as out:
        out.write("n,basis,r,shot,NL,NLp,t,expected,frame,latency_clocks,latency_us,expected_latency,windows,overrun,error,ok\n")
        for line in lines[:todo]:
            p = line.split()
            basis, r, shot, NL, NLp, frame = p[0], int(p[1]), int(p[2]), int(p[3]), int(p[4]), int(p[5])
            e = exp[n]
            if (e[1], int(e[2]), int(e[3])) != (basis, r, shot) or int(e[6]) != frame:
                sys.exit(f"shot {n}: expected file row {e} does not match vector {basis} {r} {shot} frame {frame}")
            L_exp = int(e[5])
            if n == a.inject:
                frame ^= 1
            words = [int(w, 16) for w in p[7:]]
            assert len(words) == NLp and NLp % 21 == 0 and NL <= NLp
            for i, w in enumerate(words):
                m.wr(LAYER0 + 8 * i, w & 0xFFFFFFFF); m.wr(LAYER0 + 8 * i + 4, w >> 32)
            m.wr(NLAYERS, NLp); m.wr(FINAL_IDX, NL - 1); m.wr(BASIS, 1 if basis == "X" else 0); m.wr(SHOT_ID, n)
            m.wr(CTRL, 1)
            deadline = m.now() + timeout; timed_out = 0
            while not (m.rd(STATUS) & 2):
                if m.now() > deadline:
                    timed_out = 1; break
                m.pause()
            st = m.rd(STATUS); got = m.rd(R_FRAME) & 1; lat = m.rd(R_LAT); win = m.rd(R_WIN); sid = m.rd(R_SHOT)
            ov = (st >> 2) & 1; er = (st >> 3) & 1
            exp_win = 2 * (NLp // 21) - 1
            bw = win != exp_win or sid != n
            ok = not (got != frame or ov or er or bw or timed_out or lat != L_exp)
            mism += got != frame; over += ov; err += er; bad_win += bw; tout += timed_out; lat_diff += lat != L_exp
            lats.append(lat); lat_exp.append(L_exp)
            out.write(f"{n},{basis},{r},{shot},{NL},{NLp},{NL % 21 or 21},{frame},{got},{lat},{lat / MHZ:.3f},{L_exp},"
                      f"{win},{ov},{er},{int(ok)}\n")
            if timed_out:
                print(f"shot {n}: no done within {timeout} s (STATUS 0x{st:08x}); soft reset and continue")
                m.wr(CTRL, 2); m.wr(CTRL, 0); m.wr(CADENCE, a.cadence); m.wr(PULSE_WIDTH, 125)
            n += 1
    m.close()
    dt = time.time() - t0
    if n == 0:
        sys.exit("no shots run")
    mean, med, p99, worst, best = stats(lats)
    emean, emed, ep99, eworst, ebest = stats(lat_exp)
    print(f"measured RESULT_LATENCY over {n} shots: mean {fmt(mean)}  median {fmt(med)}  p99 {fmt(p99)}  worst {fmt(worst)}  best {fmt(best)}")
    print(f"Verilator (expected_ls21.tsv), same shots: mean {fmt(emean)}  median {fmt(emed)}  p99 {fmt(ep99)}  worst {fmt(eworst)}  best {fmt(ebest)}")
    passed = n == len(lines) and mism == over == err == bad_win == tout == lat_diff == 0
    print(f"LS21 shots={n}/{len(lines)} mismatches={mism} overruns={over} errors={err} bad_window_or_id={bad_win} "
          f"timeouts={tout} latency_differs={lat_diff} mean={mean:.1f} median={med:.1f} p99={p99} worst={worst} clk "
          f"mean_us={mean / MHZ:.3f} worst_us={worst / MHZ:.3f} wall={dt:.1f} s -> {'PASS' if passed else 'FAIL'}")


if __name__ == "__main__":
    main()
