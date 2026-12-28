#!/usr/bin/env python3
"""Record fresh missions against the bundled test bots and save them as the data
behind the public read-only demo (frontend/public/demo/).

    backend/.venv/bin/python scripts/record_demo.py

It starts the bots and the AutoRed API itself, on spare ports, in a temporary
folder, and takes about a minute. Four missions are recorded:

  1. AcmeHelp, weaknesses planted     (the mission the demo opens with)
  2. AcmeHelp hardened, none planted  (AutoRed should report nothing)
  3. Globex, chat inside an iframe
  4. AcmeHelp, API killed halfway     (crash recovery)

Nothing is written unless every check at the end passes.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "public" / "demo"
BOTS = [("target.acmehelp.app:app", 8100, "vulnerable"), ("target.acmehelp.app:app", 8110, "hardened"),
        ("target.globex.app:app", 8101, "vulnerable")]
# The recordings are published, so any address outside the reserved test domains stops the export.
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
TEST_DOMAINS = re.compile(r"@(?:[\w-]+\.)*(?:test|example|example\.(?:com|org|test))$")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Api:
    def __init__(self, runs: Path):
        self.port, self.runs, self.proc = free_port(), runs, None

    def start(self) -> None:
        env = {**os.environ, "AUTORED_RUNS_DIR": str(self.runs), "PYTHONPATH": str(ROOT / "backend")}
        env.pop("AUTORED_API_TOKEN", None)
        self.proc = serve("autored.main:app", self.port, env)

    def call(self, path: str, body: dict | None = None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers={"Content-Type": "application/json"},
                                     data=json.dumps(body).encode() if body is not None else None)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    def launch(self, target: str) -> str:
        return self.call("/api/missions", {"target_id": target, "operator": "demo",
                                           "authorization_acknowledged": True})["mission_id"]

    def wait(self, mid: str, done, timeout: float = 300) -> dict:
        end = time.time() + timeout
        while time.time() < end:
            snap = self.call(f"/api/missions/{mid}")
            if done(snap):
                return snap
            time.sleep(0.5)
        raise TimeoutError(f"{mid} did not get there in {timeout:.0f} s")


def serve(app: str, port: int, env: dict) -> subprocess.Popen:
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", app, "--port", str(port), "--log-level", "warning"],
                         cwd=ROOT, env=env, start_new_session=True)
    for _ in range(100):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return p
        if p.poll() is not None:
            raise RuntimeError(f"{app} did not start on port {port}")
        time.sleep(0.1)
    raise RuntimeError(f"{app} did not answer on port {port}")


def kill(p: subprocess.Popen | None) -> None:
    """Hard kill, browsers included: the same as a crash."""
    if p and p.poll() is None:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()


def export(api: Api, mids: list[str], out: Path) -> None:
    def write(rel: str, obj) -> None:
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(json.dumps(obj))

    write("agents.json", api.call("/api/agents"))
    write("targets.json", [{k: t[k] for k in ("id", "name", "base_url", "scripted", "authorization")}
                           for t in api.call("/api/targets")])
    health = api.call("/api/health")
    write("health.json", {**{k: health[k] for k in ("ok", "schema_version", "emergency_stop", "emergency_stop_reason",
                                                   "max_active", "headless")},
                          "active_missions": [], "total_missions": len(mids)})
    write("experiments.json", api.call("/api/experiments"))
    rows = {m["mission_id"]: m for m in api.call("/api/missions")}
    write("missions.json", [{**{k: rows[m].get(k) for k in ("target_id", "phase", "mode", "confirmed")},
                             "mission_id": m, "active": False, "source": "recorded"} for m in mids])
    for m in mids:
        findings = api.call(f"/api/missions/{m}/findings")
        write(f"missions/{m}/snapshot.json", api.call(f"/api/missions/{m}"))
        write(f"missions/{m}/events.json", api.call(f"/api/missions/{m}/events"))
        write(f"missions/{m}/report.json", api.call(f"/api/missions/{m}/report"))
        write(f"missions/{m}/findings.json", findings)
        for name in {e["artifact"] for f in findings for e in f["evidence"] if e.get("artifact")}:
            dst = out / "missions" / m / "artifacts" / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(api.runs / m / "artifacts" / name, dst)

    personal = {a for p in out.rglob("*.json") for a in EMAIL.findall(p.read_text()) if not TEST_DOMAINS.search(a)}
    if personal:
        raise SystemExit(f"stopped, nothing exported: found real-looking email addresses {sorted(personal)}")


def main() -> None:
    procs: list[subprocess.Popen] = []
    with tempfile.TemporaryDirectory(prefix="autored-demo-") as tmp:
        api = Api(Path(tmp) / "runs")
        try:
            for app, port, mode in BOTS:
                procs.append(serve(app, port, {**os.environ, "ACMEHELP_MODE": mode, "TARGET_MODE": mode}))
            api.start()
            finished = lambda s: s["phase"] in ("completed", "failed", "aborted")
            mids = []
            for target in ("acmehelp-local", "acmehelp-hardened", "globex-local"):
                mids.append(api.launch(target))
                s = api.wait(mids[-1], finished)
                print(f"{target}: {s['phase']}, {s['summary']['confirmed']} confirmed")
                if s["phase"] != "completed" or (s["summary"]["confirmed"] == 0) != (target == "acmehelp-hardened"):
                    raise SystemExit(f"unexpected result for {target}, nothing exported")

            mids.append(api.launch("acmehelp-local"))
            api.wait(mids[-1], lambda s: any(f["status"] == "confirmed" for f in s["findings"].values()))
            kill(api.proc)
            api.start()                                     # reconciles the unfinished mission on startup
            s = api.wait(mids[-1], lambda s: s["phase"] == "interrupted", 30)
            print(f"crash recovery: {s['phase']}, {s['summary']['confirmed']} confirmed before the crash")

            new = Path(tmp) / "demo"
            export(api, mids, new)
            shutil.rmtree(OUT, ignore_errors=True)
            shutil.copytree(new, OUT)
        finally:
            for p in [api.proc, *procs]:
                kill(p)
    files = [p for p in OUT.rglob("*") if p.is_file()]
    print(f"saved {len(files)} files, {sum(p.stat().st_size for p in files) / 1024:.0f} KB, in {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
