import argparse
import datetime
import os
import sys

from myubuntu import config
from myubuntu.context import Context, InstallError
from myubuntu.runner import CommandError, Runner
from myubuntu.stages import STAGES, preflight

NS_ENV = "MYUBUNTU_PRIVATE_NS"


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="myubuntu")
    p.add_argument("--config", required=True)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--stage", choices=[name for name, _ in STAGES])
    p.add_argument("--log", default=f"/tmp/myubuntu-{datetime.datetime.now():%Y%m%d-%H%M%S}.log")
    return p.parse_args(argv)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    try:
        cfg = config.load(args.config)
    except (OSError, config.ConfigError) as e:
        print(f"ERRORE config: {e}", file=sys.stderr)
        return 2
    if not args.dry_run and os.geteuid() == 0 and os.environ.get(NS_ENV) != "1":
        os.environ[NS_ENV] = "1"
        os.execvp("unshare", ["unshare", "--mount", "--propagation", "private",
                              sys.executable, "-B", os.path.abspath(sys.argv[0]), *sys.argv[1:]])
    runner = Runner(dry_run=args.dry_run, log_path=args.log)
    ctx = Context(cfg, runner, interactive=sys.stdin.isatty())
    stages = [(n, s) for n, s in STAGES if not args.stage or n == args.stage]
    try:
        if args.stage and args.stage != "preflight":
            preflight.accept_disclaimer(ctx)
        for name, stage in stages:
            runner.log(f"=== {name} ===")
            stage.run(ctx)
    except (CommandError, InstallError) as e:
        runner.log(f"ERRORE: {e}")
        runner.log(f"log completo: {args.log}")
        return 1
    except KeyboardInterrupt:
        runner.log("interrotto dall'utente")
        return 130
    runner.log(f"completato. Log: {args.log}")
    return 0
