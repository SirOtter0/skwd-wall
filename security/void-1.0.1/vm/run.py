#!/usr/bin/env python3
"""Validate a candidate in disposable Void guests. The base disk is only read."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import time

HERE = Path(__file__).resolve().parent
SERIAL = "skwd-101-disposable"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True, help="clean Void qcow2")
    parser.add_argument("--console", type=Path, required=True, help="guest serial login helper")
    parser.add_argument("--package", type=Path, required=True, help="output of packaging/void/package.py")
    parser.add_argument("--previous-2", type=Path, required=True, help="beta29_2 repository")
    parser.add_argument("--previous-3", type=Path, required=True, help="beta29_3 repository")
    parser.add_argument("--deps", type=Path, required=True, help="repository with Void's dependency packages")
    parser.add_argument("--fixtures", type=Path, required=True, help="media fixtures")
    parser.add_argument("--software-icd", type=Path, required=True, help="lavapipe and its libraries")
    parser.add_argument("--data-helper", type=Path, required=True, help="scripts/skwd-data.py of the distribution")
    parser.add_argument("--output", type=Path, required=True, help="new directory")
    arguments = parser.parse_args()
    output = arguments.output.absolute()
    os.umask(0o022)
    output.mkdir()
    media = output / "media"
    media.mkdir()
    for name in ("guest.sh", "runtime.py", "user-data.py"):
        shutil.copyfile(HERE / name, media / name)
    shutil.copyfile(arguments.data_helper, media / "skwd-data.py")
    for name, source in (("next", arguments.package / "repository"), ("previous-2", arguments.previous_2),
                         ("previous-3", arguments.previous_3), ("deps", arguments.deps),
                         ("fixtures", arguments.fixtures), ("software-icd", arguments.software_icd)):
        shutil.copytree(source, media / name)
    lines = []
    for stage in sorted((arguments.package / "stage").iterdir()):
        for path in sorted(stage.rglob("*")):
            if path.is_file() and not path.is_symlink():
                lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(stage)}\n")
    (media / "installed.sha256").write_text("".join(lines))
    sums = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(media)}\n"
            for p in sorted(media.rglob("*")) if p.is_file()]
    (media / "SHA256SUMS").write_text("".join(sums))
    iso = output / "validation.iso"
    subprocess.run(["mkisofs", "-quiet", "-J", "-joliet-long", "-r", "-o", str(iso), str(media)], check=True)
    shutil.rmtree(media)

    acceleration = ["-accel", "kvm"] if os.access("/dev/kvm", os.W_OK) else []
    running = {}
    for mode in "ABC":
        disk, serial = output / f"{mode}.qcow2", output / f"{mode}.sock"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2",
                        "-b", str(arguments.base.resolve()), str(disk)], check=True)
        with (output / f"{mode}-qemu.log").open("w") as log:
            machine = subprocess.Popen(
                ["qemu-system-x86_64", "-machine", "q35,vmport=off", *acceleration,
                 "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "2048",
                 "-nodefaults", "-no-user-config", "-display", "none", "-nic", "none", "-monitor", "none",
                 "-drive", f"file={disk},format=qcow2,if=none,id=osdisk",
                 "-device", f"virtio-blk-pci,drive=osdisk,serial={SERIAL}",
                 "-drive", f"file={iso},format=raw,media=cdrom,readonly=on",
                 "-serial", f"unix:{serial},server=on,wait=off",
                 "-sandbox", "on,obsolete=deny,elevateprivileges=deny,spawn=deny,resourcecontrol=deny"],
                stdout=log, stderr=log)
        while not serial.is_socket():
            if machine.poll() is not None:
                raise RuntimeError("QEMU exited at startup")
            time.sleep(0.1)
        command = (f'test "$(cat /sys/block/vda/serial)" = {SERIAL} && mkdir -p /mnt/bootstrap && '
                   "mount -o ro /dev/sr0 /mnt/bootstrap && cp /mnt/bootstrap/guest.sh /run/guest.sh && "
                   f"umount /mnt/bootstrap && bash /run/guest.sh {mode}")
        with (output / f"{mode}.log").open("w") as log:
            guest = subprocess.Popen(["python3", "-u", str(arguments.console), "run", command, "400"],
                                     env=dict(os.environ, SKWD_VM_SERIAL=str(serial)),
                                     stdout=log, stderr=subprocess.STDOUT)
        running[mode] = machine, guest
    failed = False
    for mode, (machine, guest) in running.items():
        code = guest.wait()
        machine.terminate()
        machine.wait(timeout=20)
        print(f"{mode}: exit {code}")
        failed |= code != 0
    raise SystemExit(failed)


if __name__ == "__main__":
    main()
