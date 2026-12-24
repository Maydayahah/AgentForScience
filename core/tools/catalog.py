"""Generic discoverable tool catalog and bounded safe runner.

No query-to-workflow or chart-type branching. All tools are capability-based;
untrusted generated Python is fail-closed disabled unless an approved isolated
runtime is configured (see ADR-002).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

import duckdb

from core.config import Settings
from core.harness.state import ToolResult
from core.observability.artifacts import ArtifactStore
from core.observability.events import EventLogger

TOOL_CATALOG_VERSION = "1.0"

_NODE_OBJ_RE = re.compile(
    r"\{\s*['\"]?id['\"]?\s*:\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]?label['\"]?\s*:\s*['\"]([^'\"]*)['\"]\s*,\s*['\"]?group['\"]?\s*:\s*['\"]([^'\"]*)['\"]\s*\}"
)
_EDGE_OBJ_RE = re.compile(
    r"\{\s*['\"]?source['\"]?\s*:\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]?target['\"]?\s*:\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]?weight['\"]?\s*:\s*([0-9eE.+-]+)\s*\}"
)


def validate_html_against_graph(html: str, store: ArtifactStore, data_artifact_ids: list[Any]) -> dict[str, Any]:
    """Verify inline node/edge literals in generated HTML exactly match a referenced graph artifact."""
    graphs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for aid in data_artifact_ids or []:
        try:
            rec, path = store.get(str(aid))
        except KeyError:
            continue
        if rec.get("kind") == "graph_data":
            graphs.append((rec, json.loads(path.read_text(encoding="utf-8"))))
    if not graphs:
        return {}
    rec, g = graphs[0]
    nodes = {m.group(1): (m.group(2), m.group(3)) for m in _NODE_OBJ_RE.finditer(html)}
    edges = {frozenset((m.group(1), m.group(2))): float(m.group(3)) for m in _EDGE_OBJ_RE.finditer(html)}
    g_nodes = {str(n["id"]): (str(n["label"]), str(n["group"])) for n in g.get("nodes", [])}
    g_edges = {frozenset((str(e["source"]), str(e["target"]))): float(e["weight"]) for e in g.get("edges", [])}
    problems: list[str] = []
    if g_nodes and not nodes:
        problems.append("no node objects detected in HTML")
    else:
        missing_nodes = set(g_nodes) - set(nodes)
        extra_nodes = set(nodes) - set(g_nodes)
        if missing_nodes:
            problems.append(f"{len(missing_nodes)} graph nodes missing from HTML (e.g. {sorted(missing_nodes)[:3]})")
        if extra_nodes:
            problems.append(f"{len(extra_nodes)} HTML nodes absent from graph artifact (e.g. {sorted(extra_nodes)[:3]})")
        mismatched = [nid for nid in set(nodes) & set(g_nodes) if nodes[nid] != g_nodes[nid]]
        if mismatched:
            problems.append(f"{len(mismatched)} nodes have altered label/group (e.g. {sorted(mismatched)[:3]})")
    if g_edges and not edges:
        problems.append("no edge objects detected in HTML")
    else:
        missing_edges = set(g_edges) - set(edges)
        extra_edges = set(edges) - set(g_edges)
        if missing_edges:
            problems.append(f"{len(missing_edges)} graph edges missing from HTML")
        if extra_edges:
            problems.append(f"{len(extra_edges)} HTML edges absent from graph artifact (fabricated or unverified)")
        weight_mismatch = [k for k in set(edges) & set(g_edges) if abs(edges[k] - g_edges[k]) > 1e-9]
        if weight_mismatch:
            problems.append(f"{len(weight_mismatch)} edges have altered weights")
    if problems:
        raise ValueError(
            "VIZ_DATA_MISMATCH vs graph artifact " + rec["artifact_id"] + ": " + "; ".join(problems)
            + ". Embed data exactly as {id,label,group} nodes and {source,target,weight} edges, or write __SCIFLOW_DATA__ as a JS expression and let the tool inject the referenced graph data."
        )
    return {
        "validated_graph_artifact_id": rec["artifact_id"],
        "embedded_nodes": len(nodes),
        "embedded_edges": len(edges),
    }

def _extract_js_arrays(html: str) -> list[tuple[str, str]]:
    """Extract `var|let|const NAME = [ ... ]` array literals with balanced-bracket scanning."""
    out: list[tuple[str, str]] = []
    for m in re.finditer(r"\b(?:var|let|const)\s+([A-Za-z_$][\w$]*)\s*=\s*\[", html):
        name = m.group(1)
        start = m.end() - 1
        depth = 0
        quote: str | None = None
        escaped = False
        i = start
        raw = ""
        while i < len(html):
            ch = html[i]
            if quote:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == quote:
                    quote = None
            else:
                if ch in "'\"`":
                    quote = ch
                elif ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth == 0:
                        raw = html[start:i + 1]
                        break
            i += 1
        if raw:
            out.append((name, raw))
    return out


def _extract_js_objects(html: str) -> list[tuple[str, str]]:
    """Extract `var|let|const NAME = { ... }` object literals with balanced-brace scanning."""
    out: list[tuple[str, str]] = []
    for m in re.finditer(r"\b(?:var|let|const)\s+([A-Za-z_$][\w$]*)\s*=\s*\{", html):
        name = m.group(1)
        start = m.end() - 1
        depth = 0
        quote: str | None = None
        escaped = False
        i = start
        raw = ""
        while i < len(html):
            ch = html[i]
            if quote:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == quote:
                    quote = None
            else:
                if ch in "'\"`":
                    quote = ch
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        raw = html[start:i + 1]
                        break
            i += 1
        if raw:
            out.append((name, raw))
    return out


def _collect_numbers(obj: Any, out: list[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(obj)
    elif isinstance(obj, str):
        text = obj.strip()
        if re.fullmatch(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", text):
            try:
                out.append(float(text))
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_numbers(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _collect_numbers(v, out)


def _source_numeric_pool(store: ArtifactStore, data_artifact_ids: list[Any]) -> tuple[list[float], list[str]]:
    """Collect every numeric value present in referenced data artifacts (rows/nodes/edges/hierarchy)."""
    pool: list[float] = []
    loaded: list[str] = []
    for aid in data_artifact_ids or []:
        try:
            rec, path = store.get(str(aid))
        except KeyError:
            continue
        if rec.get("content_type") != "application/json" or rec.get("kind") not in {"query_result", "graph_data", "schema"}:
            continue
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(obj, dict):
            continue
        for key in ("rows", "nodes", "edges", "hierarchy"):
            if key in obj:
                _collect_numbers(obj[key], pool)
        loaded.append(rec["artifact_id"])
    return pool, loaded


def _number_traceable(leaf: Any, pool: list[float]) -> bool:
    """True when a numeric leaf equals a source value, or is that source value rounded to fewer decimals."""
    if isinstance(leaf, bool) or not isinstance(leaf, (int, float)):
        return True
    if leaf == 0:
        return True
    if isinstance(leaf, int):
        return any(float(x) == float(leaf) for x in pool)
    text = repr(float(leaf))
    if "e" in text or "E" in text:
        return any(abs(float(x) - leaf) <= max(1e-15, abs(leaf)) * 1e-9 for x in pool)
    decimals = len(text.split(".")[1]) if "." in text else 0
    for x in pool:
        fv = float(x)
        if fv == float(leaf):
            return True
        if decimals > 0 and round(fv, decimals) == float(leaf):
            return True
        if abs(fv - leaf) <= 1e-12 * max(1.0, abs(float(leaf))):
            return True
    return False


def validate_html_data_provenance(
    html: str, store: ArtifactStore, data_artifact_ids: list[Any]
) -> dict[str, Any]:
    """Fail-closed check that inline record arrays only contain numbers traceable to referenced artifacts.

    Visualization models receive bounded previews; this guard rejects invented/hand-computed series
    (e.g. fabricated rows for a table whose preview was truncated) unless the value is copied from
    (or rounded from) a referenced query_result/graph_data/schema artifact.
    """
    pool, loaded = _source_numeric_pool(store, data_artifact_ids)
    arrays_checked = 0
    numbers_checked = 0
    problems: list[str] = []
    for name, raw in _extract_js_arrays(html):
        parsed: Any = None
        try:
            parsed = json.loads(raw)
        except Exception:  # noqa: BLE001 - non-JSON (single-quoted) JS object arrays use the literal fallback
            parsed = None
        if isinstance(parsed, list):
            if not parsed or not all(isinstance(r, dict) for r in parsed):
                continue
            nums: list[float] = []
            _collect_numbers(parsed, nums)
            if not nums:
                continue
            bad = [v for v in nums if not _number_traceable(v, pool)]
            arrays_checked += 1
            numbers_checked += len(nums)
            if bad:
                sample = sorted({round(float(v), 8) for v in bad})[:5]
                problems.append(
                    f"array '{name}' has {len(bad)} of {len(nums)} numeric value(s) absent from the referenced "
                    f"artifacts (e.g. {sample})"
                )
        elif "{" in raw:
            lits = [float(x) for x in re.findall(r":\s*(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)", raw)]
            if not lits:
                continue
            bad = [v for v in lits if not _number_traceable(v, pool)]
            arrays_checked += 1
            numbers_checked += len(lits)
            if bad:
                sample = sorted({round(float(v), 8) for v in bad})[:5]
                problems.append(
                    f"array '{name}' has {len(bad)} of {len(lits)} numeric value(s) absent from the referenced "
                    f"artifacts (e.g. {sample})"
                )
    # Nested-array/object data structures (e.g. `var DATA = { v1: {...}, v2: {...} }`) are scanned too:
    # string literals are stripped, code-containing blocks skipped, and any object with >=8 numeric literals is
    # treated as an embedded data block whose numbers must be traceable to referenced artifacts.
    for name, raw in _extract_js_objects(html):
        if "function" in raw or "=>" in raw or "return " in raw:
            continue
        stripped = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', '""', raw)
        nums = [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", stripped)]
        if len(nums) < 8:
            continue
        bad = [v for v in nums if not _number_traceable(v, pool)]
        arrays_checked += 1
        numbers_checked += len(nums)
        if bad:
            sample = sorted({round(float(v), 8) for v in bad})[:5]
            problems.append(
                f"object '{name}' has {len(bad)} of {len(nums)} numeric literal(s) absent from the referenced "
                f"artifacts (e.g. {sample})"
            )
    if problems:
        raise ValueError(
            "VIZ_DATA_UNVERIFIED: " + "; ".join(problems[:6])
            + ". Inline data arrays must copy numeric values verbatim (rounding to fewer decimals of the same source value is allowed) "
            "from artifacts listed in data_artifact_ids; compute derived aggregates with dataset.query_sql first, and never fill arrays "
            "for rows omitted by a truncated preview (preview_complete=false)."
        )
    return {
        "inline_data_arrays_checked": arrays_checked,
        "inline_data_numbers_checked": numbers_checked,
        "inline_data_provenance_artifact_ids": loaded,
    }


CATALOG: list[dict[str, Any]] = [
    {
        "name": "dataset.inspect_schema",
        "capability": "dataset_inspect",
        "description": "List available tables/views, columns, types, row counts and sample values for the selected real dataset.",
        "args_schema": {"dataset_scope": "string", "table": "string (optional)"},
        "version": TOOL_CATALOG_VERSION,
    },
    {
        "name": "dataset.query_sql",
        "capability": "dataset_query",
        "description": "Execute a single validated read-only SELECT/WITH query against the real dataset. Returns JSON rows and row count (max 10,000 rows).",
        "args_schema": {"dataset_scope": "string", "sql": "string (read-only SELECT/WITH)"},
        "version": TOOL_CATALOG_VERSION,
    },
    {
        "name": "graph.build",
        "capability": "graph_build",
        "description": "Build a generic node/edge/hierarchy JSON data artifact from validated read-only SQL queries, or from an existing graph_data artifact (source_graph_artifact_id) to reorganize/restyle the same graph with an added hierarchy while preserving its exact nodes and edges. node_sql must yield (node_id, label, group); edge_sql must yield (source, target, weight); optional hierarchy_sql must yield (node_id, parent, level); hierarchy_mode='group' derives a hierarchy root -> group -> node from each node's group without SQL.",
        "args_schema": {
            "dataset_scope": "string",
            "node_sql": "string (required unless source_graph_artifact_id is set)",
            "edge_sql": "string (required unless source_graph_artifact_id is set)",
            "hierarchy_sql": "string (optional)",
            "hierarchy_mode": "'group' (optional: derive root -> group -> node hierarchy from node.group)",
            "source_graph_artifact_id": "string (optional: reuse exact nodes/edges/weights of an existing graph_data artifact)",
            "max_nodes": "integer <= 300 (defaults to source node count when reusing)",
            "min_weight": "number (optional)",
        },
        "version": TOOL_CATALOG_VERSION,
    },
    {
        "name": "viz.publish",
        "capability": "viz_publish",
        "description": "Publish a validated interactive visualization artifact. engine='html_standalone' accepts self-contained HTML/JS/SVG with inline data; engine='vega_lite' accepts a Vega-Lite JSON spec with inline data. Rendered in an isolated sandboxed iframe.",
        "args_schema": {
            "title": "string",
            "engine": "'html_standalone' | 'vega_lite'",
            "content": "string (HTML) or object (Vega-Lite spec)",
            "data_artifact_ids": "list[string] (optional)",
            "required_interactions": "list[string] (optional)",
            "libs": "list[string] from versioned library catalog (e.g. 'd3@7.9.0') (optional)",
            "explanation": "string (optional)",
        },
        "version": TOOL_CATALOG_VERSION,
    },
    {
        "name": "catalog.capabilities",
        "capability": "dataset_inspect",
        "description": "List tool schemas, versioned algorithms and allowed visualization libraries.",
        "args_schema": {},
        "version": TOOL_CATALOG_VERSION,
    },
    {
        "name": "artifact.inspect",
        "capability": "artifact_inspect",
        "description": "Inspect a previously produced artifact manifest record (id, kind, hash, size, metadata) without exposing raw secrets.",
        "args_schema": {"artifact_id": "string"},
        "version": TOOL_CATALOG_VERSION,
    },
    {
        "name": "code.execute_untrusted",
        "capability": "analysis_compute",
        "description": "Execute arbitrary generated Python. BLOCKED unless an approved isolated container runtime is configured (SCIFLOW_SANDBOX_MODE=container_verified).",
        "args_schema": {"code": "string"},
        "version": TOOL_CATALOG_VERSION,
    },
]

_FORBIDDEN_SQL = re.compile(
    r"\b(ATTACH|COPY|INSTALL|LOAD|PRAGMA|CREATE|INSERT|UPDATE|DELETE|DROP|ALTER|SET|EXPORT|IMPORT|read_csv|read_csv_auto|"
    r"read_parquet|read_json|read_json_auto|read_json_objects|read_ndjson|read_ndjson_auto|read_ndjson_objects|"
    r"read_text|read_blob|parquet_scan|parquet_metadata|parquet_schema|parquet_file_metadata|sniff_csv|glob|"
    r"duckdb_[a-z_]+|pragma_[a-z_]+|current_setting|current_query|sqlite_master|information_schema|sqlite_[a-z_]+)\b",
    re.IGNORECASE,
)
# A string literal directly after FROM/JOIN is a DuckDB replacement scan / file source, never a table name.
_FORBIDDEN_SQL_TABLE_LITERAL = re.compile(r"\b(?:FROM|JOIN)\s*'", re.IGNORECASE)
_FORBIDDEN_HTML = re.compile(
    r"(<\s*script[^>]+src\s*=|<\s*iframe|<\s*object|<\s*embed|fetch\s*\(|XMLHttpRequest|WebSocket|window\.top|window\.parent|document\.cookie|localStorage|eval\s*\()",
    re.IGNORECASE,
)
CSP_META = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data:; connect-src \'none\'; frame-src \'none\';">'
MAX_HTML_BYTES = 2_000_000
LIBRARY_CATALOG = {"d3@7.9.0": Path(__file__).resolve().parent / "vendor" / "d3.v7.9.0.min.js"}


def validate_readonly_sql(sql: str) -> str:
    """Validate a single read-only SELECT/WITH statement over registered datasets."""
    cleaned = re.sub(r"--[^\n]*", "", sql)
    cleaned = re.sub(r"/\*.*?\*/", "", cleaned, flags=re.DOTALL).strip().rstrip(";").strip()
    if not cleaned:
        raise ValueError("empty SQL")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        raise ValueError("only SELECT/WITH statements are allowed")
    if ";" in cleaned:
        raise ValueError("multiple SQL statements are not allowed")
    if _FORBIDDEN_SQL.search(cleaned) or _FORBIDDEN_SQL_TABLE_LITERAL.search(cleaned):
        raise ValueError("SQL contains forbidden keywords or external file access")
    if len(cleaned) > 20000:
        raise ValueError("SQL too long")
    return cleaned


class ToolRunner:
    def __init__(self, settings: Settings, store: ArtifactStore, logger: EventLogger) -> None:
        self.settings = settings
        self.store = store
        self.logger = logger
        self._connections: dict[str, duckdb.DuckDBPyConnection] = {}

    def catalog(self) -> list[dict[str, Any]]:
        from core.tools.algorithms import ALGORITHMS, ALGORITHM_CATALOG_VERSION, LIBRARY_CATALOG

        return CATALOG + [
            {
                "name": "catalog.algorithms",
                "capability": "dataset_inspect",
                "description": "Discover versioned generic algorithms and visualization libraries.",
                "args_schema": {},
                "version": ALGORITHM_CATALOG_VERSION,
                "algorithms": ALGORITHMS,
                "libraries": LIBRARY_CATALOG,
            }
        ]

    def _connection(self, scope: str) -> duckdb.DuckDBPyConnection:
        if scope in self._connections:
            return self._connections[scope]
        if scope == "ecnu":
            path = self.settings.data_root.parent / "derived" / "ecnu_subset.duckdb"
            if not path.exists():
                raise FileNotFoundError(f"dataset not prepared: {path}")
            con = duckdb.connect(str(path), read_only=True)
        elif scope == "sciscinet":
            path = self.settings.data_root.parent / "derived" / "sciscinet_p2_subset.parquet"
            if not path.exists():
                raise FileNotFoundError(f"dataset not prepared: {path}")
            con = duckdb.connect(":memory:")
            # Materialize the registered dataset once, then lock the connection: later SQL cannot open
            # any other file (read_csv_auto/glob/replacement scans) even if it bypassed the regex guard.
            con.execute(f"CREATE TABLE papers AS SELECT * FROM read_parquet('{path}')")
        else:
            raise ValueError(f"unknown dataset_scope: {scope}")
        self._harden_connection(con)
        self._connections[scope] = con
        return con

    @staticmethod
    def _harden_connection(con: duckdb.DuckDBPyConnection) -> None:
        """Defense-in-depth: disable external file access at the DuckDB engine level and lock settings."""
        con.execute("SET autoinstall_known_extensions=false")
        con.execute("SET autoload_known_extensions=false")
        con.execute("SET enable_external_access=false")
        con.execute("SET lock_configuration=true")

    def _save(self, *, kind: str, rel: str, obj: Any, producer: str, content_type: str = "application/json", parent_ids: list[str] | None = None, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        content = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return self.store.put(
            kind=kind,
            relative_path=rel,
            content=content,
            content_type=content_type,
            producer=producer,
            parent_artifact_ids=parent_ids or [],
            metadata=metadata or {},
        )

    def dataset_metadata(self, scope: str) -> dict[str, Any]:
        """Tracked dataset provenance/scope notes: dataset_notes + per-table notes/caveats/complete flag."""
        meta_dir = self.settings.data_root.parent / "metadata"
        for cand in (meta_dir / f"{scope}.json", meta_dir / f"{scope}_dataset_notes.json"):
            if cand.exists():
                try:
                    obj = json.loads(cand.read_text(encoding="utf-8"))
                    return obj if isinstance(obj, dict) else {}
                except Exception:  # noqa: BLE001 - metadata must never break queries
                    return {}
        return {}

    @staticmethod
    def _audit_args(tool: str, args: dict[str, Any]) -> dict[str, Any]:
        """Redacted, size-bounded tool arguments for the event ledger (SQL is kept verbatim)."""
        keep_keys = {"dataset_scope", "sql", "node_sql", "edge_sql", "hierarchy_sql", "hierarchy_mode", "source_graph_artifact_id", "table", "max_nodes", "min_weight", "title", "engine", "libs", "data_artifact_ids", "required_interactions", "artifact_id"}
        preview: dict[str, Any] = {}
        for key, value in args.items():
            if key not in keep_keys:
                continue
            if isinstance(value, str):
                preview[key] = value[:12000]
            elif isinstance(value, (list, tuple)):
                preview[key] = list(value)[:30]
            else:
                preview[key] = value
        if tool == "viz.publish" and isinstance(args.get("content"), str):
            content = args["content"]
            preview["content_chars"] = len(content)
            preview["content_sha256"] = hashlib.sha256(content.encode("utf-8")).hexdigest()
        return preview

    def execute(self, *, tool: str, args: dict[str, Any], run_id: str, stage_id: str, actor: str, attempt: int = 1) -> ToolResult:
        started = time.perf_counter()
        args_hash = hashlib.sha256(json.dumps(args, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()
        audit_args = self._audit_args(tool, args)
        self.logger.emit(
            run_id=run_id, stage_id=stage_id, event_type="tool.execution_started",
            actor=actor, action=tool, status="RUNNING", attempt=attempt,
            metadata={"args_sha256": args_hash, "args_preview": audit_args, "tool_catalog_version": TOOL_CATALOG_VERSION},
        )
        try:
            result = self._dispatch(tool, args, run_id, stage_id, actor)
        except Exception as exc:  # noqa: BLE001 - sanitized diagnostics only
            error_code = type(exc).__name__
            message = str(exc)
            if "VIZ_DATA_MISMATCH" in message:
                error_code = "VIZ_DATA_MISMATCH"
            if "VIZ_DATA_UNVERIFIED" in message:
                error_code = "VIZ_DATA_UNVERIFIED"
            result = ToolResult(
                status="FAIL",
                tool=tool,
                error_code=error_code,
                error_message=message[:4000],
                summary=f"{tool} failed: {error_code}",
            )
        duration_ms = (time.perf_counter() - started) * 1000
        self.logger.emit(
            run_id=run_id, stage_id=stage_id, event_type="tool.execution_finished",
            actor=actor, action=tool, status=result.status, attempt=attempt,
            duration_ms=duration_ms,
            output_artifact_ids=[result.artifact_id] if result.artifact_id else [],
            error_code=result.error_code, error_message=result.error_message,
            metadata={"args_sha256": args_hash, "args_preview": audit_args, "summary": result.summary[:300]},
        )
        result.duration_ms = round(duration_ms, 2)
        return result

    def _dispatch(self, tool: str, args: dict[str, Any], run_id: str, stage_id: str, actor: str) -> ToolResult:
        if tool == "catalog.capabilities":
            return ToolResult(status="PASS", tool=tool, summary="tool catalog returned", data={"catalog": self.catalog()})
        if tool == "catalog.algorithms":
            from core.tools.algorithms import ALGORITHMS, ALGORITHM_CATALOG_VERSION, LIBRARY_CATALOG as ALGO_LIBRARIES
            return ToolResult(status="PASS", tool=tool, summary="algorithm catalog returned", data={"algorithms": ALGORITHMS, "libraries": ALGO_LIBRARIES, "version": ALGORITHM_CATALOG_VERSION})
        if tool == "dataset.inspect_schema":
            scope = args.get("dataset_scope", "ecnu")
            con = self._connection(scope)
            notes = self.dataset_metadata(scope)
            tables = con.execute("SELECT table_name FROM information_schema.tables ORDER BY table_name").fetchall()
            schema: dict[str, Any] = {}
            for (table,) in tables:
                if args.get("table") and table != args["table"]:
                    continue
                cols = con.execute(f"DESCRIBE SELECT * FROM {table}").fetchall()
                count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                sample = con.execute(f"SELECT * FROM {table} LIMIT 2").fetchall()
                schema[table] = {
                    "row_count": count,
                    "columns": [{"name": c[0], "type": c[1]} for c in cols],
                    "sample": [list(r) for r in sample],
                }
                meta = (notes.get("tables") or {}).get(table)
                if isinstance(meta, dict) and meta:
                    schema[table]["notes"] = meta
            dataset_notes = str(notes.get("scope_notes", "") or "")
            rec = self._save(
                kind="schema", rel=f"{run_id}/schema_{scope}_{rec_nonce(scope, sorted(schema.keys()))}.json",
                obj=schema, producer=actor,
                metadata={"dataset_scope": scope, "dataset_notes": dataset_notes[:2000]},
            )
            return ToolResult(
                status="PASS", tool=tool, artifact_id=rec["artifact_id"],
                summary=f"inspected {len(schema)} tables",
                data={"schema": schema, "dataset_notes": dataset_notes},
            )

        if tool == "dataset.query_sql":
            scope = args.get("dataset_scope", "ecnu")
            sql = validate_readonly_sql(str(args.get("sql", "")))
            con = self._connection(scope)
            wrapped = f"SELECT * FROM ({sql}) AS _sciflow_q LIMIT 10000"
            rel = con.execute(wrapped)
            columns = [d[0] for d in rel.description]
            rows = [dict(zip(columns, r)) for r in rel.fetchall()]
            rec = self._save(
                kind="query_result", rel=f"{run_id}/query_{rec_nonce(columns, rows)}.json",
                obj={"sql": sql, "dataset_scope": scope, "columns": columns, "row_count": len(rows), "rows": rows},
                producer=actor, metadata={"dataset_scope": scope, "row_count": len(rows)},
            )
            return ToolResult(status="PASS", tool=tool, artifact_id=rec["artifact_id"], summary=f"returned {len(rows)} rows", data={"columns": columns, "row_count": len(rows), "rows": rows})

        if tool == "graph.build":
            scope = args.get("dataset_scope", "ecnu")
            con = self._connection(scope)
            source_graph_id = args.get("source_graph_artifact_id")
            hierarchy_mode = args.get("hierarchy_mode") or None
            hierarchy_sql = args.get("hierarchy_sql")
            if hierarchy_mode not in (None, "group"):
                raise ValueError("hierarchy_mode must be 'group' when provided")
            reused_source = None
            if source_graph_id:
                # Reuse an existing graph artifact exactly (same nodes, edges, weights) so a
                # reorganization/restyle of "the same network" cannot silently change its data.
                src_rec, src_path = self.store.get(str(source_graph_id))
                if src_rec.get("kind") != "graph_data":
                    raise ValueError("source_graph_artifact_id must refer to an existing graph_data artifact")
                src = json.loads(src_path.read_text(encoding="utf-8"))
                src_nodes = [{"id": str(n["id"]), "label": str(n["label"]), "group": str(n.get("group", ""))} for n in src.get("nodes", [])]
                src_edges = [{"source": str(e["source"]), "target": str(e["target"]), "weight": float(e["weight"])} for e in src.get("edges", [])]
                max_nodes = int(args.get("max_nodes", len(src_nodes)))
                if not (2 <= max_nodes <= 300):
                    raise ValueError("max_nodes must be in [2, 300]")
                if len(src_nodes) > max_nodes:
                    raise ValueError(
                        f"SOURCE_GRAPH_TRUNCATION: source graph {src_rec['artifact_id']} has {len(src_nodes)} nodes but "
                        f"max_nodes={max_nodes}; set max_nodes={len(src_nodes)} (<=300) to preserve the exact node/edge set"
                    )
                nodes = src_nodes
                valid_ids = {n["id"] for n in nodes}
                min_weight_arg = args.get("min_weight")
                candidate_edges = [e for e in src_edges if e["source"] != e["target"]]
                if min_weight_arg is not None:
                    mw = float(min_weight_arg)
                    candidate_edges = [e for e in candidate_edges if e["weight"] >= mw]
                edges = [e for e in candidate_edges if e["source"] in valid_ids and e["target"] in valid_ids]
                reused_source = src_rec["artifact_id"]
                node_rows_all = nodes
                nodes_truncated = False
            else:
                node_sql = validate_readonly_sql(str(args.get("node_sql", "")))
                edge_sql = validate_readonly_sql(str(args.get("edge_sql", "")))
                max_nodes = int(args.get("max_nodes", 120))
                if not (2 <= max_nodes <= 300):
                    raise ValueError("max_nodes must be in [2, 300]")
                min_weight = float(args.get("min_weight", 1))
                # Fetch one extra row to detect truncation by max_nodes (generic guard against arbitrary node caps).
                node_rel = con.execute(f"SELECT * FROM ({node_sql}) AS _n LIMIT {max_nodes + 1}")
                ncols = [d[0] for d in node_rel.description]
                node_rows_all = [dict(zip(ncols, r)) for r in node_rel.fetchall()]
                if not {"node_id", "label", "group"}.issubset(ncols):
                    raise ValueError("node_sql must yield node_id, label, group")
                nodes_truncated = len(node_rows_all) > max_nodes
                node_rows = node_rows_all[:max_nodes]
                nodes = [{"id": str(r["node_id"]), "label": str(r["label"]), "group": str(r["group"])} for r in node_rows]
                valid_ids = {n["id"] for n in nodes}
                edge_rel = con.execute(f"SELECT * FROM ({edge_sql}) AS _e LIMIT 50000")
                ecols = [d[0] for d in edge_rel.description]
                edge_rows = [dict(zip(ecols, r)) for r in edge_rel.fetchall()]
                if not {"source", "target", "weight"}.issubset(ecols):
                    raise ValueError("edge_sql must yield source, target, weight")
                candidate_edges = [
                    {"source": str(r["source"]), "target": str(r["target"]), "weight": float(r["weight"])}
                    for r in edge_rows
                    if float(r["weight"]) >= min_weight and str(r["source"]) != str(r["target"])
                ]
                edges = [e for e in candidate_edges if e["source"] in valid_ids and e["target"] in valid_ids]
            edges_dropped_by_node_filter = len(candidate_edges) - len(edges)
            hierarchy: list[dict[str, Any]] = []
            hierarchy_dropped = 0
            if hierarchy_sql:
                hrel = con.execute(f"SELECT * FROM ({hierarchy_sql}) AS _h LIMIT 1000")
                hcols = [d[0] for d in hrel.description]
                hrows = [dict(zip(hcols, r)) for r in hrel.fetchall()]
                if not {"node_id", "parent", "level"}.issubset(hcols):
                    raise ValueError("hierarchy_sql must yield node_id, parent, level")
                by_id = {
                    str(r["node_id"]): {"node_id": str(r["node_id"]), "parent": str(r["parent"]), "level": int(r["level"])}
                    for r in hrows
                }
                # Keep the leaf rows plus every referenced ancestor (root/group rows) so the hierarchy is a closed tree.
                keep_ids = set(valid_ids)
                changed = True
                while changed:
                    changed = False
                    for nid in list(keep_ids):
                        row = by_id.get(nid)
                        if row is not None and row["parent"] and row["parent"] not in keep_ids:
                            keep_ids.add(row["parent"])
                            changed = True
                hierarchy = [row for row in by_id.values() if row["node_id"] in keep_ids]
                hierarchy_dropped = len(hrows) - len(hierarchy)
            elif hierarchy_mode == "group":
                groups = list(dict.fromkeys(n["group"] for n in nodes))
                hierarchy = (
                    [{"node_id": "root", "parent": "", "level": 0}]
                    + [{"node_id": f"group:{g}", "parent": "root", "level": 1} for g in groups]
                    + [{"node_id": n["id"], "parent": f"group:{n['group']}", "level": 2} for n in nodes]
                )
            graph_stats = {
                "node_rows_returned": len(node_rows_all),
                "max_nodes": max_nodes,
                "nodes_truncated": nodes_truncated,
                "nodes_kept": len(nodes),
                "candidate_edges": len(candidate_edges),
                "edges_kept": len(edges),
                "edges_dropped_by_node_filter": edges_dropped_by_node_filter,
                "hierarchy_rows_dropped": hierarchy_dropped,
                "reused_source_graph_artifact_id": reused_source,
                "hierarchy_mode": hierarchy_mode,
            }
            graph = {"node_count": len(nodes), "edge_count": len(edges), "nodes": nodes, "edges": edges, "hierarchy": hierarchy}
            rec = self._save(
                kind="graph_data", rel=f"{run_id}/graph_{rec_nonce(nodes, edges)}.json", obj=graph, producer=actor,
                metadata={
                    "node_count": len(nodes), "edge_count": len(edges), "hierarchy_edges": len(hierarchy),
                    "graph_stats": graph_stats,
                    "reused_source_graph_artifact_id": reused_source,
                    "hierarchy_mode": hierarchy_mode,
                },
                parent_ids=[reused_source] if reused_source else [],
            )
            return ToolResult(status="PASS", tool=tool, artifact_id=rec["artifact_id"], summary=f"graph: {len(nodes)} nodes, {len(edges)} edges, {len(hierarchy)} hierarchy links", data={**graph, "graph_stats": graph_stats})

        if tool == "viz.publish":
            engine = args.get("engine", "html_standalone")
            title = str(args.get("title", "Visualization"))
            content = args.get("content")
            if engine == "html_standalone":
                html = str(content or "")
                data_ids = args.get("data_artifact_ids") or []
                viz_meta_extra: dict[str, Any] = {}
                if "__SCIFLOW_DATA__" in html:
                    for aid in data_ids:
                        try:
                            rec_d, path_d = self.store.get(str(aid))
                        except KeyError:
                            continue
                        if rec_d.get("kind") == "graph_data":
                            graph_obj = json.loads(path_d.read_text(encoding="utf-8"))
                            payload = json.dumps({
                                "nodes": graph_obj.get("nodes", []),
                                "edges": graph_obj.get("edges", []),
                                "hierarchy": graph_obj.get("hierarchy", []),
                            }, ensure_ascii=False, separators=(",", ":"))
                            html = html.replace("__SCIFLOW_DATA__", payload)
                            viz_meta_extra["injected_graph_artifact_id"] = rec_d["artifact_id"]
                            break
                    if "injected_graph_artifact_id" not in viz_meta_extra:
                        raise ValueError("HTML uses __SCIFLOW_DATA__ but data_artifact_ids contains no graph_data artifact")
                if not html.strip() or len(html.encode("utf-8")) > MAX_HTML_BYTES:
                    raise ValueError("invalid or oversized HTML content")
                if _FORBIDDEN_HTML.search(html):
                    raise ValueError("HTML contains forbidden external/network/navigation constructs")
                if "sciflow-visual" not in html:
                    raise ValueError("HTML must contain a 'sciflow-visual' root element")
                viz_meta_extra.update(validate_html_against_graph(html, self.store, data_ids))
                viz_meta_extra.update(validate_html_data_provenance(html, self.store, data_ids))
                libs = args.get("libs") or []
                lib_scripts = []
                for lib in libs:
                    if lib not in LIBRARY_CATALOG:
                        raise ValueError(f"unknown versioned library: {lib}")
                    lib_scripts.append("<script>" + LIBRARY_CATALOG[lib].read_text(encoding="utf-8") + "</script>")
                wrapped = (
                    "<!doctype html><html><head><meta charset='utf-8'>" + CSP_META
                    + "<style>html,body{margin:0;padding:0;background:#fff;color:#111;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif}</style>"
                    + "".join(lib_scripts)
                    + "</head><body>" + html + "</body></html>"
                )
                meta = {"title": title, "engine": engine, "libs": libs, "required_interactions": args.get("required_interactions", []), "explanation": args.get("explanation", "")}
                meta.update(viz_meta_extra)
                rec = self._save(kind="visualization", rel=f"{run_id}/viz_{rec_nonce(title, wrapped)}.html", obj=wrapped.encode("utf-8"), producer=actor, content_type="text/html", parent_ids=data_ids, metadata=meta)
            elif engine == "vega_lite":
                if not isinstance(content, dict) or "mark" not in content:
                    raise ValueError("Vega-Lite spec must be an object with 'mark'")
                spec = json.dumps(content, ensure_ascii=False)
                if len(spec.encode("utf-8")) > MAX_HTML_BYTES:
                    raise ValueError("Vega-Lite spec too large")
                html = (
                    "<!doctype html><html><head><meta charset='utf-8'>" + CSP_META
                    + "</head><body><div id='sciflow-visual'><pre id='spec' style='display:none'>" + spec.replace("</", "<\\/") + "</pre>"
                    + "<div id='chart'></div></div><script>"
                    + "const spec=JSON.parse(document.getElementById('spec').textContent);"
                    + "document.getElementById('chart').textContent=JSON.stringify(spec,null,2);"
                    + "</script></body></html>"
                )
                rec = self._save(kind="visualization", rel=f"{run_id}/viz_{rec_nonce(title, html)}.html", obj=html.encode("utf-8"), producer=actor, content_type="text/html", parent_ids=args.get("data_artifact_ids") or [], metadata={"title": title, "engine": engine, "required_interactions": args.get("required_interactions", []), "explanation": args.get("explanation", "")})
                # NOTE: vega_lite engine stores a validated spec preview; interactive HTML engine is the primary renderer.
            else:
                raise ValueError(f"unsupported visualization engine: {engine}")
            return ToolResult(status="PASS", tool=tool, artifact_id=rec["artifact_id"], summary=f"published {engine} visualization '{title}'", data={"artifact_id": rec["artifact_id"], "engine": engine, "title": title})

        if tool == "artifact.inspect":
            aid = str(args.get("artifact_id", ""))
            rec, path = self.store.get(aid)
            return ToolResult(status="PASS", tool=tool, artifact_id=aid, summary=f"inspected {rec['kind']}", data={"record": rec, "exists": path.exists()})

        if tool == "code.execute_untrusted":
            if not self.settings.arbitrary_code_execution_enabled:
                self.logger.emit(
                    run_id=run_id, stage_id=stage_id, event_type="tool.execution_blocked",
                    actor=actor, action=tool, status="BLOCKED", attempt=1,
                    error_code="SANDBOX_UNAVAILABLE",
                    error_message="arbitrary generated code execution disabled: no verified isolated runtime",
                )
                return ToolResult(status="BLOCKED", tool=tool, error_code="SANDBOX_UNAVAILABLE", error_message="no verified isolated runtime; use catalog tools and declarative visualization specs")
            raise RuntimeError("container_verified mode requires an approved isolated runner implementation")

        raise ValueError(f"unknown tool: {tool}")


def rec_nonce(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:12]
