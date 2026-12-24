"""Real-browser (WKWebView) runtime check for generated visualization HTML.

Generic post-publish guard: loads the artifact in WebKit, captures JavaScript
runtime exceptions and reports whether the chart drew any marks. The harness
uses this to turn blank/failed charts into concrete revision feedback for the
visualization role instead of silently passing them through.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
_PROBE = _ROOT / "scripts" / "webkit_render_probe.swift"


def check_html_render(html_path: str | Path, timeout_s: float = 30.0) -> dict[str, Any]:
    """Run the WebKit probe on a local HTML artifact. Returns available=False when unsupported."""
    if sys.platform != "darwin" or shutil.which("swift") is None or not _PROBE.exists():
        return {"available": False, "reason": "WKWebView probe unavailable on this platform"}
    html = Path(html_path)
    if not html.exists():
        return {"available": False, "reason": "html file not found"}
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "probe.json"
        try:
            proc = subprocess.run(
                ["swift", str(_PROBE), str(html), str(out)],
                capture_output=True, text=True, timeout=timeout_s,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            return {"available": False, "reason": f"probe did not run: {type(exc).__name__}"}
        if not out.exists():
            tail = ((proc.stderr or "") + (proc.stdout or ""))[-300:]
            return {"available": False, "reason": f"probe produced no result (rc={proc.returncode}): {tail}"}
        try:
            payload = json.loads(out.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {"available": False, "reason": "probe output unreadable"}
        payload["available"] = True
        return payload


def render_failure(probe: dict[str, Any]) -> tuple[str, str] | None:
    """Return (error_code, revision_message) when the artifact failed to render, else None."""
    if not probe.get("available"):
        return None
    errors = [str(e) for e in (probe.get("errors") or []) if str(e).strip()]
    if errors:
        shown = "; ".join(errors[:3])[:900]
        return (
            "VIZ_RUNTIME_ERROR",
            f"generated visualization raised JavaScript error(s) in WebKit: {shown}. Fix the script and republish: "
            "call every d3 layout (d3.cluster/tree/pack/partition/treemap) on d3.hierarchy(obj, function(d){return d.children;}), "
            "make sure all referenced variables, DOM ids and helper functions exist, and that the drawing code executes.",
        )
    svg_count = int(probe.get("svg_count") or 0)
    svg_children = int(probe.get("svg_child_elements") or 0)
    marks = int(probe.get("mark_count") or 0)
    canvas = int(probe.get("canvas_count") or 0)
    text_len = int(probe.get("body_text_len") or 0)
    if svg_count > 0 and svg_children == 0 and marks == 0 and canvas == 0 and text_len >= 40:
        return (
            "VIZ_EMPTY_RENDER",
            f"visualization contains {svg_count} SVG element(s) but drew no marks while its page text is {text_len} chars; "
            "the drawing code likely exited early or skipped rendering. Check size guards and append/enter chains, then republish.",
        )
    return None
