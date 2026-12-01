import os

from myubuntu import system
from myubuntu.context import InstallError

CHAINS = {
    "minimal": ["minimal"],
    "standard": ["minimal", "minimal.standard"],
}


def select_layers(casper_dir, variant, lang, language_layers=True):
    files = set(os.listdir(casper_dir)) if os.path.isdir(casper_dir) else set()
    if "filesystem.squashfs" in files and not any(f.startswith("minimal") for f in files):
        return [os.path.join(casper_dir, "filesystem.squashfs")]
    chain = CHAINS[variant]
    layers = []
    for name in chain:
        base = f"{name}.squashfs"
        if base not in files:
            raise InstallError(f"layer {base} non trovato in {casper_dir}")
        layers.append(base)
    lang_layer = f"{chain[-1]}.{lang}.squashfs"
    if language_layers and lang and lang_layer in files:
        layers.append(lang_layer)
    return [os.path.join(casper_dir, l) for l in layers]


def run(ctx):
    r = ctx.runner
    src = ctx.cfg["source"]
    lang = ctx.cfg["user"]["locale"].split("_")[0].split(".")[0]
    if ctx.dry_run and not os.path.isdir(src["casper_dir"]):
        layers = [os.path.join(src["casper_dir"], f"{n}.squashfs") for n in CHAINS[src["variant"]]]
    else:
        layers = select_layers(src["casper_dir"], src["variant"], lang, src["language_layers"])
    r.log("layer (dal basso verso l'alto): " + ", ".join(os.path.basename(l) for l in layers))
    if not ctx.dry_run and not system.is_mounted(ctx.target):
        raise InstallError(f"{ctx.target} non è montato (eseguire prima la fase fmt)")

    work = os.path.join(ctx.runtime_dir(), "extract")
    mounts = []
    try:
        for i, layer in enumerate(layers):
            mp = os.path.join(work, f"layer{i}")
            r.run(["mkdir", "-p", mp])
            r.run(["mount", "-t", "squashfs", "-o", "ro,loop", layer, mp])
            mounts.append(mp)
        if len(mounts) == 1:
            merged = mounts[0]
        else:
            merged = os.path.join(work, "merged")
            r.run(["mkdir", "-p", merged])
            lower = ":".join(reversed(mounts))
            r.run(["mount", "-t", "overlay", "overlay", "-o", f"ro,lowerdir={lower}", merged])
            mounts.append(merged)
        r.run(["rsync", "-aHAXx", "--numeric-ids", "--info=stats1", merged + "/", ctx.target + "/"])
    finally:
        for mp in reversed(mounts):
            r.run(["umount", mp], check=False)
