"""Mine 1C query table references from query text (BSL, SKD, dynamic lists).

Extracts `Тип.Имя` table references after FROM / JOIN keywords and from
dynamic-list MainTable values. Virtual-table suffixes (.Остатки, .СрезПоследних,
…) are stripped so the link points at the base object. Temp tables (ПОМЕСТИТЬ Вт…)
carry no Тип.Имя prefix and are naturally excluded.
"""

from __future__ import annotations

import re

# Russian metatypes that name a real, linkable metadata object.
_RU_TYPES = (
    "Справочник",
    "Документ",
    "РегистрСведений",
    "РегистрНакопления",
    "РегистрБухгалтерии",
    "РегистрРасчета",
    "ПланВидовХарактеристик",
    "ПланСчетов",
    "ПланВидовРасчета",
    "Перечисление",
    "БизнесПроцесс",
    "Задача",
    "ПланОбмена",
    "Константа",
    "Последовательность",
)

# Match `Тип.Имя` ONLY when introduced by a query source keyword (FROM / JOIN).
# Anchoring on ИЗ/СОЕДИНЕНИЕ avoids false positives where a metatype word is
# actually a variable or property name in ordinary code, e.g.
# `СведенияОЗадаче.БизнесПроцесс.ПолучитьОбъект()`.
# Note the gap class `[\s|]+`: 1C multiline query strings prefix continuation
# lines with `|`, so the keyword and the table name are often separated by a
# newline + `|`, e.g.  "ИЗ\n|\tЗадача.ЗадачаИсполнителя".
_RU_TABLE_RE = re.compile(
    r"\b(?:ИЗ|СОЕДИНЕНИЕ|FROM|JOIN)[\s|]+("
    + "|".join(_RU_TYPES)
    + r")\.([А-Яа-яЁё][А-Яа-яЁёA-Za-z0-9_]*)",
    re.IGNORECASE,
)

# English type → Russian metatype (for dynamic-list MainTable values).
_EN_TO_RU: dict[str, str] = {
    "Catalog": "Справочник",
    "Document": "Документ",
    "InformationRegister": "РегистрСведений",
    "AccumulationRegister": "РегистрНакопления",
    "AccountingRegister": "РегистрБухгалтерии",
    "CalculationRegister": "РегистрРасчета",
    "ChartOfCharacteristicTypes": "ПланВидовХарактеристик",
    "ChartOfAccounts": "ПланСчетов",
    "ChartOfCalculationTypes": "ПланВидовРасчета",
    "Enum": "Перечисление",
    "BusinessProcess": "БизнесПроцесс",
    "Task": "Задача",
    "ExchangePlan": "ПланОбмена",
    "Constant": "Константа",
    "Sequence": "Последовательность",
}

_EN_TABLE_RE = re.compile(
    r"\b(" + "|".join(_EN_TO_RU) + r")\.([A-Za-zА-Яа-яЁё][\wА-Яа-яЁё]*)",
)


def extract_query_tables(text: str) -> list[str]:
    """
    Extract distinct table FQNs (`Тип.Имя`) referenced in a query text.

    Handles Russian query syntax (ВЫБРАТЬ … ИЗ Справочник.X …, joins, virtual
    tables — the virtual-table suffix is dropped because the regex captures only
    the first two dotted parts). Order-preserving, deduplicated.
    """
    if not text:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for m in _RU_TABLE_RE.finditer(text):
        fqn = f"{m.group(1)}.{m.group(2)}"
        if fqn not in seen:
            seen.add(fqn)
            result.append(fqn)
    return result


def main_table_to_fqn(main_table: str) -> str | None:
    """
    Convert a dynamic-list MainTable value to a Russian FQN.

    e.g. "AccumulationRegister.ЗапасыВРазрезеГТД.Balance" →
         "РегистрНакопления.ЗапасыВРазрезеГТД"
    Returns None if the type prefix is unknown.
    """
    if not main_table:
        return None
    m = _EN_TABLE_RE.match(main_table.strip())
    if not m:
        return None
    rutype = _EN_TO_RU[m.group(1)]
    return f"{rutype}.{m.group(2)}"
