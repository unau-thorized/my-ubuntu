import argparse
import tomllib

from myubuntu.stages import STAGES


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="myubuntu")
    p.add_argument("--config", required=True)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--stage", choices=[name for name, _ in STAGES])
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    with open(args.config, "rb") as f:
        cfg = tomllib.load(f)
    for name, stage in STAGES:
        if args.stage and name != args.stage:
            continue
        stage.run(cfg, dry_run=args.dry_run)
    return 0
