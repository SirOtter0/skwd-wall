#!/usr/bin/env python3
"""Assemble the four coordinated XBPS archives from one verified build; never install."""
import argparse
import hashlib
from itertools import islice
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import stat
import subprocess
import tomllib

HERE = Path(__file__).resolve().parent
PORT = HERE.parents[1]
CRATE_NOTICES = PORT / "security/void-1.0.1/notices/crates"
NOTICE_NAMES = ("LICENSE", "LICENCE", "COPYING", "COPYRIGHT", "NOTICE", "UNLICENSE", "ATTRIBUTION", "AUTHORS",
                "PATENTS", "FTL.TXT")
# Also names such as DRUID_LICENSE and THIRDPARTYNOTICES.
NOTICE_WORDS = re.compile("LICEN[SC]E|COPYING|NOTICES")
SOURCE_SUFFIXES = {".rs", ".c", ".h", ".py", ".sh", ".cfg", ".a"}
RELEASE = PORT / "security/void-1.0.1"
RECIPES = json.loads((HERE / "recipes.json").read_text())
VERSION = RECIPES["version"]
PRIVATE = set(RECIPES["private_sonames"])
COMPONENTS = RECIPES["components"]
NAMES = {component: recipe["package"] for component, recipe in COMPONENTS.items()}
RUNPATHS = ("$ORIGIN", "$ORIGIN/../lib/skwd-paper")
SHADER_COMPILER = "usr/lib/skwd-paper/libdxcompiler.so"
DECK_OUTDOORS = "5eaa5fa2f55295abf4863539d7e2527f5f69aa39c49247f76f9b33d37307e891"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(path, expected):
    if not path.is_file() or path.is_symlink() or sha(path) != expected:
        raise ValueError(f"Unexpected build input: {path}")


