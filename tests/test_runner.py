import os
import tempfile
import unittest

from myubuntu.runner import CommandError, Runner


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.tmp.name, "t.log")

    def tearDown(self):
        self.tmp.cleanup()

    def read_log(self):
        with open(self.log) as f:
            return f.read()

    def test_log_permissions(self):
        Runner(log_path=self.log)
        self.assertEqual(os.stat(self.log).st_mode & 0o777, 0o600)

    def test_rejects_string_cmd(self):
        with self.assertRaises(TypeError):
            Runner().run("echo hi")

    def test_dry_run_skips_execution(self):
        target = os.path.join(self.tmp.name, "x")
        Runner(dry_run=True, log_path=self.log).run(["touch", target])
        self.assertFalse(os.path.exists(target))
        self.assertIn("[dry-run]", self.read_log())

    def test_dry_run_executes_readonly(self):
        r = Runner(dry_run=True).run(["echo", "hi"], readonly=True)
        self.assertEqual(r.stdout.strip(), "hi")

    def test_secret_not_logged(self):
        Runner(log_path=self.log).run(["cat"], input="S3CRET", secret=True)
        self.assertNotIn("S3CRET", self.read_log())
        self.assertIn("redacted", self.read_log())

    def test_secret_stderr_not_in_exception(self):
        with self.assertRaises(CommandError) as cm:
            Runner().run(["sh", "-c", "cat >&2; exit 3"], input="S3CRET", secret=True)
        self.assertNotIn("S3CRET", str(cm.exception))
        self.assertEqual(cm.exception.returncode, 3)

    def test_error_raises(self):
        with self.assertRaises(CommandError):
            Runner().run(["false"])

    def test_no_check(self):
        self.assertEqual(Runner().run(["false"], check=False).returncode, 1)


if __name__ == "__main__":
    unittest.main()
