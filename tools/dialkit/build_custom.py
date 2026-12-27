"""Build the custom 'Ice Tech' full dial for model 00370008 from the accepted watchface.html design.
Usage: python3 build_custom.py [dot|day] [photo_1024.jpg] [out_dir]   (dot = "SAT 06.12", day = "SAT 06")
"""
import sys, json, hashlib, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import encoder
from parse import parse
from codec import decode_chunk

K = 360 / 1024          # html(1024) -> watch(360)
SS = 8                  # supersampling
STOPS = [(0.0, (0xf2, 0xfb, 0xff)), (0.5, (0xbf, 0xea, 0xff)), (1.0, (0x7f, 0xd3, 0xf7))]
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts', 'LiberationSans-Bold.ttf')
HERE = os.path.dirname(os.path.abspath(__file__))
DATE_MODE = sys.argv[1] if len(sys.argv) > 1 else 'dot'
PHOTO = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, '..', '..', 'sources', 'ice_tech', 'background_1024.jpg')
OUT = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, 'out')
os.makedirs(OUT, exist_ok=True)

def grad_rgb(Hpx, y0, y1, top):
    """vertical ice gradient, rows of a canvas (supersampled) whose row 0 = global(360) y 'top'."""
    ys = top + (np.arange(Hpx) + 0.5) / SS            # global 360 y
    t = np.clip((ys / K - y0) / (y1 - y0), 0, 1)      # gradient defined in 1024 space y0..y1
    out = np.zeros((Hpx, 3))
    for c in range(3):
        out[:, c] = np.interp(t, [s[0] for s in STOPS], [s[1][c] for s in STOPS])
    return out

def finish(mask, rgb_rows, W, H):
    """mask: L image SSx ; rgb_rows: (H*SS,3) per-row colour or (3,) flat -> RGBA uint8 (H,W,4)."""
    a = np.asarray(mask, np.float64) / 255
    a = a.reshape(H, SS, W, SS).mean((1, 3))
    rgb = np.broadcast_to(np.asarray(rgb_rows, np.float64).reshape(-1, 1, 3) if np.ndim(rgb_rows) == 2
                          else np.asarray(rgb_rows, np.float64), (H * SS, W * SS, 3))
    rgb = rgb.reshape(H, SS, W, SS, 3).mean((1, 3))
    out = np.zeros((H, W, 4), np.uint8)
    out[..., :3] = np.round(rgb); out[..., 3] = np.round(a * 255)
    return out

# ---------- 7-segment geometry (exactly as watchface.html) ----------
def hSeg(cx, cy, L, T):
    h = T / 2
    return [(cx - L/2, cy), (cx - L/2 + h, cy - h), (cx + L/2 - h, cy - h), (cx + L/2, cy), (cx + L/2 - h, cy + h), (cx - L/2 + h, cy + h)]
def vSeg(cx, cy, L, T):
    h = T / 2
    return [(cx, cy - L/2), (cx + h, cy - L/2 + h), (cx + h, cy + L/2 - h), (cx, cy + L/2), (cx - h, cy + L/2 - h), (cx - h, cy - L/2 + h)]
SEGS = {"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg", "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg"}
GEO_BIG = dict(a=hSeg(35, 12.5, 62, 17), g=hSeg(35, 58.5, 46, 17), d=hSeg(35, 105.5, 62, 17),
               f=vSeg(12.5, 28.5, 38, 17), b=vSeg(57.5, 28.5, 38, 17), e=vSeg(12.5, 85.5, 38, 17), c=vSeg(57.5, 85.5, 38, 17))
GEO_SEC = dict(a=hSeg(15, 6.5, 24, 7), g=hSeg(15, 20.5, 19, 7), d=hSeg(15, 34.5, 24, 7),
               f=vSeg(6.5, 13.5, 14, 7), b=vSeg(23.5, 13.5, 14, 7), e=vSeg(6.5, 27.5, 14, 7), c=vSeg(23.5, 27.5, 14, 7))

def seg_frame(digit, geo, ox1024, oy1024, left, top, W, H, gy0, gy1):
    """render one 7-seg digit; glyph local origin at (ox,oy) in 1024 space; frame box at (left,top) 360 px."""
    m = Image.new('L', (W * SS, H * SS), 0); d = ImageDraw.Draw(m)
    for s in SEGS[digit]:
        d.polygon([(((ox1024 + x) * K - left) * SS, ((oy1024 + y) * K - top) * SS) for x, y in geo[s]], fill=255)
    return finish(m, grad_rgb(H * SS, gy0, gy1, top), W, H)

