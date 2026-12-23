import re

import isa


def test_encodings_match_rtl_header():
    import cosim
    src = (cosim.ROOT / "rtl/imc_pkg.svh").read_text()
    for prefix, table in (("OP", isa.OPS), ("FN", isa.FNS)):
        rtl = {k: int(v) for k, v in re.findall(rf"`define {prefix}_(\w+)\s+4'd(\d+)", src)}
        assert rtl == table


def test_assembler():
    p = isa.assemble("""
        xor   [40:32] [0:32] [80:32]     # comment
        add.t [16:9] [0:8] [8:8]
        or.range tag=load [0:8]
        macc  [16:20] [0:8] [8:8]
    """)
    assert [i.op for i in p] == ["LOGIC", "ADD", "RANGE", "MACC"]
    assert p[1].cout and p[1].pred == "t" and p[3].w == 20 and not p[2].write
