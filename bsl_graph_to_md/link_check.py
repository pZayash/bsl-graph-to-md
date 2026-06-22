"""Link-integrity check: find wikilinks `[[FQN]]` whose target .md is missing,
and grounding check: find `[[FQN#anchor]]` whose target exists but lacks a
`## anchor` heading (an ungrounded edge — a call/handler to a method that does
not actually exist in the target module).

Scans an already-generated corpus (no regeneration). Target resolution is
file-level (`Тип.Имя.md` exists). Anchor grounding is heading-level and
case-insensitive (1C identifiers are case-insensitive).
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

# `[[fqn]]` or `[[fqn#anchor]]`; capture fqn (group 1) and optional anchor (group 2).
# FQN/anchor are word chars (incl. Cyrillic via \w) and dots — this deliberately
# refuses to match across spaces/quotes/newlines, so a stray `[[` inside a code
# block cannot pair with a distant `]]` and capture a garbage span.
_WIKILINK_RE = re.compile(r"\[\[([\w.]+)(?:#([\w.]+))?\]\]")

# Generated bookkeeping files — not link targets.
_SKIP_STEMS = {"_meta", "_meta.run", "_errors", "_unresolved", "_ungrounded"}

# Heading of the derived backlink section appended by graph.write_backlinks.
# Its links are computed from the graph, not authored source edges, so they are
# stripped before scanning to keep the graph/grounding free of feedback edges.
BACKLINK_HEADING = "## Входящие вызовы"


def _strip_backlinks(text: str) -> str:
    """Drop a derived backlink section (from its heading to EOF)."""
    marker = "\n" + BACKLINK_HEADING
    idx = text.find(marker)
    if idx != -1:
        return text[:idx]
    if text.startswith(BACKLINK_HEADING):
        return ""
    return text


def _strip_code_fences(text: str) -> str:
    """Drop fenced code blocks (```…```). Procedure bodies are copied verbatim,
    so a `[[…]]`-looking token in BSL source/comments is not a navigation link
    and must not be validated."""
    out: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(line)
    return "\n".join(out)


def _headings(text: str) -> set[str]:
    """Casefolded `## ` heading texts of a (fence-stripped) md document."""
    out: set[str] = set()
    for line in text.splitlines():
        if line.startswith("## "):
            out.add(line[3:].strip().casefold())
    return out


@dataclass
class LinkReport:
    md_files: int = 0
    total_links: int = 0
    unique_targets: int = 0
    dangling_targets: int = 0
    dangling_occurrences: int = 0
    # dangling fqn → (occurrences, first source file stem)
    dangling: dict[str, tuple[int, str]] = field(default_factory=dict)
    # type prefix (first dotted segment) → dangling occurrences
    by_prefix: dict[str, int] = field(default_factory=dict)
    # anchor grounding: links whose target exists but lacks the `## anchor` heading
    anchor_links: int = 0           # total links that carry a #anchor
    ungrounded_anchors: int = 0     # distinct "fqn#anchor" that are ungrounded
    ungrounded_occurrences: int = 0
    # "fqn#anchor" → (occurrences, first source file stem)
    ungrounded: dict[str, tuple[int, str]] = field(default_factory=dict)


@dataclass
class ScanResult:
    """Raw wikilink scan of a generated corpus, shared by link-checking and
    graph-building so the corpus is read once.

    `existing`  — stems of real `.md` targets (bookkeeping files excluded).
    `headings`  — stem → casefolded `## ` heading texts (for anchor grounding).
    `refs`      — every wikilink as (target_fqn, anchor|None, source_stem),
                  collected from fence-stripped text.
    """

    existing: set[str] = field(default_factory=set)
    headings: dict[str, set[str]] = field(default_factory=dict)
    refs: list[tuple[str, str | None, str]] = field(default_factory=list)


def scan_links(out_dir: Path) -> ScanResult:
    """Read every `.md` once and extract existing stems, headings, and wikilink
    references. The single read pass behind both `check_links` and the graph
    builder."""
    result = ScanResult()
    for p in sorted(out_dir.glob("*.md")):
        if p.stem in _SKIP_STEMS:
            continue
        result.existing.add(p.stem)
        text = _strip_code_fences(_strip_backlinks(p.read_text(encoding="utf-8")))
        result.headings[p.stem] = _headings(text)
        for m in _WIKILINK_RE.finditer(text):
            fqn = m.group(1).strip()
            if not fqn:
                continue
            result.refs.append((fqn, m.group(2), p.stem))
    return result


def check_links(out_dir: Path) -> LinkReport:
    scan = scan_links(out_dir)
    existing = scan.existing
    headings = scan.headings
    refs = scan.refs
    md_files = sorted(existing)

    targets_seen: set[str] = set()
    dangling_count: dict[str, int] = defaultdict(int)
    dangling_first: dict[str, str] = {}
    ungrounded_count: dict[str, int] = defaultdict(int)
    ungrounded_first: dict[str, str] = {}
    total_links = 0
    anchor_links = 0

    for fqn, anchor, src in refs:
        total_links += 1
        targets_seen.add(fqn)
        if fqn not in existing:
            dangling_count[fqn] += 1
            dangling_first.setdefault(fqn, src)
            continue
        if anchor is None:
            continue
        anchor_links += 1
        if anchor.casefold() not in headings.get(fqn, ()):
            key = f"{fqn}#{anchor}"
            ungrounded_count[key] += 1
            ungrounded_first.setdefault(key, src)

    by_prefix: dict[str, int] = defaultdict(int)
    dangling: dict[str, tuple[int, str]] = {}
    occurrences = 0
    for fqn, cnt in dangling_count.items():
        dangling[fqn] = (cnt, dangling_first[fqn])
        occurrences += cnt
        prefix = fqn.split(".", 1)[0]
        by_prefix[prefix] += cnt

    ungrounded: dict[str, tuple[int, str]] = {}
    ung_occ = 0
    for key, cnt in ungrounded_count.items():
        ungrounded[key] = (cnt, ungrounded_first[key])
        ung_occ += cnt

    return LinkReport(
        md_files=len(md_files),
        total_links=total_links,
        unique_targets=len(targets_seen),
        dangling_targets=len(dangling_count),
        dangling_occurrences=occurrences,
        dangling=dangling,
        by_prefix=dict(by_prefix),
        anchor_links=anchor_links,
        ungrounded_anchors=len(ungrounded_count),
        ungrounded_occurrences=ung_occ,
        ungrounded=ungrounded,
    )


def write_unresolved_log(out_dir: Path, report: LinkReport) -> None:
    """Write _unresolved.log (target<TAB>occurrences<TAB>sample-source), or remove
    it when there are no dangling links."""
    log_path = out_dir / "_unresolved.log"
    if not report.dangling:
        if log_path.exists():
            log_path.unlink()
        return
    lines = [
        f"{fqn}\t{cnt}\t{src}"
        for fqn, (cnt, src) in sorted(
            report.dangling.items(), key=lambda kv: (-kv[1][0], kv[0])
        )
    ]
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_ungrounded_log(out_dir: Path, report: LinkReport) -> None:
    """Write _ungrounded.log (fqn#anchor<TAB>occurrences<TAB>sample-source) for
    edges whose target exists but lacks the referenced method heading, or remove
    it when every anchor is grounded."""
    log_path = out_dir / "_ungrounded.log"
    if not report.ungrounded:
        if log_path.exists():
            log_path.unlink()
        return
    lines = [
        f"{key}\t{cnt}\t{src}"
        for key, (cnt, src) in sorted(
            report.ungrounded.items(), key=lambda kv: (-kv[1][0], kv[0])
        )
    ]
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
