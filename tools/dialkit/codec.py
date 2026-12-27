import struct, sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse import parse
def chunk(b, a):
    alpha = b[a+3]; w,h = struct.unpack_from('<HH', b, a+4); fmt = struct.unpack_from('<H', b, a+8)[0]; X = struct.unpack_from('<H', b, a+10)[0]
    tsz = fmt >> 8
    if tsz == 2: tab = struct.unpack_from('<%dh'%(h+1), b, a+16)
    else: tab = struct.unpack_from('<%db'%(h+1), b, a+16)
    offs = [tab[i] + i*X for i in range(h+1)]   # h+1 entries: last = end sentinel
    base = a + 16 + tsz*(h+1)
    return dict(alpha=alpha,w=w,h=h,fmt=fmt,X=X,offs=offs,base=base)
def tokens(b, c, r):
    ps = 3 if c['alpha'] else 2
    p = c['base'] + c['offs'][r]
    end = c['base'] + c['offs'][r+1]
    n = 0; out = []
    while n < c['w']:
        x = b[p]; p += 1
        if x < 0x80: out.append(('one', x)); n += 1
        elif x < 0xC0:
            m = x & 0x3f
            if ps == 3: al = b[p]; col = struct.unpack_from('<H', b, p+1)[0]
            else: al = 255; col = struct.unpack_from('<H', b, p)[0]
            p += ps; out.append(('run', m, col, al)); n += m
        else:
            m = x & 0x3f; px = []
            for i in range(m):
                px.append((struct.unpack_from('<H', b, p)[0], 255)); p += 2
            out.append(('lit', px)); n += m
    return out, n, p, end

def split565(v): return (v>>11)&31, (v>>5)&63, v&31
def decode_chunk(b, a):
    """Decode a PA image chunk (row-table formats 0x0200/0x0100) -> (RGBA uint8 (h,w,4), info)."""
    import numpy as np
    c = chunk(b, a)
    out = np.zeros((c['h'], c['w'], 4), np.uint8)
    for r in range(c['h']):
        tk, n, p, end = tokens(b, c, r)
        x = 0; prev = 0; pal = 255
        row = out[r]
        def put(v, al):
            nonlocal x
            R, G, B = split565(v); row[x] = (R*255//31, G*255//63, B*255//31, al); x += 1
        for t in tk:
            if t[0] == 'run':
                R, G, B = split565(t[2]); m = min(t[1], c['w']-x)
                row[x:x+m] = (R*255//31, G*255//63, B*255//31, t[3]); x += m; prev = t[2]; pal = t[3]
            elif t[0] == 'lit':
                for v, al in t[1]:
                    put(v, al); prev = v; pal = al
            else:
                code = t[1]
                pr, pg, pb = split565(prev)
                nr = min(31, max(0, pr + ((code >> 5) & 3) - 2))
                ng = min(63, max(0, pg + ((code >> 2) & 7) - 4))
                nb = min(31, max(0, pb + (code & 3) - 2))
                prev = (nr << 11) | (ng << 5) | nb; put(prev, pal)
    return out, c
