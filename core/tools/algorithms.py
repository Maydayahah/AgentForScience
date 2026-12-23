"""Versioned, generic algorithm and library catalog for agent discovery.

This is documentation of available capabilities, NOT a workflow or query-to-chart mapping.
Agents choose algorithms dynamically based on user intent and data shape.
"""

from __future__ import annotations

ALGORITHM_CATALOG_VERSION = "1.0"

ALGORITHMS: list[dict[str, str]] = [
    {
        "id": "statistical_aggregation",
        "name": "SQL aggregation / binning / correlation / regression",
        "library": "DuckDB SQL (read-only)",
        "suitable_for": "grouped summaries, time series, distributions, relationships, uncertainty estimates",
        "notes": "single SELECT/WITH statement; max 10,000 returned rows; no external file reads",
    },
    {
        "id": "force_directed_layout",
        "name": "Force-directed graph layout",
        "library": "d3@7.9.0 (d3.forceSimulation, forceLink, forceManyBody, forceCollide, forceCenter)",
        "suitable_for": "node-link networks where local cluster structure and connectivity are the focus",
        "notes": "deterministic seed by sorting nodes/edges before simulation; encode node attributes by color/size; hover/click/drag interactions",
    },
    {
        "id": "hierarchical_edge_bundling",
        "name": "Hierarchical edge bundling",
        "library": "d3@7.9.0 (d3.cluster, d3.lineRadial().curve(d3.curveBundle.beta(...)))",
        "suitable_for": "reducing edge clutter in networks with a real documented hierarchy",
        "notes": "requires a genuine hierarchy mapping node_id -> parent -> level; bundle paths through least common ancestors; not plain curved links",
    },
    {
        "id": "radial_or_matrix_layout",
        "name": "Radial dendrogram / adjacency matrix / arc diagram",
        "library": "d3@7.9.0",
        "suitable_for": "dense graphs or hierarchy-focused views",
        "notes": "choose when node/edge density makes force layouts unreadable",
    },
    {
        "id": "mark_based_charts",
        "name": "Mark-based statistical charts (bars, lines, scatter, histogram, heatmap, Sankey)",
        "library": "inline SVG + d3@7.9.0 scales/axes/shapes",
        "suitable_for": "quantitative comparisons, temporal trends, distributions, two-dimensional matrices, flows",
        "notes": "embed all data inline; provide hover tooltips and filtering/selection",
    },
]

LIBRARY_CATALOG: dict[str, str] = {
    "d3@7.9.0": "inline vendored d3.v7.9.0.min.js (no network)",
    "inline-svg": "browser SVG DOM (no external libraries)",
    "duckdb-sql": "read-only DuckDB query engine",
}
