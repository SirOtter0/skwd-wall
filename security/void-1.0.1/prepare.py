#!/usr/bin/env python3
"""Stage the offline Skwd 1.0.1 build suite from the official archive and this port."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
PORT = HERE.parents[1]
COMPONENTS = ("wall", "deck", "lens", "paper")
SUITE_NAME = "skwd-suite-1.0.1"
SUITE_SHA = "51c52378769874b581a52e2293aa115138b6c1d9d0cdf65fa828f7dfe1dacb2f"
FFMPEG = {
    "version": "9.1",
    "tag_commit": "74e4393595cf2b5857f0da925c4e0dd74ea306e5",
    "branch_commit": "8012bd6348d71fba31006a7eb94d8d9c3b877be2",
    "path": "vendor-ffmpeg/ffmpeg-9.1.tar.xz",
    "sha256": "1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433",
}
UPSTREAM_FFMPEG = "vendor-ffmpeg/ffmpeg-9.0.1.tar.xz"
PREVIEW = "skwd-wall/data/preview"
ICED = "vendor/iced_graphics-0.14.0"
ZSTD = "vendor/zstd-sys-2.1.3+zstd.1.5.7"
ICONS = PORT / "security/void-beta29/icons"
WALL_ICONS = "Skwd-Experiment-Wall-Icons.ttf"
WIDGET_ICONS = "Skwd-Experiment-Widget-Icons.ttf"
# Files with unresolved origin or licence, the FFmpeg release this port replaces, and the
# prebuilt Microsoft shader compiler that Void packages itself.
RETIRED = {
    f"{PREVIEW}/Flower-3.webp": "7d91c433e46df8487f207fcb6804e334483a9dd012cda9b388e5efb441eb07b9",
    f"{PREVIEW}/Flower-3/analysis.json": "b5bc284e9056cfa74cdf1f40fbe72b55e098b74dd6c106485a6eb9bea468d2d1",
    f"{PREVIEW}/Flower-3/maps.skm": "8bef9b8e3e04bcaca86e2d48f9afc6b1377c3b4ae0bdadafb02550d9b3536de6",
    f"{PREVIEW}/Tori-Jade.webp": "fe6f6716176e4de878c7a626f8cecc5191fe5e85bd7e8482970770ee8fe1c498",
    f"{PREVIEW}/Tori-Jade/analysis.json": "26f4ddd26e37a35652770d0d7e232a3fd8cbf53110c17674a98d29cf3d44d7a4",
    f"{PREVIEW}/Tori-Jade/maps.skm": "87456acd6383c12b42dedefb9b97d2324ce16117dac203fca279275d7fd312f7",
    f"{PREVIEW}/analysis-provenance.json": "424e1d0adfd8479f7b0c29db6f9648629013ddd59f94e64ad96864468e89df12",
    f"{ICED}/fonts/Iced-Icons.ttf": "2289860dbd2201295bf451deb155561abf4b1fb06899d6f1f81eb294bfebb7ec",
    "skwd-wall/assets/SymbolsNerdFont-Regular.ttf": "71db104aa66567d0efe0b98758f9dfc1895573a453fe85fb53d1c38544a55106",
    "vendor-dxc/linux_dxc_2025_07_14.x86_64.tar.gz": "f2213da1fc99dc8778c8823078e16ba97c7f80f86a1d4520ab1adf4b462bc48c",
    UPSTREAM_FFMPEG: "cf38e0e28c7e5605942c4a77755349b0145804a397af37eb1fb4c77cb237f635",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require_hash(path, expected):
    if path.is_symlink() or digest(path) != expected:
        raise ValueError(f"Checksum mismatch: {path}")


def extract(archive, output):
    with tarfile.open(archive) as source:
        for member in source.getmembers():
            name = Path(member.name)
            if (name.is_absolute() or ".." in name.parts or not name.parts
                    or name.parts[0] != SUITE_NAME or not (member.isfile() or member.isdir())):
                raise ValueError(f"Unexpected archive member: {member.name}")
        source.extractall(output, filter="data")
    (output / SUITE_NAME).rename(output / "suite")
    return output / "suite"


def add(suite, source, relative, added):
    target = suite / relative
    if target.exists() or target.is_symlink():
        raise ValueError(f"Port file would replace an upstream file: {relative}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    added[relative] = digest(target)


def update_checksums(suite, crate, *changed, removed=()):
    """Keep Cargo's vendor checksums in step with a changed crate."""
    path = suite / crate / ".cargo-checksum.json"
    metadata = json.loads(path.read_text())
    for name in removed:
        del metadata["files"][name]
    for name in changed:
        metadata["files"][name] = digest(suite / crate / name)
    path.write_text(json.dumps(metadata, sort_keys=True) + "\n")
    return f"{crate}/.cargo-checksum.json"


