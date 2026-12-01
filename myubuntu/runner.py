import datetime
import os
import shlex
import subprocess


class CommandError(RuntimeError):
    def __init__(self, cmd, returncode, stderr):
        self.cmd = cmd
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(f"{shlex.join(cmd)} -> exit {returncode}\n{stderr.strip()}")


class Runner:
    def __init__(self, *, dry_run=False, log_path=None):
        self.dry_run = dry_run
        self.log_path = log_path
        if log_path:
            fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            os.close(fd)

    def log(self, msg):
        line = f"{datetime.datetime.now().isoformat(timespec='seconds')} {msg}"
        print(line)
        if self.log_path:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")

    def write(self, path, content, *, mode=0o644, secret=False):
        tag = "[dry-run] " if self.dry_run else ""
        self.log(f"{tag}write {path} (mode {mode:o})")
        if not secret and isinstance(content, str):
            for l in content.splitlines():
                self.log(f"  | {l}")
        if self.dry_run:
            return
        data = content.encode() if isinstance(content, str) else content
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        try:
            os.fchmod(fd, mode)
            os.write(fd, data)
        finally:
            os.close(fd)

    def run(self, cmd, *, input=None, secret=False, check=True, readonly=False):
        if isinstance(cmd, str) or not all(isinstance(a, str) for a in cmd):
            raise TypeError("cmd must be a list of str")
        tag = "[dry-run] " if self.dry_run and not readonly else ""
        stdin_note = " <stdin: redacted>" if input is not None and secret else ""
        self.log(f"{tag}$ {shlex.join(cmd)}{stdin_note}")

        if self.dry_run and not readonly:
            return subprocess.CompletedProcess(cmd, 0, "", "")

        if isinstance(input, str):
            input = input.encode()
        proc = subprocess.run(cmd, input=input, capture_output=True)
        out = proc.stdout.decode(errors="replace")
        err = proc.stderr.decode(errors="replace")
        if not secret:
            for stream, text in (("out", out), ("err", err)):
                for l in text.splitlines():
                    self.log(f"  {stream}| {l}")
        result = subprocess.CompletedProcess(cmd, proc.returncode, out, err)
        if check and proc.returncode != 0:
            raise CommandError(cmd, proc.returncode, "" if secret else err)
        return result