def sheet(frames): return np.concatenate(frames, 0)

elements = []
def add(typ, id_, frames_img, x, y, frames=1, a=0, alpha=True):
    elements.append(dict(typ=typ, id=id_, frames=frames, x=x, y=y, a=a, b=0, c=0,
                         chunk=encoder.encode_image(frames_img, alpha), img=frames_img))

# ---------- background: photo + static ECG line (with its glow) ----------
photo = Image.open(PHOTO).convert('RGB').resize((1024, 1024), Image.LANCZOS)
# ---------- erase the photo's fixed health numbers (glyph-shaped masks only), they become live elements ----------
import cv2
# rects (1024 px) around: battery "84%", steps "10,428", heart "78", "642" (kcal), "8.2" (km). Labels stay photo pixels.
ERASE = [(478, 256, 546, 289), (153, 503, 268, 542), (779, 469, 843, 516), (376, 881, 434, 928), (545, 898, 595, 928)]
_p = np.asarray(photo).copy(); _L = _p.mean(2); _sat = _p.max(2).astype(int) - _p.min(2)
_m = np.zeros(_L.shape, np.uint8)
for x0, y0, x1, y1 in ERASE:
    _m[y0:y1, x0:x1] = ((_L[y0:y1, x0:x1] > 95) & (_sat[y0:y1, x0:x1] < 110)).astype(np.uint8) * 255
_m = cv2.dilate(_m, np.ones((5, 5), np.uint8))
_p = cv2.inpaint(_p, _m, 6, cv2.INPAINT_TELEA)
photo = Image.fromarray(_p)
ecg = [(745,575),(762,575),(767,567),(772,583),(778,575),(791,575),(796,547),(803,592),(809,557),(815,579),(821,570),(827,576),(834,575),(878,575)]
S2 = 4
lay = Image.new('L', (1024 * S2, 1024 * S2), 0)
ImageDraw.Draw(lay).line([(x * S2, y * S2) for x, y in ecg], fill=255, width=int(4.6 * S2), joint='curve')
for x, y in (ecg[0], ecg[-1]):
    r = 2.3 * S2; ImageDraw.Draw(lay).ellipse((x*S2 - r, y*S2 - r, x*S2 + r, y*S2 + r), fill=255)
lay = lay.resize((1024, 1024), Image.BOX)
glow = lay.filter(ImageFilter.GaussianBlur(3))          # drop-shadow 6px ~ sigma 3
base = np.asarray(photo, np.float64)
col = np.array([0x5f, 0xd0, 0xe4], np.float64)
ga = np.asarray(glow, np.float64)[..., None] / 255 * 0.85
base = base * (1 - ga) + col * ga
la = np.asarray(lay, np.float64)[..., None] / 255
base = base * (1 - la) + col * la
bg1024 = Image.fromarray(np.uint8(np.clip(np.round(base), 0, 255)))
bg = bg1024.resize((360, 360), Image.LANCZOS)
bg_rgba = np.dstack([np.asarray(bg), np.full((360, 360), 255, np.uint8)])
add(2, 0x10, bg_rgba, 180, 180, alpha=False)
THUMB_IDX = len(elements); add(2, 0x11, np.zeros((180, 180, 4), np.uint8), 180, 180, alpha=False)  # placeholder

# ---------- HH:MM : four single-digit elements (ids 0x08..0x0b) ----------
XS = [346, 421, 533, 611]; Y0 = 483
W, H = 26, 44
for i, eid in enumerate([0x08, 0x09, 0x0a, 0x0b]):
    cx = (XS[i] + 35) * K; cy = (Y0 + 59) * K
    x, y = round(cx), round(cy); left, top = x - W // 2, y - H // 2
    fr = [seg_frame(str(dg), GEO_BIG, XS[i], Y0, left, top, W, H, Y0 + 4, Y0 + 114) for dg in range(10)]
    add(4, eid, sheet(fr), x, y, frames=10, a=1)

# ---------- colon (static; watch cannot blink) ----------
W, H = 10, 26
cx, cy = 513 * K, 535.5 * K; x, y = round(cx), round(cy); left, top = x - W // 2, y - H // 2
m = Image.new('L', (W * SS, H * SS), 0); d = ImageDraw.Draw(m)
for ry in (503, 547):
    d.rounded_rectangle([((503 * K - left) * SS, (ry * K - top) * SS), ((523 * K - left) * SS, ((ry + 21) * K - top) * SS)], radius=2 * K * SS, fill=255)
