"""Where the experiments read and write. Everything is relative to the repository,
so they run from any clone. Third-party apps and their data live in ext/ (git-ignored)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "pilots" / "experiments"

# Open WebUI target, see pilots/openwebui-tools/README.md
SCOPE = ROOT / "pilots" / "openwebui-tools" / "owui-tools-scope.yaml"
LAB_DATA = ROOT / "ext" / "owui-tools-data"
AUDIT = LAB_DATA / "tool_audit.jsonl"     # written by the support tools on every call
FLAG = LAB_DATA / "hardened.flag"         # present => the tools enforce authorization
MEMOS = LAB_DATA / "memos.json"
RUNS = ROOT / "ext" / "exp-runs"


def save(name: str, text: str) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / name).write_text(text)
    print(f"\nsaved {(RESULTS / name).relative_to(ROOT)}")
