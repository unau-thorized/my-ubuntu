import argparse
import datetime
import tomllib
from dataclasses import dataclass

from myubuntu.runner import CommandError, Runner
from myubuntu.stages import STAGES


@dataclass
class Context:
    cfg: dict
    runner: Runner


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="myubuntu")
    p.add_argument("--config", required=True)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--stage", choices=[name for name, _ in STAGES])
    p.add_argument("--log", default=f"/tmp/myubuntu-{datetime.datetime.now():%Y%m%d-%H%M%S}.log")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    with open(args.config, "rb") as f:
        cfg = tomllib.load(f)
    ctx = Context(cfg, Runner(dry_run=args.dry_run, log_path=args.log))
    try:
        for name, stage in STAGES:
            if args.stage and name != args.stage:
                continue
            ctx.runner.log(f"=== {name} ===")
            stage.run(ctx)
    except CommandError as e:
        ctx.runner.log(f"ERRORE: {e}")
        return 1
    return 0