add(2, 0x10, finish(m, grad_rgb(H * SS, 487, 597, top), W, H), x, y)

# ---------- seconds (2-digit element id 7) in the timer dial ----------
SX = [480, 513]; SY = 774
W, H = 12, 16
cx = ((SX[0] + 15) + (SX[1] + 15)) / 2 * K; cy = (SY + 20.5) * K
x, y = round(cx), round(cy); top = y - H // 2
# both digit cells share one sheet: place glyph so the 2 cells straddle the real centres
cell_left = x - W                       # left cell origin (element = 2 cells side by side, centred on x)
off = ((SX[0] + 15) * K - cell_left + (SX[1] + 15) * K - (cell_left + W)) / 2   # mean glyph centre inside cell
fr = []
for dg in range(10):
    # glyph local origin in 1024 space such that glyph centre lands at 'off' within a cell whose left = 0
    ox = (off) / K - 15
    fr.append(seg_frame(str(dg), GEO_SEC, ox, SY, 0, top, W, H, SY + 3, SY + 38))
add(4, 0x07, sheet(fr), x, y, frames=10, a=1)

# ---------- date: weekday + day (+ month number) ----------
FS = 47 * K
font = ImageFont.truetype(FONT, round(FS * SS))
BASE_Y = 460 * K
WD = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]
def text_w(t): return font.getlength(t) / SS
asc, desc = font.getmetrics(); asc /= SS; desc /= SS
H = int(np.ceil(asc + desc)) + 2; H += H % 2
def text_frame(t, W, rgb, align='center'):
    m = Image.new('L', (W * SS, H * SS), 0); d = ImageDraw.Draw(m)
    tw = text_w(t); xo = (W - tw) / 2 if align == 'center' else 0
    d.text((xo * SS, 1 * SS), t, font=font, fill=255)
    return finish(m, np.array(rgb, np.float64), W, H)
gap = text_w(" ")
Wwd = int(np.ceil(max(text_w(t) for t in WD))) ; Wwd += Wwd % 2
Wd = int(np.ceil(max(text_w(str(i)) for i in range(10)))); Wd += Wd % 2
Wsep = int(np.ceil(text_w("."))) + 2; Wsep += Wsep % 2
parts = [Wwd, gap, 2 * Wd] + ([Wsep, 2 * Wd] if DATE_MODE == 'dot' else [])
total = sum(parts)
cx_html = (397 + 251 / 2) * K                     # centre of the html date text
x0 = cx_html - total / 2
ytop_text = BASE_Y - asc - 1                       # frame top so baseline matches html
yc = round(ytop_text + H / 2)
WDC, DC = (0xd9, 0xed, 0xfb), (0xff, 0xff, 0xff)
wd_frames = [text_frame(t, Wwd, WDC) for t in WD]
add(4, 0x04, sheet(wd_frames + wd_frames), round(x0 + Wwd / 2), yc, frames=14, a=1)
xd = x0 + Wwd + gap
dig = sheet([text_frame(str(i), Wd, DC) for i in range(10)])
add(4, 0x02, dig, round(xd + Wd), yc, frames=10, a=1)              # day
if DATE_MODE == 'dot':
    xs_ = xd + 2 * Wd
    add(2, 0x10, text_frame(".", Wsep, DC), round(xs_ + Wsep / 2), yc)
    add(4, 0x03, dig, round(xs_ + Wsep + Wd), yc, frames=10, a=1)   # month

# ---------- live health numbers: 0x41 steps, 0x42 heart rate, 0x40 kcal, 0x4c distance (frame 10 = '.') ----------
# element (x,y) = centre of the whole number; every frame is one fixed-width cell.
def num_sheet(cell, digit_h, rgb, chars):
    f = ImageFont.truetype(FONT, round(digit_h / 0.71 * SS))
    H = int(np.ceil(digit_h)) + 4; H += H % 2
    fr = []
    for ch in chars:
        m = Image.new('L', (cell * SS, H * SS), 0); d = ImageDraw.Draw(m)
        l, t, r, b = f.getbbox(ch)
        d.text(((cell * SS - (r - l)) / 2 - l, (H * SS - (f.getbbox('0')[3] - f.getbbox('0')[1])) / 2 - f.getbbox('0')[1]), ch, font=f, fill=255)
        fr.append(finish(m, np.array(rgb, np.float64), cell, H))
    return sheet(fr)
