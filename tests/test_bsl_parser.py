from bsl_graph_to_md.bsl_parser import extract_qualified_calls, parse_procedures

BSL_SAMPLE = """\
Функция ПараметрыПодключения() Экспорт
\tРезультатОперации = Новый Структура;
\tРезультатОперации.Вставить("ComponentId");
\tВозврат РезультатОперации;
КонецФункции

Процедура ВыполнитьПодключение(Параметры) Экспорт
\tРезультат = ВнешниеКомпонентыБПОКлиент.РезультатПодключения();
\tМенеджерОборудованияКлиент.ДобавитьДрайверВКэш("Имя", Результат);
\tМенеджерОборудованияКлиент.ДобавитьДрайверВКэш("Имя2", Результат);
КонецПроцедуры
"""

INDEX = {
    "ВнешниеКомпонентыБПОКлиент": "ОбщийМодуль.ВнешниеКомпонентыБПОКлиент.Модуль",
    "МенеджерОборудованияКлиент": "ОбщийМодуль.МенеджерОборудованияКлиент.Модуль",
}


def test_parse_count() -> None:
    procs = parse_procedures(BSL_SAMPLE)
    assert len(procs) == 2


def test_parse_names() -> None:
    procs = parse_procedures(BSL_SAMPLE)
    assert procs[0].name == "ПараметрыПодключения"
    assert procs[1].name == "ВыполнитьПодключение"


def test_full_text_contains_end_keyword() -> None:
    procs = parse_procedures(BSL_SAMPLE)
    assert "КонецФункции" in procs[0].full_text
    assert "КонецПроцедуры" in procs[1].full_text


def test_extract_calls_resolves_known_modules() -> None:
    procs = parse_procedures(BSL_SAMPLE)
    calls = extract_qualified_calls(procs[1].full_text, INDEX)
    assert ("ВнешниеКомпонентыБПОКлиент", "РезультатПодключения") in calls
    assert ("МенеджерОборудованияКлиент", "ДобавитьДрайверВКэш") in calls


def test_extract_calls_deduplicates() -> None:
    procs = parse_procedures(BSL_SAMPLE)
    calls = extract_qualified_calls(procs[1].full_text, INDEX)
    # ДобавитьДрайверВКэш called twice — must appear once
    assert calls.count(("МенеджерОборудованияКлиент", "ДобавитьДрайверВКэш")) == 1


def test_no_calls_in_first_proc() -> None:
    procs = parse_procedures(BSL_SAMPLE)
    calls = extract_qualified_calls(procs[0].full_text, INDEX)
    assert calls == []


def test_unknown_module_not_in_calls() -> None:
    procs = parse_procedures(BSL_SAMPLE)
    calls = extract_qualified_calls(procs[0].full_text, INDEX)
    # Результат.Вставить — not a known module
    mods = {mod for mod, _ in calls}
    assert "РезультатОперации" not in mods


def test_manager_method_not_a_module_call() -> None:
    # `Справочники.Пользователи.ПустаяСсылка()` — Пользователи is a catalog
    # manager, not the common module of the same name. The lookbehind must
    # reject it even when "Пользователи" is a known module name.
    index = {"Пользователи": "ОбщийМодуль.Пользователи.Модуль"}
    bsl = (
        "Процедура П()\n"
        "\tСсылка = Справочники.Пользователи.ПустаяСсылка();\n"
        "\tПользователи.ПрямойВызов();\n"
        "КонецПроцедуры\n"
    )
    calls = extract_qualified_calls(bsl, index)
    # direct call kept; chained manager method dropped
    assert ("Пользователи", "ПрямойВызов") in calls
    assert ("Пользователи", "ПустаяСсылка") not in calls


def test_async_function() -> None:
    bsl = "Асинх Функция ПодключитьАсинх() Экспорт\n\tВозврат Ждать Что-то();\nКонецФункции\n"
    procs = parse_procedures(bsl)
    assert len(procs) == 1
    assert procs[0].name == "ПодключитьАсинх"
