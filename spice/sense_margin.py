#!/usr/bin/env python3
"""Sensing window of the 10T read port, simulated with SKY130 models.

For each corner / temperature / supply point:
  * slowest correct discharge: one conducting cell must pull the bitline below
    VDD/2. 200 mismatched cells give a mean and sigma; the design value is
    mean + 6 sigma.
  * false discharge: a bitline that should stay high leaks through 255
    unselected cells that all store the leaky value, plus one selected cell
    that must not conduct. The time to fall to VDD/2 bounds the window.

Writes data/sense_margin.csv. Usage: sense_margin.py [path to sky130_fd_pr]
"""
import concurrent.futures as cf, csv, os, pathlib, subprocess, sys, tempfile
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODELS = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                      ROOT / "spice/models/sky130/src/sky130_fd_pr").resolve()
W, L, N = 0.42, 0.15, 200
CBL = 300e-15        # assumed load of a 256-row bitline, no extraction
PVTS = [(c, t, v) for c in ("tt", "ss", "ff", "sf", "fs") for t in (-40, 27, 125) for v in (1.62, 1.8, 1.98)]


def spice(pvt, mismatch, body):
    c = MODELS / "cells/nfet_01v8/sky130_fd_pr__nfet_01v8"
    net = f"""* 10T read port
.option scale=1u seed=11
.param mc_mm_switch={mismatch}
.include "{c}__{pvt[0]}.pm3.spice"
.include "{c}__mismatch.corner.spice"
.temp {pvt[1]}
.subckt cell bl wl q
xm1 bl wl x 0 sky130_fd_pr__nfet_01v8 w={W} l={L}
xm2 x q 0 0 sky130_fd_pr__nfet_01v8 w={W} l={L}
.ends
vdd vdd 0 {pvt[2]}
{body}
.end
"""
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        (d / ".spiceinit").write_text("set ngbehavior=hsa\nset skywaterpdk\nset ng_nomodcheck\nset num_threads=1\noption noinit\n")
        (d / "n.sp").write_text(net)
        r = subprocess.run(["ngspice", "-b", "n.sp"], cwd=d, capture_output=True, text=True, env={**os.environ, "HOME": str(d)})
        if not (d / "out.txt").exists():
            raise RuntimeError(r.stdout[-2000:] + r.stderr[-2000:])
        return np.loadtxt(d / "out.txt", ndmin=2)


def point(pvt):
    vdd = pvt[2]
    cells = "\n".join(f"x{i} b{i} wl vdd cell\nc{i} b{i} 0 {CBL}\n.ic v(b{i})={vdd}" for i in range(N))
    a = spice(pvt, 1, f"vwl wl 0 pulse(0 {vdd} 50p 20p 20p 1 2)\n{cells}\n.tran 10p 12n uic\n.control\nrun\n"
                      f"wrdata out.txt {' '.join(f'v(b{i})' for i in range(N))}\n.endc")
    t = np.array([np.interp(-vdd / 2, -a[:, 2 * i + 1], a[:, 0]) for i in range(N)]) - 50e-12
    # Leakage current of the bitline that must stay high, at VDD/2 .. VDD.
    # The cells are instantiated one by one: "m=255" on a subcircuit call is
    # silently ignored by these models under ngspice.
    off = "\n".join(f"xo{i} b 0 vdd cell" for i in range(255))
    b = spice(pvt, 0, f"vb b 0 {vdd}\n{off}\nx1 b vdd 0 cell\n.control\ndc vb {vdd/2} {vdd} {vdd/20}\nwrdata out.txt i(vb)\n.endc")
    leak = -b[:, 1]
    hold = np.trapezoid(CBL / np.maximum(leak, 1e-18), b[:, 0])
    worst = t.mean() + 6 * t.std(ddof=1)
    return [*pvt, f"{t.mean()*1e12:.1f}", f"{t.std(ddof=1)*1e12:.2f}", f"{worst*1e12:.1f}",
            f"{leak[-1]*1e9:.4f}", f"{hold*1e9:.2f}", f"{hold/worst:.1f}"]


if __name__ == "__main__":
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        rows = list(ex.map(point, PVTS))
    with open(ROOT / "data/sense_margin.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["corner", "temp_c", "vdd", "t_mean_ps", "t_sigma_ps", "t_6sigma_ps", "leak_na", "t_hold_ns", "window_ratio"])
        w.writerows(rows)
