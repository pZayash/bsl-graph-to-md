"""Orchestration: walk conf/, parse BSL + metadata XML, emit Markdown."""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from bsl_graph_to_md.bsl_parser import extract_qualified_calls, parse_procedures
from bsl_graph_to_md.emitter import (
    emit_event_subscription_md,
    emit_module_md,
    emit_object_md,
    emit_scheduled_job_md,
    emit_skd_md,
)
from bsl_graph_to_md.event_parser import parse_event_subscription
from bsl_graph_to_md.scheduled_job_parser import parse_scheduled_job
from bsl_graph_to_md.form_parser import parse_dynamic_lists, parse_form_events
from bsl_graph_to_md.fqn import FOLDER_TO_RUTYPE, bsl_path_to_fqn
from bsl_graph_to_md.meta_parser import parse_object_meta
from bsl_graph_to_md.query_parser import extract_query_tables
from bsl_graph_to_md.skd_parser import is_skd_schema, parse_skd_tables

META_VERSION = 5


@dataclass
class RunStats:
    bsl_processed: int = 0
    obj_processed: int = 0
    skd_processed: int = 0
    evt_processed: int = 0
    job_processed: int = 0
    md_created: int = 0
    skipped: int = 0
    errors_count: int = 0
    duration_seconds: float = 0.0


@dataclass
class RunResult:
    stats: RunStats
    exit_code: int = 0
    message: str = ""


def _read_bsl(path: Path) -> str:
    """Read BSL file with encoding detection (utf-8-sig → utf-16 → cp1251)."""
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, ValueError):
            pass
    return raw.decode("cp1251", errors="replace")


def _build_module_index(conf_dir: Path) -> dict[str, str]:
    """Build CommonModule name → FQN index for cross-module call resolution."""
    index: dict[str, str] = {}
    cm_dir = conf_dir / "CommonModules"
    if not cm_dir.is_dir():
        return index
    for obj_dir in sorted(cm_dir.iterdir()):
        if obj_dir.is_dir() and (obj_dir / "Ext" / "Module.bsl").exists():
            index[obj_dir.name] = f"ОбщийМодуль.{obj_dir.name}.Модуль"
    return index


def _build_object_index(conf_dir: Path) -> set[str]:
    """
    Build the set of object FQNs (`{RuType}.{Имя}`) that Pass 2 emits — one per
    `conf/{Папка}/{Объект}.xml`. Used to filter query-table links so only links
    to real objects are written (placeholder/foreign table names are dropped).
    """
    index: set[str] = set()
    for folder, rutype in FOLDER_TO_RUTYPE.items():
        folder_dir = conf_dir / folder
        if not folder_dir.is_dir():
            continue
        for xml_path in folder_dir.glob("*.xml"):
            index.add(f"{rutype}.{xml_path.stem}")
    return index


def _filter_existing(fqns: list[str], object_index: set[str]) -> list[str]:
    return [f for f in fqns if f in object_index]


def _form_xml_for_bsl(bsl_path: Path) -> Path | None:
    """
    Given a form module BSL path (.../Forms/FName/Ext/Form/Module.bsl),
    return the sibling Form.xml path (.../Forms/FName/Ext/Form.xml),
    or None if not a form module.
    """
    # Expected tail: .../Ext/Form/Module.bsl
    if bsl_path.name != "Module.bsl":
        return None
    if bsl_path.parent.name != "Form":
        return None
    ext_dir = bsl_path.parent.parent  # .../Ext/
    candidate = ext_dir / "Form.xml"
    return candidate if candidate.is_file() else None


def _skd_fqns(xml_path: Path, conf_dir: Path) -> tuple[str, str | None] | None:
    """
    Derive (skd_fqn, owner_fqn) for an SKD Template.xml.

    Owned template:  conf/{Folder}/{Object}/Templates/{Name}/Ext/Template.xml
                     → ("{RuType}.{Object}.Макет.{Name}", "{RuType}.{Object}")
    Common template: conf/CommonTemplates/{Name}/Ext/Template.xml
                     → ("ОбщийМакет.{Name}", None)
    Returns None if the path does not match a recognised layout.
    """
    parts = xml_path.relative_to(conf_dir).parts
    # Owned: Folder, Object, "Templates", Name, "Ext", "Template.xml"
    if len(parts) == 6 and parts[2] == "Templates" and parts[4] == "Ext":
        rutype = FOLDER_TO_RUTYPE.get(parts[0])
        if rutype is None:
            return None
        owner = f"{rutype}.{parts[1]}"
        return f"{owner}.Макет.{parts[3]}", owner
    # Common: "CommonTemplates", Name, "Ext", "Template.xml"
    if len(parts) == 4 and parts[0] == "CommonTemplates" and parts[2] == "Ext":
        return f"ОбщийМакет.{parts[1]}", None
    return None


