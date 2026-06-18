"""Parse 1C managed form XML (Ext/Form.xml) → form event handlers."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from bsl_graph_to_md.query_parser import extract_query_tables, main_table_to_fqn

_NS_LF = "http://v8.1c.ru/8.3/xcf/logform"
_NS_V8 = "http://v8.1c.ru/8.1/data/core"
_FORM_ELEMENT_NAME = "Форма"


@dataclass
class FormEvent:
    element_name: str  # "Форма" for form-level events; element name otherwise
    event_name: str    # e.g. "OnChange", "OnOpen", "OnCreateAtServer"
    proc_name: str     # BSL procedure name in the form module


@dataclass
class DynamicListSource:
    name: str                       # form attribute name (e.g. "Список")
    main_table: str | None          # base-object FQN from MainTable, or None
    query_tables: list[str] = field(default_factory=list)  # FQNs from custom QueryText


def _walk(elem: ET.Element, parent_name: str, results: list[FormEvent]) -> None:
    """Recursively collect events, tracking the containing element name."""
    events_el = elem.find(f"{{{_NS_LF}}}Events")
    if events_el is not None:
        for ev in events_el:
            proc = ev.text
            if proc:
                results.append(
                    FormEvent(
                        element_name=parent_name,
                        event_name=ev.get("name", ""),
                        proc_name=proc,
                    )
                )
    for child in elem:
        name = child.get("name", "")
        _walk(child, name if name else parent_name, results)


def parse_form_events(xml_path: Path) -> list[FormEvent]:
    """
    Parse Form.xml and return all event→procedure bindings.
    Returns empty list on parse error.
    """
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError:
        return []

    results: list[FormEvent] = []
    _walk(tree.getroot(), _FORM_ELEMENT_NAME, results)
    return results


def parse_dynamic_lists(xml_path: Path) -> list[DynamicListSource]:
    """
    Parse Form.xml and return dynamic-list data sources (MainTable + custom
    QueryText table refs). Returns empty list on parse error or no lists.
    """
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError:
        return []

    results: list[DynamicListSource] = []
    for attr in tree.iter(f"{{{_NS_LF}}}Attribute"):
        type_el = attr.find(f"{{{_NS_LF}}}Type/{{{_NS_V8}}}Type")
        if type_el is None or (type_el.text or "").strip() != "cfg:DynamicList":
            continue
        settings = attr.find(f"{{{_NS_LF}}}Settings")
        if settings is None:
            continue
        main_el = settings.find(f"{{{_NS_LF}}}MainTable")
        main_table = main_table_to_fqn(main_el.text or "") if main_el is not None else None
        query_el = settings.find(f"{{{_NS_LF}}}QueryText")
        query_tables = extract_query_tables(query_el.text or "") if query_el is not None else []
        results.append(
            DynamicListSource(
                name=attr.get("name", ""),
                main_table=main_table,
                query_tables=query_tables,
            )
        )
    return results
