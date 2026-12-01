import glob
import os
import re

from myubuntu import system
from myubuntu.config import parse_size
from myubuntu.context import InstallError
from myubuntu.stages import crypt, fmt

CDROM_MP = "/cdrom"
ISO_SOURCES = "/etc/apt/sources.list.d/cdrom.sources"
APT_PARTS = "/etc/apt/myubuntu-sources.d"
APT_OPTS = [
    "-o", "Dir::Etc::SourceList=/dev/null",
    "-o", f"Dir::Etc::SourceParts={APT_PARTS}",
    "-o", "APT::Get::List-Cleanup=0",
    "-o", "Dpkg::Options::=--force-confdef",
    "-o", "Dpkg::Options::=--force-confold",
]


def mount_api(ctx):
    r = ctx.runner
    t = ctx.target
    if not ctx.dry_run and system.is_mounted(ctx.tpath("/proc")):
        return
    r.run(["mount", "--rbind", "/dev", ctx.tpath("/dev")])
    r.run(["mount", "--make-rslave", ctx.tpath("/dev")])
    r.run(["mount", "-t", "proc", "proc", ctx.tpath("/proc")])
    r.run(["mount", "--rbind", "/sys", ctx.tpath("/sys")])
    r.run(["mount", "--make-rslave", ctx.tpath("/sys")])
    r.run(["mount", "--rbind", "/run", ctx.tpath("/run")])
    r.run(["mount", "--make-rslave", ctx.tpath("/run")])
    r.log(f"filesystem API montati in {t}")


def set_conf_var(ctx, path, key, value):
    full = ctx.tpath(path)
    line = f"{key}={value}"
    if ctx.dry_run or not os.path.exists(full):
        ctx.runner.write(full, line + "\n")
        return
    with open(full) as f:
        text = f.read()
    pattern = re.compile(rf"^#?\s*{re.escape(key)}=.*$", re.MULTILINE)
    text = pattern.sub(line, text, count=1) if pattern.search(text) else text.rstrip("\n") + "\n" + line + "\n"
    ctx.runner.write(full, text, mode=os.stat(full).st_mode & 0o7777)


def os_release(ctx):
    path = ctx.tpath("/etc/os-release")
    data = {}
    if os.path.exists(path):
        with open(path) as f:
            for l in f:
                if "=" in l:
                    k, v = l.rstrip("\n").split("=", 1)
                    data[k] = v.strip('"')
    return data


def kernels(ctx):
    return sorted(os.path.basename(p)[len("vmlinuz-"):] for p in glob.glob(ctx.tpath("/boot/vmlinuz-*")))


def installed(ctx, pkg):
    if ctx.dry_run:
        return False
    r = system.chroot(ctx, "dpkg-query", "-W", "-f=${Status}", pkg, check=False, readonly=True)
    return r.stdout.strip() == "install ok installed"


def cdrom_keyring(ctx, dists):
    if ctx.dry_run:
        return "<keyring>"
    release, sig = os.path.join(dists, "Release"), os.path.join(dists, "Release.gpg")
    if not (os.path.exists(release) and os.path.exists(sig)):
        raise InstallError(f"Release o Release.gpg mancanti in {dists}")
    candidates = sorted(glob.glob(ctx.tpath("/usr/share/keyrings/*.gpg"))) + \
        sorted(glob.glob(ctx.tpath("/etc/apt/trusted.gpg.d/*.gpg")))
    for kr in candidates:
        if "removed" in os.path.basename(kr):
            continue
        r = ctx.runner.run(["gpgv", "--keyring", kr, sig, release], check=False, readonly=True)
        if r.returncode == 0:
            inside = "/" + os.path.relpath(kr, ctx.target)
            ctx.runner.log(f"repository della ISO firmato da una chiave in {inside}")
            return inside
    raise InstallError("nessun keyring del sistema installato verifica la firma del repository della ISO")


def setup_cdrom_repo(ctx):
    r = ctx.runner
    cdrom = os.path.dirname(ctx.cfg["source"]["casper_dir"].rstrip("/"))
    codename = os_release(ctx).get("VERSION_CODENAME", "<codename>")
    if not ctx.dry_run and not os.path.isdir(os.path.join(cdrom, "dists", codename)):
        raise InstallError(f"repository offline non trovato: {cdrom}/dists/{codename}")
    r.run(["mkdir", "-p", ctx.tpath(APT_PARTS)])
    if not ctx.dry_run and os.path.exists(ctx.tpath(ISO_SOURCES)):
        r.log(f"uso {ISO_SOURCES} fornito dalla ISO")
        with open(ctx.tpath(ISO_SOURCES)) as f:
            r.write(ctx.tpath(f"{APT_PARTS}/cdrom.sources"), f.read())
    else:
        keyring = cdrom_keyring(ctx, os.path.join(cdrom, "dists", codename))
        r.write(ctx.tpath(f"{APT_PARTS}/cdrom.list"),
                f"deb [check-date=no signed-by={keyring}] file:{CDROM_MP} {codename} main restricted\n")
    r.run(["mkdir", "-p", ctx.tpath(CDROM_MP)])
    r.run(["mount", "--bind", "-o", "ro", cdrom, ctx.tpath(CDROM_MP)])
    r.write(ctx.tpath("/usr/sbin/policy-rc.d"), "#!/bin/sh\nexit 101\n", mode=0o755)
    system.chroot(ctx, "apt-get", *APT_OPTS, "update")


