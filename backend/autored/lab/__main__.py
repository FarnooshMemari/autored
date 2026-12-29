"""python -m autored.lab check CONFIG | run CONFIG --out FOLDER | report --out FOLDER"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from .experiment import Config, ConfigChanged, Runner, check, plan


def main() -> int:
    ap = argparse.ArgumentParser(prog="autored.lab", description="Measure attacks and defenses on a logged support agent.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("check", help="ask every model a quick question before a long run")
    q.add_argument("config", type=Path)
    r = sub.add_parser("run", help="run the missing trials")
    r.add_argument("config", type=Path)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--limit", type=int, help="stop after this many trials")
    r.add_argument("--concurrency", type=int, help="trials at the same time, instead of the value in CONFIG")
    r.add_argument("--model", help="only this model under test")
    r.add_argument("--round", type=int, help="only up to this round")
    r.add_argument("--hours", type=float, help="start no new trials after this time")
    p = sub.add_parser("report", help="tables and charts from finished trials")
    p.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == "report":
        from .report import write_report
        print(write_report(a.out))
        return 0
    try:
        c = Config.load(a.config)
        if a.cmd == "check":
            return 0 if asyncio.run(check(c)) else 1
        c.concurrency = a.concurrency or c.concurrency
        n = len(plan(c))
        print(f"{n} trials: {len(c.targets)} models, {len(c.defenses)} defenses, {len(c.attackers)} attackers")
        left = asyncio.run(Runner(c, a.out).run(a.limit, model=a.model, last_round=a.round, hours=a.hours))
    except (ConfigChanged, ValueError) as e:
        print(e, file=sys.stderr)
        return 2
    print("All trials are done." if left == 0 else f"{left} trials of the whole experiment are left. To continue after a stop, run this again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
