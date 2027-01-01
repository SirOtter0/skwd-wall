#!/usr/bin/env python3
"""Pin the files of a reviewed build so package.py accepts exactly those bytes."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib

RECIPES = json.loads((Path(__file__).resolve().parents[2] / "packaging/void/recipes.json").read_text())
FLOORS = {
    "wall": ("fontconfig", "freetype", "glibc", "libgcc", "libglvnd", "libxkbcommon", "vulkan-loader", "wayland"),
    "deck": ("glibc", "libgcc"),
    "lens": ("glibc", "libgcc"),
    "paper": ("DirectXShaderCompiler", "alsa-lib", "freetype", "glibc", "libdav1d", "libdrm", "libgcc",
              "libglvnd", "libva", "shaderc", "vulkan-loader", "wayland", "zlib"),
}
# Built by Void; not needed on the build machine, so its version is not read from there.
SHADER_COMPILER = "1.9.2607_1"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("output", type=Path, help="new xbps-inputs.json")
    args = parser.parse_args()
    package = args.build / "suite/.skwd-package"
    database = plistlib.loads(Path("/var/db/xbps/pkgdb-0.38.plist").read_bytes())
    versions = {name: entry["pkgver"][len(name) + 1:] for name, entry in database.items()
                if "pkgver" in entry}  # Skip the alternatives table
    versions["DirectXShaderCompiler"] = SHADER_COMPILER
    toolchain = (args.build / "toolchain.txt").read_text().splitlines()
    record = {
        "version": RECIPES["version"],
        "rust": next(line for line in toolchain if line.startswith("rustc")),
        "receipt_sha256": digest(args.build / "sources.json"),
        "executables": {name: digest(package / "bin" / name)
                        for recipe in RECIPES["components"].values() for name in recipe["binaries"]},
        "libraries": {path.name: digest(path) for path in sorted((package / "ffmpeg/lib").glob("*.so.*"))
                      if not path.is_symlink()},
        "system_dependencies": {component: {name: versions[name] for name in names}
                                for component, names in FLOORS.items()},
        "toolchain": toolchain,
    }
    with args.output.open("x") as stream:
        stream.write(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
