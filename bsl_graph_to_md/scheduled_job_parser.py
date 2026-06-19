"""Parse 1C scheduled jobs (conf/ScheduledJobs/*.xml).

A scheduled job is a config-defined call edge: the platform invokes a
common-module method on a timer (MethodName = CommonModule.Module.Method).
This edge does not appear in BSL code, so it is invisible to the call-graph
parser.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from bsl_graph_to_md.meta_parser import _v8_content

_NS_MD = "http://v8.1c.ru/8.3/MDClasses"


@dataclass
class ScheduledJob:
    name: str
    synonym: str
    handler_module: str  # common-module name
    handler_method: str  # method name in that module
    use: bool            # Use flag (job enabled)
    predefined: bool     # Predefined flag


def _split_method(method: str) -> tuple[str, str] | None:
    """`CommonModule.Модуль.Метод` → ("Модуль", "Метод"); None if unexpected."""
    parts = method.strip().split(".")
    if len(parts) != 3 or parts[0] != "CommonModule":
        return None
    return parts[1], parts[2]


def parse_scheduled_job(xml_path: Path) -> ScheduledJob | None:
    """Parse one ScheduledJob XML. Returns None on parse error / bad shape."""
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError:
        return None

    root = tree.getroot()
    if len(root) == 0:
        return None
    props = root[0].find(f"{{{_NS_MD}}}Properties")
    if props is None:
        return None

    name_el = props.find(f"{{{_NS_MD}}}Name")
    name = name_el.text or "" if name_el is not None else ""
    synonym = _v8_content(props.find(f"{{{_NS_MD}}}Synonym"))

    method_el = props.find(f"{{{_NS_MD}}}MethodName")
    split = _split_method(method_el.text or "") if method_el is not None else None
    if split is None:
        return None
    handler_module, handler_method = split

    def _bool(tag: str) -> bool:
        el = props.find(f"{{{_NS_MD}}}{tag}")
        return el is not None and (el.text or "").strip().lower() == "true"

    return ScheduledJob(
        name=name,
        synonym=synonym,
        handler_module=handler_module,
        handler_method=handler_method,
        use=_bool("Use"),
        predefined=_bool("Predefined"),
    )
