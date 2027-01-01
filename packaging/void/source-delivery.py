#!/usr/bin/env python3
"""Pack the corresponding source: the prepared suite plus the tracked port files.

This checks integrity. It is neither legal approval nor proof of a reproducible build.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
import tarfile
import tomllib

PORT = Path(__file__).resolve().parents[2]
RELEASE = "security/void-1.0.1"
PORT_PATHS = (RELEASE, "packaging/void", "LICENSE", "security/void-beta29/icons",
              "experiments/beta29-icons", "docs/void/BETA27-5-DECK-IMAGE-CREDITS.md",
              "docs/void/1.0.1-ASSETS.md")
SUITE_ENTRIES = {".cargo", "SBOM.spdx.json", "distribution", "release-manifest.json", "release-policy",
                 "release-policy-report.json", "skwd-wall", "skwd-deck", "skwd-lens", "skwd-paper",
                 "vendor", "vendor-ffmpeg", "vendor-nv_codec_headers", "vendor-vulkan_headers"}
MANIFEST = "SOURCE-FILES.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe(name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or ".git" in path.parts:
        raise ValueError(f"Unsafe source path: {name}")
    return name


def verify_vendor(suite, receipt):
    """Match every registry crate with its lockfile checksum and its vendored file list."""
    crates = {}
    for component, expected in receipt["locks"].items():
        lock = suite / f"skwd-{component}/Cargo.lock"
        if digest(lock) != expected:
            raise ValueError(f"Lockfile mismatch: {component}")
        for crate in tomllib.loads(lock.read_text())["package"]:
            if crate.get("source", "").startswith("registry+"):
                key = f"{crate['name']}-{crate['version']}"
                if crates.setdefault(key, crate["checksum"]) != crate["checksum"]:
                    raise ValueError(f"Conflicting registry checksum: {key}")
    for key, checksum in crates.items():
        vendor = suite / "vendor" / key
        metadata = json.loads((vendor / ".cargo-checksum.json").read_text())
        if metadata["package"] != checksum:
            raise ValueError(f"Registry checksum mismatch: {key}")
        actual = {str(path.relative_to(vendor)) for path in vendor.rglob("*") if path.is_file()}
        if actual != set(metadata["files"]) | {".cargo-checksum.json"}:
            raise ValueError(f"Unlisted vendor files: {key}")
        for relative, expected in metadata["files"].items():
            if digest(vendor / safe(relative)) != expected:
                raise ValueError(f"Vendor content mismatch: {key}/{relative}")
    return len(crates)


def verify_suite(suite, receipt):
    pins = json.loads((PORT / RELEASE / "xbps-inputs.json").read_text())
    if digest(suite.parent / "sources.json") != pins["receipt_sha256"]:
        raise ValueError("These are not the sources of the pinned build")
    if {path.name for path in suite.iterdir()} != SUITE_ENTRIES:
        raise ValueError("Unexpected suite entries")
    for relative, expected in (receipt["patched"] | receipt["added"]).items():
        if digest(suite / relative) != expected:
            raise ValueError(f"Prepared source changed: {relative}")
    retired = set(receipt["removed"].values())
    for path in suite.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError(f"Unexpected file type: {path}")
        if path.is_file() and digest(path) in retired:
            raise ValueError(f"Retired upstream content is present: {path}")
    for sdk in (suite / "vendor").glob("steamworks-sys-*"):
        if any(path.is_file() for path in (sdk / "lib").rglob("*")):
            raise ValueError("The Steam SDK payload needs its own redistribution review")
    return pins["version"], verify_vendor(suite, receipt)


def port_files():
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", *PORT_PATHS], cwd=PORT, check=True)
    names = subprocess.check_output(["git", "ls-files", "-z", "--", *PORT_PATHS], cwd=PORT)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=PORT, text=True).strip()
    return [name for name in names.decode().split("\0") if name], commit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path, help="suite directory written by prepare.py")
    parser.add_argument("output", type=Path, help="new directory")
    args = parser.parse_args()
    if os.getuid() == 0:
        parser.error("run as an ordinary user")
    suite, output = args.suite.resolve(), args.output.absolute()
    receipt = json.loads((suite.parent / "sources.json").read_text())
    version, crates = verify_suite(suite, receipt)
    tracked, commit = port_files()
    inputs = [(f"suite/{path.relative_to(suite)}", path) for path in sorted(suite.rglob("*")) if path.is_file()]
    inputs += [("sources.json", suite.parent / "sources.json"), ("REBUILD.md", PORT / RELEASE / "README.md")]
    inputs += [(f"void-port/{name}", PORT / name) for name in tracked]
    output.mkdir()
    archive = output / "corresponding-source.tar.xz"
    epoch, rows = receipt["source_date_epoch"], []
    compressor = subprocess.Popen(["xz", "-T0", "-6", "-c"], stdin=subprocess.PIPE, stdout=archive.open("xb"))
    with tarfile.open(fileobj=compressor.stdin, mode="w|") as tar:
        def write(name, data, mode):
            item = tarfile.TarInfo(safe(name))
            item.size, item.mode, item.mtime = len(data), mode, epoch
            tar.addfile(item, io.BytesIO(data))

        for name, path in inputs:
            data, mode = path.read_bytes(), stat.S_IMODE(path.stat().st_mode)
            if mode & 0o6000:
                raise ValueError(f"Privileged source file: {name}")
            mode = 0o755 if mode & 0o100 else 0o644
            write(name, data, mode)
            rows.append({"path": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "mode": mode})
        manifest = (json.dumps({"schema": 1, "package_version": version, "files": rows,
                                "registry_packages_verified": crates, "source_provenance": receipt,
                                "port_commit": commit}, indent=1) + "\n").encode()
        write(MANIFEST, manifest, 0o644)
    compressor.stdin.close()
    if compressor.wait() != 0:
        raise ValueError("xz failed")
    # Read back the archive itself, not just the inputs.
    expected = {row["path"]: (row["sha256"], row["mode"]) for row in rows}
    expected[MANIFEST] = (hashlib.sha256(manifest).hexdigest(), 0o644)
    with tarfile.open(archive, "r|xz") as tar:
        for item in tar:
            found = (hashlib.sha256(tar.extractfile(item).read()).hexdigest(), item.mode)
            if expected.pop(item.name) != found:
                raise ValueError(f"Archive entry mismatch: {item.name}")
    if expected:
        raise ValueError("Files are missing from the archive")
    (output / MANIFEST).write_bytes(manifest)
    result = {"archive": archive.name, "archive_sha256": digest(archive), "archive_bytes": archive.stat().st_size,
              "manifest_sha256": hashlib.sha256(manifest).hexdigest(), "files": len(rows), "archive_verified": True}
    (output / "SOURCE-RECEIPT.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
