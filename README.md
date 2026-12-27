# watchfaces

Watch-face backend (private) for the Smartwatch app. The app downloads `catalog.json`, shows the previews, and fetches the chosen dial `.bin` on demand, so watch faces are never bundled in the APK.

```
catalog.json                     index of all dials, grouped by watch model
dials/<productType><productId>/  dial binaries (.bin) + 360x360 previews (.png)
tools/dialkit/                   decoder / encoder / builder for the dial format (Python 3 + Pillow + numpy)
sources/                         source artwork for our custom dials
FORMAT.md                        dial .bin format + SUOTA transfer protocol
```

* Model key = productType + productId reported by the watch (BLE reply 0x34), e.g. `00370008`.
* Every entry carries an MD5; the app verifies it before flashing.
* `source: "jyoupro"` = migrated from the JYouPro dial market; `source: "custom"` = our own.

**This repo is private.** The app reads files through the GitHub contents API
(`GET /repos/Hau04/watchfaces/contents/<file>?ref=main`, `Accept: application/vnd.github.raw+json`)
with a fine-grained, read-only token (Contents: read, this repo only). CI injects the token as
`BuildConfig.WATCHFACES_TOKEN` from the `WATCHFACES_TOKEN` secret of Hau04/Smartwatch. It is never committed.

## Custom dials

| id | name | built from |
|----|------|-----------|
| `003700080900` | Ice Tech | `sources/ice_tech/background_1024.jpg` + `tools/dialkit/build_custom.py` |

Rebuild (deterministic, same MD5):

```
cd tools/dialkit
python3 build_custom.py dot      # -> out/003700080900.bin + .png
```
