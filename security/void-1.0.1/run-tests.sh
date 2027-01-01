#!/bin/bash
# Run one upstream test suite offline against the prepared sources and the built FFmpeg.
# The sources stay read-only; only the new target directory is written.
# SKWD_TEST_DXC: libdxcompiler.so to load. SKWD_TEST_FFMPEG: directory with the ffmpeg and ffprobe
# programs that many tests use to make their fixtures. SKWD_TEST_GPU=1: allow the host's GPU and give
# the transition tests this port's two previews. SKWD_TEST_TRACE=1: log every library each process loads.
# SKWD_TEST_WE_ASSETS: stand-in for Wallpaper Engine's assets, which are not redistributable.
set -euo pipefail
[[ $(id -u) != 0 && $# -ge 4 ]] || {
    echo 'Usage: run-tests.sh PREPARED-SUITE BUILD NEW-OR-EXISTING-TARGET wall|deck|lens|paper [cargo test arguments]' >&2
    exit 2
}
suite=$(realpath -- "$1")
ffmpeg=$(realpath -- "$2/suite/.skwd-package/ffmpeg")
mkdir -p -- "$3"
target=$(realpath -- "$3")
component=$4
shift 4
private=()
if [[ $component != lens ]]; then
    private=(--setenv FFMPEG_DIR /work/suite/.skwd-package/ffmpeg
             --setenv SKWD_FFMPEG_PREFIX /work/suite/.skwd-package/ffmpeg
             --setenv PKG_CONFIG_PATH /work/suite/.skwd-package/ffmpeg/lib/pkgconfig
             --setenv LD_LIBRARY_PATH /work/suite/.skwd-package/ffmpeg/lib
             --setenv CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER /work/suite/skwd-paper/packaging/link-private-ffmpeg.sh)
fi
if [[ -n ${SKWD_TEST_DXC:-} ]]; then
    private+=(--ro-bind "$SKWD_TEST_DXC" /work/libdxcompiler.so --setenv SKWD_DXC_PATH /work/libdxcompiler.so)
fi
profile=(--profile ci)
if [[ $component == lens ]]; then profile=(--release); fi
if [[ -n ${SKWD_TEST_GPU:-} ]]; then
    private+=(--dev-bind /dev/dri /dev/dri --ro-bind /sys /sys)
    for device in /dev/nvidia*; do private+=(--dev-bind-try "$device" "$device"); done
    if [[ -d /etc/vulkan ]]; then private+=(--ro-bind /etc/vulkan /etc/vulkan); fi
fi
programs=/usr/bin:/usr/sbin
if [[ -n ${SKWD_TEST_FFMPEG:-} ]]; then
    private+=(--ro-bind "$SKWD_TEST_FFMPEG" /work/programs)
    programs=/work/programs:$programs
fi
if [[ $component == deck ]]; then
    programs=/work/suite/skwd-deck/crates/skwd-wall-core/tests/absent-programs:$programs
fi
mkdir -p "$target/tmp"
scratch=$(mktemp -d "$target/tmp/run.XXXXXX")
# Some tests start programs with an empty environment, so the loader cache must know the private libraries.
# Others need a machine ID; this one is invented.
printf '%s\n' /work/suite/.skwd-package/ffmpeg/lib /usr/lib > "$scratch/ld.so.conf"
printf '%032d\n' 1 > "$scratch/machine-id"
work=/work/target/tmp/${scratch##*/}
if [[ -n ${SKWD_TEST_GPU:-} && $component == paper ]]; then
    python3 -I - "$suite/skwd-wall/data/preview" "$scratch/analysis" "$work/analysis" <<'ANALYSIS'
import json, pathlib, shutil, sys

source, output, inside = map(pathlib.Path, sys.argv[1:])
for name in ("Void-Dusk", "Void-Meadow"):
    (output / name).mkdir(parents=True)
    image = output / f"{name}.png"
    shutil.copyfile(source / image.name, image)
    manifest = json.loads((source / name / "analysis.json").read_text())
    shutil.copyfile(source / name / manifest["maps"], output / name / manifest["maps"])
    manifest["source"] |= {"path": str(inside / image.name), "size": image.stat().st_size,
                           "mtime_ns": image.stat().st_mtime_ns}
    (output / name / "analysis.json").write_text(json.dumps(manifest))
ANALYSIS
    private+=(--setenv SKWD_PAPER_ANALYSIS_FROM "$work/analysis/Void-Dusk/analysis.json"
              --setenv SKWD_PAPER_ANALYSIS_TO "$work/analysis/Void-Meadow/analysis.json"
              --setenv SKWD_PAPER_ANALYSIS_FROM_STILL "$work/analysis/Void-Dusk.png"
              --setenv SKWD_PAPER_ANALYSIS_TO_STILL "$work/analysis/Void-Meadow.png"
              --setenv SKWD_PAPER_ANALYSIS_CAPTURE "$work/analysis/capture"
              --setenv SKWD_PAPER_TAKE_PERF "$work/analysis/perf")
fi
if [[ -n ${SKWD_TEST_WE_ASSETS:-} ]]; then
    private+=(--ro-bind "$SKWD_TEST_WE_ASSETS" /work/we-assets --setenv SKWD_WE_ASSETS /work/we-assets)
fi
trace=()
if [[ -n ${SKWD_TEST_TRACE:-} ]]; then
    trace=(--setenv LD_DEBUG libs --setenv LD_DEBUG_OUTPUT "$work/loaded")
fi
sandbox=(nice -n 12 bwrap --unshare-all --die-with-parent --new-session \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/bin /sbin \
    --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --ro-bind "$scratch/machine-id" /etc/machine-id --ro-bind /etc/fonts /etc/fonts --ro-bind /etc/passwd /etc/passwd --ro-bind /etc/group /etc/group \
    --proc /proc --dev /dev --tmpfs /tmp --dir /tmp/home --dir /tmp/runtime --chmod 0700 /tmp/runtime \
    --overlay-src "$suite" --tmp-overlay /work/suite --bind "$target" /work/target \
    --dir /work/suite/.skwd-package --ro-bind "$ffmpeg" /work/suite/.skwd-package/ffmpeg \
    --clearenv --setenv PATH "$programs" --setenv TMPDIR "/work/target/tmp/${scratch##*/}" --setenv LANG C.UTF-8 \
    --setenv HOME /tmp/home --setenv XDG_RUNTIME_DIR /tmp/runtime \
    --setenv CARGO_HOME /work/target/cargo-home --setenv CARGO_TARGET_DIR /work/target \
    --setenv CARGO_NET_OFFLINE true --setenv CARGO_BUILD_JOBS "${SKWD_BUILD_JOBS:-2}" \
    --setenv CARGO_PROFILE_CI_PANIC unwind \
    --setenv SHADERC_LIB_DIR /usr/lib --setenv LIBCLANG_PATH "${LIBCLANG_PATH:-/usr/lib/llvm/19/lib}" \
    --setenv BINDGEN_EXTRA_CLANG_ARGS "-resource-dir=${CLANG_RESOURCE_DIR:-/usr/lib/llvm/19/lib/clang/19}" \
    "${private[@]}" --chdir "/work/suite/skwd-$component")
"${sandbox[@]}" -- ldconfig -C "$work/ld.so.cache" -f "$work/ld.so.conf"
exec "${sandbox[@]}" "${trace[@]}" --ro-bind "$scratch/ld.so.cache" /etc/ld.so.cache -- \
    cargo test --frozen "${profile[@]}" --workspace --no-fail-fast "$@"
