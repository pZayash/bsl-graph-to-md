"""Tests for query table mining."""

from bsl_graph_to_md.query_parser import extract_query_tables, main_table_to_fqn


def test_simple_from():
    sql = "ВЫБРАТЬ Т.Ссылка ИЗ Справочник.Контрагенты КАК Т"
    assert extract_query_tables(sql) == ["Справочник.Контрагенты"]


def test_virtual_table_strips_suffix():
    sql = "ИЗ РегистрНакопления.ТоварыНаСкладах.Остатки(&Дата) КАК Ост"
    assert extract_query_tables(sql) == ["РегистрНакопления.ТоварыНаСкладах"]


def test_joins():
    sql = (
        "ВЫБРАТЬ * ИЗ Документ.РасходТовара КАК Р "
        "ЛЕВОЕ СОЕДИНЕНИЕ Справочник.Номенклатура КАК Н "
        "ПО Р.Номенклатура = Н.Ссылка"
    )
    assert extract_query_tables(sql) == [
        "Документ.РасходТовара",
        "Справочник.Номенклатура",
    ]


def test_temp_table_excluded():
    sql = (
        "ВЫБРАТЬ Т.Ссылка ПОМЕСТИТЬ ВтТовары ИЗ Справочник.Номенклатура КАК Т "
        ";ВЫБРАТЬ * ИЗ ВтТовары КАК В"
    )
    # Only the real table; ВтТовары has no Тип. prefix
    assert extract_query_tables(sql) == ["Справочник.Номенклатура"]


def test_dedup_preserves_order():
    sql = (
        "ИЗ Справочник.Номенклатура КАК Н1 "
        "ОБЪЕДИНИТЬ ВСЕ ИЗ Документ.Продажа КАК Д "
        "ИЗ Справочник.Номенклатура КАК Н2"
    )
    assert extract_query_tables(sql) == [
        "Справочник.Номенклатура",
        "Документ.Продажа",
    ]


def test_all_metatypes():
    sql = (
        "ИЗ РегистрСведений.Цены "
        "СОЕДИНЕНИЕ ПланСчетов.Хозрасчетный "
        "ИЗ Перечисление.СтавкиНДС "
        "СОЕДИНЕНИЕ ПланВидовХарактеристик.Свойства"
    )
    assert extract_query_tables(sql) == [
        "РегистрСведений.Цены",
        "ПланСчетов.Хозрасчетный",
        "Перечисление.СтавкиНДС",
        "ПланВидовХарактеристик.Свойства",
    ]


def test_multiline_pipe_continuation():
    # 1C multiline string: `|` prefixes continuation lines between ИЗ and table.
    sql = (
        '"ВЫБРАТЬ\n'
        "|\tМАКСИМУМ(Т.Дата) КАК Д\n"
        "|ИЗ\n"
        "|\tЗадача.ЗадачаИсполнителя КАК Т\n"
        '|ГДЕ Т.Выполнена"'
    )
    assert extract_query_tables(sql) == ["Задача.ЗадачаИсполнителя"]


def test_property_access_not_matched():
    # `БизнесПроцесс` here is a struct property, not a query table.
    code = "БизнесПроцессОбъект = СведенияОЗадаче.БизнесПроцесс.ПолучитьОбъект();"
    assert extract_query_tables(code) == []


def test_bare_ref_without_keyword_not_matched():
    # No ИЗ/СОЕДИНЕНИЕ anchor → not a query table.
    assert extract_query_tables("Справочник.Контрагенты.СоздатьЭлемент()") == []


def test_english_from_join():
    sql = "SELECT * FROM Документ.Продажа JOIN Справочник.Номенклатура"
    assert extract_query_tables(sql) == [
        "Документ.Продажа",
        "Справочник.Номенклатура",
    ]


def test_empty():
    assert extract_query_tables("") == []
    assert extract_query_tables("ВЫБРАТЬ 1") == []


def test_main_table_english():
    assert main_table_to_fqn("AccumulationRegister.ЗапасыВРазрезеГТД") == (
        "РегистрНакопления.ЗапасыВРазрезеГТД"
    )


def test_main_table_strips_balance_suffix():
    assert main_table_to_fqn("AccumulationRegister.Остатки.Balance") == (
        "РегистрНакопления.Остатки"
    )


def test_main_table_catalog():
    assert main_table_to_fqn("Catalog.Номенклатура") == "Справочник.Номенклатура"


def test_main_table_unknown():
    assert main_table_to_fqn("Foo.Bar") is None
    assert main_table_to_fqn("") is None
