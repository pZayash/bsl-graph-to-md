"""Emit Markdown for BSL modules and metadata objects."""

from __future__ import annotations

from bsl_graph_to_md.bsl_parser import Procedure
from bsl_graph_to_md.form_parser import DynamicListSource, FormEvent
from bsl_graph_to_md.meta_parser import ObjectMeta


def emit_module_md(
    fqn: str,
    source_rel: str,
    procs: list[Procedure],
    module_index: dict[str, str],
    form_events: list[FormEvent] | None = None,
    list_sources: list[DynamicListSource] | None = None,
) -> str:
    """Produce full .md content for one BSL module."""
    lines: list[str] = [
        "---",
        f"fqn: {fqn}",
        f"title: {fqn}",
        f"source: {source_rel}",
        "---",
        "",
        f"# {fqn}",
        "",
    ]

    for proc in procs:
        lines.append(f"## {proc.name}")
        lines.append("")
        lines.append("```bsl")
        lines.append(proc.full_text.rstrip())
        lines.append("```")
        lines.append("")
        if proc.calls:
            links = ", ".join(
                f"[[{module_index[mod]}#{pname}]]"
                for mod, pname in proc.calls
            )
            lines.append(f"**Вызовы:** {links}")
            lines.append("")
        if proc.query_tables:
            tables = ", ".join(f"[[{t}]]" for t in proc.query_tables)
            lines.append(f"**Таблицы запросов:** {tables}")
            lines.append("")

    if form_events:
        lines.append("## События формы")
        lines.append("")
        lines.append("| Элемент | Событие | Обработчик |")
        lines.append("|---------|---------|------------|")
        for ev in form_events:
            lines.append(
                f"| {ev.element_name} | {ev.event_name} | [[{fqn}#{ev.proc_name}]] |"
            )
        lines.append("")

    if list_sources:
        lines.append("## Источники списков")
        lines.append("")
        lines.append("| Список | Основная таблица | Таблицы запроса |")
        lines.append("|--------|------------------|-----------------|")
        for src in list_sources:
            main = f"[[{src.main_table}]]" if src.main_table else ""
            qt = ", ".join(f"[[{t}]]" for t in src.query_tables)
            lines.append(f"| {src.name} | {main} | {qt} |")
        lines.append("")

    return "\n".join(lines) + "\n"


def emit_skd_md(
    fqn: str,
    source_rel: str,
    owner_fqn: str,
    tables: list[str],
) -> str:
    """Produce .md content for one SKD layout (DataCompositionSchema)."""
    lines: list[str] = [
        "---",
        f"fqn: {fqn}",
        f"title: {fqn}",
        f"owner: {owner_fqn}",
        f"source: {source_rel}",
        "---",
        "",
        f"# {fqn}",
        "",
    ]
    if owner_fqn:
        lines.append(f"**Владелец:** [[{owner_fqn}]]")
        lines.append("")
    if tables:
        lines.append("## Таблицы запросов")
        lines.append("")
        for t in tables:
            lines.append(f"- [[{t}]]")
        lines.append("")
    return "\n".join(lines) + "\n"


def emit_object_md(
    fqn: str,
    source_rel: str,
    meta: ObjectMeta,
) -> str:
    """Produce full .md content for one metadata object (attributes + tabular sections)."""
    title = meta.synonym or meta.name
    lines: list[str] = [
        "---",
        f"fqn: {fqn}",
        f"title: {title}",
        f"synonym: {meta.synonym}",
        f"source: {source_rel}",
        "---",
        "",
        f"# {fqn}",
        "",
    ]

    if meta.synonym:
        lines.append(f"**Синоним:** {meta.synonym}")
        lines.append("")

    if meta.attributes:
        lines.append("## Реквизиты")
        lines.append("")
        lines.append("| Имя | Тип | Синоним |")
        lines.append("|-----|-----|---------|")
        for attr in meta.attributes:
            types_str = ", ".join(attr.types) if attr.types else ""
            lines.append(f"| {attr.name} | {types_str} | {attr.synonym} |")
        lines.append("")

    for ts in meta.tabular_sections:
        ts_title = f"{ts.name}" + (f" ({ts.synonym})" if ts.synonym and ts.synonym != ts.name else "")
        lines.append(f"## Табличная часть {ts_title}")
        lines.append("")
        if ts.attributes:
            lines.append("| Имя | Тип | Синоним |")
            lines.append("|-----|-----|---------|")
            for attr in ts.attributes:
                types_str = ", ".join(attr.types) if attr.types else ""
                lines.append(f"| {attr.name} | {types_str} | {attr.synonym} |")
        lines.append("")

    return "\n".join(lines) + "\n"
