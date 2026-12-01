import json
import os
import time

from myubuntu import system
from myubuntu.config import parse_size

GUID_ESP = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"
GUID_LINUX = "0FC63DAF-8483-4772-8E79-3D69D8477DE4"
GUID_LUKS = "CA7D7CCB-63ED-4C53-861C-1742536059CC"


def sfdisk_script(cfg):
    p = cfg["partitions"]
    mib = 1024**2
    esp = parse_size(p["esp_size"]) // mib
    boot = parse_size(p["boot_size"]) // mib
    root = "" if p["root_size"] == "rest" else f"size={parse_size(p['root_size']) // mib}MiB, "
    return (
        "label: gpt\n"
        f"size={esp}MiB, type={GUID_ESP}, name=\"EFI\"\n"
        f"size={boot}MiB, type={GUID_LINUX}, name=\"boot\"\n"
        f"{root}type={GUID_LUKS}, name=\"root\"\n"
    )


def existing_children(ctx, disk):
    r = ctx.runner.run(["lsblk", "-J", "-p", "-o", "PATH,TYPE", disk], readonly=True)
    root = json.loads(r.stdout)["blockdevices"][0]
    return [n["path"] for n in system.walk(root) if n is not root and n["type"] == "part"]


def run(ctx):
    r = ctx.runner
    disk = ctx.cfg["target"]["disk"]
    system.require_exists(ctx, disk)
    if not ctx.dry_run:
        for part in existing_children(ctx, disk):
            r.run(["wipefs", "-a", part])
    r.run(["wipefs", "-a", disk])
    if ctx.cfg["partitions"]["wipe_discard"]:
        r.run(["blkdiscard", "-f", disk])
    r.run(["sfdisk", "--wipe", "always", "--wipe-partitions", "always", disk], input=sfdisk_script(ctx.cfg))
    r.run(["blockdev", "--rereadpt", disk], check=False)
    r.run(["partx", "-u", disk], check=False)
    r.run(["udevadm", "settle"], check=False)
    lay = system.layout(ctx)
    wait_for(ctx, lay["esp"], lay["boot"], lay["root"])


def wait_for(ctx, *paths, timeout=15):
    deadline = time.monotonic() + timeout
    while not ctx.dry_run and not all(os.path.exists(p) for p in paths):
        if time.monotonic() > deadline:
            break
        time.sleep(0.5)
    system.require_exists(ctx, *paths)
