# max(A, B) per column. A in rows 0-7, B in rows 8-15, result in rows 16-23.
ltu    [0:8] [8:8]            # tag = A < B
copy   [16:8] [0:8]           # result = A
copy.t [16:8] [8:8]           # where tag: result = B
