# Evidence files

One JSON file for each check at each width, with a name that ends in `.evidence.json`. Keep it beside its pictures, in a folder of its own. Keep the whole evidence folder outside Git. [An example](example.evidence.json), for a made-up shop:

| Key | Value |
|---|---|
| `format`, `version` | `"devtech-evidence"`, `1` |
| `check` | The walk's ID in the impact map. With no map, a short name of your own: small letters, digits and hyphens |
| `build` | The full 40-character commit that was tested. Read it from the site under test, not from your clone |
| `environment` | Where it ran. It must match `test_site.environment` in the settings. With no test site, name the place, such as `local` |
| `width` | The screen width in pixels, one of `widths` in the settings |
| `started`, `ended` | Times with a time zone, such as `2026-03-02T11:00:00Z` |
| `verdict` | `PASS`, `FAIL` or `BLOCKED`. Something that did not run, or found nothing to look at, is `BLOCKED` |
| `steps` | A list of `{"name": "...", "ok": true}` |
| `pictures` | Names of `png`, `jpg`, `jpeg` or `webp` files in the same folder. An empty list is allowed and is shown as odd |

Every key is needed and no other is allowed.

**A cause.** Beside a file that is not a pass, add a file with its whole name and `.cause` at the end: `checkout.evidence.json.cause`. It holds one word: `product`, `script`, `data` or `environment`. It explains the failure. It does not remove it.

**Keep it clean.** Never put credentials or personal data in an evidence file or a picture. Logs, notes and scripts go elsewhere: anything the tool does not know is listed as not read. Never change or remove a file to get rid of a line.
