#!/usr/bin/env python3
"""Regenerate the tables and figures in results/. Cycle counts come from RTL runs."""
import csv

import numpy as np
from matplotlib.patches import Patch

import apps
import cosim
import isa
from plotstyle import AQUA, BLUE, INK, MUTED, ORANGE, plt

R = cosim.ROOT / "results"
# Eckert et al., Neural Cache (ISCA 2018), 28 nm SPICE, per 256 bitlines.
E_COMPUTE = 25.7 / 256       # pJ per column per compute cycle (two reads + write-back)
E_ACCESS = 13.9 / 256        # pJ per bit of an ordinary read or write


def modes(i):
    """Cycle-by-cycle mode of an instruction: 0 Boolean, 1 arithmetic."""
    n, w = i.n, i.w
    if i.op in ("ADD", "SUB"):
        return [1] * n + [0] * i.cout
    if i.op == "ACC":
        return [1] * w
    if i.op == "LTU":
        return [1] * n
    if i.op == "MUL":
        return [0] * (n + 1) + ([0] + [1] * n + [0]) * (n - 1)
    if i.op == "MACC":
        return [m for j in range(n) for m in [0] + [1] * (w - j)]
    return [0] * i.cycles()


def load_store_bits(i):
    """Bits a conventional load/compute/store of the same operation moves."""
    n, w = i.n, i.w
    if i.op == "LOGIC":
        src = 0 if i.fn in ("ZERO", "ONE", "TAG") else 1 if i.fn in ("A", "NOTA") else 2
        return src * n + n * i.write
    return {"RANGE": n + i.write, "ADD": 3 * n + i.cout, "SUB": 3 * n + i.cout, "ACC": 2 * w + n,
            "LTU": 2 * n, "EQ": 2 * n, "MUL": 4 * n, "MACC": 2 * w + 2 * n, "NOP": 0}[i.op]


def write(name, head, rows):
    with open(R / name, "w", newline="") as f:
        w = csv.writer(f); w.writerow(head); w.writerows(rows)


# ---- instruction costs -----------------------------------------------------
ops = [("8-row OR", isa.rng("OR", 0, 8, 100)), ("8-bit XOR", isa.logic("XOR", 100, 0, 8, 8)),
       ("8-bit ADD", isa.add(100, 0, 8, 8)), ("8-bit SUB", isa.sub(100, 0, 8, 8)),
       ("8-bit compare", isa.ltu(0, 8, 8)), ("24-bit accumulate of 8-bit", isa.acc(100, 24, 0, 8)),
       ("8 x 8 multiply", isa.mul(100, 0, 8, 8)), ("8 x 8 MAC into 20 bits", isa.macc(100, 20, 0, 8, 8))]
rows = []
for name, i in ops:
    r = cosim.run(np.zeros((256, 64), np.uint8), [i])
    assert r["cycles"] == i.cycles() and [r["logic"], r["arith"]] == [modes(i).count(0), modes(i).count(1)]
    imc_e, base = r["cycles"] * E_COMPUTE, load_store_bits(i) * E_ACCESS
    be = max(0.0, (imc_e - base) / load_store_bits(i))
    rows.append([name, r["cycles"], f"{imc_e:.3f}", f"{base:.3f}", f"{base/imc_e:.2f}", f"{be:.3f}"])
write("instruction_cost.csv", ["operation", "cycles", "imc_pj_per_column", "load_store_array_pj", "ratio", "break_even_transfer_pj_per_bit"], rows)

# ---- applications ----------------------------------------------------------
arows, tl = [], {}
for name, f in apps.APPS.items():
    mem, prog, check = f()
    r = cosim.run(mem, prog)
    assert check(r["mem"], r["tag"])
    m = [x for i in prog for x in modes(i)]
    assert (m.count(0), m.count(1)) == (r["logic"], r["arith"])
    tl[name] = m
    imc_e = r["cycles"] * E_COMPUTE
    step = sum(load_store_bits(i) for i in prog) * E_ACCESS
    io = apps.IO_BITS[name] * E_ACCESS
    arows.append([name, len(prog), r["cycles"], r["logic"], r["arith"], int(np.abs(np.diff(m)).sum()),
                  f"{r['cycles']/64:.2f}", f"{imc_e:.2f}", f"{step:.2f}", f"{io:.2f}",
                  f"{max(0, imc_e - io)/apps.IO_BITS[name]:.3f}"])
write("applications.csv", ["application", "instructions", "cycles", "boolean_cycles", "arithmetic_cycles", "mode_switches",
                           "cycles_per_item", "imc_pj_per_item", "load_store_every_step_pj", "load_store_io_only_pj",
                           "break_even_transfer_pj_per_bit"], arows)

# ---- figures ---------------------------------------------------------------
fig, ax = plt.subplots(len(tl), 1, figsize=(8.5, 4.6), layout="constrained")
for a, (name, m) in zip(ax, tl.items()):
    a.imshow([m], aspect="auto", cmap=plt.matplotlib.colors.ListedColormap([BLUE, ORANGE]), vmin=0, vmax=1,
             interpolation="nearest", extent=(0, len(m), 0, 1))
    a.set(yticks=[], xlim=(0, len(m)))
    a.set_title(f"{name.replace('_', ' ')}   ({len(m)} cycles)", fontsize=9)
    a.grid(False); a.spines[:].set_visible(False); a.tick_params(labelsize=8, length=2)
ax[-1].set_xlabel("clock cycle")
fig.legend(handles=[Patch(color=BLUE, label="Boolean"), Patch(color=ORANGE, label="arithmetic")], loc="outside upper right", ncols=2)
fig.savefig(R / "mode_timeline.png"); plt.close(fig)

fig, ax = plt.subplots(figsize=(7.5, 3.4), layout="constrained")
names, ratio = [r[0] for r in rows], [float(r[4]) for r in rows]
ax.barh(names, ratio, height=.55, color=BLUE)
for y, v in enumerate(ratio):
    ax.text(v + .05, y, f"{v:.2f}x", va="center", fontsize=9, color=INK)
ax.axvline(1, color=MUTED, lw=1)
ax.invert_yaxis(); ax.grid(axis="y", visible=False)
ax.set(xlabel="array energy of load / compute / store divided by in-memory energy", title="Above 1x the array wins on access energy alone")
fig.savefig(R / "instruction_energy.png"); plt.close(fig)

with open(cosim.ROOT / "data/sense_margin.csv") as f:
    s = list(csv.DictReader(f))
fig, ax = plt.subplots(figsize=(7.5, 3.4), layout="constrained")
for t, c in ((-40, AQUA), (27, BLUE), (125, ORANGE)):
    q = [r for r in s if int(r["temp_c"]) == t]
    x = [["ss", "fs", "tt", "ff", "sf"].index(r["corner"]) * 4 + [1.62, 1.8, 1.98].index(float(r["vdd"])) for r in q]
    ax.scatter(x, [float(r["t_6sigma_ps"]) / 1e3 for r in q], s=34, color=c, label=f"{t} °C", edgecolors="white", linewidths=.8)
ax.set_xticks([k * 4 + 1 for k in range(5)], ["ss", "fs", "tt", "ff", "sf"])
ax.set(ylim=(0, None), ylabel="discharge time to VDD/2 (ns)", xlabel="process corner, left to right within each: 1.62, 1.80, 1.98 V",
       title="Slowest one-cell discharge, mean + 6 sigma")
ax.legend(ncols=3, loc="upper right")
fig.savefig(R / "sense_time.png"); plt.close(fig)
