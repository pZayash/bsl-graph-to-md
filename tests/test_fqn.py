from pathlib import Path

import pytest

from bsl_graph_to_md.fqn import bsl_path_to_fqn

CONF = Path("conf")


def _p(rel: str) -> Path:
    """Build a Path from slash-separated relative string."""
    return Path(*rel.split("/"))


@pytest.mark.parametrize(
    "rel,expected",
    [
        (
            "CommonModules/ESPConnectorКлиент/Ext/Module.bsl",
            "ОбщийМодуль.ESPConnectorКлиент.Модуль",
        ),
        (
            "Catalogs/Контрагенты/Ext/ObjectModule.bsl",
            "Справочник.Контрагенты.МодульОбъекта",
        ),
        (
            "Catalogs/Контрагенты/Ext/ManagerModule.bsl",
            "Справочник.Контрагенты.МодульМенеджера",
        ),
        (
            "Documents/ЗаказПокупателя/Ext/ObjectModule.bsl",
            "Документ.ЗаказПокупателя.МодульОбъекта",
        ),
        (
            "InformationRegisters/КурсыВалют/Ext/RecordSetModule.bsl",
            "РегистрСведений.КурсыВалют.МодульНабораЗаписей",
        ),
        (
            "DataProcessors/Обработка1/Ext/ObjectModule.bsl",
            "Обработка.Обработка1.МодульОбъекта",
        ),
        (
            "Catalogs/АвтоматическиеСкидки/Forms/ФормаВыбора/Ext/Form/Module.bsl",
            "Справочник.АвтоматическиеСкидки.Форма.ФормаВыбора",
        ),
        (
            "DataProcessors/Обработка1/Commands/Команда1/Ext/CommandModule.bsl",
            "Обработка.Обработка1.Команда.Команда1",
        ),
        ("UnknownFolder/Obj/Ext/Module.bsl", None),
        ("Catalogs/Obj/Ext/UnknownFile.bsl", None),
        ("Catalogs/Obj/Ext/Module.bsl", "Справочник.Obj.Модуль"),
    ],
)
def test_bsl_path_to_fqn(rel: str, expected: str | None) -> None:
    path = CONF / _p(rel)
    assert bsl_path_to_fqn(path, CONF) == expected


def test_path_outside_conf_returns_none() -> None:
    assert bsl_path_to_fqn(Path("other/Module.bsl"), CONF) is None
