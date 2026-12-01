import os

from myubuntu import system
from myubuntu.stages import crypt


def ensure_open(ctx):
    lay = system.layout(ctx)
    c = ctx.cfg["crypt"]
    for part, name in ((lay["boot"], c["boot_name"]), (lay["root"], c["root_name"])):
        if ctx.dry_run or not os.path.exists(f"/dev/mapper/{name}"):
            crypt.open_volume(ctx, part, name)


def mount_target(ctx):
    r = ctx.runner
    lay = system.layout(ctx)
    r.run(["mkdir", "-p", ctx.target])
    r.run(["mount", lay["root_map"], ctx.target])
    r.run(["mkdir", "-p", ctx.tpath("/boot")])
    r.run(["mount", lay["boot_map"], ctx.tpath("/boot")])
    r.run(["mkdir", "-p", ctx.tpath("/boot/efi")])
    r.run(["mount", "-o", "umask=0077", lay["esp"], ctx.tpath("/boot/efi")])


def ensure_mounted(ctx):
    if ctx.dry_run or system.is_mounted(ctx.target):
        return
    ctx.runner.log(f"{ctx.target} non montato: riapro i volumi e lo rimonto")
    ensure_open(ctx)
    mount_target(ctx)


def run(ctx):
    r = ctx.runner
    lay = system.layout(ctx)
    system.require_exists(ctx, lay["esp"], lay["boot_map"], lay["root_map"])
    r.run(["mkfs.vfat", "-F", "32", "-n", "EFI", lay["esp"]])
    r.run(["mkfs.ext4", "-q", "-F", "-L", "boot", lay["boot_map"]])
    r.run(["mkfs.ext4", "-q", "-F", "-L", "root", lay["root_map"]])
    mount_target(ctx)
