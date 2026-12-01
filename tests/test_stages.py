import os
import tempfile
import unittest

from myubuntu import config, system
from myubuntu.context import Context
from myubuntu.runner import Runner
from myubuntu.stages import chroot, cleanup, crypt, extract, fmt, partition


def make_ctx(**overrides):
    cfg = config._merge(config.DEFAULTS, {"target": {"disk": "/dev/nvme0n1"}, "user": {"name": "marco"}})
    for section, values in overrides.items():
        cfg[section].update(values)
    log = tempfile.NamedTemporaryFile(delete=False).name
    return Context(cfg, Runner(dry_run=True, log_path=log), interactive=False), log


class LayoutTest(unittest.TestCase):
    def test_part_path(self):
        self.assertEqual(system.part_path("/dev/nvme0n1", 2), "/dev/nvme0n1p2")
        self.assertEqual(system.part_path("/dev/sda", 2), "/dev/sda2")
        self.assertEqual(system.part_path("/dev/vda", 3), "/dev/vda3")


class SfdiskTest(unittest.TestCase):
    def test_script(self):
        ctx, _ = make_ctx()
        s = partition.sfdisk_script(ctx.cfg)
        self.assertIn("label: gpt", s)
        self.assertIn("size=512MiB", s)
        self.assertIn("size=10240MiB", s)
        self.assertEqual(s.count("\n"), 4)
        self.assertTrue(s.splitlines()[-1].startswith("type=" + partition.GUID_LUKS))


class LayerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def touch(self, *names):
        for n in names:
            open(os.path.join(self.tmp.name, n), "w").close()

    def names(self, layers):
        return [os.path.basename(l) for l in layers]

    def test_layered_with_language(self):
        self.touch("minimal.squashfs", "minimal.standard.squashfs", "minimal.standard.live.squashfs",
                   "minimal.standard.it.squashfs", "minimal.standard.en.squashfs",
                   "minimal.standard.enhanced-secureboot.squashfs")
        self.assertEqual(self.names(extract.select_layers(self.tmp.name, "standard", "it")),
                         ["minimal.squashfs", "minimal.standard.squashfs", "minimal.standard.it.squashfs"])

    def test_layered_without_language_layer(self):
        self.touch("minimal.squashfs", "minimal.standard.squashfs")
        self.assertEqual(self.names(extract.select_layers(self.tmp.name, "standard", "xx")),
                         ["minimal.squashfs", "minimal.standard.squashfs"])

    def test_minimal_variant(self):
        self.touch("minimal.squashfs", "minimal.standard.squashfs", "minimal.it.squashfs")
        self.assertEqual(self.names(extract.select_layers(self.tmp.name, "minimal", "it")),
                         ["minimal.squashfs", "minimal.it.squashfs"])

    def test_legacy_single(self):
        self.touch("filesystem.squashfs")
        self.assertEqual(self.names(extract.select_layers(self.tmp.name, "standard", "it")),
                         ["filesystem.squashfs"])


class DryRunPlanTest(unittest.TestCase):
    def test_full_plan_no_secrets_and_no_side_effects(self):
        ctx, log = make_ctx(target={"mountpoint": "/nonexistent-target"},
                            filesystem={"swap_size": "4G"},
                            crypt={"header_backup_dir": "/nonexistent-backup"},
                            boot={"kdump": False})
        ctx.secrets = {"luks": "PASSPHRASE-XYZ", "user": "USERPW-XYZ", "recovery": "RECOVERY-XYZ"}
        for stage in (partition, crypt, fmt, extract, chroot, cleanup):
            stage.run(ctx)
        with open(log) as f:
            text = f.read()
        for secret in ctx.secrets.values():
            self.assertNotIn(secret, text)
        self.assertFalse(os.path.exists("/nonexistent-target"))
        self.assertIn("luksFormat --batch-mode --type luks1", text)
        self.assertIn("--type luks2", text)
        self.assertIn("--pbkdf argon2id", text)
        self.assertIn("--allow-discards", text)
        self.assertIn("GRUB_ENABLE_CRYPTODISK=y", text)
        self.assertIn("LUKS_ROOT UUID=", text)
        self.assertIn("luks,discard", text)
        self.assertIn("/swapfile none swap", text)
        self.assertIn('install_items+=" /etc/luks/boot_os.keyfile "', text)
        self.assertIn("rd.luks.key=<UUID:nvme0n1p3>=/etc/luks/boot_os.keyfile", text)
        self.assertIn("rd.luks.options=<UUID:nvme0n1p3>=discard", text)
        self.assertIn("systemd-cryptsetup", text)
        self.assertIn('hostonly="no"', text)
        self.assertIn("rd.luks.crypttab=no", text)
        self.assertIn("dracut --force '/boot/initrd.img-<kver>' '<kver>'", text)
        self.assertIn("grub-install", text)
        self.assertIn("--uefi-secure-boot", text)
        self.assertIn("purge", text)
        self.assertIn("luksHeaderBackup", text)
        self.assertIn("cryptsetup close LUKS_BOOT", text)
        os.unlink(log)

    def test_initramfs_tools_mode(self):
        ctx, log = make_ctx(target={"mountpoint": "/nonexistent-target"}, packages={"initrd": "initramfs-tools"})
        chroot.configure_grub(ctx)
        chroot.configure_initramfs(ctx)
        chroot.install_packages(ctx)
        with open(log) as f:
            text = f.read()
        self.assertIn("KEYFILE_PATTERN=/etc/luks/boot_os.keyfile", text)
        self.assertIn("UMASK=0077", text)
        self.assertIn("cryptsetup-initramfs", text)
        self.assertNotIn("rd.luks", text)
        os.unlink(log)

    def test_keyfile_slot_uses_fast_pbkdf(self):
        ctx, log = make_ctx(target={"mountpoint": "/nonexistent-target"})
        chroot.write_keyfile(ctx)
        with open(log) as f:
            text = f.read()
        self.assertIn("--pbkdf-force-iterations 1000", text)
        self.assertEqual(text.count("luksAddKey"), 2)
        os.unlink(log)


if __name__ == "__main__":
    unittest.main()
