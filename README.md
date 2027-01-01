# Skwd-wall 1.0.1 for Void Linux: packaging

Recipes, patches, checks and documents that turn upstream's [Skwd-wall 1.0.1](https://github.com/liixini/skwd-wall/releases/tag/v1.0.1) into the **Void Linux x86_64 glibc** packages `1.0.1_1`: Wall, Deck, Lens and Paper.

This branch holds only the port's own files. It has no upstream source code and its history starts here. The rebuild downloads upstream's release and checks its SHA-256.

- [Rebuild the packages](security/void-1.0.1/README.md)
- [Resource, licence and security review](docs/void/1.0.1-ASSETS.md) · [Changes and risks](docs/void/1.0.1-RISK-MATRIX.md) · [Validation](docs/void/1.0.1-VALIDATION.md)
- [Install](https://github.com/SirOtter0/skwd-void-repo/blob/main/docs/INSTALLATION.md) · [Update, back up and go back](https://github.com/SirOtter0/skwd-void-repo/blob/main/docs/USERS.md)
- [Report Void packaging issues](https://github.com/SirOtter0/skwd-void-repo/issues)

## Where it comes from

| | |
|---|---|
| Upstream | tag `v1.0.1`, commit `6583e6df348e005b3daadc2fccebb83482cd2a44` |
| Signed release | `xbps-1.0.1_1` in [skwd-void-repo](https://github.com/SirOtter0/skwd-void-repo/releases) |
| Port files | The same bytes as `void-port/` in the signed `corresponding-source.tar.xz` |

[`TRACEABILITY.json`](TRACEABILITY.json) records every hash. Check the port files with:

```sh
python3 -c "import hashlib,json; d=json.load(open('TRACEABILITY.json'))['files_from_signed_archive']; print(all(hashlib.sha256(open(n,'rb').read()).hexdigest()==h for n,h in d.items()), len(d))"
```

`SOURCE-FILES.json` names port commit `19747c7`. That commit is not published, because its history includes upstream's, with files of doubtful origin. For the same reason, the remark in the resource review about seven upstream files "still tracked in this branch" does not apply here: this branch never held them.

The data helper used by `security/void-1.0.1/vm/run.py` is in the distribution repository. Since that archive was signed, the helper asks for `--mine` with directories that do not have Skwd's name. So the custom layout of `vm/user-data.py` needs the helper of its commit `e9b01c4`.

## Credits and licence

Skwd-wall is developed by [liixini](https://github.com/liixini/skwd-wall). This independent Void port is maintained by **SirOtter0**. The port's files are under the [MIT licence](LICENSE), except for the third-party notices, patches and icons, which keep their own terms.