def _out_dir_is_safe(out: Path, clean: bool) -> tuple[bool, str]:
    if not out.exists():
        return True, ""
    entries = list(out.iterdir())
    if not entries:
        return True, ""
    if clean:
        return True, ""
    return False, f"Выходной каталог не пуст: {out}. Укажите --clean для очистки."


def run(
    conf_dir: Path,
    out_dir: Path,
    *,
    clean: bool = False,
) -> RunResult:
    conf_dir = conf_dir.resolve()
    out_dir = out_dir.resolve()

    if not conf_dir.is_dir():
        return RunResult(
            stats=RunStats(),
            exit_code=1,
            message=f"Каталог источника не найден: {conf_dir}",
        )

    ok, msg = _out_dir_is_safe(out_dir, clean)
    if not ok:
        return RunResult(stats=RunStats(), exit_code=1, message=msg)

    if clean and out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()
    module_index = _build_module_index(conf_dir)
    object_index = _build_object_index(conf_dir)
    stats = RunStats()
    errors: list[str] = []

    # Pass 1: BSL modules
    for bsl_path in sorted(conf_dir.rglob("*.bsl")):
        fqn = bsl_path_to_fqn(bsl_path, conf_dir)
        if fqn is None:
            stats.skipped += 1
            continue

        source_rel = str(bsl_path.relative_to(conf_dir.parent)).replace("\\", "/")

        try:
            text = _read_bsl(bsl_path)
        except OSError as exc:
            errors.append(f"{source_rel}\tread\t{exc}")
            stats.errors_count += 1
            continue

        procs = parse_procedures(text)
        for proc in procs:
            proc.calls = extract_qualified_calls(proc.full_text, module_index)
            proc.query_tables = _filter_existing(
                extract_query_tables(proc.full_text), object_index
            )

        # Form events + dynamic-list sources: attach if sibling Form.xml exists
        form_events = None
        list_sources = None
        form_xml = _form_xml_for_bsl(bsl_path)
        if form_xml is not None:
            form_events = parse_form_events(form_xml) or None
            list_sources = parse_dynamic_lists(form_xml) or None
            if list_sources:
                for src in list_sources:
                    src.query_tables = _filter_existing(src.query_tables, object_index)
                    if src.main_table is not None and src.main_table not in object_index:
                        src.main_table = None

        md_content = emit_module_md(
            fqn, source_rel, procs, module_index, form_events, list_sources
        )

        out_path = out_dir / f"{fqn}.md"
        try:
            out_path.write_text(md_content, encoding="utf-8", newline="\n")
        except OSError as exc:
            errors.append(f"{source_rel}\twrite\t{exc}")
            stats.errors_count += 1
            continue

        stats.bsl_processed += 1
        stats.md_created += 1

    # Pass 2: metadata XML objects ({Folder}/{Object}.xml at depth 2 from conf_dir)
    known_folders = set(FOLDER_TO_RUTYPE.keys())
    for folder_dir in sorted(conf_dir.iterdir()):
        if not folder_dir.is_dir():
            continue
        folder_name = folder_dir.name
        rutype = FOLDER_TO_RUTYPE.get(folder_name)
        if rutype is None:
            continue
        for xml_path in sorted(folder_dir.glob("*.xml")):
            obj_name = xml_path.stem
            fqn = f"{rutype}.{obj_name}"
            source_rel = str(xml_path.relative_to(conf_dir.parent)).replace("\\", "/")

            meta = parse_object_meta(xml_path)
            if meta is None:
                stats.skipped += 1
                continue

            if meta.register_records:
                meta.register_records = _filter_existing(
                    meta.register_records, object_index
                )

            md_content = emit_object_md(fqn, source_rel, meta)
            out_path = out_dir / f"{fqn}.md"
            try:
                out_path.write_text(md_content, encoding="utf-8", newline="\n")
            except OSError as exc:
                errors.append(f"{source_rel}\twrite\t{exc}")
                stats.errors_count += 1
                continue

            stats.obj_processed += 1
            stats.md_created += 1

    # Pass 3: SKD layouts (DataCompositionSchema in Template.xml)
    for xml_path in sorted(conf_dir.rglob("Template.xml")):
        fqns = _skd_fqns(xml_path, conf_dir)
        if fqns is None:
            continue
        if not is_skd_schema(xml_path):
            continue
        skd_fqn, owner_fqn = fqns
        source_rel = str(xml_path.relative_to(conf_dir.parent)).replace("\\", "/")

        tables = _filter_existing(parse_skd_tables(xml_path), object_index)
        md_content = emit_skd_md(skd_fqn, source_rel, owner_fqn or "", tables)
        out_path = out_dir / f"{skd_fqn}.md"
        try:
            out_path.write_text(md_content, encoding="utf-8", newline="\n")
        except OSError as exc:
            errors.append(f"{source_rel}\twrite\t{exc}")
            stats.errors_count += 1
            continue

        stats.skd_processed += 1
        stats.md_created += 1

    # Pass 4: event subscriptions (config-defined source → handler edges)
    evt_dir = conf_dir / "EventSubscriptions"
    if evt_dir.is_dir():
        for xml_path in sorted(evt_dir.glob("*.xml")):
            sub = parse_event_subscription(xml_path)
            if sub is None or not sub.name:
                stats.skipped += 1
                continue
            fqn = f"ПодпискаНаСобытие.{sub.name}"
            source_rel = str(xml_path.relative_to(conf_dir.parent)).replace("\\", "/")
            md_content = emit_event_subscription_md(fqn, source_rel, sub)
            out_path = out_dir / f"{fqn}.md"
            try:
                out_path.write_text(md_content, encoding="utf-8", newline="\n")
            except OSError as exc:
                errors.append(f"{source_rel}\twrite\t{exc}")
                stats.errors_count += 1
                continue
            stats.evt_processed += 1
            stats.md_created += 1

    # Pass 5: scheduled jobs (config-defined timer → handler edges)
    job_dir = conf_dir / "ScheduledJobs"
    if job_dir.is_dir():
        for xml_path in sorted(job_dir.glob("*.xml")):
            job = parse_scheduled_job(xml_path)
            if job is None or not job.name:
                stats.skipped += 1
                continue
            fqn = f"РегламентноеЗадание.{job.name}"
            source_rel = str(xml_path.relative_to(conf_dir.parent)).replace("\\", "/")
            handler_exists = job.handler_module in module_index
            md_content = emit_scheduled_job_md(
                fqn, source_rel, job, handler_exists
            )
            out_path = out_dir / f"{fqn}.md"
            try:
                out_path.write_text(md_content, encoding="utf-8", newline="\n")
            except OSError as exc:
                errors.append(f"{source_rel}\twrite\t{exc}")
                stats.errors_count += 1
                continue
            stats.job_processed += 1
            stats.md_created += 1

    stats.duration_seconds = round(time.perf_counter() - started, 3)

    if errors:
        (out_dir / "_errors.log").write_text(
            "\n".join(errors) + "\n", encoding="utf-8"
        )
    elif (out_dir / "_errors.log").exists():
        (out_dir / "_errors.log").unlink()

    _write_meta(out_dir, conf_dir=conf_dir, clean=clean, stats=stats)

    return RunResult(stats=stats, exit_code=0)


def _write_meta(
    out: Path,
    *,
    conf_dir: Path,
    clean: bool,
    stats: RunStats,
) -> None:
    payload = {
        "version": META_VERSION,
        "parameters": {
            "conf_dir": str(conf_dir),
            "out_dir": str(out),
            "clean": clean,
        },
        "statistics": {
            "bsl_processed": stats.bsl_processed,
            "obj_processed": stats.obj_processed,
            "skd_processed": stats.skd_processed,
            "evt_processed": stats.evt_processed,
            "job_processed": stats.job_processed,
            "md_created": stats.md_created,
            "skipped": stats.skipped,
            "errors": stats.errors_count,
        },
    }
    (out / "_meta.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (out / "_meta.run.json").write_text(
        json.dumps(
            {
                "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "duration_seconds": stats.duration_seconds,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
