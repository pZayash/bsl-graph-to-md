"""Link-integrity check: find wikilinks `[[FQN]]` whose target .md is missing.

Scans an already-generated corpus (no regeneration). Resolution is file-level:
a link `[[Тип.Имя#Метод]]` is satisfied if `Тип.Имя.md` exists; the `#Метод`
anchor is not verified here.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

# `[[fqn]]` or `[[fqn#anchor]]`; capture the fqn part only.
# FQN/anchor are word chars (incl. Cyrillic via \w) and dots — this deliberately
# refuses to match across spaces/quotes/newlines, so a stray `[[` inside a code
# block cannot pair with a distant `]]` and capture a garbage span.
_WIKILINK_RE = re.compile(r"\[\[([\w.]+)(?:#[\w.]+)?\]\]")

# Generated bookkeeping files — not link targets.
_SKIP_STEMS = {"_meta", "_meta.run", "_errors", "_unresolved"}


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


def check_links(out_dir: Path) -> LinkReport:
    existing: set[str] = set()
    md_files: list[Path] = []
    for p in out_dir.glob("*.md"):
        if p.stem in _SKIP_STEMS:
            continue
        existing.add(p.stem)
        md_files.append(p)

    targets_seen: set[str] = set()
    dangling_count: dict[str, int] = defaultdict(int)
    dangling_first: dict[str, str] = {}
    total_links = 0

    for p in sorted(md_files):
        text = _strip_code_fences(p.read_text(encoding="utf-8"))
        for m in _WIKILINK_RE.finditer(text):
            fqn = m.group(1).strip()
            if not fqn:
                continue
            total_links += 1
            targets_seen.add(fqn)
            if fqn not in existing:
                dangling_count[fqn] += 1
                dangling_first.setdefault(fqn, p.stem)

    by_prefix: dict[str, int] = defaultdict(int)
    dangling: dict[str, tuple[int, str]] = {}
    occurrences = 0
    for fqn, cnt in dangling_count.items():
        dangling[fqn] = (cnt, dangling_first[fqn])
        occurrences += cnt
        prefix = fqn.split(".", 1)[0]
        by_prefix[prefix] += cnt

    return LinkReport(
        md_files=len(md_files),
        total_links=total_links,
        unique_targets=len(targets_seen),
        dangling_targets=len(dangling_count),
        dangling_occurrences=occurrences,
        dangling=dangling,
        by_prefix=dict(by_prefix),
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
