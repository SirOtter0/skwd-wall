#!/bin/bash
# Run inside a fresh, disposable Void guest with the validation ISO.
set -euo pipefail
[[ $(id -u) == 0 && $(cat /sys/block/vda/serial) == skwd-r29-disposable ]]
[[ $(uname -m) == x86_64 && $(cat /proc/1/comm) == runit && $(ls /sys/class/net) == lo ]]
if findmnt -rn -t 9p,virtiofs; then exit 1; fi
mode=${1:?Use A for clean, B for beta29_1, C for beta29_2}
case "$mode" in
    A) previous= ;;
    B) previous=1.0.0beta29_1 ;;
    C) previous=1.0.0beta29_2 ;;
    *) exit 2 ;;
esac
candidate=1.0.0beta29_3
mountpoint=/mnt/skwd-r29-validation
scratch=/run/skwd-r29-validation
conf=$scratch/xbps.d
mkdir -p "$mountpoint" "$conf"
mount -o ro /dev/sr0 "$mountpoint"
(cd "$mountpoint" && sha256sum --quiet -c SHA256SUMS)
packages=(skwd-wall-v2-local skwd-deck-local skwd-paper-local)
lens=skwd-lens-local

require_absent() {
    local p
    for p; do
        if xbps-query -p pkgver "$p" >/dev/null 2>&1; then
            echo "Unexpected installed package: $p" >&2
            exit 1
        fi
    done
}

require_absent "${packages[@]}" "$lens"
xbps-install -C "$conf" -i -M -y -R "$mountpoint/deps" libdav1d-1.5.5_1
mkdir -p /var/lib/skwd-validation
printf 'user data sentinel\n' > /var/lib/skwd-validation/beta29.txt
sha256sum /var/lib/skwd-validation/beta29.txt > "$scratch/state.sha256"

verify_versions() {
    local version=$1 p
    shift
    for p; do
        test "$(xbps-query -p pkgver "$p")" = "$p-$version"
        xbps-pkgdb "$p"
    done
    xbps-pkgdb -a
    sha256sum -c "$scratch/state.sha256"
}

if [[ $previous ]]; then
    old="$mountpoint/previous-${previous##*_}"
    # Scenario B starts without Lens. Scenario C starts with all four packages.
    if [[ $mode == C ]]; then packages+=("$lens"); fi
    xbps-install -C "$conf" -i -M -y -R "$old" "${packages[@]/%/-$previous}"
    verify_versions "$previous" "${packages[@]}"
    printf 'repository=%s/next\n' "$mountpoint" > "$conf/skwd.conf"
    xbps-install -C "$conf" -M -Sun | tee "$scratch/plan"
    printf '%s\n' "${packages[@]/%/-$candidate}" | sort | diff -u - <(awk '{print $1}' "$scratch/plan" | sort)
    xbps-install -C "$conf" -M -Suy
else
    xbps-install -C "$conf" -i -M -y -R "$mountpoint/next" "skwd-wall-v2-local-$candidate"
fi
verify_versions "$candidate" "${packages[@]}"
if [[ $mode != C ]]; then require_absent "$lens"; fi
echo "PASS $mode: clean or coordinated update and package database"

if [[ $mode == A ]]; then
    xbps-install -C "$conf" -i -M -y -R "$mountpoint/next" "$lens-$candidate"
    packages+=("$lens")
    verify_versions "$candidate" "${packages[@]}"
    (cd / && sha256sum -c "$mountpoint/installed.sha256")
    for command in skwd-wall-v2 skwd-walld skwd-helm skwd-lens skwd-paper-v2 skwd-wall-scan skwd-wall-vk; do
        ldd "/usr/bin/$command" > "$scratch/$command.ldd"
        if grep -F 'not found' "$scratch/$command.ldd"; then exit 1; fi
    done
    test -s /usr/share/licenses/skwd-wall-v2/third-party/tabler-icons/TABLER-LICENSE.txt
    test -s /usr/share/licenses/skwd-wall-v2/third-party/tabler-icons/glyphs.json
    test -s /usr/share/licenses/skwd-wall-v2/third-party/remediation/Roboto-OFL.txt
    test ! -e /usr/share/licenses/skwd-wall-v2/third-party/remediation/Iced-Icons-PROVENANCE.txt
    runtime=$(mktemp -d)
    chown nobody:"$(id -gn nobody)" "$runtime"
    su -s /bin/bash nobody -c "timeout 150 python3 '$mountpoint/runtime.py' '$mountpoint' '$runtime'"
    xbps-remove -C "$conf" -y "${packages[@]}"
    require_absent "${packages[@]}"
    xbps-pkgdb -a
    echo "PASS A: optional Lens, payload hashes, runtime and removal"
else
    xbps-install -C "$conf" -i -M -n -f -R "$old" "${packages[@]/%/-$previous}" | tee "$scratch/rollback"
    awk '$2!="downgrade" && $2!="reinstall" {exit 1}' "$scratch/rollback"
    printf '%s\n' "${packages[@]/%/-$previous}" | sort | diff -u - <(awk '{print $1}' "$scratch/rollback" | sort)
    xbps-install -C "$conf" -i -M -y -f -R "$old" "${packages[@]/%/-$previous}"
    verify_versions "$previous" "${packages[@]}"
    if [[ $mode == B ]]; then require_absent "$lens"; fi
    echo "PASS $mode: rollback to $previous and preserved data"
fi
