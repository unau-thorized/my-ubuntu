import glob
import os
import shutil
import time

from myubuntu import system
from myubuntu.context import InstallError


def backup_headers(ctx):
    c = ctx.cfg["crypt"]
    dest = c["header_backup_dir"]
    if not dest:
        ctx.runner.log("AVVISO: crypt.header_backup_dir vuoto, nessun backup degli header LUKS")
        return
    lay = system.layout(ctx)
    host = ctx.cfg["target"]["hostname"]
    ctx.runner.run(["mkdir", "-p", dest])
    for part, label in ((lay["boot"], "boot"), (lay["root"], "root")):
        path = os.path.join(dest, f"{host}-{label}-luks-header.img")
        if os.path.exists(path):
            ctx.runner.run(["mv", path, path + ".old"])
        ctx.runner.run(["cryptsetup", "luksHeaderBackup", part, "--header-backup-file", path])
        ctx.runner.run(["chmod", "0400", path])
    ctx.runner.log(
        "AVVISO: chi possiede un backup dell'header e una passphrase valida al momento del backup "
        "può decifrare il disco anche dopo un cambio passphrase. Conservalo come la chiave di recovery."
    )


def copy_log(ctx):
    src = ctx.runner.log_path
    dst = ctx.tpath("/var/log/myubuntu-install.log")
    if ctx.dry_run or not src or not os.path.isdir(os.path.dirname(dst)):
        return
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o600)


def close_volume(ctx, name, attempts=5):
    r = ctx.runner
    r.run(["udevadm", "settle"], check=False)
    for i in range(attempts):
        if r.run(["cryptsetup", "close", name], check=False).returncode == 0 or ctx.dry_run:
            return
        time.sleep(1)
    dev = f"/dev/mapper/{name}"
    r.log(f"AVVISO: {dev} ancora in uso, diagnostica:")
    r.run(["dmsetup", "info", name], check=False, readonly=True)
    r.run(["findmnt", "-S", dev], check=False, readonly=True)
    r.run(["fuser", "-vm", dev], check=False, readonly=True)
    r.run(["grep", "-l", name, *glob.glob("/proc/[0-9]*/mountinfo")], check=False, readonly=True)
    r.run(["cryptsetup", "close", "--deferred", name])
    r.log(f"AVVISO: {name} verrà chiuso appena libero (deferred). Il disco è comunque coerente dopo sync.")


def run(ctx):
    r = ctx.runner
    c = ctx.cfg["crypt"]
    backup_headers(ctx)
    r.log("smontaggio e chiusura volumi")
    copy_log(ctx)
    if ctx.dry_run or system.is_mounted(ctx.target):
        r.run(["umount", "-R", ctx.target])
    if not ctx.dry_run and system.is_mounted(ctx.target):
        raise InstallError(f"{ctx.target} risulta ancora montato dopo umount -R")
    for name in (c["root_name"], c["boot_name"]):
        if ctx.dry_run or os.path.exists(f"/dev/mapper/{name}"):
            close_volume(ctx, name)
    r.run(["sync"])
    if os.path.isdir("/run/myubuntu") and not ctx.dry_run:
        shutil.rmtree("/run/myubuntu", ignore_errors=True)
