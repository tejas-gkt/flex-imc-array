import shutil

import pytest

import apps
import cosim
from isa import Golden


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("name", apps.APPS)
def test_app_golden(name, seed):
    mem, prog, check = apps.APPS[name](seed)
    g = Golden(mem.copy()).run(prog)
    assert check(g.mem, g.tag)


@pytest.mark.skipif(not shutil.which("iverilog"), reason="needs Icarus Verilog")
@pytest.mark.parametrize("name", apps.APPS)
def test_app_rtl(name):
    mem, prog, check = apps.APPS[name]()
    r = cosim.run(mem, prog)
    assert check(r["mem"], r["tag"])
    assert r["cycles"] == sum(i.cycles() for i in prog)
