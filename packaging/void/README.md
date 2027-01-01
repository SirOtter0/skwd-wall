# Void Linux packaging

Start with the [rebuild guide for 1.0.1](../../security/void-1.0.1/README.md).

| File | Purpose |
|---|---|
| `build.sh` | Builds the prepared sources offline in a sandbox |
| `recipes.json`, `package.py` | Assemble the four unsigned XBPS packages from a pinned build |
| `compare.py` | Compares two package outputs |
| `source-delivery.py` | Packs the corresponding source |
| `candidate.py` | Collects the unsigned release files and inventories |

Nothing here signs or publishes. The [distribution repository](https://github.com/SirOtter0/skwd-void-repo) does that.
