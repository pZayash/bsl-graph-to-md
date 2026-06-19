"""Tests for link-integrity check."""

from bsl_graph_to_md.link_check import (
    check_links,
    write_ungrounded_log,
    write_unresolved_log,
)


def _md(tmp_path, stem, body):
    (tmp_path / f"{stem}.md").write_text(body, encoding="utf-8")


def test_resolved_and_dangling(tmp_path):
    _md(tmp_path, "Справочник.Контрагенты", "см. [[Справочник.Валюты]] и [[ОпределяемыйТип.Сумма]]")
    _md(tmp_path, "Справочник.Валюты", "ничего")
    # Справочник.Валюты exists → resolved; ОпределяемыйТип.Сумма missing → dangling
    report = check_links(tmp_path)
    assert report.md_files == 2
    assert report.total_links == 2
    assert report.dangling_targets == 1
    assert "ОпределяемыйТип.Сумма" in report.dangling
    assert report.by_prefix == {"ОпределяемыйТип": 1}


def test_anchor_grounded(tmp_path):
    _md(tmp_path, "А.Б", "[[ОбщийМодуль.X.Модуль#Метод]]")
    _md(tmp_path, "ОбщийМодуль.X.Модуль", "## Метод\n\nтело")
    report = check_links(tmp_path)
    # module file exists AND has `## Метод` heading → grounded
    assert report.dangling_targets == 0
    assert report.total_links == 1
    assert report.anchor_links == 1
    assert report.ungrounded_anchors == 0


def test_anchor_grounded_case_insensitive(tmp_path):
    _md(tmp_path, "А.Б", "[[ОбщийМодуль.X.Модуль#метод]]")
    _md(tmp_path, "ОбщийМодуль.X.Модуль", "## Метод\n")
    report = check_links(tmp_path)
    # 1C identifiers are case-insensitive
    assert report.ungrounded_anchors == 0


def test_anchor_ungrounded(tmp_path):
    _md(tmp_path, "А.Б", "[[ОбщийМодуль.X.Модуль#НетТакого]]")
    _md(tmp_path, "ОбщийМодуль.X.Модуль", "## ДругойМетод\n")
    report = check_links(tmp_path)
    # target exists but method heading missing → ungrounded edge
    assert report.dangling_targets == 0
    assert report.ungrounded_anchors == 1
    assert report.ungrounded_occurrences == 1
    assert "ОбщийМодуль.X.Модуль#НетТакого" in report.ungrounded


def test_ungrounded_not_double_counted_when_target_missing(tmp_path):
    _md(tmp_path, "А.Б", "[[Нет.Модуля#Метод]]")
    report = check_links(tmp_path)
    # missing target → dangling, NOT an ungrounded anchor
    assert report.dangling_targets == 1
    assert report.ungrounded_anchors == 0
    assert report.anchor_links == 0


def test_ungrounded_log_written_and_removed(tmp_path):
    _md(tmp_path, "А.Б", "[[М.К.Модуль#Нет]]")
    _md(tmp_path, "М.К.Модуль", "## Есть\n")
    report = check_links(tmp_path)
    write_ungrounded_log(tmp_path, report)
    log = tmp_path / "_ungrounded.log"
    assert log.exists()
    assert "М.К.Модуль#Нет\t1\tА.Б" in log.read_text(encoding="utf-8")

    _md(tmp_path, "А.Б", "[[М.К.Модуль#Есть]]")
    report2 = check_links(tmp_path)
    write_ungrounded_log(tmp_path, report2)
    assert not log.exists()


def test_meta_files_skipped(tmp_path):
    _md(tmp_path, "_meta", "[[НеСчитается.Это]]")
    _md(tmp_path, "Объект.Один", "нет ссылок")
    report = check_links(tmp_path)
    # _meta.md is skipped as both source and target
    assert report.md_files == 1
    assert report.total_links == 0


def test_links_in_code_fence_ignored(tmp_path):
    _md(
        tmp_path,
        "Обработка.X.Модуль",
        "текст [[Реально.Висит]]\n\n```bsl\n// формат [[ВКоде.НеСсылка]]\n```\n",
    )
    report = check_links(tmp_path)
    # only the link outside the fence counts
    assert report.total_links == 1
    assert "ВКоде.НеСсылка" not in report.dangling
    assert "Реально.Висит" in report.dangling


def test_occurrence_count(tmp_path):
    _md(tmp_path, "А.Б", "[[Нет.Цели]] [[Нет.Цели]] [[Нет.Цели]]")
    report = check_links(tmp_path)
    assert report.dangling["Нет.Цели"][0] == 3
    assert report.dangling_occurrences == 3


def test_unresolved_log_written_and_removed(tmp_path):
    _md(tmp_path, "А.Б", "[[Нет.Цели]]")
    report = check_links(tmp_path)
    write_unresolved_log(tmp_path, report)
    log = tmp_path / "_unresolved.log"
    assert log.exists()
    assert "Нет.Цели\t1\tА.Б" in log.read_text(encoding="utf-8")

    # No dangling → log removed
    _md(tmp_path, "Нет.Цели", "теперь существует")
    report2 = check_links(tmp_path)
    write_unresolved_log(tmp_path, report2)
    assert not log.exists()
