"""Structural query layer over the generated Markdown corpus.

The emitter writes one `.md` per node with `[[FQN]]`/`[[FQN#метод]]` wikilinks
encoding directed edges. This module reuses the link-scan from
[link_check.scan_links] to build a sidecar directed graph (`_graph.jsonl`) and
answer structural queries qmd cannot: cycle-safe multi-hop reverse dependencies
(blast radius), minimal change-set (boundary), and tiered name search.

Edges are kept at module level (the `#анкор` is dropped for traversal but
preserved per-edge in the sidecar). Only edges whose target is a real node are
kept — dangling targets are already reported by the grounding oracle.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from bsl_graph_to_md.link_check import (
    BACKLINK_HEADING,
    _strip_backlinks,
    scan_links,
)

GRAPH_FILE = "_graph.jsonl"


@dataclass
class Graph:
    nodes: set[str] = field(default_factory=set)
    # module-level adjacency (anchors dropped) for traversal
    edges_from: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    edges_to: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # full edges with anchor detail, for the sidecar / inspection
    edges: list[tuple[str, str, str | None]] = field(default_factory=list)


def build_graph(out_dir: Path) -> Graph:
    """Build the directed graph from the generated corpus (single read pass)."""
    scan = scan_links(out_dir)
    g = Graph(nodes=set(scan.existing))
    seen: set[tuple[str, str, str | None]] = set()
    for dst, anchor, src in scan.refs:
        if dst not in g.nodes or src == dst:
            continue  # drop dangling and self-loops
        g.edges_from[src].add(dst)
        g.edges_to[dst].add(src)
        key = (src, dst, anchor)
        if key not in seen:
            seen.add(key)
            g.edges.append(key)
    return g


def write_graph(out_dir: Path, graph: Graph) -> None:
    """Serialise to `_graph.jsonl`: one node/edge fact per line."""
    lines: list[str] = [
        json.dumps({"node": n}, ensure_ascii=False) for n in sorted(graph.nodes)
    ]
    for src, dst, anchor in sorted(graph.edges):
        lines.append(
            json.dumps(
                {"src": src, "dst": dst, "anchor": anchor}, ensure_ascii=False
            )
        )
    (out_dir / GRAPH_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_graph(out_dir: Path) -> Graph:
    """Load the graph from `_graph.jsonl` without re-reading the whole corpus."""
    path = out_dir / GRAPH_FILE
    g = Graph()
    if not path.is_file():
        return g
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rec = json.loads(line)
        if "node" in rec:
            g.nodes.add(rec["node"])
        else:
            src, dst, anchor = rec["src"], rec["dst"], rec.get("anchor")
            g.edges_from[src].add(dst)
            g.edges_to[dst].add(src)
            g.edges.append((src, dst, anchor))
    return g


# --- traversal --------------------------------------------------------------


def _walk(
    adjacency: dict[str, set[str]], start: str, max_depth: int
) -> list[tuple[str, int, bool]]:
    """Breadth-first walk from `start` over `adjacency`. Returns (node, depth,
    is_cycle) excluding the start node itself. `is_cycle` flags a node already
    visited via a shorter/equal path (the edge revisits the visited set)."""
    visited: set[str] = {start}
    out: list[tuple[str, int, bool]] = []
    frontier = [start]
    depth = 1
    while frontier and depth <= max_depth:
        nxt: list[str] = []
        for node in frontier:
            for neighbour in sorted(adjacency.get(node, ())):
                if neighbour in visited:
                    out.append((neighbour, depth, True))
                    continue
                visited.add(neighbour)
                out.append((neighbour, depth, False))
                nxt.append(neighbour)
        frontier = nxt
        depth += 1
    return out


def deps(graph: Graph, node: str, depth: int = 2) -> list[tuple[str, int, bool]]:
    return _walk(graph.edges_from, node, depth)


def rdeps(graph: Graph, node: str, depth: int = 2) -> list[tuple[str, int, bool]]:
    return _walk(graph.edges_to, node, depth)


def boundary(graph: Graph, node: str) -> tuple[list[str], list[str]]:
    """Minimal change-set: (direct deps, direct reverse-deps) of `node`."""
    return (
        sorted(graph.edges_from.get(node, set())),
        sorted(graph.edges_to.get(node, set())),
    )


# --- search -----------------------------------------------------------------


def search(graph: Graph, pattern: str) -> list[str]:
    """Tiered resolution: exact stem → substring → casefold substring. Returns
    matches (possibly empty). 1C identifiers are case-insensitive and Cyrillic,
    so the casefold fallback matters."""
    if pattern in graph.nodes:
        return [pattern]
    substr = sorted(n for n in graph.nodes if pattern in n)
    if substr:
        return substr
    low = pattern.casefold()
    return sorted(n for n in graph.nodes if low in n.casefold())


def write_backlinks(out_dir: Path, graph: Graph) -> int:
    """Append a `## Входящие вызовы` section to each node's `.md`, listing the
    nodes that link to it (depth-1 blast radius inline). Idempotent: an existing
    backlink section is replaced. Returns the number of files touched.

    All listed sources are real nodes, so every emitted `[[…]]` is grounded —
    the section adds no anchors and cannot dangle."""
    touched = 0
    for node in sorted(graph.edges_to):
        callers = sorted(graph.edges_to[node])
        if not callers:
            continue
        path = out_dir / f"{node}.md"
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        body = _strip_backlinks(text).rstrip("\n")
        section = BACKLINK_HEADING + "\n\n" + "\n".join(
            f"- [[{c}]]" for c in callers
        )
        path.write_text(body + "\n\n" + section + "\n", encoding="utf-8")
        touched += 1
    return touched


def suggestions(graph: Graph, pattern: str, limit: int = 5) -> list[str]:
    """Closest node names for a no-match, by shared casefolded token/substring."""
    low = pattern.casefold()
    # progressively shorter prefixes of the pattern until something matches
    for cut in range(len(low), 1, -1):
        frag = low[:cut]
        hits = sorted(n for n in graph.nodes if frag in n.casefold())
        if hits:
            return hits[:limit]
    return []
