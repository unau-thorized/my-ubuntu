from . import preflight, partition, crypt, fmt, extract, chroot, cleanup

STAGES = [
    ("preflight", preflight),
    ("partition", partition),
    ("crypt", crypt),
    ("fmt", fmt),
    ("extract", extract),
    ("chroot", chroot),
    ("cleanup", cleanup),
]
