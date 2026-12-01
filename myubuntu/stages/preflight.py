import os
import platform
import shutil

from myubuntu import disclaimer, system
from myubuntu.config import parse_size
from myubuntu.context import InstallError

TOOLS = [
    "lsblk", "blkid", "wipefs", "sfdisk", "partx", "findmnt", "blockdev", "udevadm", "cryptsetup", "gpgv",
    "mkfs.vfat", "mkfs.ext4", "mount", "umount", "rsync", "chroot", "fallocate", "mkswap",
]


def accept_disclaimer(ctx):
    print(disclaimer.TEXT)
    if not ctx.interactive:
        raise InstallError("serve una sessione interattiva per accettare il disclaimer")
    ans = input(f"Per accettare e proseguire scrivi {disclaimer.ACCEPT_WORD}: ").strip()
    if ans != disclaimer.ACCEPT_WORD:
        raise InstallError("disclaimer non accettato")
    ctx.runner.log("disclaimer accettato")


def meminfo_kib():
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemTotal:"):
                return int(line.split()[1])
    return 0


def cpu_vendor():
    with open("/proc/cpuinfo") as f:
        for line in f:
            if line.startswith("vendor_id"):
                return line.split(":", 1)[1].strip()
    return ""


def secure_boot_state(ctx):
    if not shutil.which("mokutil"):
        return "sconosciuto"
    r = ctx.runner.run(["mokutil", "--sb-state"], readonly=True, check=False)
    return r.stdout.strip() or r.stderr.strip()


def environment_errors(ctx):
    req = ctx.cfg["requirements"]
    errors, warnings = [], []
    if os.geteuid() != 0:
        errors.append("va eseguito come root")
    if platform.machine() != "x86_64":
        errors.append(f"architettura {platform.machine()} non supportata (serve x86_64)")
    vendor = cpu_vendor()
    if vendor not in ("GenuineIntel", "AuthenticAMD"):
        errors.append(f"CPU {vendor or 'sconosciuta'} non supportata (serve Intel o AMD)")
    if not os.path.isdir("/sys/firmware/efi"):
        errors.append("sistema non avviato in modalità UEFI")
    ram = meminfo_kib() / 1024**2
    if ram < req["min_ram_gib"]:
        errors.append(f"RAM {ram:.1f} GiB < {req['min_ram_gib']} GiB")
    sb = secure_boot_state(ctx)
    if "enabled" not in sb.lower():
        msg = f"Secure Boot: {sb}"
        (errors if req["require_secure_boot"] else warnings).append(msg)
    casper = ctx.cfg["source"]["casper_dir"]
    if not os.path.isdir(casper):
        errors.append(f"{casper} non trovato: non sembra una live di Ubuntu")
    missing = [t for t in TOOLS if not shutil.which(t)]
    if missing:
        errors.append("comandi mancanti: " + ", ".join(missing))
    if system.is_mounted(ctx.target):
        errors.append(f"{ctx.target} è già montato")
    for k in ("boot_name", "root_name"):
        if os.path.exists(f"/dev/mapper/{ctx.cfg['crypt'][k]}"):
            errors.append(f"/dev/mapper/{ctx.cfg['crypt'][k]} esiste già")
    return errors, warnings


def live_medium_disk(ctx):
    casper = ctx.cfg["source"]["casper_dir"]
    r = ctx.runner.run(["findmnt", "-n", "-o", "SOURCE", "--target", casper], readonly=True, check=False)
    src = r.stdout.strip()
    if not src.startswith("/dev/"):
        return None
    r = ctx.runner.run(["lsblk", "-n", "-s", "-p", "-o", "PATH,TYPE", src], readonly=True, check=False)
    disks = [l.split()[0] for l in r.stdout.splitlines() if l.split()[-1:] == ["disk"]]
    return disks[0] if disks else None


def disk_errors(ctx):
    req = ctx.cfg["requirements"]
    disk = ctx.cfg["target"]["disk"]
    if not os.path.exists(disk):
        return [f"{disk} non esiste"], None
    info = system.lsblk(ctx, disk)
    errors = []
    if info["type"] != "disk":
        errors.append(f"{disk} non è un disco intero (tipo {info['type']})")
    if req["require_nvme"] and info.get("tran") != "nvme":
        errors.append(f"{disk} non è NVMe (trasporto: {info.get('tran')})")
    size = int(info["size"])
    if size < req["min_disk_gb"] * 1000**3:
        errors.append(f"{disk} è di {size / 1000**3:.0f} GB < {req['min_disk_gb']} GB")
    if info.get("ro"):
        errors.append(f"{disk} è in sola lettura")
    for node in system.walk(info):
        mps = [m for m in node.get("mountpoints") or [] if m]
        if mps:
            errors.append(f"{node['path']} è montato su {', '.join(mps)}")
    with open("/proc/swaps") as f:
        swaps = [l.split()[0] for l in f.readlines()[1:]]
    for node in system.walk(info):
        if node["path"] in swaps:
            errors.append(f"{node['path']} è in uso come swap")
    if live_medium_disk(ctx) == info["path"]:
        errors.append(f"{disk} contiene la live in esecuzione")
    p = ctx.cfg["partitions"]
    need = parse_size(p["esp_size"]) + parse_size(p["boot_size"]) + 8 * 1024**3
    if p["root_size"] != "rest":
        need += parse_size(p["root_size"]) - 8 * 1024**3
    if size < need:
        errors.append(f"{disk} troppo piccolo per il layout richiesto")
    return errors, info


def confirm_disk(ctx, info):
    disk = ctx.cfg["target"]["disk"]
    print(f"\nDISCO TARGET: {disk}  {info.get('model') or ''}  {int(info['size']) / 1000**3:.0f} GB")
    for node in system.walk(info):
        if node is not info:
            print(f"   └─ {node['path']}  {int(node['size']) / 1000**3:.1f} GB  {node['type']}")
    print("\nTUTTI I DATI SU QUESTO DISCO VERRANNO DISTRUTTI.")
    if not ctx.interactive:
        raise InstallError("serve una sessione interattiva per confermare il disco")
    ans = input(f"Riscrivi il percorso completo del disco ({disk}) per confermare: ").strip()
    if ans != disk:
        raise InstallError("conferma del disco non valida")
    ctx.runner.log(f"disco {disk} confermato")


def run(ctx):
    accept_disclaimer(ctx)
    errors, warnings = environment_errors(ctx)
    derr, info = disk_errors(ctx)
    errors += derr
    for w in warnings:
        ctx.runner.log(f"AVVISO: {w}")
    for e in errors:
        ctx.runner.log(f"ERRORE: {e}")
    if errors and not ctx.dry_run:
        raise InstallError(f"preflight fallito ({len(errors)} errori)")
    if errors:
        ctx.runner.log("dry-run: errori ignorati per mostrare il piano completo")
    if info is not None:
        confirm_disk(ctx, info)
    ctx.secret("luks")
    ctx.secret("user")
    if ctx.cfg["crypt"]["recovery_keyslot"]:
        ctx.secret("recovery")
    ctx.runner.log("preflight completato")
