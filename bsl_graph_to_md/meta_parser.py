"""Parse 1C metadata XML (conf/{Folder}/{Object}.xml) → ObjectMeta."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

# Namespace URIs used in metadata XML
_NS_MD = "http://v8.1c.ru/8.3/MDClasses"
_NS_V8 = "http://v8.1c.ru/8.1/data/core"
_NS_XR = "http://v8.1c.ru/8.3/xcf/readable"  # MDObjectRef items (RegisterRecords)

# RegisterRecords item base type → Russian metatype (document movements).
# Only register kinds are valid movement targets.
_REGISTER_BASE_TO_RUTYPE: dict[str, str] = {
    "AccumulationRegister": "РегистрНакопления",
    "InformationRegister": "РегистрСведений",
    "AccountingRegister": "РегистрБухгалтерии",
    "CalculationRegister": "РегистрРасчета",
}

# cfg:TypeKind → Russian metadata type name
_CFG_TO_RUTYPE: dict[str, str] = {
    "CatalogRef": "Справочник",
    "DocumentRef": "Документ",
    "EnumRef": "Перечисление",
    "ChartOfAccountsRef": "ПланСчетов",
    "ChartOfCharacteristicTypesRef": "ПланВидовХарактеристик",
    "ChartOfCalculationTypesRef": "ПланВидовРасчета",
    "AccumulationRegisterRecordType": "РегистрНакопления",
    "InformationRegisterRecordType": "РегистрСведений",
    "AccountingRegisterRecordType": "РегистрБухгалтерии",
    "CalculationRegisterRecordType": "РегистрРасчета",
    "DataProcessorRef": "Обработка",
    "ReportRef": "Отчет",
    "BusinessProcessRef": "БизнесПроцесс",
    "TaskRef": "Задача",
    "ExchangePlanRef": "ПланОбмена",
    "DefinedType": "ОпределяемыйТип",
    "ExternalDataSourceTableRef": None,
}

_XS_PRIMITIVES: dict[str, str] = {
    "xs:string": "Строка",
    "xs:decimal": "Число",
    "xs:boolean": "Булево",
    "xs:dateTime": "Дата",
    "xs:date": "Дата",
    "xs:time": "Время",
    "xs:integer": "Целое",
    "xs:base64Binary": "ХранилищеЗначения",
    "xs:anyURI": "УникальныйИдентификатор",
}


def _type_text_to_display(type_str: str) -> str | None:
    """Convert XML type string to display value or None to skip."""
    if not type_str:
        return None
    if type_str.startswith("cfg:"):
        rest = type_str[4:]
        dot = rest.find(".")
        if dot == -1:
            return None
        kind, obj_name = rest[:dot], rest[dot + 1 :]
        rutype = _CFG_TO_RUTYPE.get(kind)
        if rutype is None:
            return None  # internal/skip type
        return f"[[{rutype}.{obj_name}]]"
    return _XS_PRIMITIVES.get(type_str)


def _v8_content(el: ET.Element | None) -> str:
    """Extract first ru-lang content from a v8:Synonym / v8:item structure."""
    if el is None:
        return ""
    content = el.find(f".//{{{_NS_V8}}}content")
    return content.text or "" if content is not None else ""


def _parse_types(props: ET.Element) -> list[str]:
    """Extract display type strings from a Properties element."""
    type_container = props.find(f"{{{_NS_MD}}}Type")
    if type_container is None:
        return []
    results: list[str] = []
    for t in type_container.findall(f"{{{_NS_V8}}}Type"):
        display = _type_text_to_display(t.text or "")
        if display:
            results.append(display)
    return results


@dataclass
class AttributeMeta:
    name: str
    synonym: str
    types: list[str]  # display strings: FQN links or primitive names


@dataclass
class TabularSectionMeta:
    name: str
    synonym: str
    attributes: list[AttributeMeta] = field(default_factory=list)


@dataclass
class EnumValueMeta:
    name: str
    synonym: str


@dataclass
class ObjectMeta:
    name: str
    synonym: str
    attributes: list[AttributeMeta] = field(default_factory=list)
    dimensions: list[AttributeMeta] = field(default_factory=list)
    resources: list[AttributeMeta] = field(default_factory=list)
    tabular_sections: list[TabularSectionMeta] = field(default_factory=list)
    enum_values: list[EnumValueMeta] = field(default_factory=list)
    value_types: list[str] = field(default_factory=list)  # composite type (defined types)
    register_records: list[str] = field(default_factory=list)  # document movements → register FQNs


def _parse_attribute(attr_el: ET.Element) -> AttributeMeta:
    props = attr_el.find(f"{{{_NS_MD}}}Properties")
    if props is None:
        return AttributeMeta(name="?", synonym="", types=[])
    name_el = props.find(f"{{{_NS_MD}}}Name")
    name = name_el.text or "" if name_el is not None else ""
    synonym = _v8_content(props.find(f"{{{_NS_MD}}}Synonym"))
    types = _parse_types(props)
    return AttributeMeta(name=name, synonym=synonym, types=types)


def _parse_register_records(props: ET.Element) -> list[str]:
    """
    Extract document movement targets from a Properties/RegisterRecords element.

    Items are `<xr:Item>BaseType.Name</xr:Item>` (no cfg: prefix), e.g.
    `AccumulationRegister.ПартииТоваров` → `РегистрНакопления.ПартииТоваров`.
    Non-register bases are skipped. Order-preserving, deduplicated.
    """
    rr = props.find(f"{{{_NS_MD}}}RegisterRecords")
    if rr is None:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in rr.findall(f"{{{_NS_XR}}}Item"):
        text = (item.text or "").strip()
        dot = text.find(".")
        if dot == -1:
            continue
        rutype = _REGISTER_BASE_TO_RUTYPE.get(text[:dot])
        if rutype is None:
            continue
        fqn = f"{rutype}.{text[dot + 1:]}"
        if fqn not in seen:
            seen.add(fqn)
            result.append(fqn)
    return result


def _parse_enum_value(val_el: ET.Element) -> EnumValueMeta:
    props = val_el.find(f"{{{_NS_MD}}}Properties")
    if props is None:
        return EnumValueMeta(name="?", synonym="")
    name_el = props.find(f"{{{_NS_MD}}}Name")
    name = name_el.text or "" if name_el is not None else ""
    synonym = _v8_content(props.find(f"{{{_NS_MD}}}Synonym"))
    return EnumValueMeta(name=name, synonym=synonym)


def _parse_tabular_section(ts_el: ET.Element) -> TabularSectionMeta:
    props = ts_el.find(f"{{{_NS_MD}}}Properties")
    if props is None:
        return TabularSectionMeta(name="?", synonym="")
    name_el = props.find(f"{{{_NS_MD}}}Name")
    name = name_el.text or "" if name_el is not None else ""
    synonym = _v8_content(props.find(f"{{{_NS_MD}}}Synonym"))
    attrs: list[AttributeMeta] = []
    children_el = ts_el.find(f"{{{_NS_MD}}}ChildObjects")
    if children_el is not None:
        for ch in children_el:
            if ch.tag == f"{{{_NS_MD}}}Attribute":
                attrs.append(_parse_attribute(ch))
    return TabularSectionMeta(name=name, synonym=synonym, attributes=attrs)


def parse_object_meta(xml_path: Path) -> ObjectMeta | None:
    """
    Parse metadata XML file at {conf}/{Folder}/{Object}.xml.
    Returns None if parsing fails or file has unrecognised structure.
    """
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError:
        return None

    root = tree.getroot()
    # Root is MetaDataObject; its first child is the typed element (Catalog, Document, …)
    if len(root) == 0:
        return None
    typed_el = root[0]

    props_el = typed_el.find(f"{{{_NS_MD}}}Properties")
    if props_el is None:
        return None

    name_el = props_el.find(f"{{{_NS_MD}}}Name")
    name = name_el.text or "" if name_el is not None else ""
    synonym = _v8_content(props_el.find(f"{{{_NS_MD}}}Synonym"))
    value_types = _parse_types(props_el)  # composite type — populated for defined types
    register_records = _parse_register_records(props_el)  # movements — populated for documents

    attributes: list[AttributeMeta] = []
    dimensions: list[AttributeMeta] = []
    resources: list[AttributeMeta] = []
    tabular_sections: list[TabularSectionMeta] = []
    enum_values: list[EnumValueMeta] = []

    children_el = typed_el.find(f"{{{_NS_MD}}}ChildObjects")
    if children_el is not None:
        for ch in children_el:
            tag = ch.tag
            if tag == f"{{{_NS_MD}}}Attribute":
                attributes.append(_parse_attribute(ch))
            elif tag == f"{{{_NS_MD}}}Dimension":
                dimensions.append(_parse_attribute(ch))
            elif tag == f"{{{_NS_MD}}}Resource":
                resources.append(_parse_attribute(ch))
            elif tag == f"{{{_NS_MD}}}TabularSection":
                tabular_sections.append(_parse_tabular_section(ch))
            elif tag == f"{{{_NS_MD}}}EnumValue":
                enum_values.append(_parse_enum_value(ch))

    return ObjectMeta(
        name=name,
        synonym=synonym,
        attributes=attributes,
        dimensions=dimensions,
        resources=resources,
        tabular_sections=tabular_sections,
        enum_values=enum_values,
        value_types=value_types,
        register_records=register_records,
    )
