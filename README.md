# watchfaces

Watch-face backend for the Smartwatch app. The app downloads `catalog.json`, shows the previews, and fetches the chosen dial `.bin` on demand, so watch faces are never bundled in the APK.

```
catalog.json                     index of all dials, grouped by watch model
dials/<productType><productId>/  dial binaries (.bin) + 360x360 previews (.png)
```

* Model key = productType + productId reported by the watch (BLE reply 0x34), e.g. `00370008`.
* Every entry carries an MD5; the app verifies it before flashing.
* `source: "jyoupro"` = migrated from the JYouPro dial market; `source: "custom"` = our own.

Raw URL pattern: `https://raw.githubusercontent.com/Hau04/watchfaces/main/<file>`