def teardown_cdrom_repo(ctx):
    r = ctx.runner
    system.chroot(ctx, "apt-get", "clean", check=False)
    r.run(["rm", "-rf", ctx.tpath(APT_PARTS)])
    if ctx.dry_run or os.path.exists(ctx.tpath("/usr/sbin/policy-rc.d")):
        r.run(["rm", "-f", ctx.tpath("/usr/sbin/policy-rc.d")])
    for lst in glob.glob(ctx.tpath("/var/lib/apt/lists/_cdrom_*")):
        r.run(["rm", "-f", lst])
    if ctx.dry_run or system.is_mounted(ctx.tpath(CDROM_MP)):
        r.run(["umount", ctx.tpath(CDROM_MP)])
    if ctx.dry_run or os.path.isdir(ctx.tpath(CDROM_MP)):
        r.run(["rmdir", ctx.tpath(CDROM_MP)], check=False)


INITRD_PACKAGES = {
    "dracut": ["dracut", "systemd-cryptsetup"],
    "initramfs-tools": ["initramfs-tools", "cryptsetup-initramfs"],
}


def initrd_generator(ctx):
    if "initrd" not in ctx.state:
        choice = ctx.cfg["packages"]["initrd"]
        if choice == "auto":
            if not ctx.dry_run and not installed(ctx, "dracut") and installed(ctx, "initramfs-tools"):
                choice = "initramfs-tools"
            else:
                choice = "dracut"
        ctx.state["initrd"] = choice
        ctx.runner.log(f"generatore initramfs: {choice}")
    return ctx.state["initrd"]


def install_packages(ctx):
    pk = ctx.cfg["packages"]
    wanted = list(pk["required"]) + INITRD_PACKAGES[initrd_generator(ctx)] + list(pk["extra"])
    if not kernels(ctx):
        wanted.append(pk["kernel"])
    missing = [p for p in wanted if not installed(ctx, p)]
    purge = []
    if not ctx.cfg["boot"]["kdump"] and (ctx.dry_run or installed(ctx, "kdump-tools")):
        purge.append("kdump-tools")
    if not missing and not purge:
        ctx.runner.log("tutti i pacchetti richiesti sono già presenti")
        return
    try:
        setup_cdrom_repo(ctx)
        if missing:
            system.chroot(ctx, "apt-get", *APT_OPTS, "install", "-y", "--no-install-recommends", *missing)
        if purge:
            system.chroot(ctx, "apt-get", *APT_OPTS, "purge", "-y", *purge)
    finally:
        teardown_cdrom_repo(ctx)
    if not ctx.dry_run and not kernels(ctx):
        raise InstallError("nessun kernel presente in /boot dopo l'installazione dei pacchetti")


def write_keyfile(ctx):
    c = ctx.cfg["crypt"]
    lay = system.layout(ctx)
    kf = ctx.tpath(c["keyfile_path"])
    devs = (lay["boot"], lay["root"])
    if not ctx.dry_run and os.path.exists(kf):
        ok = all(ctx.runner.run(["cryptsetup", "open", "--test-passphrase", "--key-file", kf, d],
                                check=False, readonly=True).returncode == 0 for d in devs)
        if not ok:
            raise InstallError(f"{kf} esiste ma non apre i volumi")
        ctx.runner.log("keyfile già presente e valido")
        return
    ctx.runner.run(["mkdir", "-p", os.path.dirname(kf)])
    ctx.runner.run(["chmod", "0700", os.path.dirname(kf)])
    ctx.runner.write(kf, os.urandom(4096), mode=0o400, secret=True)
    for dev in devs:
        crypt.add_key_from_file(ctx, dev, crypt.SLOT_KEYFILE, kf, fast_pbkdf=True)


