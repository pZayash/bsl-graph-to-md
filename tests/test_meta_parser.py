"""Tests for metadata XML parsing: enum values, register dimensions/resources."""

from bsl_graph_to_md.meta_parser import parse_object_meta

_MD = "http://v8.1c.ru/8.3/MDClasses"
_V8 = "http://v8.1c.ru/8.1/data/core"


def _syn(text: str) -> str:
    return (
        f"<Synonym xmlns:v8='{_V8}'><v8:item>"
        f"<v8:lang>ru</v8:lang><v8:content>{text}</v8:content>"
        f"</v8:item></Synonym>"
    )


def _write(tmp_path, name, body):
    p = tmp_path / f"{name}.xml"
    p.write_text(body, encoding="utf-8")
    return p


def test_enum_values(tmp_path):
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="{_MD}" xmlns:v8="{_V8}">
  <Enum>
    <Properties>
      <Name>СтавкиНДС</Name>
      {_syn("Ставки НДС")}
    </Properties>
    <ChildObjects>
      <EnumValue>
        <Properties><Name>БезНДС</Name>{_syn("Без НДС")}</Properties>
      </EnumValue>
      <EnumValue>
        <Properties><Name>НДС20</Name>{_syn("НДС 20%")}</Properties>
      </EnumValue>
    </ChildObjects>
  </Enum>
</MetaDataObject>"""
    meta = parse_object_meta(_write(tmp_path, "СтавкиНДС", xml))
    assert meta is not None
    assert meta.name == "СтавкиНДС"
    assert [(v.name, v.synonym) for v in meta.enum_values] == [
        ("БезНДС", "Без НДС"),
        ("НДС20", "НДС 20%"),
    ]
    assert meta.attributes == []


def test_defined_type_composite(tmp_path):
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="{_MD}" xmlns:v8="{_V8}">
  <DefinedType>
    <Properties>
      <Name>СуммаИлиСсылка</Name>
      {_syn("Сумма или ссылка")}
      <Type>
        <v8:Type>xs:decimal</v8:Type>
        <v8:Type>cfg:DocumentRef.Продажа</v8:Type>
      </Type>
    </Properties>
  </DefinedType>
</MetaDataObject>"""
    meta = parse_object_meta(_write(tmp_path, "СуммаИлиСсылка", xml))
    assert meta is not None
    assert meta.name == "СуммаИлиСсылка"
    assert meta.value_types == ["Число", "[[Документ.Продажа]]"]
    assert meta.attributes == []


def test_document_register_records(tmp_path):
    xr = "http://v8.1c.ru/8.3/xcf/readable"
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="{_MD}" xmlns:v8="{_V8}" xmlns:xr="{xr}">
  <Document>
    <Properties>
      <Name>АвансовыйОтчет</Name>
      {_syn("Авансовый отчёт")}
      <RegisterRecords>
        <xr:Item xsi:type="xr:MDObjectRef" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">AccumulationRegister.ПартииТоваров</xr:Item>
        <xr:Item xsi:type="xr:MDObjectRef" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">InformationRegister.Цены</xr:Item>
        <xr:Item xsi:type="xr:MDObjectRef" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">AccumulationRegister.ПартииТоваров</xr:Item>
      </RegisterRecords>
    </Properties>
  </Document>
</MetaDataObject>"""
    meta = parse_object_meta(_write(tmp_path, "АвансовыйОтчет", xml))
    assert meta is not None
    assert meta.register_records == [
        "РегистрНакопления.ПартииТоваров",
        "РегистрСведений.Цены",
    ]


def test_register_dimensions_resources(tmp_path):
    def _prop(name, syn, typ):
        return (
            f"<Properties><Name>{name}</Name>{_syn(syn)}"
            f"<Type><v8:Type>{typ}</v8:Type></Type></Properties>"
        )

    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="{_MD}" xmlns:v8="{_V8}">
  <AccumulationRegister>
    <Properties><Name>Остатки</Name>{_syn("Остатки")}</Properties>
    <ChildObjects>
      <Dimension>{_prop("Номенклатура", "Номенклатура", "cfg:CatalogRef.Номенклатура")}</Dimension>
      <Resource>{_prop("Количество", "Количество", "xs:decimal")}</Resource>
      <Attribute>{_prop("Комментарий", "Комментарий", "xs:string")}</Attribute>
    </ChildObjects>
  </AccumulationRegister>
</MetaDataObject>"""
    meta = parse_object_meta(_write(tmp_path, "Остатки", xml))
    assert meta is not None
    assert [d.name for d in meta.dimensions] == ["Номенклатура"]
    assert meta.dimensions[0].types == ["[[Справочник.Номенклатура]]"]
    assert [r.name for r in meta.resources] == ["Количество"]
    assert meta.resources[0].types == ["Число"]
    assert [a.name for a in meta.attributes] == ["Комментарий"]
