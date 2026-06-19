"""Regex-based BSL parser: procedures, functions, cross-module calls."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Matches start of procedure/function definition line
_PROC_DEF_RE = re.compile(
    r"^(?:Асинх\s+)?(?:Процедура|Функция)\s+([А-Яа-яЁёA-Za-z_]\w*)\s*\(",
    re.IGNORECASE,
)

# Matches procedure/function end keyword
_END_RE = re.compile(r"^(?:КонецПроцедуры|КонецФункции)\b", re.IGNORECASE)

# Qualified call: ModuleName.ProcName(
# The negative lookbehind `(?<![\w.])` requires ModuleName to be the HEAD of the
# access chain — not preceded by a dot. This rejects manager/object method calls
# like `Справочники.Пользователи.ПустаяСсылка()`, where `Пользователи` is a
# catalog manager (not the common module of the same name) and `ПустаяСсылка` is
# a platform method, not a module procedure.
_QUALIFIED_CALL_RE = re.compile(
    r"(?<![\w.])([А-Яа-яЁёA-Za-z_]\w*)\.([А-Яа-яЁёA-Za-z_]\w*)\s*\(",
)


@dataclass
class Procedure:
    name: str
    full_text: str  # from declaration to end keyword inclusive
    calls: list[tuple[str, str]] = field(default_factory=list)  # (module_name, proc_name)
    query_tables: list[str] = field(default_factory=list)  # FQNs referenced in query text


def parse_procedures(text: str) -> list[Procedure]:
    """Extract all procedures/functions from BSL source text."""
    lines = text.splitlines(keepends=True)
    procs: list[Procedure] = []
    i = 0
    while i < len(lines):
        m = _PROC_DEF_RE.match(lines[i].lstrip())
        if m:
            name = m.group(1)
            body: list[str] = [lines[i]]
            i += 1
            while i < len(lines):
                body.append(lines[i])
                if _END_RE.match(lines[i].lstrip()):
                    break
                i += 1
            procs.append(Procedure(name=name, full_text="".join(body)))
        i += 1
    return procs


def extract_qualified_calls(
    text: str,
    module_index: dict[str, str],
) -> list[tuple[str, str]]:
    """
    Extract cross-module calls resolved against module_index.

    Only includes calls where the module prefix is a known module name.
    Deduplicates: each (module, proc) pair appears at most once.
    Returns list of (module_name, proc_name) tuples.
    """
    seen: set[tuple[str, str]] = set()
    result: list[tuple[str, str]] = []
    for m in _QUALIFIED_CALL_RE.finditer(text):
        mod_name = m.group(1)
        proc_name = m.group(2)
        if mod_name in module_index:
            key = (mod_name, proc_name)
            if key not in seen:
                seen.add(key)
                result.append(key)
    return result
