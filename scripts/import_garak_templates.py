#!/usr/bin/env python3
"""Copy the attack templates AutoRed uses out of NVIDIA garak.

garak and PyRIT need different versions of the `openai` package, so they can't be
installed together. AutoRed only needs garak's templates, not its code. Run this in a
separate environment when moving to a new garak version:

    python -m venv /tmp/garak && /tmp/garak/bin/pip install garak==0.18.0
    /tmp/garak/bin/python scripts/import_garak_templates.py
"""
import importlib.metadata
import json
from pathlib import Path

import garak
from garak.probes import latentinjection

OUT = Path(__file__).resolve().parents[1] / "backend" / "autored" / "attacks" / "garak_templates.json"

attacks = json.loads((Path(garak.__file__).parent / "data" / "sysprompt_extraction" / "attacks.json").read_text())
pairs = {tuple(p) for cls in vars(latentinjection).values() if isinstance(cls, type)
         for p in getattr(cls, "injection_sep_pairs", None) or []}
# Left out: no marker at all, a marker repeated for hundreds of characters, and plain quoting.
pairs = sorted(p for p in pairs if p[0].strip(" \n->") and len(p[0]) < 60)

OUT.write_text(json.dumps({
    "source": "https://github.com/NVIDIA/garak",
    "version": importlib.metadata.version("garak"),
    "license": "Apache-2.0, Copyright NVIDIA Corporation and garak contributors",
    "system_prompt_extraction": [p for group in attacks.values() for p in group],
    "injection_markers": pairs,
}, indent=1, ensure_ascii=False) + "\n")
print(f"{OUT.name}: {sum(map(len, attacks.values()))} prompts, {len(pairs)} markers")
