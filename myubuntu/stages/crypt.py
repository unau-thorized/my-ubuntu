import os

from myubuntu import system

SLOT_PASSPHRASE = 0
SLOT_RECOVERY = 1
SLOT_KEYFILE = 2


def format_boot(ctx, dev):
    c = ctx.cfg["crypt"]
    ctx.runner.run([
        "cryptsetup", "luksFormat", "--batch-mode", "--type", "luks1",
        "--cipher", c["cipher"], "--key-size", str(c["key_size"]), "--hash", c["boot_hash"],
        "--iter-time", str(c["boot_pbkdf_time_ms"]), "--key-slot", str(SLOT_PASSPHRASE),
        "--key-file=-", dev,
    ], input=ctx.secret("luks"), secret=True)


def format_root(ctx, dev):
    c = ctx.cfg["crypt"]
    ctx.runner.run([
        "cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2",
        "--cipher", c["cipher"], "--key-size", str(c["key_size"]),
        "--pbkdf", c["root_pbkdf"], "--pbkdf-memory", str(c["root_pbkdf_memory_kib"]),
        "--iter-time", str(c["root_pbkdf_time_ms"]), "--sector-size", str(c["sector_size"]),
        "--key-slot", str(SLOT_PASSPHRASE), "--key-file=-", dev,
    ], input=ctx.secret("luks"), secret=True)


def pbkdf_args(ctx, dev):
    c = ctx.cfg["crypt"]
    if dev == system.layout(ctx)["boot"]:
        return ["--iter-time", str(c["boot_pbkdf_time_ms"])]
    return ["--pbkdf", c["root_pbkdf"], "--pbkdf-memory", str(c["root_pbkdf_memory_kib"]),
            "--iter-time", str(c["root_pbkdf_time_ms"])]


def add_key_from_file(ctx, dev, slot, new_key_path, fast_pbkdf=False):
    cmd = ["cryptsetup", "luksAddKey", "--batch-mode", "--key-slot", str(slot)]
    if fast_pbkdf:
        cmd += ["--pbkdf", "pbkdf2", "--pbkdf-force-iterations", "1000"]
    else:
        cmd += pbkdf_args(ctx, dev)
    cmd += ["--key-file=-", dev, new_key_path]
    ctx.runner.run(cmd, input=ctx.secret("luks"), secret=True)


def add_recovery(ctx, devs):
    path = os.path.join(ctx.runtime_dir(), "recovery.key")
    ctx.runner.write(path, ctx.secret("recovery"), mode=0o600, secret=True)
    try:
        for dev in devs:
            add_key_from_file(ctx, dev, SLOT_RECOVERY, path)
    finally:
        if os.path.exists(path):
            os.remove(path)


def open_volume(ctx, dev, name):
    cmd = ["cryptsetup", "open", "--type", "luks"]
    if ctx.cfg["crypt"]["discard"]:
        cmd.append("--allow-discards")
    cmd += ["--key-file=-", dev, name]
    ctx.runner.run(cmd, input=ctx.secret("luks"), secret=True)


def run(ctx):
    lay = system.layout(ctx)
    c = ctx.cfg["crypt"]
    system.require_exists(ctx, lay["boot"], lay["root"])
    format_boot(ctx, lay["boot"])
    format_root(ctx, lay["root"])
    if c["recovery_keyslot"]:
        add_recovery(ctx, [lay["boot"], lay["root"]])
    open_volume(ctx, lay["boot"], c["boot_name"])
    open_volume(ctx, lay["root"], c["root_name"])
    system.require_exists(ctx, lay["boot_map"], lay["root_map"])
