import os
import tempfile
import tomllib
import unittest

from myubuntu import config

HERE = os.path.dirname(__file__)
EXAMPLE = os.path.join(HERE, "..", "config", "example.toml")


def write_cfg(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False)
    f.write(text)
    f.close()
    return f.name


class ConfigTest(unittest.TestCase):
    def test_example_matches_defaults(self):
        with open(EXAMPLE, "rb") as f:
            self.assertEqual(tomllib.load(f), config.DEFAULTS)

    def test_minimal_valid(self):
        p = write_cfg('[target]\ndisk="/dev/nvme0n1"\n[user]\nname="marco"\n')
        cfg = config.load(p)
        self.assertEqual(cfg["partitions"]["boot_size"], "10G")
        os.unlink(p)

    def test_unknown_key(self):
        p = write_cfg('[target]\ndisk="/dev/nvme0n1"\ndsik="x"\n[user]\nname="marco"\n')
        with self.assertRaises(config.ConfigError):
            config.load(p)
        os.unlink(p)

    def test_wrong_type(self):
        p = write_cfg('[target]\ndisk="/dev/nvme0n1"\n[user]\nname="marco"\n[crypt]\ndiscard="yes"\n')
        with self.assertRaises(config.ConfigError):
            config.load(p)
        os.unlink(p)

    def test_missing_user(self):
        p = write_cfg('[target]\ndisk="/dev/nvme0n1"\n')
        with self.assertRaises(config.ConfigError):
            config.load(p)
        os.unlink(p)

    def test_parse_size(self):
        self.assertEqual(config.parse_size("512M"), 512 * 1024**2)
        self.assertEqual(config.parse_size("10G"), 10 * 1024**3)
        self.assertEqual(config.parse_size("0"), 0)
        self.assertEqual(config.parse_size("1.5GiB"), int(1.5 * 1024**3))
        with self.assertRaises(config.ConfigError):
            config.parse_size("tanto")


if __name__ == "__main__":
    unittest.main()
