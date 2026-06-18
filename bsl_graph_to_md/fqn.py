"""BSL file path → FQN for 1C config dump layout."""

from __future__ import annotations

from pathlib import Path

# Maps conf dump folder → Russian metadata type name
FOLDER_TO_RUTYPE: dict[str, str] = {
    "Catalogs": "Справочник",
    "Documents": "Документ",
    "CommonModules": "ОбщийМодуль",
    "DataProcessors": "Обработка",
    "Reports": "Отчет",
    "InformationRegisters": "РегистрСведений",
    "AccumulationRegisters": "РегистрНакопления",
    "AccountingRegisters": "РегистрБухгалтерии",
    "CalculationRegisters": "РегистрРасчета",
    "ChartsOfAccounts": "ПланСчетов",
    "ChartsOfCharacteristicTypes": "ПланВидовХарактеристик",
    "ChartsOfCalculationTypes": "ПланВидовРасчета",
    "Enums": "Перечисление",
    "BusinessProcesses": "БизнесПроцесс",
    "Tasks": "Задача",
    "ExchangePlans": "ПланОбмена",
    "Constants": "Константа",
    "DocumentJournals": "ЖурналДокументов",
    "Sequences": "Последовательность",
    "FilterCriteria": "КритерийОтбора",
    "DefinedTypes": "ОпределяемыйТип",
}

# Maps BSL module filename → Russian module suffix
MODULE_FILE_TO_SUFFIX: dict[str, str] = {
    "Module.bsl": "Модуль",
    "ObjectModule.bsl": "МодульОбъекта",
    "ManagerModule.bsl": "МодульМенеджера",
    "RecordSetModule.bsl": "МодульНабораЗаписей",
    "RecordModule.bsl": "МодульЗаписи",
    "ValueManagerModule.bsl": "МодульМенеджераЗначений",
    "CommandModule.bsl": "МодульКоманды",
    "SessionModule.bsl": "МодульСеанса",
    "ExternalConnectionModule.bsl": "МодульВнешнегоСоединения",
    "ManagedApplicationModule.bsl": "МодульПриложения",
    "OrdinaryApplicationModule.bsl": "МодульОбычногоПриложения",
}


def bsl_path_to_fqn(bsl_path: Path, conf_dir: Path) -> str | None:
    """BSL file path → FQN string. Returns None for unknown patterns."""
    try:
        rel = bsl_path.relative_to(conf_dir)
    except ValueError:
        return None

    parts = rel.parts
    if len(parts) < 3:
        return None

    folder = parts[0]
    rutype = FOLDER_TO_RUTYPE.get(folder)
    if rutype is None:
        return None

    obj_name = parts[1]

    # {Folder}/{Object}/Ext/{ModuleFile}
    if len(parts) == 4 and parts[2] == "Ext":
        suffix = MODULE_FILE_TO_SUFFIX.get(parts[3])
        if suffix:
            return f"{rutype}.{obj_name}.{suffix}"

    # {Folder}/{Object}/Forms/{FormName}/Ext/Form/Module.bsl
    if (
        len(parts) == 7
        and parts[2] == "Forms"
        and parts[4] == "Ext"
        and parts[5] == "Form"
        and parts[6] == "Module.bsl"
    ):
        return f"{rutype}.{obj_name}.Форма.{parts[3]}"

    # {Folder}/{Object}/Commands/{CmdName}/Ext/CommandModule.bsl
    if (
        len(parts) == 6
        and parts[2] == "Commands"
        and parts[4] == "Ext"
        and parts[5] == "CommandModule.bsl"
    ):
        return f"{rutype}.{obj_name}.Команда.{parts[3]}"

    return None
