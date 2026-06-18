"""Parse SKD layout XML (DataCompositionSchema) → query table references."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from bsl_graph_to_md.query_parser import extract_query_tables

_NS_DCS = "http://v8.1c.ru/8.1/data-composition-system/schema"


def is_skd_schema(xml_path: Path) -> bool:
    """Cheap check: root element is DataCompositionSchema."""
    try:
        for _, elem in ET.iterparse(xml_path, events=("start",)):
            return elem.tag == f"{{{_NS_DCS}}}DataCompositionSchema"
    except ET.ParseError:
        return False
    return False


def parse_skd_tables(xml_path: Path) -> list[str]:
    """
    Parse a DataCompositionSchema XML and return distinct table FQNs referenced
    across all <query> elements (DataSetQuery datasets). Empty on parse error.
    """
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError:
        return []

    seen: set[str] = set()
    result: list[str] = []
    for q in tree.iter(f"{{{_NS_DCS}}}query"):
        for fqn in extract_query_tables(q.text or ""):
            if fqn not in seen:
                seen.add(fqn)
                result.append(fqn)
    return result
