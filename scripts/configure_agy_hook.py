#!/usr/bin/env python3
"""Register the Zotero hook while preserving other Antigravity hooks."""

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.engines.antigravity_cli_engine import HOOK_FILE, HOOK_NAME, hook_definition


if __name__ == "__main__":
    config = json.loads(HOOK_FILE.read_text()) if HOOK_FILE.exists() else {}
    definition = hook_definition()
    if config.get(HOOK_NAME) != definition:
        config[HOOK_NAME] = definition
        HOOK_FILE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=HOOK_FILE.parent, delete=False) as file:
            json.dump(config, file, ensure_ascii=False, indent=2)
            file.write("\n")
        os.replace(file.name, HOOK_FILE)
    print(f"Zotero approval hook configured in {HOOK_FILE}")
