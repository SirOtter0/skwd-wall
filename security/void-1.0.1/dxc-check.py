#!/usr/bin/env python3
"""Prove which shader compiler the packaged Paper loads when nothing names it.

usage: dxc-check.py PAYLOAD DXC_ROOT NEW-OUTPUT

PAYLOAD holds the merged usr/ of the four packages and DXC_ROOT the extracted DirectXShaderCompiler package.
Both are laid over the host's /usr inside Bubblewrap, so every file is where XBPS installs it. A small scene
with its own shader is rendered on the real GPU three times: as installed, without the compiler, and with
HLSL turned off. Paper stores what each compiler produces under a different tag, which shows whether the
shader was compiled and not only the library loaded. The host is only read.
"""
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

VERTEX = b"""attribute vec3 a_Position;
attribute vec2 a_TexCoord;
uniform mat4 g_ModelViewProjectionMatrix;
varying vec2 v_TexCoord;
void main(){gl_Position=mul(vec4(a_Position,1.0),g_ModelViewProjectionMatrix);v_TexCoord=a_TexCoord;}"""
FRAGMENT = b"uniform vec4 g_Color4;\nvoid main(){gl_FragColor=g_Color4;}"


def package(files):
    head, body = struct.pack("<I", 8) + b"PKGV0007" + struct.pack("<I", len(files)), b""
    for name, data in files.items():
        head += struct.pack("<I", len(name)) + name.encode() + struct.pack("<II", len(body), len(data))
        body += data
    return head + body


def texture():
    pixel = b"\xff" * 4
    return (b"TEXV0005\0TEXI0001\0" + struct.pack("<7I", 0, 2, 1, 1, 1, 1, 0) + b"TEXB0002\0" +
            struct.pack("<2I", 1, 1) + struct.pack("<5I", 1, 1, 0, 4, 4) + pixel)


def main():
    payload, dxc, output = (Path(value).resolve() for value in sys.argv[1:4])
    scene = output / "scene"
    scene.mkdir(parents=True)
    (scene / "project.json").write_text(json.dumps({"type": "scene", "file": "scene.json", "title": "probe"}))
    (scene / "scene.pkg").write_bytes(package({
        "scene.json": json.dumps({
            "camera": {"eye": "0 0 2", "center": "0 0 0", "up": "0 1 0"},
            "general": {"fov": 50, "nearz": 0.1, "farz": 100, "clearcolor": "0 0 0"},
            "objects": [{"id": 1, "image": "models/probe1.json", "origin": "0 0 0", "size": "300 300",
                         "scale": "0.003 0.003 0.003", "color": "0 1 0"}]}).encode(),
        "materials/textures/white.tex": texture(),
        "models/probe1.json": b'{"material":"materials/probe1.json"}',
        "materials/probe1.json": json.dumps({"passes": [{
            "shader": "probe", "textures": ["textures/white"], "blending": "normal",
            "cullmode": "nocull"}]}).encode(),
        "shaders/probe.vert": VERTEX, "shaders/probe.frag": FRAGMENT}))
    devices = [arg for path in sorted(Path("/dev").glob("nvidia*")) for arg in ("--dev-bind", str(path), str(path))]
    if Path("/usr/lib/libdxcompiler.so").exists():
        sys.exit("The host has its own compiler, so the runs without one would prove nothing")
    failed = False
    for name, layers, extra, expected in (
            ("installed", [dxc / "usr", payload / "usr"], [], True),
            ("without-compiler", [payload / "usr"], [], False),
            ("hlsl-off", [dxc / "usr", payload / "usr"], ["--setenv", "SKWD_PAPER_SHADER_BACKEND", "glsl"], False)):
        out = output / name
        out.mkdir()
        cache = output / f"{name}-cache"
        cache.mkdir()
        sources = [arg for layer in (Path("/usr"), *layers) for arg in ("--overlay-src", str(layer))]
        result = subprocess.run(
            ["bwrap", "--unshare-all", "--die-with-parent", "--clearenv", *sources, "--ro-overlay", "/usr",
             "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
             "--ro-bind", "/etc", "/etc", "--ro-bind", "/sys", "/sys", "--proc", "/proc", "--dev", "/dev",
             "--dev-bind", "/dev/dri", "/dev/dri", *devices, "--tmpfs", "/tmp", "--dir", "/tmp/home",
             "--bind", str(cache), "/tmp/home/.cache", "--dir", "/tmp/run", "--ro-bind", str(scene), "/tmp/scene", "--bind", str(out), "/tmp/out",
             "--setenv", "HOME", "/tmp/home", "--setenv", "XDG_RUNTIME_DIR", "/tmp/run", "--setenv", "PATH",
             "/usr/bin", "--setenv", "RUST_LOG", "info", "--setenv", "LD_DEBUG", "libs", *extra,
             "/usr/bin/skwd-wall-vk", "scene-dump", "/tmp/scene", "--size", "64x64", "--out", "/tmp/out"],
            capture_output=True, text=True, errors="replace", timeout=60)
        (output / f"{name}.log").write_text(result.stdout + result.stderr)
        loaded = sorted({os.path.normpath(path) for path in
                         re.findall(r"calling init: (\S*libdxcompiler\S*)", result.stderr)})
        frames = [path.name for path in out.iterdir()]
        compiled = sorted({part for path in cache.rglob("*.spv") for part in re.findall(r"hvert|hfrag", path.name)})
        good = result.returncode == 0 and frames and (compiled == ["hfrag", "hvert"]) == expected and loaded == (["/usr/lib/libdxcompiler.so"] if expected else [])
        failed |= not good
        print("PASS" if good else "FAIL", name, "exit", result.returncode, "compiler", loaded or "none", "HLSL stages", compiled,
              "files", len(frames))
    sys.exit(failed)


if __name__ == "__main__":
    main()
