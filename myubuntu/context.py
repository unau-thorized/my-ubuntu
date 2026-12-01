import getpass
import os
import secrets as _secrets
from dataclasses import dataclass, field

from myubuntu.runner import Runner

RUNTIME_DIR = "/run/myubuntu"
RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
SAFE_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ")


class InstallError(Exception):
    pass


@dataclass
class Context:
    cfg: dict
    runner: Runner
    interactive: bool = True
    secrets: dict = field(default_factory=dict)
    state: dict = field(default_factory=dict)

    @property
    def dry_run(self):
        return self.runner.dry_run

    @property
    def target(self):
        return self.cfg["target"]["mountpoint"]

    def tpath(self, path):
        return os.path.join(self.target, path.lstrip("/"))

    def runtime_dir(self):
        if self.dry_run:
            return RUNTIME_DIR
        os.makedirs(RUNTIME_DIR, mode=0o700, exist_ok=True)
        os.chmod(RUNTIME_DIR, 0o700)
        return RUNTIME_DIR

    def secret(self, name):
        if name not in self.secrets:
            if self.dry_run:
                self.secrets[name] = f"dry-run-{name}"
            else:
                self.secrets[name] = _PROMPTS[name](self)
        return self.secrets[name]


def _ask_twice(label, min_len):
    while True:
        a = getpass.getpass(f"{label}: ")
        if len(a) < min_len:
            print(f"  troppo corta (minimo {min_len} caratteri)")
            continue
        if getpass.getpass(f"{label} (conferma): ") != a:
            print("  non coincidono, riprova")
            continue
        return a


def _prompt_luks(ctx):
    print("\nPassphrase LUKS (sblocco di /boot in GRUB e recovery di root).")
    print("ATTENZIONE: in GRUB la tastiera è US. Lettere, cifre e spazio sono")
    print("nella stessa posizione su tastiera italiana; i simboli no.")
    while True:
        p = _ask_twice("Passphrase LUKS", ctx.cfg["crypt"]["min_passphrase_len"])
        if set(p) <= SAFE_CHARS:
            return p
        ans = input("Contiene simboli che in GRUB potrebbero corrispondere a tasti diversi. Usarla comunque? [s/N] ")
        if ans.strip().lower() == "s":
            return p


def _prompt_user(ctx):
    print(f"\nPassword per l'utente {ctx.cfg['user']['name']}.")
    return _ask_twice("Password utente", 8)


def _prompt_recovery(ctx):
    key = "".join(_secrets.choice(RECOVERY_ALPHABET) for _ in range(30))
    groups = " ".join(key[i:i + 5] for i in range(0, 30, 5))
    print("\n" + "=" * 60)
    print("CHIAVE DI RECOVERY LUKS — scrivila su carta e conservala al sicuro:")
    print(f"\n    {groups}\n")
    print("Va digitata SENZA spazi. Apre sia /boot sia root.")
    print("=" * 60)
    while True:
        typed = input("Riscrivi l'ultimo gruppo per confermare di averla annotata: ").strip()
        if typed == key[-5:]:
            print("\n" * 40)
            return key
        print("  non corrisponde")


_PROMPTS = {
    "luks": _prompt_luks,
    "user": _prompt_user,
    "recovery": _prompt_recovery,
}
