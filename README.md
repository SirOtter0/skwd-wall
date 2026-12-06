# Skwd-wall v2 for Void Linux

This repository provides independently maintained packages for **Void Linux x86_64 glibc with runit**. The published release `1.0.0beta29_2` contains Wall, Deck, Lens and Paper. The [official Skwd-wall README](https://github.com/liixini/skwd-wall/blob/v2/README.md#void-linux) links to the Void port.

- [Download the signed beta29_2 release](https://github.com/SirOtter0/skwd-void-repo/releases/tag/xbps-beta29_2)
- [Installation guide](https://github.com/SirOtter0/skwd-void-repo/blob/main/docs/INSTALLATION.md) · [User guide](https://github.com/SirOtter0/skwd-void-repo/blob/main/docs/USERS.md)
- [beta29_3 candidate assets and license review](docs/void/BETA29-3-ASSETS.md)
- [Build and reproduce the beta29_2 packages](docs/void/BETA29-2-REBUILD.md)
- [Review the Void integration for Skwd-release](docs/void/UPSTREAM.md)
- [Report Void packaging issues](https://github.com/SirOtter0/skwd-void-repo/issues)

Native XBPS is the default installation method. Verify the repository key fingerprint when prompted, then use `sudo xbps-install -Su` for updates. For independent index authentication and freshness checks, use the [authenticated installation guide](https://github.com/SirOtter0/skwd-void-repo#authenticated-installation). The original sources and license notices ship alongside the XBPS files. No systemd dependency, service activation or desktop configuration changes are required by the packages.

The signed delivery passed clean installation in a Void VM. Upgrade, removal and rollback were tested in isolated Void guests. Wall beta29_2 rendered in Niri on Wayland with NVIDIA RTX 4060 Ti; the user confirmed general visual operation. These results cover the tested environment. Other architectures, musl and further hardware acceleration paths remain outside the validated scope.

## Credits and maintenance

Skwd-wall is developed upstream by **liixini**. The independent Void port is maintained by **SirOtter0**. The hybrid maintenance arrangement allows suitable packaging changes to be reviewed upstream for Skwd-release. [Upstream issue #155](https://github.com/liixini/skwd-wall/issues/155#issuecomment-6547549776)
