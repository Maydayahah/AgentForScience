"""Fetch a deterministic byte-range sample of SciSciNet v1 SciSciNet_Papers.tsv.

Source: https://huggingface.co/datasets/Northwestern-CSSI/sciscinet-v1/resolve/main/SciSciNet_Papers.tsv
The full file is ~17.6 GB; this script reads a small number of fixed 1 MiB byte ranges
with HTTP Range requests, parses only complete lines, and keeps real rows with
precomputed Disruption, Team_Size, Citation_Count and Year.

Usage:
    .venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import time
from pathlib import Path

import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.observability.events import EventLogger, utc_now

URL = "https://huggingface.co/datasets/Northwestern-CSSI/sciscinet-v1/resolve/main/SciSciNet_Papers.tsv"
KEEP_COLS = ["PaperID", "DOI", "DocType", "Year", "Date", "Citation_Count", "Reference_Count", "Team_Size", "Institution_Count", "Disruption", "C10", "C5"]


def get_total_size(client: httpx.Client) -> int:
    resp = client.head(URL, follow_redirects=True, timeout=30.0)
    resp.raise_for_status()
    size = int(resp.headers["content-length"])
    return size


def fetch_range(client: httpx.Client, start: int, end: int) -> bytes:
    resp = client.get(URL, headers={"Range": f"bytes={start}-{end}"}, follow_redirects=True, timeout=60.0)
    if resp.status_code != 206:
        raise RuntimeError(f"expected HTTP 206 for range {start}-{end}, got {resp.status_code}")
    return resp.content


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunks", type=int, default=24)
    parser.add_argument("--chunk-bytes", type=int, default=1024 * 1024)
    args = parser.parse_args()

    settings = load_settings()
    logger = EventLogger(settings.runtime_root / "build-events.jsonl")
    run_id = "p01-sciscinet-range"
    started = time.time()
    logger.emit(
        run_id=run_id,
        stage_id="P01",
        event_type="fetch.start",
        actor="data_agent",
        action="fetch_sciscinet_v1_range_sample",
        status="RUNNING",
        metadata={"chunks": args.chunks, "chunk_bytes": args.chunk_bytes},
    )

    raw_dir = settings.data_root / "sciscinet"
    derived_dir = ROOT / "datasets" / "derived"
    raw_dir.mkdir(parents=True, exist_ok=True)
    derived_dir.mkdir(parents=True, exist_ok=True)

    with httpx.Client(follow_redirects=True) as client:
        total_size = get_total_size(client)
        header_bytes = fetch_range(client, 0, 4095)
        first_newline = header_bytes.find(b"\n")
        header = header_bytes[:first_newline].decode("utf-8").rstrip("\r").split("\t")
        col_idx = {name: header.index(name) for name in KEEP_COLS if name in header}
        range_starts = [int((first_newline + 1) + i * (total_size - first_newline - 1 - args.chunk_bytes) / max(args.chunks - 1, 1)) for i in range(args.chunks)]
        ranges = []
        all_rows: list[dict] = []
        parsed_lines = 0
        for start in range_starts:
            end = min(start + args.chunk_bytes - 1, total_size - 1)
            chunk = fetch_range(client, start, end)
            ranges.append({"start": start, "end": end, "bytes": len(chunk)})
            lines = chunk.split(b"\n")
            # First and last lines of a mid-file byte range are partial; discard both.
            complete = lines[1:-1] if start > first_newline + 1 else lines[:-1]
            for line in complete:
                if not line.strip():
                    continue
                parts = line.decode("utf-8", errors="replace").split("\t")
                if len(parts) != len(header):
                    continue
                parsed_lines += 1
                row = {name: parts[col_idx[name]] for name in KEEP_COLS if name in col_idx}
                all_rows.append(row)

    df = pd.DataFrame(all_rows)
    for col in ["Year", "Citation_Count", "Reference_Count", "Team_Size", "Institution_Count", "Disruption", "C10", "C5"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["Disruption", "Team_Size", "Year", "Citation_Count"])
    df = df[df["Team_Size"] > 0]
    df["Year"] = df["Year"].astype(int)

    raw_path = raw_dir / "sciscinet_papers_rangesample.tsv"
    raw_bytes = ("\t".join(KEEP_COLS) + "\n" + "\n".join("\t".join("" if pd.isna(v) else str(v) for v in row) for row in df[KEEP_COLS].itertuples(index=False, name=None)) + "\n").encode("utf-8")
    raw_path.write_bytes(raw_bytes)
    parquet_path = derived_dir / "sciscinet_p2_subset.parquet"
    df.to_parquet(parquet_path, index=False)

    report = {
        "schema_version": "1.0",
        "run_id": run_id,
        "retrieved_utc": utc_now(),
        "source": "SciSciNet v1 (Northwestern-CSSI/sciscinet-v1 on Hugging Face)",
        "source_url": URL,
        "upstream_doi": "https://doi.org/10.6084/m9.figshare.c.6076908.v1",
        "license": "CC BY 4.0 (SciSciNet v1; verify upstream terms before redistribution)",
        "full_file_bytes": total_size,
        "sampling": f"deterministic uniform byte-range sample: {len(ranges)} ranges x <= {args.chunk_bytes} bytes; complete lines only",
        "ranges": ranges,
        "header_columns": header,
        "kept_columns": list(df.columns),
        "parsed_lines": parsed_lines,
        "valid_rows": len(df),
        "year_min": int(df["Year"].min()) if len(df) else None,
        "year_max": int(df["Year"].max()) if len(df) else None,
        "team_size_median": float(df["Team_Size"].median()) if len(df) else None,
        "disruption_min": float(df["Disruption"].min()) if len(df) else None,
        "disruption_max": float(df["Disruption"].max()) if len(df) else None,
        "raw_file": str(raw_path.relative_to(ROOT)),
        "raw_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "parquet_file": str(parquet_path.relative_to(ROOT)),
        "missingness": {c: int(df[c].isna().sum()) for c in ["Disruption", "Team_Size", "Citation_Count", "Reference_Count"] if c in df.columns},
        "duration_s": round(time.time() - started, 2),
    }
    report_path = ROOT / "artifacts" / "evidence" / "p01_sciscinet_manifest.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.emit(
        run_id=run_id,
        stage_id="P01",
        event_type="fetch.finished",
        actor="data_agent",
        action="fetch_sciscinet_v1_range_sample",
        status="PASS" if len(df) > 0 else "FAIL",
        duration_ms=(time.time() - started) * 1000,
        metadata={"valid_rows": len(df), "raw_sha256": report["raw_sha256"], "bytes_read": sum(r["bytes"] for r in ranges)},
    )
    print(json.dumps({"valid_rows": len(df), "years": [report["year_min"], report["year_max"]], "raw_sha256": report["raw_sha256"], "manifest": str(report_path)}))
    return 0 if len(df) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
