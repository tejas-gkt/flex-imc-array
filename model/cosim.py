"""Run a program on the RTL and return the final state."""
import atexit
import functools
import pathlib
import shutil
import subprocess
import tempfile

import numpy as np

from isa import COLS

ROOT = pathlib.Path(__file__).resolve().parent.parent


@functools.lru_cache(None)
def simulator():
    exe = pathlib.Path(tempfile.mkdtemp(prefix="flex_imc_")) / "flex.vvp"
    atexit.register(shutil.rmtree, exe.parent, ignore_errors=True)
    src = [*sorted((ROOT / "rtl").glob("*.sv")), ROOT / "tb/tb_flex.sv"]
    subprocess.run(["iverilog", "-g2012", f"-I{ROOT/'rtl'}", "-o", str(exe), *map(str, src)],
                   check=True, capture_output=True, text=True)
    return exe


def run(mem, prog, workdir=None, plusargs=()):
    with tempfile.TemporaryDirectory() as tmp:
        d = pathlib.Path(workdir or tmp)
        d.mkdir(parents=True, exist_ok=True)
        (d / "mem_in.hex").write_text("\n".join(
            f"{sum(int(b) << c for c, b in enumerate(row)):016x}" for row in mem) + "\n")
        (d / "prog.hex").write_text("\n".join(f"{p.encode():013x}" for p in prog) + "\n")
        r = subprocess.run(["vvp", str(simulator()), f"+dir={d}", *plusargs], capture_output=True, text=True)
        if r.returncode or "TIMEOUT" in r.stdout:
            raise RuntimeError(r.stdout + r.stderr)
        head, *rows = (d / "log.txt").read_text().split("\n")[:257]
    cyc, cl, ca, tag = head.split()
    bits = lambda h: [int(h, 16) >> c & 1 for c in range(COLS)]
    return dict(mem=np.array([bits(r) for r in rows], np.uint8), tag=np.array(bits(tag), np.uint8),
                cycles=int(cyc), logic=int(cl), arith=int(ca))
