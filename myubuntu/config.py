import copy
import re
import tomllib

DEFAULTS = {
    "target": {
        "disk": "",
        "hostname": "myubuntu",
        "mountpoint": "/target",
    },
    "requirements": {
        "min_ram_gib": 7.0,
        "min_disk_gb": 120,
        "require_nvme": True,
        "require_secure_boot": False,
    },
    "source": {
        "casper_dir": "/cdrom/casper",
        "variant": "standard",
        "language_layers": True,
    },
    "partitions": {
        "esp_size": "512M",
        "boot_size": "10G",
        "root_size": "rest",
        "wipe_discard": False,
    },
    "crypt": {
        "boot_name": "LUKS_BOOT",
        "root_name": "LUKS_ROOT",
        "cipher": "aes-xts-plain64",
        "key_size": 512,
        "boot_hash": "sha256",
        "boot_pbkdf_time_ms": 2000,
        "root_pbkdf": "argon2id",
        "root_pbkdf_memory_kib": 1048576,
        "root_pbkdf_time_ms": 5000,
        "sector_size": 4096,
        "keyfile_path": "/etc/luks/boot_os.keyfile",
        "discard": True,
        "min_passphrase_len": 12,
        "recovery_keyslot": True,
        "header_backup_dir": "",
    },
    "filesystem": {
        "root_fstype": "ext4",
        "swap_size": "0",
    },
    "boot": {
        "kernel_cmdline_extra": "",
        "grub_timeout": 10,
        "grub_font": "",
        "efi_bootloader_id": "ubuntu",
        "efi_extra_removable": False,
        "kdump": True,
    },
    "packages": {
        "initrd": "auto",
        "required": [
            "cryptsetup",
            "grub-efi-amd64-signed",
            "shim-signed",
            "efibootmgr",
        ],
        "kernel": "linux-generic",
        "extra": [],
    },
    "user": {
        "name": "",
        "full_name": "",
        "groups": ["adm", "cdrom", "sudo", "dip", "plugdev", "lpadmin"],
        "locale": "it_IT.UTF-8",
        "keyboard": "it",
        "timezone": "Europe/Rome",
    },
}


class ConfigError(Exception):
    pass


_SIZE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([KMGT]?)i?B?\s*$", re.IGNORECASE)
_UNITS = {"": 1, "K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4}


def parse_size(value):
    m = _SIZE_RE.match(str(value))
    if not m:
        raise ConfigError(f"dimensione non valida: {value!r}")
    return int(float(m.group(1)) * _UNITS[m.group(2).upper()])


def _merge(defaults, user, path=""):
    out = copy.deepcopy(defaults)
    for key, value in user.items():
        full = f"{path}{key}"
        if key not in defaults:
            raise ConfigError(f"chiave sconosciuta: {full}")
        if isinstance(defaults[key], dict):
            if not isinstance(value, dict):
                raise ConfigError(f"{full} deve essere una sezione")
            out[key] = _merge(defaults[key], value, full + ".")
        else:
            expected = type(defaults[key])
            if expected is float and isinstance(value, int):
                value = float(value)
            if not isinstance(value, expected) or (expected is int and isinstance(value, bool)):
                raise ConfigError(f"{full} deve essere di tipo {expected.__name__}")
            out[key] = value
    return out


_NAME_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
_HOST_RE = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$")
_MAPPER_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")


def validate(cfg):
    t, c, u, p = cfg["target"], cfg["crypt"], cfg["user"], cfg["partitions"]
    if not t["disk"].startswith("/dev/"):
        raise ConfigError("target.disk deve essere un device sotto /dev/")
    if not _HOST_RE.match(t["hostname"]):
        raise ConfigError("target.hostname non valido")
    if not _NAME_RE.match(u["name"]) or u["name"] == "root":
        raise ConfigError("user.name mancante o non valido")
    for k in ("boot_name", "root_name"):
        if not _MAPPER_RE.match(c[k]):
            raise ConfigError(f"crypt.{k} non valido")
    if c["boot_name"] == c["root_name"]:
        raise ConfigError("crypt.boot_name e crypt.root_name devono essere diversi")
    if not c["keyfile_path"].startswith("/etc/"):
        raise ConfigError("crypt.keyfile_path deve stare sotto /etc/")
    if c["sector_size"] not in (512, 4096):
        raise ConfigError("crypt.sector_size deve essere 512 o 4096")
    if cfg["filesystem"]["root_fstype"] != "ext4":
        raise ConfigError("filesystem.root_fstype: supportato solo ext4")
    if cfg["packages"]["initrd"] not in ("auto", "dracut", "initramfs-tools"):
        raise ConfigError("packages.initrd deve essere auto, dracut o initramfs-tools")
    if cfg["source"]["variant"] not in ("minimal", "standard"):
        raise ConfigError("source.variant deve essere minimal o standard")
    parse_size(p["esp_size"])
    parse_size(p["boot_size"])
    if p["root_size"] != "rest":
        parse_size(p["root_size"])
    parse_size(cfg["filesystem"]["swap_size"])
    if parse_size(p["esp_size"]) < 100 * 1024**2:
        raise ConfigError("partitions.esp_size troppo piccola (min 100M)")
    if parse_size(p["boot_size"]) < 512 * 1024**2:
        raise ConfigError("partitions.boot_size troppo piccola (min 512M)")
    return cfg


def load(path):
    with open(path, "rb") as f:
        user = tomllib.load(f)
    return validate(_merge(DEFAULTS, user))
