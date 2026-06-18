"""Parse 1C event subscriptions (conf/EventSubscriptions/*.xml).

An event subscription is a config-defined call edge: a source object's event
(BeforeWrite, OnWrite, …) is dispatched to a common-module handler. This edge
does not appear in BSL code, so it is invisible to the call-graph parser.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from bsl_graph_to_md.meta_parser import _v8_content

_NS_MD = "http://v8.1c.ru/8.3/MDClasses"
_NS_V8 = "http://v8.1c.ru/8.1/data/core"

# Source type base (suffix-agnostic: Object / Manager / RecordSet / ValueManager …)
# → Russian metatype. Order is irrelevant; matched by exact base word.
_SOURCE_BASE_TO_RUTYPE: dict[str, str] = {
    "Catalog": "Справочник",
    "Document": "Документ",
    "Constant": "Константа",
    "InformationRegister": "РегистрСведений",
    "AccumulationRegister": "РегистрНакопления",
    "AccountingRegister": "РегистрБухгалтерии",
    "CalculationRegister": "РегистрРасчета",
    "ChartOfCharacteristicTypes": "ПланВидовХарактеристик",
    "ChartOfCalculationTypes": "ПланВидовРасчета",
    "ChartOfAccounts": "ПланСчетов",
    "BusinessProcess": "БизнесПроцесс",
    "Task": "Задача",
    "ExchangePlan": "ПланОбмена",
    "DataProcessor": "Обработка",
    "Report": "Отчет",
    "DefinedType": "ОпределяемыйТип",
}

# Longest bases first so e.g. "ChartOfCharacteristicTypes" wins over a prefix.
_SOURCE_RE = re.compile(
    r"cfg:("
    + "|".join(sorted(_SOURCE_BASE_TO_RUTYPE, key=len, reverse=True))
    + r")\w*\.(.+)$"
)


@dataclass
class EventSubscription:
    name: str
    synonym: str
    event: str                       # English event name, e.g. "BeforeWrite"
    handler_module: str              # common-module name
    handler_method: str              # method name in that module
    sources: list[str] = field(default_factory=list)  # source FQNs (Тип.Имя)


def _source_type_to_fqn(type_str: str) -> str | None:
    """`cfg:CatalogObject.ВидыДоходов` → `Справочник.ВидыДоходов`; None if unknown."""
    m = _SOURCE_RE.match(type_str.strip())
    if not m:
        return None
    return f"{_SOURCE_BASE_TO_RUTYPE[m.group(1)]}.{m.group(2)}"


def _split_handler(handler: str) -> tuple[str, str] | None:
    """`CommonModule.Модуль.Метод` → ("Модуль", "Метод"); None if unexpected."""
    parts = handler.strip().split(".")
    if len(parts) != 3 or parts[0] != "CommonModule":
        return None
    return parts[1], parts[2]


def parse_event_subscription(xml_path: Path) -> EventSubscription | None:
    """Parse one EventSubscription XML. Returns None on parse error / bad shape."""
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

    event_el = props.find(f"{{{_NS_MD}}}Event")
    event = event_el.text or "" if event_el is not None else ""

    handler_el = props.find(f"{{{_NS_MD}}}Handler")
    split = _split_handler(handler_el.text or "") if handler_el is not None else None
    if split is None:
        return None
    handler_module, handler_method = split

    sources: list[str] = []
    seen: set[str] = set()
    source_el = props.find(f"{{{_NS_MD}}}Source")
    if source_el is not None:
        for t in source_el.findall(f"{{{_NS_V8}}}Type"):
            fqn = _source_type_to_fqn(t.text or "")
            if fqn and fqn not in seen:
                seen.add(fqn)
                sources.append(fqn)

    return EventSubscription(
        name=name,
        synonym=synonym,
        event=event,
        handler_module=handler_module,
        handler_method=handler_method,
        sources=sources,
    )