def copy(source, destination, mode=0o644):
    if not source.is_file() or source.is_symlink():
        raise ValueError(f"Expected a regular file: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    destination.chmod(mode)


def copy_tree(source, destination):
    if any(path.is_symlink() for path in [source, *source.rglob("*")]):
        raise ValueError(f"Unexpected symlink below {source}")
    shutil.copytree(source, destination)


def run(*args):
    return subprocess.check_output(args, text=True, env=dict(os.environ, LC_ALL="C"))


def validate(build, pins):
    """Check that the build used exactly the reviewed sources and produced the pinned files."""
    suite = build / "suite"
    receipt_path = build / "sources.json"
    require(receipt_path, pins["receipt_sha256"])
    receipt = json.loads(receipt_path.read_text())
    release = json.loads((suite / "release-manifest.json").read_text())
    if (release["version"] != receipt["version"]
            or {c: release["products"][c]["revision"] for c in COMPONENTS} != receipt["commits"]):
        raise ValueError("The build tree is not the coordinated suite")
    for relative, expected in (receipt["patched"] | receipt["added"]).items():
        require(suite / relative, expected)
    for component, expected in receipt["locks"].items():
        require(suite / f"skwd-{component}/Cargo.lock", expected)
    for relative in receipt["removed"]:
        if os.path.lexists(suite / relative):
            raise ValueError(f"Retired upstream file is present: {relative}")
    binaries = {name for recipe in COMPONENTS.values() for name in recipe["binaries"]}
    if set(pins["executables"]) != binaries:
        raise ValueError("The pinned executables do not match the recipe")
    for name, expected in pins["executables"].items():
        require(suite / ".skwd-package/bin" / name, expected)
    return receipt


def is_notice(file):
    name = file.name.upper()
    return ((name.startswith(NOTICE_NAMES) or bool(NOTICE_WORDS.search(name)))
            and file.suffix not in SOURCE_SUFFIXES)


def header(source):
    """The comments before the first line of code, where some files carry a notice of their own."""
    lines, block = [], False
    for line in source.read_text().splitlines():
        text = line.strip()
        if not (block or not text or text.startswith(("//", "/*"))):
            break
        block = (block or text.startswith("/*")) and "*/" not in text
        lines.append(line)
    return "\n".join(lines).rstrip() + "\n"


def add_dependency_notices(suite, component, licenses):
    """Keep notices for every external crate in the lockfile, a superset of what is linked."""
    lock = tomllib.loads((suite / f"skwd-{component}/Cargo.lock").read_text())
    # Some crates omit their license text, or the one of the native code they bundle. The manifest says
    # where each added text comes from.
    supplement = json.loads((CRATE_NOTICES / "manifest.json").read_text())
    inventory = []
    for crate in lock["package"]:
        source = crate.get("source")
        if source is None:
            continue
        key = f"{crate['name']}-{crate['version']}"
        vendor = suite / "vendor" / key
        metadata = tomllib.loads((vendor / "Cargo.toml").read_text())["package"]
        target = licenses / "registry" / key
        copy(vendor / "Cargo.toml", target / "Cargo.toml")
        notices = 0
        for file in sorted(vendor.rglob("*")):
            relative = file.relative_to(vendor)
            if file.is_file() and (is_notice(file) or str(relative) == metadata.get("license-file")):
                copy(file, target / relative)
                notices += 1
        for relative in supplement["source_headers"].get(key, []):
            (target / "source-headers").mkdir(exist_ok=True)
            (target / "source-headers" / f"{Path(relative).name}.txt").write_text(header(vendor / relative))
            notices += 1
        added = supplement["crates"].get(key)
        if added:
            for row in added["notices"]:
                if (target / Path(row["file"]).name).exists():
                    raise ValueError(f"{key} already has {row['file']}")
                require(CRATE_NOTICES / row["file"], row["sha256"])
                copy(CRATE_NOTICES / row["file"], target / Path(row["file"]).name)
                notices += 1
        elif not notices and key not in supplement["not_in_the_linux_build"]:
            raise ValueError(f"No license text for {key}")
        row = {"package": key, "source": source, "license": metadata.get("license"),
               "license_file": metadata.get("license-file"), "notices": notices,
               "checksum": crate.get("checksum")}
        if added:
            row["added_notices"] = {name: added[name] for name in ("basis", "evidence", "covers") if name in added}
        elif not notices:
            row["added_notices"] = {"basis": "none", "evidence": "not compiled for Linux; only its manifest is present"}
        inventory.append(row)
    (licenses / "registry-inventory.json").write_text(json.dumps(inventory, indent=2) + "\n")
    return {row["license"] for row in inventory if row["license"]}


def add_wall(suite, stage, licenses):
    source = suite / "skwd-wall"
    for old, new in (("skwd-wall.desktop", "usr/share/applications/skwd-wall-v2.desktop"),
                     ("skwd-wall.metainfo.xml", "usr/share/metainfo/org.skwd.wall.v2.metainfo.xml")):
        text = (source / "data" / old).read_text()
        for before, after in (("Exec=skwd-wall\n", "Exec=skwd-wall-v2\n"),
                              ("Icon=skwd-wall\n", "Icon=skwd-wall-v2\n"),
                              ("<id>org.skwd.wall</id>", "<id>org.skwd.wall.v2</id>"),
                              (">skwd-wall.desktop</launchable>", ">skwd-wall-v2.desktop</launchable>"),
                              ("<binary>skwd-wall</binary>", "<binary>skwd-wall-v2</binary>")):
            text = text.replace(before, after)
        target = stage / new
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    copy(source / "data/skwd-wall.svg", stage / "usr/share/icons/hicolor/scalable/apps/skwd-wall-v2.svg")


def add_deck(suite, stage, licenses):
    copy_tree(suite / "skwd-deck/data/matugen/templates",
              stage / "usr/share/skwd-wall-v2/data/matugen/templates")
    outdoors = suite / "skwd-deck/crates/skwd-walld/assets/outdoors/sources.json"
    require(outdoors, DECK_OUTDOORS)
    copy(outdoors, licenses / "OUTDOOR-IMAGE-SOURCES.json")
    lock = tomllib.loads((suite / "skwd-deck/Cargo.lock").read_text())["package"]
    version = next(crate["version"] for crate in lock if crate["name"] == "libsqlite3-sys")
    with (suite / f"vendor/libsqlite3-sys-{version}/sqlite3/sqlite3.c").open() as stream:
        header = "".join(islice(stream, 100))
    marker = header.index("** The author disclaims copyright to this source code.")
    start, end = header.rfind("/*", 0, marker), header.index("*/", marker) + 2
    (licenses / "SQLITE-SOURCE.txt").write_text(header[start:end] + "\n")


def add_paper(suite, stage, licenses, pins):
    runtime = suite / ".skwd-package/ffmpeg"
    libraries = sorted((runtime / "lib").glob("*.so.*"))
    regular = {library.name for library in libraries if not library.is_symlink()}
    links = {library.name: os.readlink(library) for library in libraries if library.is_symlink()}
    expected = {name: next(file for file in regular if file.startswith(name + ".")) for name in PRIVATE}
    if regular != pins["libraries"].keys() or links != expected:
        raise ValueError("Unexpected private FFmpeg files or SONAME links")
    directory = stage / "usr/lib/skwd-paper"
    directory.mkdir(parents=True)
    for library, digest in pins["libraries"].items():
        require(runtime / "lib" / library, digest)
        copy(runtime / "lib" / library, directory / library, 0o755)
    for name, target in links.items():
        (directory / name).symlink_to(target)
    # Paper loads DXC from its own directory; Void builds and maintains the library.
    (stage / SHADER_COMPILER).symlink_to("../libdxcompiler.so")
    copy(suite / "skwd-paper/packaging/runtime-capabilities.json",
         stage / "usr/share/skwd-paper/runtime-capabilities.json")
    copy_tree(runtime / "share/licenses/ffmpeg", licenses / "ffmpeg")


def inspect_elf(stage):
    public, inventory = set(), []
    for file in sorted(stage.rglob("*")):
        if file.is_symlink():
            relative = str(file.relative_to(stage))
            if relative != SHADER_COMPILER and not file.resolve().is_relative_to(stage.resolve()):
                raise ValueError(f"Symlink leaves the package: {relative}")
            continue
        if file.is_dir():
            file.chmod(0o755)
            continue
        if file.stat().st_mode & (stat.S_ISUID | stat.S_ISGID):
            raise ValueError(f"Privileged file: {file}")
        with file.open("rb") as stream:
            is_elf = stream.read(4) == b"\x7fELF"
        file.chmod(0o755 if is_elf else 0o644)
        if not is_elf:
            continue
        header = run("readelf", "-h", str(file))
        if "ELF64" not in header or "Advanced Micro Devices X86-64" not in header:
            raise ValueError(f"Unexpected architecture: {file}")
        dynamic = run("readelf", "-d", str(file))
        needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic)
        paths = re.findall(r"\(RUNPATH\).*?\[(.*?)\]", dynamic)
        if "(RPATH)" in dynamic or any(path not in RUNPATHS for path in paths) or (PRIVATE & set(needed) and not paths):
            raise ValueError(f"Unexpected library search path: {file} {paths}")
        public.update(set(needed) - PRIVATE)
        glibc = sorted(set(re.findall(r"GLIBC_[0-9.]+", run("readelf", "-V", str(file)))))
        inventory.append({"path": "/" + str(file.relative_to(stage)), "architecture": "x86_64",
                          "mode": oct(stat.S_IMODE(file.stat().st_mode)), "sha256": sha(file),
                          "needed": needed, "runpath": paths, "glibc_versions": glibc})
    return public, inventory


