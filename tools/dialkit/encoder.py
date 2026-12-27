"""JYouPro / Keeprapid dial .bin encoder (model 00370008, 360x360).

Format (reverse-engineered, verified on 99 official dials):
  0x00 "pa" ff ff | u32 filesize-64 | u32 CRC32(b[0x40:]) | name ascii(14) 00 00 | ff.. | @0x38 00000000 40000000 | ff.. to 0x80
  0x80 "WF" 02 04 | zeros | @+0x2A u16 w, u16 h, u16 n | @+0x30 u32 filesize-128 | element table (20B each) | image chunks
  element: <IBBHHHHHI> off(rel 0x80), type, id, frames, x, y (centre), a, b, c
  chunk:   "PA" 00 alpha | u16 w | u16 h(total) | u16 fmt (0x0200=int16 table) | u16 X | 4x00 |
           (h+1) x int16 row table: row_off[i] = tab[i] + i*X | RLE rows
  RLE: 0x80|n run (opaque: col16 ; alpha chunk: a8 col16), 0xC0|n literal of n col16 (opaque),
       0x00-0x7F single pixel = delta from previous colour: 0 RR GGG BB, d = (RR-2, GGG-4, BB-2)
"""
import struct, zlib
import numpy as np

def to565(rgb):
    rgb = rgb.astype(np.int32)
    r = (rgb[..., 0] * 31 + 127) // 255
    g = (rgb[..., 1] * 63 + 127) // 255
    b = (rgb[..., 2] * 31 + 127) // 255
    return (r << 11) | (g << 5) | b

def _delta(prev, cur):
    pr, pg, pb = (prev >> 11) & 31, (prev >> 5) & 63, prev & 31
    cr, cg, cb = (cur >> 11) & 31, (cur >> 5) & 63, cur & 31
    dr, dg, db = cr - pr, cg - pg, cb - pb
    if -2 <= dr <= 1 and -4 <= dg <= 3 and -2 <= db <= 1:
        return ((dr + 2) << 5) | ((dg + 4) << 2) | (db + 2)
    return None

def encode_row(cols, alphas, has_alpha):
    """cols: list of RGB565 ints, alphas: list 0..255. Returns bytes."""
    out = bytearray(); n = len(cols); i = 0
    prev = 0; prev_opaque = False   # delta/literal only between fully opaque pixels
    lit = []
    def flush():
        nonlocal lit
        while lit:
            k = lit[:63]; lit = lit[63:]
            out.append(0xC0 | len(k))
            for v in k: out.extend(struct.pack('<H', v))
    while i < n:
        c, a = cols[i], alphas[i]
        if has_alpha and a == 0: c = 0   # normalise fully transparent colour
        j = i + 1
        while j < n and j - i < 63:
            c2 = 0 if (has_alpha and alphas[j] == 0) else cols[j]
            if c2 != c or alphas[j] != a: break
            j += 1
        m = j - i
        opaque = (not has_alpha) or a == 255
        if m >= 2 or not opaque:
            flush()
            out.append(0x80 | m)
            if has_alpha: out.append(a)
            out += struct.pack('<H', c)
            prev = c; prev_opaque = opaque; i = j; continue
        d = _delta(prev, c) if prev_opaque and not lit else None
        if d is not None:
            out.append(d); prev = c; i += 1; continue
        lit.append(c); prev = c; prev_opaque = True; i += 1
        if len(lit) == 63: flush()
    flush()
    return bytes(out)

def encode_image(rgba, has_alpha=True):
    """rgba: uint8 (h,w,4). Returns PA chunk bytes."""
    h, w = rgba.shape[:2]
    cols = to565(rgba[..., :3]); al = rgba[..., 3]
    rows = [encode_row(cols[r].tolist(), al[r].tolist(), has_alpha) for r in range(h)]
    offs = [0]
    for r in rows: offs.append(offs[-1] + len(r))
    X = max(1, round(offs[-1] / h))
    tab = [offs[i] - i * X for i in range(h + 1)]
    if not all(-32768 <= t <= 32767 for t in tab):
        raise ValueError('row table overflow')
    hdr = b'PA\x00' + bytes([1 if has_alpha else 0]) + struct.pack('<HHHH', w, h, 0x0200, X) + b'\0' * 4
    return hdr + struct.pack('<%dh' % (h + 1), *tab) + b''.join(rows)

def build_dial(name, elements, w=360, h=360):
    """elements: list of dict(typ,id,frames,x,y,a,b,c, chunk=bytes) ; identical chunks are shared."""
    n = len(elements)
    data = bytearray(); cache = {}; table = bytearray()
    base = 0x34 + 20 * n          # first chunk offset relative to 0x80
    for e in elements:
        ch = e['chunk']
        if ch not in cache:
            cache[ch] = base + len(data); data += ch
        table += struct.pack('<IBBHHHHHI', cache[ch], e['typ'], e['id'], e['frames'],
                             e['x'], e['y'], e.get('a', 0), e.get('b', 0), e.get('c', 0))
    inner = bytearray(b'WF\x02\x04' + b'\0' * 0x26) + struct.pack('<HHH', w, h, n)
    total = 0x80 + 0x34 + len(table) + len(data)
    inner += struct.pack('<I', total - 128) + table + data
    outer = bytearray(b'\xff' * 0x80)
    outer[0:4] = b'pa\xff\xff'
    nm = name.encode('ascii')[:14]
    outer[12:12 + len(nm)] = nm; outer[12 + len(nm):12 + len(nm) + 2] = b'\0\0'
    outer[0x38:0x40] = bytes.fromhex('0000000040000000')
    b = outer + inner
    struct.pack_into('<I', b, 4, len(b) - 64)
    struct.pack_into('<I', b, 8, zlib.crc32(bytes(b[0x40:])) & 0xffffffff)
    return bytes(b)
