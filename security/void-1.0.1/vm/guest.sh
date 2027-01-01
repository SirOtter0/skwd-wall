#!/bin/bash
# Run inside a fresh, disposable Void guest with the validation ISO.
set -euo pipefail
[[ $(id -u) == 0 && $(cat /sys/block/vda/serial) == skwd-101-disposable ]]
[[ $(uname -m) == x86_64 && $(cat /proc/1/comm) == runit && $(ls /sys/class/net) == lo ]]
if findmnt -rn -t 9p,virtiofs; then exit 1; fi
mode=${1:?Use A for a clean installation, B for beta29_2, C for beta29_3}
case "$mode" in
    A) previous= ;;
    B) previous=1.0.0beta29_2 ;;
    C) previous=1.0.0beta29_3 ;;
    *) exit 2 ;;
esac
candidate=1.0.1_1
media=/mnt/skwd-101-validation
scratch=/run/skwd-101-validation
conf=$scratch/xbps.d
mkdir -p "$media" "$conf"
mount -o ro /dev/sr0 "$media"
(cd "$media" && sha256sum --quiet -c SHA256SUMS)
packages=(skwd-wall-v2-local skwd-deck-local skwd-paper-local)
lens=skwd-lens-local
# The guest is offline. Mask Void's mirrors for this lab and offer only its two dependency packages.
for file in /usr/share/xbps.d/*repository*.conf; do printf '# masked\n' > "$conf/${file##*/}"; done
printf 'repository=%s/deps\n' "$media" > "$conf/00-deps.conf"

require_absent() {
    local p
    for p; do
        if xbps-query -p pkgver "$p" >/dev/null 2>&1; then
            echo "Unexpected installed package: $p" >&2
            exit 1
        fi
    done
}

verify_versions() {
    local version=$1 p
    shift
    for p; do
        test "$(xbps-query -p pkgver "$p")" = "$p-$version"
        xbps-pkgdb "$p"
    done
    xbps-pkgdb -a
}

user=skwdlab
home=/var/lib/skwd-lab
as_user() { su -s /bin/bash "$user" -c "timeout 170 $*"; }

require_absent "${packages[@]}" "$lens"
useradd -M -d "$home" -s /bin/bash "$user"
install -d -o "$user" -g "$user" -m700 "$home"

if [[ $previous ]]; then
    old="$media/previous-${previous##*_}"
    # B starts without Lens. C starts with all four packages.
    if [[ $mode == C ]]; then packages+=("$lens"); fi
    xbps-install -C "$conf" -y -R "$old" "${packages[@]/%/-$previous}"
    verify_versions "$previous" "${packages[@]}"
    # C keeps its data in unusual directories.
    layout=default
    if [[ $mode == C ]]; then layout=custom; fi
    user_data() { as_user python3 "$media/user-data.py" "$1" "$home" "$media" "$layout"; }
    user_data seed
    user_data backup
    printf 'repository=%s/next\n' "$media" > "$conf/30-skwd-void.conf"
    xbps-install -C "$conf" -Sun | tee "$scratch/plan"
    printf '%s\n' "${packages[@]/%/-$candidate}" | sort |
        diff -u - <(awk '$1 ~ /^skwd-/ {print $1}' "$scratch/plan" | sort)
    xbps-install -C "$conf" -Suy
else
    xbps-install -C "$conf" -y -R "$media/next" skwd-wall-v2-local
fi
verify_versions "$candidate" "${packages[@]}"
if [[ $mode != C ]]; then require_absent "$lens"; fi
xbps-query -p pkgver DirectXShaderCompiler
echo "PASS $mode: clean installation or coordinated update and package database"

if [[ $mode == A ]]; then
    xbps-install -C "$conf" -y -R "$media/next" "$lens"
    packages+=("$lens")
    verify_versions "$candidate" "${packages[@]}"
    (cd / && sha256sum --quiet -c "$media/installed.sha256")
    for command in skwd-wall-v2 skwd-walld skwd-wall-scan skwd-wall-effects skwd-wall-draw skwd-helm \
        skwd-lens skwd-paper-v2 skwd-wall-still skwd-wall-vk; do
        ldd "/usr/bin/$command" > "$scratch/$command.ldd"
        if grep -F 'not found' "$scratch/$command.ldd"; then exit 1; fi
    done
    ldd /usr/lib/skwd-paper/libdxcompiler.so | { ! grep -F 'not found'; }
    for notice in skwd-wall-v2/third-party/tabler-icons/TABLER-LICENSE.txt \
        skwd-wall-v2/third-party/void-redistribution/Roboto-OFL.txt \
        skwd-deck/third-party/void-redistribution/OUTDOOR-IMAGE-CREDITS.md \
        skwd-paper/third-party/void-redistribution/GL-Transitions-MIT.txt; do
        test -s "/usr/share/licenses/$notice"
    done
    runtime=$home/runtime
    install -d -o "$user" -g "$user" -m700 "$runtime"
    as_user python3 "$media/runtime.py" "$media" "$runtime"
    xbps-remove -C "$conf" -y "${packages[@]}"
    require_absent "${packages[@]}"
    xbps-pkgdb -a
    echo "PASS A: optional Lens, payload hashes, notices, runtime and removal"
else
    user_data upgraded
    rm "$conf/30-skwd-void.conf"
    xbps-install -C "$conf" -n -f -R "$old" "${packages[@]/%/-$previous}" | tee "$scratch/rollback"
    printf '%s\n' "${packages[@]/%/-$previous}" | sort |
        diff -u - <(awk '$1 ~ /^skwd-/ && ($2 == "downgrade" || $2 == "reinstall") {print $1}' "$scratch/rollback" | sort)
    xbps-install -C "$conf" -y -f -R "$old" "${packages[@]/%/-$previous}"
    verify_versions "$previous" "${packages[@]}"
    if [[ $mode == B ]]; then require_absent "$lens"; fi
    # First keep the data as 1.0.1 left it, then restore the backup taken before the upgrade.
    user_data rolled-back
    user_data restore
    user_data restored
    echo "PASS $mode: rollback to $previous with and without the data backup"
fi
