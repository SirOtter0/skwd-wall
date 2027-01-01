# Rebuild Skwd-wall 1.0.1 for Void Linux

Everything below runs as an ordinary user on Void Linux x86_64 glibc and installs nothing.
Allow about 10 GB of free space. `packaging/void/build.sh` lists any missing tool or library;
`xbps-inputs.json` records the toolchain of the published build.

From the signed corresponding source, extract `corresponding-source.tar.xz` in an empty directory.
`suite/` is already prepared, so skip step 1 and run the commands from `void-port/`.

1. Prepare the sources. The two downloads are checked against pinned SHA-256 values.

   ```sh
   python3 -I security/void-1.0.1/prepare.py skwd-suite-1.0.1.tar.xz ffmpeg-9.1.tar.xz "$PWD/../prepared"
   ```

   - [skwd-suite-1.0.1.tar.xz](https://github.com/liixini/skwd-wall/releases/tag/v1.0.1)
   - [ffmpeg-9.1.tar.xz](https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz)

2. Build the four components in a sandbox with no network.

   ```sh
   SKWD_BUILD_JOBS=8 packaging/void/build.sh ../prepared/suite "$PWD/../build" all
   ```

   From the source archive, use `../suite` in place of `../prepared/suite`.

3. Compare the executables with the published ones. `record-build.py` writes the pins of a build;
   an identical build gives an identical `executables` and `libraries` section.

   ```sh
   python3 -I security/void-1.0.1/record-build.py ../build ../my-pins.json
   diff ../my-pins.json security/void-1.0.1/xbps-inputs.json
   ```

4. Assemble the unsigned XBPS packages. This accepts only a build that matches `xbps-inputs.json`.

   ```sh
   python3 packaging/void/package.py ../build ../packages
   ```

## Tests

`run-tests.sh` runs upstream's own test suites offline against the prepared sources and the FFmpeg
of the build. `vm/run.py` installs, updates and rolls back the packages in disposable Void guests.

```sh
SKWD_TEST_DXC=/usr/lib/libdxcompiler.so security/void-1.0.1/run-tests.sh ../prepared/suite ../build ../test-target paper
```

Upstream marks its GPU tests as ignored. Run at least the decode test on NVIDIA after any FFmpeg change:

```sh
SKWD_TEST_GPU=1 SKWD_TEST_FFMPEG=/usr/bin SKWD_TEST_DXC=/usr/lib/libdxcompiler.so \
    security/void-1.0.1/run-tests.sh ../prepared/suite ../build ../test-target paper -p skwd-wall-vk \
    --bin skwd-wall-vk -- --ignored --exact decode::picture::tests::gpu_honours_picture
```

For Deck add `--exclude skwd-steam`: that optional component needs Valve's SDK, which the suite does not
contain. Seven of its video cover tests need an FFmpeg with the GPL encoder libx264.

## Differences from upstream

| Change | Reason |
|---|---|
| FFmpeg 9.1 plus `release/9.1` at `8012bd63`, JPEG-LS `60bc31fc` and v210 `5d04db5c` in place of 9.0.1 | Published security fixes |
| FFmpeg 9.1 releases decode buffers as late as 9.0.1 did | Skwd-paper's NVIDIA H.264 guard depends on it; without it H.264 video turns green |
| 16 unused FFmpeg components disabled | Smaller attack surface |
| zstd `0c9d2975` | CVE-2026-124851 |
| Void's `DirectXShaderCompiler` in place of Microsoft's prebuilt archive | Built from source by Void, clear licence |
| Deck looks for the picker as `skwd-wall-v2` first | Upstream installs it under that name but looks for `skwd-wall` |
| Deck keeps its records when the cache and state directories are the same | Upstream deletes them |
| Tabler icons and two generated preview images | Unresolved origin or licence of the originals: [resource review](../../docs/void/1.0.1-ASSETS.md) |
| Added notices | Attribution missing upstream |

[Change and risk matrix](https://github.com/SirOtter0/skwd-wall/blob/release/1.0.1-candidate/docs/void/1.0.1-RISK-MATRIX.md)