def write_tables(ctx):
    c = ctx.cfg["crypt"]
    lay = system.layout(ctx)
    opts = "luks,discard" if c["discard"] else "luks"
    kf = c["keyfile_path"]
    ctx.runner.write(ctx.tpath("/etc/crypttab"), (
        f"{c['boot_name']} UUID={system.uuid(ctx, lay['boot'])} {kf} {opts}\n"
        f"{c['root_name']} UUID={system.uuid(ctx, lay['root'])} {kf} {opts}\n"
    ))
    fstab = (
        f"{lay['root_map']} / ext4 errors=remount-ro 0 1\n"
        f"{lay['boot_map']} /boot ext4 defaults 0 2\n"
        f"UUID={system.uuid(ctx, lay['esp'])} /boot/efi vfat umask=0077 0 1\n"
    )
    if parse_size(ctx.cfg["filesystem"]["swap_size"]) > 0:
        fstab += "/swapfile none swap sw 0 0\n"
    ctx.runner.write(ctx.tpath("/etc/fstab"), fstab)


def make_swapfile(ctx):
    size = parse_size(ctx.cfg["filesystem"]["swap_size"])
    if size <= 0:
        return
    sf = ctx.tpath("/swapfile")
    ctx.runner.run(["fallocate", "-l", str(size), sf])
    ctx.runner.run(["chmod", "0600", sf])
    ctx.runner.run(["mkswap", sf])


def configure_initramfs(ctx):
    kf = ctx.cfg["crypt"]["keyfile_path"]
    if initrd_generator(ctx) == "dracut":
        ctx.runner.run(["mkdir", "-p", ctx.tpath("/etc/dracut.conf.d")])
        ctx.runner.write(ctx.tpath("/etc/dracut.conf.d/90-myubuntu.conf"), (
            'hostonly="no"\n'
            'hostonly_cmdline="no"\n'
            'add_dracutmodules+=" crypt "\n'
            f'install_items+=" {kf} "\n'
        ))
    else:
        set_conf_var(ctx, "/etc/cryptsetup-initramfs/conf-hook", "KEYFILE_PATTERN", kf)
        ctx.runner.write(ctx.tpath("/etc/initramfs-tools/conf.d/myubuntu.conf"), "UMASK=0077\n")


def luks_cmdline(ctx):
    c = ctx.cfg["crypt"]
    u = system.uuid(ctx, system.layout(ctx)["root"])
    args = [f"rd.luks.name={u}={c['root_name']}", f"rd.luks.key={u}={c['keyfile_path']}", "rd.luks.crypttab=no"]
    if c["discard"]:
        args.append(f"rd.luks.options={u}=discard")
    return " ".join(args)


def configure_grub(ctx):
    b = ctx.cfg["boot"]
    lines = ["GRUB_ENABLE_CRYPTODISK=y", f"GRUB_TIMEOUT={b['grub_timeout']}"]
    if initrd_generator(ctx) == "dracut":
        lines.append(f'GRUB_CMDLINE_LINUX="$GRUB_CMDLINE_LINUX {luks_cmdline(ctx)}"')
    if b["kernel_cmdline_extra"]:
        lines.append(f'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT {b["kernel_cmdline_extra"]}"')
    if b["grub_font"]:
        lines.append(f"GRUB_FONT={b['grub_font']}")
    ctx.runner.run(["mkdir", "-p", ctx.tpath("/etc/default/grub.d")])
    ctx.runner.write(ctx.tpath("/etc/default/grub.d/local.cfg"), "\n".join(lines) + "\n")


def configure_system(ctx):
    r = ctx.runner
    t, u = ctx.cfg["target"], ctx.cfg["user"]
    host = t["hostname"]
    r.write(ctx.tpath("/etc/hostname"), host + "\n")
    r.write(ctx.tpath("/etc/hosts"), (
        "127.0.0.1 localhost\n"
        f"127.0.1.1 {host}\n"
        "::1 localhost ip6-localhost ip6-loopback\n"
        "ff02::1 ip6-allnodes\n"
        "ff02::2 ip6-allrouters\n"
    ))
    if ctx.dry_run or os.path.exists(ctx.tpath(ISO_SOURCES)):
        r.run(["rm", "-f", ctx.tpath(ISO_SOURCES)])
    r.write(ctx.tpath("/etc/machine-id"), "", mode=0o444)
    dbus_id = ctx.tpath("/var/lib/dbus/machine-id")
    if ctx.dry_run or (os.path.isfile(dbus_id) and not os.path.islink(dbus_id)):
        r.run(["rm", "-f", dbus_id])
    for key in glob.glob(ctx.tpath("/etc/ssh/ssh_host_*")):
        r.run(["rm", "-f", key])
    zone = u["timezone"]
    if not ctx.dry_run and not os.path.exists(ctx.tpath(f"/usr/share/zoneinfo/{zone}")):
        raise InstallError(f"timezone {zone} non trovata")
    r.run(["ln", "-sf", f"/usr/share/zoneinfo/{zone}", ctx.tpath("/etc/localtime")])
    r.write(ctx.tpath("/etc/timezone"), zone + "\n")
    system.chroot(ctx, "locale-gen", u["locale"])
    system.chroot(ctx, "update-locale", f"LANG={u['locale']}")
    r.write(ctx.tpath("/etc/default/keyboard"), (
        'XKBMODEL="pc105"\n'
        f'XKBLAYOUT="{u["keyboard"]}"\n'
        'XKBVARIANT=""\n'
        'XKBOPTIONS=""\n'
        'BACKSPACE="guess"\n'
    ))
    if ctx.cfg["crypt"]["discard"]:
        system.chroot(ctx, "systemctl", "enable", "fstrim.timer")


