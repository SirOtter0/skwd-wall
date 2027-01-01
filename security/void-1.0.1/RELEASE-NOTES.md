# Skwd-wall 1.0.1_1 for Void Linux

The first stable Skwd-wall release, packaged for Void Linux x86_64 glibc. It replaces 1.0.0beta29_3.

## Before you update

- Close Skwd and back up your data before you update. The two versions do not work together, and 1.0.1 moves
  the wallpaper history and monitor state. One command does both. [How to back up, update and go back](https://github.com/SirOtter0/skwd-void-repo/blob/main/docs/USERS.md#update-from-beta29-to-101)
- If you use the authenticated channel, renew its helper once. The one installed with beta29 refuses
  stable versions and stays on beta29_3. [Steps](https://github.com/SirOtter0/skwd-void-repo/blob/main/docs/VERIFIED-INSTALL.md#renew-the-helper)
- XBPS also installs `DirectXShaderCompiler` from the official Void repository.

## New in Skwd-wall

- A Layout screen, rearranged settings and three new picker views: Lighthouse, Crescents and Bias.
- Two new filter bars, touch input and searching by file name with `f:`.
- Twelve new transitions, including ones that follow the subject of the picture.
- A choice of GPU and a switch for software video decoding.
- Cropping in the effects editor, and file choosers through the desktop portal.

[Upstream release notes](https://github.com/liixini/skwd-wall/releases/tag/v1.0.1)

## Changes in this port

- FFmpeg 9.1 with later official security fixes instead of 9.0.1, and a fix for zstd (CVE-2026-124851).
- Corrections in Deck and Wall. Deck finds the installed picker to prepare shaders and to migrate the GPU
  setting, and that change is now saved. When Deck moves its records to the state directory, the newest copy of
  each wins and no copy is deleted: the files it found stay where they were, with `.superseded-` in their name.
  Nothing is lost if the cache and state directories are the same one. A second daemon on the same socket exits before it moves any record.
- Void's own shader compiler replaces the prebuilt Microsoft library.
- Tabler icons remain in place of two icon fonts with unresolved licences. Two pictures drawn for this port
  replace the transition previews of unknown origin.
- Added missing licence notices, among them those that some Rust dependencies omit, Intel's texture
  compressor, GL Transitions and Three.js.

## Known limits

- Run one daemon for each set of data directories. As in upstream, two daemons with different
  `SKWD_WALL_V2_SOCK` values and the same data overwrite each other's history.
- Tested on Niri with an NVIDIA RTX 4060 Ti, and in virtual machines without a GPU. AMD and Intel GPUs,
  other compositors, other architectures and musl were not tested.
- The Lens and drawing models are optional downloads from upstream and are not part of these packages.
