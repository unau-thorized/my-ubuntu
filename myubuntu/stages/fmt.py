from myubuntu import system


def run(ctx):
    r = ctx.runner
    lay = system.layout(ctx)
    t = ctx.target
    system.require_exists(ctx, lay["esp"], lay["boot_map"], lay["root_map"])
    r.run(["mkfs.vfat", "-F", "32", "-n", "EFI", lay["esp"]])
    r.run(["mkfs.ext4", "-q", "-F", "-L", "boot", lay["boot_map"]])
    r.run(["mkfs.ext4", "-q", "-F", "-L", "root", lay["root_map"]])
    r.run(["mkdir", "-p", t])
    r.run(["mount", lay["root_map"], t])
    r.run(["mkdir", "-p", ctx.tpath("/boot")])
    r.run(["mount", lay["boot_map"], ctx.tpath("/boot")])
    r.run(["mkdir", "-p", ctx.tpath("/boot/efi")])
    r.run(["mount", "-o", "umask=0077", lay["esp"], ctx.tpath("/boot/efi")])
