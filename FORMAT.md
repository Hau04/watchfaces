# Dial `.bin` format (Keeprapid / JYouPro, model 00370008, 360×360)

Reverse-engineered and verified on all 99 official dials:
- All 99 containers rebuild byte-identical (`tools/dialkit/encoder.py`).
- All 786 non-hand images round-trip pixel-exact.

All integers are little-endian.

## Outer header (0x00–0x7F)

| off  | size | value |
|------|------|-------|
| 0x00 | 4    | `70 61 FF FF` ("pa") |
| 0x04 | u32  | file size − 64 |
| 0x08 | u32  | **CRC-32 (zlib) of bytes `[0x40:]`** |
| 0x0C | 14   | ASCII name, e.g. `WD003700080900`, followed by `00 00` |
| …    |      | `FF` fill |
| 0x38 | 8    | `00 00 00 00 40 00 00 00` |
| 0x40 | 64   | `FF` fill |

## Inner header (I = 0x80)

| off    | size | value |
|--------|------|-------|
| I+0x00 | 4    | `57 46 02 04` ("WF") |
| I+0x2A | u16×3 | width, height, element count N |
| I+0x30 | u32  | file size − 128 |
| I+0x34 | 20×N | element table |

Image chunks follow, tightly packed, with no alignment padding.

## Element (20 bytes, `<IBBHHHHHI`)

The fields are `off` (relative to 0x80), `type`, `id`, `frames`, `x`, `y`, `a`, `b`, `c`.
- `x`/`y` are the **centre** of the image.
- Elements may share one chunk offset.

| type | id | meaning |
|------|----|---------|
| 2 | 0x10 | static image: background (360×360 at 180,180), colon, separators |
| 2 | 0x11 | 180×180 thumbnail |
| 2 | 0x17 | status image, 2 frames (seen in one dial; meaning not confirmed) |
| 4 | 0x05 / 0x06 | hour / minute, 2 digits side by side, 10-frame digit sheet |
| 4 | 0x08 / 0x09 / 0x0a / 0x0b | single digits: H tens, H units, M tens, M units |
| 4 | 0x07 | seconds (2 digits) |
| 4 | 0x02 / 0x03 | day / month (2 digits) |
| 4 | 0x01 | year |
| 4 | 0x04 | weekday, 14 frames (frames 0–6 English SUN..SAT, frames 7–13 Chinese) |
| 4 | 0x40 | calories (kcal), 10 frames 0–9 |
| 4 | 0x41 | steps, 10 frames 0–9 |
| 4 | 0x42 | heart rate (BPM), 10 frames 0–9 |
| 4 | 0x4c | distance, 11 frames: 0–9 then `.` |
| 4 | 0x47 | weather temperature, 11 frames: 0–9 then `-` |
| 4 | 0x48 | temperature unit, 2 frames (°C / °F) |
| 2 | 0x15 | weather icon (7 frames) |
| 2 | 0x16 | phone-link (Bluetooth) status, 2 frames: connected / disconnected |
| 2 | 0x1e | unit / label text, 2 frames (Chinese / English) |
| 2 | 0x1f | AM / PM, 4 frames (Chinese AM, PM, English AM, PM) |

Health numbers: `(x, y)` is the centre of the whole number; every frame is one fixed-width cell.
No vendor dial uses a battery element, so its ID is unknown.
| 1 | 5 / 6 / 7 (1) | hour / minute / second hand; `a,b` = pivot inside the image, `c` = 900 |

For type 4 elements, `a = 1`.

## Image chunk

```
"PA" 00 alpha | u16 w | u16 h_total (= frame_h * frames) | u16 fmt | u16 X | 4×00
row table: (h_total + 1) entries, int16 (fmt 0x0200) or int8 (fmt 0x0100)
           row_off[i] = tab[i] + i*X      (the last entry is the end sentinel)
RLE rows
```

`alpha = 0` means the chunk is opaque (background, thumbnail). `alpha = 1` means it has an alpha channel.

The RLE codes per row are:

| byte | meaning |
|------|---------|
| `0x80 \| n` | run of n pixels. Opaque chunk: then `u16 RGB565`. Alpha chunk: then `u8 alpha, u16 RGB565` |
| `0xC0 \| n` | literal of n pixels, each `u16 RGB565` (opaque) |
| `0x00–0x7F` | one pixel, delta from the previous colour. `0 RR GGG BB`: dR = RR−2, dG = GGG−4, dB = BB−2 (keeps the previous alpha) |

Hand images (fmt low byte `0x1E`) use a grouped row table, which is not decoded yet.

## Transfer to the watch: Dialog SUOTA on service `FEF5`

The transfer uses the same GATT link as the main `56FF` protocol.

1. Optionally read the patch-data-size (`42c3dfdd…`) and MTU (`b7de1eea…`) characteristics. Request MTU = patch size + 3.
   - chunk = min(patchSize, MTU − 3)
   - block = max(240, chunk)
2. Enable notifications on SERV_STATUS `5f78df94…`.
3. Write MEM_DEV `8082caa8…` = `0x13000000` (SPI, bank 0). The watch notifies `0x10` (image started).
4. Write GPIO_MAP `724249f0…` = `0x05060300` (MISO 5, MOSI 6, CS 3, SCK 0).
5. Write PATCH_LEN `9d84b9a3…` = block size (u16).
6. The image is the file plus 1 trailing byte: the XOR of all file bytes.
   - Send each block in `chunk`-sized writes to PATCH_DATA `457871e8…`, using write-without-response.
   - After each block, the watch notifies `0x02`.
   - Before the last partial block, rewrite PATCH_LEN with its length.
7. Write MEM_DEV = `0xFE000000` (end); the watch notifies `0x02`.
8. Write MEM_DEV = `0xFD000000` (reboot/apply), as the official app does.

Error codes:

| code | meaning |
|------|---------|
| 3 | forced exit |
| 4 | CRC mismatch |
| 5 | patch length mismatch |
| 6 | external memory error |
| 7 | internal memory full |
| 8 | invalid memory device |
| 17 | invalid image bank |
| 18 | invalid image header |
| 19 | invalid image size |
| 20 | invalid product header |
| 21 | same image |
| 22 | flash read error |
