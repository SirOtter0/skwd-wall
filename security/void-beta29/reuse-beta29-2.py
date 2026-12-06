#!/usr/bin/env python3
"""Stage unchanged executables and the private runtime from signed beta29_2 XBPS."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
PINS = json.loads((HERE / "xbps-inputs.json").read_text())
SPKI = "3860084bca30b2022dd851490ba2f920524feb1dd38b578f69252e0a76e9d987"
BINS = {
    "deck": {"skwd-walld": "skwd-walld", "skwd-helm": "skwd-helm",
             "skwd-wall-effects": "skwd-wall-effects", "skwd-wall-draw": "skwd-wall-draw",
             "skwd-wall-scan": "skwd-wall-scan"},
    "lens": {"skwd-lens": "skwd-lens"},
    "paper": {"skwd-paper": "skwd-paper-v2", "skwd-wall-still": "skwd-wall-still",
              "skwd-wall-vk": "skwd-wall-vk"},
}


def write_file(archive, member, output, expected):
    entry = archive.getmember(member)
    if not entry.isfile():
        raise ValueError(f"Unexpected XBPS member type: {member}")
    with archive.extractfile(entry) as before, output.open("xb") as after:
        shutil.copyfileobj(before, after)
    with output.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected payload digest: {member}")
    output.chmod(0o755)


def reuse(signed, built_suite, output):
    public_key = signed / "xbps-public.pem"
    der = subprocess.check_output(["openssl", "pkey", "-pubin", "-in", public_key, "-outform", "DER"])
    if hashlib.sha256(der).hexdigest() != SPKI:
        raise ValueError("Unexpected beta29_2 public key")
    subprocess.run(["openssl", "dgst", "-sha256", "-verify", public_key,
                    "-signature", signed / "SHA256SUMS.sig", signed / "SHA256SUMS"], check=True)
    subprocess.run(["sha256sum", "--strict", "-c", "SHA256SUMS"], cwd=signed, check=True)
    stage = built_suite / ".skwd-package"
    binaries = stage / "bin"
    if {p.name for p in binaries.iterdir()} != {"skwd-wall"}:
        raise ValueError("Expected a fresh Wall build")
    if output.exists() or output.is_symlink() or output.resolve().is_relative_to(built_suite.resolve()):
        raise ValueError("Use a new assembly root outside the Wall build")
    libraries = stage / "ffmpeg/lib"
    libraries.mkdir(parents=True)
    output.mkdir(mode=0o700)
    for component, names in BINS.items():
        with tarfile.open(signed / f"skwd-{component}-local-1.0.0beta29_2.x86_64.xbps") as archive:
            for name, installed in names.items():
                write_file(archive, f"./usr/bin/{installed}", binaries / name, PINS["executables"][name])
                print("reused executable", name, PINS["executables"][name])
            if component == "paper":
                for name, expected in PINS["libraries"].items():
                    write_file(archive, f"./usr/lib/skwd-paper/{name}", libraries / name, expected)
                    print("reused private FFmpeg library", name, expected)
                for soname in ("libavcodec.so.63", "libavformat.so.63", "libavutil.so.61",
                               "libswresample.so.7", "libswscale.so.10"):
                    member = archive.getmember(f"./usr/lib/skwd-paper/{soname}")
                    target = member.linkname
                    if not member.issym() or target not in PINS["libraries"] or not target.startswith(soname + "."):
                        raise ValueError(f"Unexpected FFmpeg SONAME link: {soname}")
                    (libraries / soname).symlink_to(target)
    for component in ("wall", *BINS):
        destination = output / component
        destination.mkdir()
        (destination / "suite").symlink_to(built_suite.resolve(), target_is_directory=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("signed_beta29_2", "built_suite", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    reuse(args.signed_beta29_2, args.built_suite, args.output)