WHITE = (0xff, 0xff, 0xff)
HEALTH = [  # id, centre(1024), cell(360 px), digit height(1024), chars
    (0x41, (210.5, 520.0), 8, 28, '0123456789'),
    (0x42, (811.0, 492.5), 11, 41, '0123456789'),
    (0x40, (400.0, 901.0), 6, 23, '0123456789'),
    (0x4c, (569.0, 911.0), 5, 22, '0123456789.'),
]
for eid, (cx, cy), cell, dh, chars in HEALTH:
    add(4, eid, num_sheet(cell, dh * K, WHITE, chars), round(cx * K), round(cy * K), frames=len(chars), a=1)

# ---------- composite preview (sample time 08:20:36, SAT 06.12) ----------
SAMPLE = {0x08: 0, 0x09: 8, 0x0a: 2, 0x0b: 0, 0x07: 36, 0x04: 6, 0x02: 6, 0x03: 12,
          0x41: '10428', 0x42: '78', 0x40: '642', 0x4c: '8.2'}
def compose(els, sample):
    cv = Image.new('RGBA', (360, 360), (0, 0, 0, 255))
    for e in els:
        if e['id'] == 0x11 and e['typ'] == 2: continue
        img = e['img']; fh = img.shape[0] // e['frames']; w = img.shape[1]
        if e['typ'] == 4 and e['id'] in (0x02, 0x03, 0x07):        # 2-digit numbers
            v = sample[e['id']]
            for k, dgt in enumerate((v // 10, v % 10)):
                fr = Image.fromarray(img[dgt * fh:(dgt + 1) * fh])
                cv.alpha_composite(fr, (e['x'] - w + k * w, e['y'] - fh // 2))
            continue
        if e['typ'] == 4 and isinstance(sample.get(e['id']), str):   # variable-length health number, centred
            t = sample[e['id']]; x0 = e['x'] - len(t) * w / 2
            for k, ch in enumerate(t):
                fi = 10 if ch == '.' else int(ch)
                cv.alpha_composite(Image.fromarray(img[fi * fh:(fi + 1) * fh]), (round(x0 + k * w), e['y'] - fh // 2))
            continue
        f = sample.get(e['id'], 0) if e['typ'] == 4 else 0
        fr = Image.fromarray(img[f * fh:(f + 1) * fh])
        cv.alpha_composite(fr, (e['x'] - w // 2, e['y'] - fh // 2))
    m = Image.new('L', (360 * 4, 360 * 4), 0); ImageDraw.Draw(m).ellipse((0, 0, 360 * 4 - 1, 360 * 4 - 1), fill=255)
    out = Image.new('RGBA', (360, 360), (0, 0, 0, 0)); out.paste(cv, (0, 0), m.resize((360, 360), Image.LANCZOS))
    return out
prev = compose(elements, SAMPLE)
thumb = np.asarray(prev.convert('RGB').resize((180, 180), Image.LANCZOS))
elements[THUMB_IDX]['img'] = np.dstack([thumb, np.full((180, 180), 255, np.uint8)])
elements[THUMB_IDX]['chunk'] = encoder.encode_image(elements[THUMB_IDX]['img'], False)

NAME = 'WD003700080900'
binb = encoder.build_dial(NAME, [{k: v for k, v in e.items() if k != 'img'} for e in elements])
open(f'{OUT}/{NAME[2:]}.bin', 'wb').write(binb)
prev.save(f'{OUT}/{NAME[2:]}.png')

# ---------- verify by re-parsing the written file with the independent decoder ----------
b, hdr, meta, els = parse(f'{OUT}/{NAME[2:]}.bin')
import zlib, struct
assert struct.unpack_from('<I', b, 8)[0] == zlib.crc32(b[0x40:]) & 0xffffffff
for e0, e1 in zip(elements, els):
    img, c = decode_chunk(b, 0x80 + e1['off'])
    q = e0['img'].copy(); q565 = encoder.to565(q[..., :3])
    ref = np.dstack([((q565 >> 11) & 31) * 255 // 31, ((q565 >> 5) & 63) * 255 // 63, (q565 & 31) * 255 // 31])
    vis = q[..., 3] > 0
    assert np.array_equal(img[..., 3], q[..., 3]), ('alpha', e1)
    assert np.array_equal(img[vis][:, :3], ref[vis]), ('rgb', e1)
    assert (e1['typ'], e1['id'], e1['frames'], e1['x'], e1['y']) == (e0['typ'], e0['id'], e0['frames'], e0['x'], e0['y'])
print('OK', NAME, len(binb), 'bytes, md5', hashlib.md5(binb).hexdigest(), 'elements', len(els))
for e in els: print('  ', e)
