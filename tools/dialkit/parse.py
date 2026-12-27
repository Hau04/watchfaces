import struct, glob, sys, collections
def parse(path):
    b = open(path,'rb').read()
    assert b[:2] == b'pa', path
    hdr = dict(len_field=struct.unpack_from('<I',b,4)[0], crc=struct.unpack_from('<I',b,8)[0],
               name=b[12:28].split(b'\0')[0].decode(errors='replace'))
    I = 0x80
    assert b[I:I+2] == b'WF', path
    w,h,cnt = struct.unpack_from('<HHH', b, I+0x2A)
    inner_len = struct.unpack_from('<I', b, I+0x30)[0]
    els = []
    for k in range(cnt):
        o = I + 0x34 + 20*k
        off,typ,eid,frames,x,y,a,bb,c = struct.unpack_from('<IBBHHHHHI', b, o)
        els.append(dict(off=off,typ=typ,id=eid,frames=frames,x=x,y=y,a=a,b=bb,c=c))
    return b, hdr, (w,h,cnt,inner_len), els
if __name__ == '__main__':
    import os
    fs = sorted(glob.glob(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'dials', '00370008', '*.bin')))
    combo = collections.Counter(); ex = {}
    for f in fs:
        b,hdr,(w,h,cnt,il),els = parse(f)
        assert hdr['len_field'] == len(b)-64 and il == len(b)-128, (f, hdr['len_field'], len(b))
        for e in els:
            key=(e['typ'],e['id']); combo[key]+=1; ex.setdefault(key, (f.split('/')[-1], e))
    print("all headers consistent for", len(fs), "files")
    for k,v in sorted(combo.items()):
        print(f"type {k[0]} id 0x{k[1]:02x}: in {v:3d} dials  e.g. {ex[k][0]} {ex[k][1]}")
