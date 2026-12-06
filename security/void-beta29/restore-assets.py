#!/usr/bin/env python3
"""Restore the original text faces while retaining the verified beta29_2 icons."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

HERE = Path(__file__).resolve().parent
RELEASE = "skwd-suite-1.0.0-beta.29"
UPSTREAM_SHA256 = "da903c5e999ad7792dcb3b5e5d7db1820de092abe92942329211483518617df4"
BASE_RECEIPT_SHA256 = "fac20b5c98e29bab2ce43f42349c84937d3234fee005ee11dbde80f4d691cabd"
BASE_MANIFEST_SHA256 = "79e1c76058fde58fd5bcd0b93fee085e1e63b7abc417061d09fad598136cab47"
WALL = "skwd-wall"
ICED = "vendor/iced_graphics-0.14.0"
NOTICES = f"{WALL}/LICENSES/remediation"
ROBOTO = tuple(f"{WALL}/assets/RobotoCondensed-Bold-{lang}.ttf"
               for lang in ("UI", "AR", "BN", "HI", "JP", "SC"))
EXCLUDED_FACES = (f"{WALL}/assets/SymbolsNerdFont-Regular.ttf",
                  f"{ICED}/fonts/Iced-Icons.ttf")
EXCLUDED = ("Flower-3.webp", "Tori-Jade.webp")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(path, expected):
    if path.is_symlink() or digest(path) != expected:
        raise ValueError(f"Unexpected source input: {path}")


def replace(path, before, after):
    data = path.read_bytes()
    if data.count(before) != 1:
        raise ValueError(f"Unexpected resource reference in {path}")
    path.write_bytes(data.replace(before, after))


def prepare(base, manifest, archive, output):
    verify(base / "sources.json", BASE_RECEIPT_SHA256)
    verify(manifest, BASE_MANIFEST_SHA256)
    verify(archive, UPSTREAM_SHA256)
    source = base / "suite"
    actual = set()
    for path in source.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Unexpected source symlink: {path}")
        if path.is_file():
            actual.add(str(path.relative_to(source)))
    rows = json.loads(manifest.read_text())["files"]
    expected = {row["path"].removeprefix("suite/"): row["sha256"]
                for row in rows if row["path"].startswith("suite/")}
    if expected.keys() != actual:
        raise ValueError("The complete beta29_2 suite must match its source manifest")
    for rel, sha in expected.items():
        verify(source / rel, sha)
    if output.exists() or output.is_symlink() or output.resolve().is_relative_to(base.resolve()):
        raise ValueError("Use a new output directory outside the baseline")
    output.mkdir(mode=0o700)
    suite = output / "suite"
    shutil.copytree(source, suite)
    receipt = json.loads((base / "sources.json").read_text())
    pending = set(ROBOTO)
    with tarfile.open(archive, "r|xz") as original:
        for member in original:
            rel = member.name.removeprefix(f"{RELEASE}/")
            if rel not in pending or not member.name.startswith(f"{RELEASE}/"):
                continue
            if not member.isfile():
                raise ValueError(f"Unexpected upstream resource type: {member.name}")
            with original.extractfile(member) as stream:
                (suite / rel).write_bytes(stream.read())
            pending.remove(rel)
    if pending:
        raise ValueError(f"Missing upstream resources: {sorted(pending)}")
    for rel in ROBOTO:
        receipt["imports"].pop(rel)

    wall = suite / WALL
    typography = f"{WALL}/src/frontend/ui/misc/typography.rs"
    replace(suite / typography, b'"Skwd Void UI"', b'"Roboto Condensed"')
    scope = f"{NOTICES}/RESOURCE-SCOPE.txt"
    shutil.copyfile(HERE / "notices/restored/RESOURCE-SCOPE.txt", suite / scope)
    receipt["notices"][scope] = digest(suite / scope)
    for rel in EXCLUDED_FACES:
        if (suite / rel).exists():
            raise ValueError(f"Excluded original icon font found: {rel}")
    for name in EXCLUDED:
        if any(wall.rglob(name)):
            raise ValueError(f"Excluded preview found: {name}")
    receipt["asset_restoration"] = {
        "baseline_receipt_sha256": BASE_RECEIPT_SHA256,
        "upstream_archive_sha256": UPSTREAM_SHA256,
        "changed": {rel: digest(suite / rel) for rel in sorted((*ROBOTO, typography))},
        "excluded": list(EXCLUDED_FACES),
    }
    (output / "sources.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "baseline_manifest", "upstream_archive", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    prepare(args.baseline, args.baseline_manifest, args.upstream_archive, args.output)
