"""CLI: replay provenance for a visualization artifact ID."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.harness.replay import replay_artifact


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: replay_evidence.py <artifact_id>", file=sys.stderr)
        return 2
    result = replay_artifact(load_settings(), sys.argv[1])
    print(json.dumps({
        "artifact_id": result["artifact_id"],
        "hash_chain_ok": result["hash_chain_ok"],
        "lineage_count": len(result["lineage"]),
        "event_count": len(result["events"]),
        "run_id": (result["run_state"] or {}).get("run_id"),
        "llm_rerun": result["llm_rerun"],
    }, indent=2))
    return 0 if result["hash_chain_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
