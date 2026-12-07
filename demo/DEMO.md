# Recording a 60 to 90 second demo

The video has two parts: a short phone clip of the board, then a screen recording of the terminal while the board
decodes the 1,008 shots. `live_demo.py --board` runs the bench once at full speed (about 1.2 s), then shows the
measured rows at 60 lines per second, so the 1,008 lines take about 17 s and the summary stays on screen.

## Before recording

1. Load the bitstream as in `board/README.md` and check `pl0_ref`. The demo prints the bitstream's SHA-256 and
   the PL clock; it reads the bitstream from `/lib/firmware/xilinx/ls21/ls21.bit.bin` unless `--bitstream PATH` is
   given.
2. Open the terminal you will record (a serial console window on the Mac, or a terminal on the board). Set the font
   to about 18 pt and the window to at least 110 columns by 34 rows. The fixed panel needs the header plus about 20
   rows; with fewer rows the demo falls back to a scrolling view that prints the histogram every 200 shots.
3. In that terminal, `cd ~/kv260-qec-decoder` (or wherever the repository is) and run `sudo -v`, so no password
   prompt appears on camera. If `bench_ls21.py` is not at `board/bench_ls21.py` relative to the demo, pass
   `--bench PATH`.
4. Do one dry run of the command below and check that it ends in PASS. Then `clear`.
5. Close notifications (Focus mode on), hide other windows.

## Screen recording on macOS

1. Press Cmd+Shift+5, choose Record Selected Portion, drag the frame over the terminal window.
2. Options: Microphone None, Show Mouse Clicks off.
3. Click Record, wait one second, then type in the terminal:

        sudo python3 demo/live_demo.py --board --display-rate 60

4. Let it run to the summary (about 20 s in all). Hold the summary for 5 seconds.
5. Optional, about 15 s more: the negative control, which flips the expected frame of shot 500 and must end in FAIL:

        clear
        sudo python3 demo/live_demo.py --board --inject 500 --display-rate 200

6. Stop with the stop button in the menu bar (or Cmd+Ctrl+Esc). The file goes to the Desktop.

## Phone clip of the board

10 to 15 s, in landscape, steady. Start on the whole KV260 with its power and USB cables, then move in on the K26
module (the heat sink) and the cable to the computer. Record it the same day as the screen recording, with the board
running. Do not describe LEDs or anything on the board as showing the decoding; nothing on the board displays it.

## Edit

Phone clip first (about 12 s), then the terminal recording (about 25 s, or 45 s with the control). Speed up nothing
in the terminal part; the pace on screen is set by `--display-rate` and the caption can say so. A caption that fits:
"KV260, decoding 1,008 recorded Google Willow d = 7 shots. Latency counted in PL clocks, compared shot by shot
with a Verilator simulation of the same Verilog."

Never present a replay (`--replay`) as a live run. A replay's header reads "replay of" the CSV and "no hardware access"; a
live run's reads "live run on this board". If a replay is shown, the caption must say so.
