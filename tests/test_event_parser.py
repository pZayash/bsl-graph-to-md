"""Tests for event subscription parsing."""

from bsl_graph_to_md.event_parser import (
    _source_type_to_fqn,
    parse_event_subscription,
)

_MD = "http://v8.1c.ru/8.3/MDClasses"
_V8 = "http://v8.1c.ru/8.1/data/core"


def test_source_type_resolution():
    assert _source_type_to_fqn("cfg:CatalogObject.Контрагенты") == "Справочник.Контрагенты"
    assert _source_type_to_fqn("cfg:DocumentObject.Продажа") == "Документ.Продажа"
    assert _source_type_to_fqn("cfg:ConstantValueManager.Курс") == "Константа.Курс"
    assert _source_type_to_fqn("cfg:InformationRegisterRecordSet.Цены") == (
        "РегистрСведений.Цены"
    )
    assert _source_type_to_fqn("cfg:ChartOfCharacteristicTypesObject.Свойства") == (
        "ПланВидовХарактеристик.Свойства"
    )


def test_source_type_unknown():
    assert _source_type_to_fqn("cfg:SomethingElse.X") is None
    assert _source_type_to_fqn("") is None


def test_parse_subscription(tmp_path):
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="{_MD}" xmlns:v8="{_V8}">
  <EventSubscription>
    <Properties>
      <Name>ПроверкаПриЗаписи</Name>
      <Synonym><v8:item><v8:lang>ru</v8:lang>
        <v8:content>Проверка при записи</v8:content></v8:item></Synonym>
      <Source>
        <v8:Type>cfg:CatalogObject.Контрагенты</v8:Type>
        <v8:Type>cfg:DocumentObject.Продажа</v8:Type>
      </Source>
      <Event>BeforeWrite</Event>
      <Handler>CommonModule.ОбщегоНазначенияСобытия.ПроверкаПриЗаписи</Handler>
    </Properties>
  </EventSubscription>
</MetaDataObject>"""
    p = tmp_path / "ПроверкаПриЗаписи.xml"
    p.write_text(xml, encoding="utf-8")

    sub = parse_event_subscription(p)
    assert sub is not None
    assert sub.name == "ПроверкаПриЗаписи"
    assert sub.event == "BeforeWrite"
    assert sub.handler_module == "ОбщегоНазначенияСобытия"
    assert sub.handler_method == "ПроверкаПриЗаписи"
    assert sub.sources == ["Справочник.Контрагенты", "Документ.Продажа"]


def test_non_common_module_handler_rejected(tmp_path):
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="{_MD}" xmlns:v8="{_V8}">
  <EventSubscription>
    <Properties>
      <Name>X</Name>
      <Event>OnWrite</Event>
      <Handler>Документ.Продажа.МодульМенеджера.Обработчик</Handler>
    </Properties>
  </EventSubscription>
</MetaDataObject>"""
    p = tmp_path / "X.xml"
    p.write_text(xml, encoding="utf-8")
    assert parse_event_subscription(p) is None