def patch_zstd(suite):
    """Backport the fix for CVE-2026-124851 to the vendored zstd 1.5.7."""
    changed = "zstd/lib/decompress/zstd_decompress_block.c"
    subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "--no-backup-if-mismatch", "-p1",
                    "-i", str(HERE / "patches/zstd-0c9d2975.patch")], cwd=suite / ZSTD / "zstd", check=True)
    return [f"{ZSTD}/{changed}", update_checksums(suite, ZSTD, changed)]


def replace_widget_font(suite):
    """iced_graphics embeds its own icon font."""
    source = suite / ICED / "src/text.rs"
    text = source.read_text()
    if text.count("Iced-Icons.ttf") != 1:
        raise ValueError("Unexpected iced_graphics font reference")
    source.write_text(text.replace("Iced-Icons.ttf", WIDGET_ICONS))
    return [f"{ICED}/src/text.rs",
            update_checksums(suite, ICED, "src/text.rs", f"fonts/{WIDGET_ICONS}",
                             removed=("fonts/Iced-Icons.ttf",))]


def stage(archive, ffmpeg_archive, output):
    if os.getuid() == 0:
        raise ValueError("Run source preparation as an ordinary user")
    require_hash(archive, SUITE_SHA)
    require_hash(ffmpeg_archive, FFMPEG["sha256"])
    if output.exists() or output.is_symlink():
        raise ValueError("Output must be new")
    output.mkdir(mode=0o700)
    suite = extract(archive, output)

    for relative, expected in RETIRED.items():
        require_hash(suite / relative, expected)
        (suite / relative).unlink()
    for name in ("Flower-3", "Tori-Jade"):
        (suite / PREVIEW / name).rmdir()
    (suite / "vendor-dxc").rmdir()

    patch = HERE / "patches/void-port.patch"
    subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "--no-backup-if-mismatch",
                    "-p1", "-i", str(patch)], cwd=suite, check=True)
    patched = [line[6:].split("\t")[0] for line in patch.read_text().splitlines()
               if line.startswith("+++ b/")]

    added = {}
    assets = HERE / "preview/assets"
    for line in (assets / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        require_hash(assets / name, expected)
        add(suite, assets / name, f"{PREVIEW}/{name}", added)
    glyphs = json.loads((ICONS / "glyphs.json").read_text())
    require_hash(ICONS / WALL_ICONS, glyphs["wall"]["experimental_sha256"])
    require_hash(ICONS / WIDGET_ICONS, glyphs["iced"]["experimental_sha256"])
    add(suite, ICONS / WALL_ICONS, f"skwd-wall/assets/{WALL_ICONS}", added)
    add(suite, ICONS / WIDGET_ICONS, f"{ICED}/fonts/{WIDGET_ICONS}", added)
    patched += replace_widget_font(suite) + patch_zstd(suite)
    for name in ("TABLER-LICENSE.txt", "PROVENANCE.md", "glyphs.json"):
        add(suite, ICONS / name, f"skwd-wall/LICENSES/tabler-icons/{name}", added)
    for component in ("wall", "deck", "paper"):
        for notice in sorted((HERE / "notices" / component).iterdir()):
            add(suite, notice, f"skwd-{component}/LICENSES/void-redistribution/{notice.name}", added)
    add(suite, PORT / "docs/void/BETA27-5-DECK-IMAGE-CREDITS.md",
        "skwd-deck/LICENSES/void-redistribution/OUTDOOR-IMAGE-CREDITS.md", added)
    add(suite, ffmpeg_archive, FFMPEG["path"], added)
    ffmpeg_patches = {}
    for source in sorted((HERE / "patches").glob("[0-9][0-9]-ffmpeg-*.patch")):
        relative = f"vendor-ffmpeg/security-patches/{source.name}"
        add(suite, source, relative, added)
        ffmpeg_patches[relative] = added[relative]

    release = json.loads((suite / "release-manifest.json").read_text())
    receipt = {
        "schema": 1,
        "version": release["version"],
        "commits": {c: release["products"][c]["revision"] for c in COMPONENTS},
        "original_archive_sha256": SUITE_SHA,
        "source_date_epoch": release["source_date_epoch"],
        "patch_sha256": digest(patch),
        "zstd_patch_sha256": digest(HERE / "patches/zstd-0c9d2975.patch"),
        "patched": {relative: digest(suite / relative) for relative in sorted(patched)},
        "added": dict(sorted(added.items())),
        "removed": RETIRED,
        "ffmpeg": FFMPEG | {"patches": ffmpeg_patches},
        "locks": {c: digest(suite / f"skwd-{c}/Cargo.lock") for c in COMPONENTS},
        "native_recipe_sha256": digest(suite / "skwd-paper/packaging/build-ffmpeg-runtime.sh"),
        "note": "Upstream's SBOM and release policy describe the unmodified upstream suite.",
    }
    (output / "sources.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="skwd-suite-1.0.1.tar.xz")
    parser.add_argument("ffmpeg_archive", type=Path, help="ffmpeg-9.1.tar.xz")
    parser.add_argument("output", type=Path, help="new directory")
    arguments = parser.parse_args()
    stage(arguments.archive.resolve(), arguments.ffmpeg_archive.resolve(), arguments.output.absolute())