def package_dependencies(component, public, pins):
    """Compare the packages that own each needed library with the reviewed floors."""
    database = plistlib.loads(Path("/var/db/xbps/pkgdb-0.38.plist").read_bytes())
    owners = {}
    for name, package in database.items():
        if not name.endswith("-32bit"):
            for soname in package.get("shlib-provides", []):
                owners.setdefault(soname, []).append(name)
    dependencies = set(COMPONENTS[component]["dlopen_dependencies"])
    for soname in public:
        if len(owners.get(soname, [])) != 1:
            raise ValueError(f"Cannot identify the package for {soname}: {owners.get(soname)}")
        dependencies.add(owners[soname][0])
    floors = pins["system_dependencies"][component]
    if dependencies != floors.keys():
        raise ValueError(f"{component}: system dependencies changed: {sorted(dependencies ^ floors.keys())}")
    result = [f"{name}>={floors[name]}" for name in sorted(floors)]
    if component in ("deck", "wall"):
        result.append(f"{NAMES['paper']}-{VERSION}")
    if component == "wall":
        result.append(f"{NAMES['deck']}-{VERSION}")
    return result


def payload_of(stage, name):
    owned = subprocess.run(["xbps-query", "-f", name], capture_output=True, text=True)
    own_paths = {line.split(" -> ", 1)[0].strip() for line in owned.stdout.splitlines()}
    payload = []
    for file in sorted(stage.rglob("*")):
        if file.is_dir() and not file.is_symlink():
            continue
        path = "/" + str(file.relative_to(stage))
        if any(token in path for token in ("/systemd/", "/autostart/", "/runit/", "/etc/")) or path.endswith(".service"):
            raise ValueError(f"The packages must not install services: {path}")
        if os.path.lexists(path) and path not in own_paths:
            raise ValueError(f"Another package or a manual install owns {path}")
        payload.append({"path": path, "symlink": os.readlink(file) if file.is_symlink() else None,
                        "sha256": None if file.is_symlink() else sha(file)})
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, help="output directory of build.sh all")
    parser.add_argument("output", type=Path, help="new directory")
    args = parser.parse_args()
    if os.getuid() == 0:
        parser.error("run as an ordinary user")
    build, output = args.build.resolve(), args.output.absolute()
    pins = json.loads((RELEASE / "xbps-inputs.json").read_text())
    if pins["version"] != VERSION:
        raise ValueError("The recipe and the pinned build have different versions")
    receipt = validate(build, pins)
    suite, epoch = build / "suite", receipt["source_date_epoch"]
    output.mkdir()
    repository = output / "repository"
    repository.mkdir()
    inventory = []
    for component in ("paper", "deck", "wall", "lens"):
        recipe, name = COMPONENTS[component], NAMES[component]
        stage = output / "stage" / name
        for binary, target in recipe["binaries"].items():
            copy(suite / ".skwd-package/bin" / binary, stage / target, 0o755)
        source = suite / f"skwd-{component}"
        licenses = stage / "usr/share/licenses" / recipe["license_directory"]
        copy(source / "LICENSE", licenses / "LICENSE")
        copy_tree(source / "LICENSES", licenses / "third-party")
        for notice, digest in recipe.get("superseded_notices", {}).items():
            require(licenses / "third-party" / notice, digest)
            (licenses / "third-party" / notice).unlink()
        declared = add_dependency_notices(suite, component, licenses)
        if component == "wall":
            add_wall(suite, stage, licenses)
        elif component == "deck":
            add_deck(suite, stage, licenses)
        elif component == "paper":
            add_paper(suite, stage, licenses, pins)
        (licenses / "SOURCE-DELIVERY.txt").write_text(
            f"The complete corresponding source for {VERSION} is corresponding-source.tar.xz in the\n"
            "same release as this package. Its SHA-256 is in that release's SHA256SUMS.\n")
        public, elf = inspect_elf(stage)
        dependencies = package_dependencies(component, public, pins)
        payload = payload_of(stage, name)
        for path in [*stage.rglob("*"), stage]:
            os.utime(path, (epoch, epoch), follow_symlinks=False)
        license_value = ", ".join(sorted(declared | set(recipe["bundled_licenses"])))
        command = ["xbps-create", "-A", "x86_64", "-n", f"{name}-{VERSION}",
                   "-s", f"Skwd {component} {receipt['version']} for Void Linux (independent port)",
                   "-l", license_value, "-H", "https://github.com/SirOtter0/skwd-wall",
                   "-B", f"Void glibc; {pins['rust']}", "-D", " ".join(dependencies),
                   "--shlib-requires", " ".join(sorted(public)), str(stage)]
        subprocess.run(command, cwd=repository, check=True, stdout=subprocess.DEVNULL,
                       env=dict(os.environ, SOURCE_DATE_EPOCH=str(epoch)))
        archive = repository / f"{name}-{VERSION}.x86_64.xbps"
        inventory.append({"name": name, "component": component, "version": VERSION,
                          "source_date_epoch": epoch, "dependencies": dependencies,
                          "shlib_requires": sorted(public), "license": license_value,
                          "dlopen_dependencies": recipe["dlopen_dependencies"], "elf": elf,
                          "payload": payload, "archive": archive.name,
                          "archive_sha256": sha(archive), "archive_size": archive.stat().st_size})
        print(component, archive.stat().st_size, dependencies, flush=True)
    (output / "packages.json").write_text(json.dumps(inventory, indent=2) + "\n")
    subprocess.run(["xbps-rindex", "-a", *[str(repository / row["archive"]) for row in inventory]], check=True)


if __name__ == "__main__":
    main()
