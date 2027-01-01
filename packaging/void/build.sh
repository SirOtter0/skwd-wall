#!/bin/bash
# Build offline as an ordinary user. Nothing is installed.
set -euo pipefail
umask 022
usage='Usage: build.sh PREPARED-SUITE NEW-OUTPUT all|wall|wall-tests|deck|lens|paper'
[[ $(id -u) != 0 && $# == 3 ]] || { echo "$usage" >&2; exit 2; }
suite=$(realpath -- "$1")
build_dir=$2
component=$3
jobs=${SKWD_BUILD_JOBS:-2}
case "$component" in all|wall|wall-tests|deck|lens|paper) ;; *) echo "$usage" >&2; exit 2;; esac
[[ $build_dir == /* && ! -e $build_dir && ! -L $build_dir ]] || { echo 'The output must be a new absolute path' >&2; exit 2; }
[[ $jobs =~ ^[1-9][0-9]?$ && $jobs -le 64 ]] || { echo 'SKWD_BUILD_JOBS must be between 1 and 64' >&2; exit 2; }
for tool in bwrap cargo rustc cc c++ make cmake nasm patchelf pkg-config python3 git curl; do
    command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }
done
for module in alsa fontconfig freetype2 xkbcommon wayland-client libva libva-drm libdrm vulkan dav1d zlib shaderc; do
    pkg-config --exists "$module" || { echo "Missing pkg-config module: $module" >&2; exit 1; }
done
# Set both variables together to use another installed LLVM.
libclang=${LIBCLANG_PATH:-/usr/lib/llvm/19/lib}
resource_dir=${CLANG_RESOURCE_DIR:-/usr/lib/llvm/19/lib/clang/19}
if [[ ! -f $resource_dir/include/stddef.h ]] || ! compgen -G "$libclang/libclang.so*" >/dev/null; then
    echo 'Set LIBCLANG_PATH and CLANG_RESOURCE_DIR for the installed libclang' >&2
    exit 1
fi
build_inputs=$(python3 -I - "$suite" <<'CHECK'
import hashlib, json, pathlib, sys

suite = pathlib.Path(sys.argv[1])
receipt = json.loads((suite.parent / "sources.json").read_text())


def require(relative, expected):
    path = suite / relative
    with path.open("rb") as stream:
        if path.is_symlink() or hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            sys.exit(f"Prepared source changed: {relative}")


ffmpeg = receipt["ffmpeg"]
for relative, expected in (receipt["patched"] | receipt["added"]).items():
    require(relative, expected)
for component, expected in receipt["locks"].items():
    require(f"skwd-{component}/Cargo.lock", expected)
present = {str(p.relative_to(suite)) for p in (suite / "vendor-ffmpeg/security-patches").iterdir()}
if present != set(ffmpeg["patches"]):
    sys.exit("Unexpected FFmpeg patch set")
if any((suite / relative).exists() for relative in receipt["removed"]):
    sys.exit("A retired upstream file is present")
epoch = receipt["source_date_epoch"]
if type(epoch) is not int or epoch < 0:
    sys.exit("Invalid source epoch")
print(epoch, ffmpeg["path"])
CHECK
)
read -r source_epoch ffmpeg_archive <<< "$build_inputs"
mkdir -m700 -- "$build_dir"
cp -a --reflink=auto -- "$suite" "$build_dir/suite"
cp -- "$suite/../sources.json" "$build_dir/sources.json"
mkdir -m700 -- "$build_dir/cargo"
{
    cargo --version
    rustc --version
    cc --version | sed -n 1p
    pkg-config --modversion libva libdrm vulkan dav1d zlib shaderc | paste -sd' '
    xbps-query -l 2>/dev/null | awk '{print $2}' | grep -E '^(rust|cargo|gcc|glibc|binutils|libva|libdrm|Vulkan-Headers|vulkan-loader|dav1d|libdav1d|zlib|shaderc|nasm|libclang|llvm)[A-Za-z0-9-]*-[0-9]' || true
} > "$build_dir/toolchain.txt"
# No network, home, graphical session, D-Bus, /run, GPU or administrator rights.
# The only writable persistent tree is the disposable copy in /work.
nice -n 10 bwrap --unshare-all --die-with-parent --new-session \
    --ro-bind /usr /usr \
    --symlink usr/bin /bin --symlink usr/bin /sbin \
    --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --proc /proc --dev /dev --tmpfs /tmp \
    --bind "$build_dir" /work \
    --clearenv --setenv PATH /usr/bin:/usr/sbin --setenv LC_ALL C \
    --setenv CARGO_HOME /work/cargo --setenv CARGO_TARGET_DIR /work/target \
    --setenv CARGO_NET_OFFLINE true --setenv CARGO_BUILD_JOBS "$jobs" \
    --setenv SKWD_FFMPEG_JOBS "$jobs" --setenv SKWD_KEEP_TARGET 1 \
    --setenv SKWD_FFMPEG_TARBALL "/work/suite/$ffmpeg_archive" \
    --setenv SHADERC_LIB_DIR /usr/lib \
    --setenv LIBCLANG_PATH "$libclang" \
    --setenv BINDGEN_EXTRA_CLANG_ARGS -resource-dir="$resource_dir" \
    --setenv SOURCE_DATE_EPOCH "$source_epoch" \
    --chdir /work/suite -- /bin/sh distribution/build.sh "$component" \
    >"$build_dir/build.log" 2>&1
echo "Built $component in $build_dir. Nothing was installed."
