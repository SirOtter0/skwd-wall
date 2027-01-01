#!/usr/bin/env python3
"""Check the notices inside finished XBPS archives against what the build really compiled.

Every external crate compiled in BUILD must be in a package's inventory, and each package's inventory must have
every external crate of its own lockfile. The package must hold a text for a license that the crate declares,
every license file of the crate, every text that this port adds for it, unchanged, the notices of any native code
it links statically and those in the listed source files. Exceptions are listed."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile
import tomllib

HERE = Path(__file__).resolve().parent
TEXTS = {
    "MIT": ("permission is hereby granted, free of charge",),
    "Apache-2.0": ("apache license",),
    "BSD-3-Clause": ("neither the name", "endorse or promote products"),
    "BSD-2-Clause": ("redistributions in binary form",),
    "ISC": ("purpose with or without fee",),
    "0BSD": ("purpose with or without fee",),
    "Zlib": ("provided 'as-is', without any express", 'provided "as is", without any express'),
    "MPL-2.0": ("mozilla public license",),
    "Unicode-3.0": ("unicode license v3", "unicode, inc"),
    "Unlicense": ("unencumbered",),
    "BSL-1.0": ("boost software license",),
    "CDLA-Permissive-2.0": ("community data license",),
    "WTFPL": ("do what the fuck you want to", "do what you want to"),
    "CC0-1.0": ("cc0", "public domain"),
}


def covered(expression, present):
    expression = expression.replace("/", " OR ").replace("Apache-2.0 WITH LLVM-exception", "Apache-2.0")
    words = {"OR": "or", "AND": "and", "(": "(", ")": ")"}
    source = " ".join(words.get(token, str(token in present))
                      for token in re.findall(r"\(|\)|[^\s()]+", expression))
    return eval(source, {"__builtins__": {}})  # only True, False, and, or and parentheses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("packages", type=Path)
    args = parser.parse_args()
    manifest = json.loads((HERE / "notices/crates/manifest.json").read_text())
    # Cargo names the directory of workspace members; crates from the registry or Git mirrors have none.
    compiled = {f"{name}-{version}" for name, version in
                re.findall(r"Compiling (\S+) v(\S+)(?! \(/work/suite/skwd-)(?=\s)",
                           (args.build / "build.log").read_text())}
    if len(compiled) < 500:
        raise SystemExit(f"The build log shows only {len(compiled)} external crates: not a complete build")
    native = {output.parent.name.rsplit("-", 1)[0] for output in args.build.glob("target/**/build/*/output")
              if re.search(r"rustc-link-lib=static", output.read_text(errors="replace"))}
    problems, exceptions, checked = [], set(), set()
    known = {name.rsplit("-", 1)[0] if "+" not in name else re.sub(r"-\d.*", "", name)
             for name in manifest["required_notices"]}
    problems += [f"static library without a reviewed notice: {name}" for name in sorted(native - known)
                 if not name.startswith(("skwd-", "paper-"))]
    for row in json.loads((args.packages / "packages.json").read_text()):
        files = {}
        with tarfile.open(args.packages / "repository" / row["archive"], "r|*") as archive:
            for member in archive:
                if member.isfile() and "/share/licenses/" in member.name:
                    files[member.name.split("/share/licenses/", 1)[1].split("/", 1)[1]] = \
                        archive.extractfile(member).read()
        digests = {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}
        files = {name: content.decode(errors="replace") for name, content in files.items()}
        inventory = json.loads(files["registry-inventory.json"])
        lock = tomllib.loads((args.build / f"suite/skwd-{row['component']}/Cargo.lock").read_text())
        locked = {f"{crate['name']}-{crate['version']}" for crate in lock["package"] if crate.get("source")}
        problems += [f"{row['component']}: inventory and lockfile differ in {key}"
                     for key in sorted(locked ^ {crate["package"] for crate in inventory})]
        for crate in inventory:
            key, prefix = crate["package"], f"registry/{crate['package']}/"
            if key not in compiled:
                continue
            checked.add(key)
            texts = {name[len(prefix):]: " ".join(text.lower().split()) for name, text in files.items()
                     if name.startswith(prefix) and name != prefix + "Cargo.toml"}
            present = {name for name, marks in TEXTS.items()
                       if any(mark in text for text in texts.values() for mark in marks)}
            if key in manifest["crates"] and not manifest["crates"][key]["notices"]:
                exceptions.add(key)
            elif not covered(crate["license"], present):
                problems.append(f"{row['component']}: {key} declares {crate['license']}, found {sorted(present)}")
            vendor = args.build / "suite/vendor" / key
            for file in vendor.rglob("*"):
                name = str(file.relative_to(vendor))
                if (file.is_file() and re.search("licen[sc]e|copying|copyright|notices?", file.name, re.I)
                        and file.suffix not in {".rs", ".c", ".h", ".py", ".sh", ".cfg", ".a"}
                        and not re.search("(update|no)-copyright", file.name) and name not in texts):
                    problems.append(f"{row['component']}: {key} lacks its {name}")
            for source in manifest["source_headers"].get(key, []):
                if "copyright" not in texts.get(f"source-headers/{Path(source).name}.txt", ""):
                    problems.append(f"{row['component']}: {key} lacks the notice in {source}")
            for added in manifest["crates"].get(key, {}).get("notices", []):
                if digests.get(prefix + Path(added["file"]).name) != added["sha256"]:
                    problems.append(f"{row['component']}: {key} lacks the added {added['file']}")
            for notice in manifest["required_notices"].get(key, []):
                if notice.startswith("../../"):
                    found = notice[6:] in files
                else:
                    found = notice in texts
                if not found:
                    problems.append(f"{row['component']}: {key} lacks {notice}")
    problems += [f"compiled but in no package's inventory: {key}" for key in sorted(compiled - checked)]
    print(json.dumps({"compiled_crates_checked": len(checked), "exceptions": sorted(exceptions),
                      "problems": problems}, indent=2))
    raise SystemExit(bool(problems))


if __name__ == "__main__":
    main()