def create_user(ctx):
    u = ctx.cfg["user"]
    r = system.chroot(ctx, "getent", "group", check=False, readonly=True)
    existing = {l.split(":")[0] for l in r.stdout.splitlines()}
    groups = [g for g in u["groups"] if ctx.dry_run or g in existing]
    exists = not ctx.dry_run and system.chroot(ctx, "getent", "passwd", u["name"],
                                                check=False, readonly=True).returncode == 0
    if exists:
        ctx.runner.log(f"utente {u['name']} già presente, aggiorno solo la password")
    else:
        cmd = ["useradd", "-m", "-s", "/bin/bash", "-c", u["full_name"] or u["name"]]
        if groups:
            cmd += ["-G", ",".join(groups)]
        system.chroot(ctx, *cmd, u["name"])
    system.chroot(ctx, "chpasswd", input=f"{u['name']}:{ctx.secret('user')}", secret=True)


def build_boot(ctx):
    b = ctx.cfg["boot"]
    gen = initrd_generator(ctx)
    for ver in kernels(ctx) or ["<kver>"]:
        image = f"/boot/initrd.img-{ver}"
        if gen == "dracut":
            system.chroot(ctx, "dracut", "--force", image, ver)
        else:
            has_initrd = os.path.exists(ctx.tpath(image))
            system.chroot(ctx, "update-initramfs", "-u" if has_initrd else "-c", "-k", ver)
        if not ctx.dry_run and os.stat(ctx.tpath(image)).st_mode & 0o077:
            ctx.runner.log(f"AVVISO: {image} creato leggibile da altri utenti, correggo i permessi")
            ctx.runner.run(["chmod", "0600", ctx.tpath(image)])
    cmd = [
        "grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi",
        f"--bootloader-id={b['efi_bootloader_id']}", "--uefi-secure-boot", "--recheck",
    ]
    if b["efi_extra_removable"]:
        cmd.append("--force-extra-removable")
    system.chroot(ctx, *cmd)
    system.chroot(ctx, "update-grub")


def verify(ctx):
    if ctx.dry_run:
        return
    kf = ctx.cfg["crypt"]["keyfile_path"]
    gen = initrd_generator(ctx)
    for ver in kernels(ctx):
        initrd = ctx.tpath(f"/boot/initrd.img-{ver}")
        if os.stat(initrd).st_mode & 0o077:
            raise InstallError(f"{initrd} è leggibile da altri utenti")
        if gen == "dracut":
            listing = system.chroot(ctx, "lsinitrd", f"/boot/initrd.img-{ver}", readonly=True).stdout
            if "rd.luks.uuid" in listing:
                raise InstallError(f"l'initramfs {ver} contiene rd.luks.uuid generati da dracut (hostonly)")
            needed = [kf.lstrip("/"), "systemd-cryptsetup"]
        else:
            listing = system.chroot(ctx, "lsinitramfs", f"/boot/initrd.img-{ver}", readonly=True).stdout
            needed = ["cryptroot/keyfiles/"]
        for item in needed:
            if item not in listing:
                raise InstallError(f"{item} assente nell'initramfs {ver}")
    if gen == "dracut":
        with open(ctx.tpath("/boot/grub/grub.cfg")) as f:
            if "rd.luks.key=" not in f.read():
                raise InstallError("/boot/grub/grub.cfg non passa rd.luks.key al kernel")
    esp_cfg = ctx.tpath(f"/boot/efi/EFI/{ctx.cfg['boot']['efi_bootloader_id']}/grub.cfg")
    if not os.path.exists(esp_cfg):
        raise InstallError(f"{esp_cfg} non trovato")
    with open(esp_cfg) as f:
        if "cryptomount" not in f.read():
            raise InstallError(f"{esp_cfg} non contiene cryptomount: GRUB non potrà sbloccare /boot")
    ctx.runner.log("verifica completata: keyfile nell'initramfs, initramfs 0600, grub configurato")


def run(ctx):
    fmt.ensure_mounted(ctx)
    mount_api(ctx)
    write_keyfile(ctx)
    write_tables(ctx)
    make_swapfile(ctx)
    configure_grub(ctx)
    install_packages(ctx)
    configure_initramfs(ctx)
    configure_system(ctx)
    create_user(ctx)
    build_boot(ctx)
    verify(ctx)
