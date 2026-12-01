import json
import os

from myubuntu.context import InstallError


def part_path(disk, n):
    return f"{disk}p{n}" if disk[-1].isdigit() else f"{disk}{n}"


def layout(ctx):
    disk = ctx.cfg["target"]["disk"]
    c = ctx.cfg["crypt"]
    return {
        "esp": part_path(disk, 1),
        "boot": part_path(disk, 2),
        "root": part_path(disk, 3),
        "boot_map": f"/dev/mapper/{c['boot_name']}",
        "root_map": f"/dev/mapper/{c['root_name']}",
    }


def lsblk(ctx, dev):
    r = ctx.runner.run(
        ["lsblk", "-J", "-b", "-o", "NAME,PATH,TYPE,TRAN,SIZE,MOUNTPOINTS,RO,RM,MODEL", dev],
        readonly=True,
    )
    return json.loads(r.stdout)["blockdevices"][0]


def walk(node):
    yield node
    for child in node.get("children", []) or []:
        yield from walk(child)


def uuid(ctx, dev):
    if ctx.dry_run:
        return f"<UUID:{os.path.basename(dev)}>"
    r = ctx.runner.run(["blkid", "-s", "UUID", "-o", "value", dev], readonly=True)
    value = r.stdout.strip()
    if not value:
        raise InstallError(f"UUID non trovato per {dev}")
    return value


def require_exists(ctx, *paths):
    if ctx.dry_run:
        return
    for p in paths:
        if not os.path.exists(p):
            raise InstallError(f"{p} non esiste")


def chroot(ctx, *cmd, **kw):
    return ctx.runner.run(
        ["chroot", ctx.target, "env", "DEBIAN_FRONTEND=noninteractive", "LC_ALL=C.UTF-8", *cmd], **kw
    )


def is_mounted(path):
    path = os.path.realpath(path)
    with open("/proc/self/mounts") as f:
        return any(line.split()[1] == path for line in f)
