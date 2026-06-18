"""Tests for runner helpers: object index and link filtering."""

from bsl_graph_to_md.runner import _build_object_index, _filter_existing


def test_build_object_index(tmp_path):
    (tmp_path / "Catalogs").mkdir()
    (tmp_path / "Catalogs" / "Контрагенты.xml").write_text("x", encoding="utf-8")
    (tmp_path / "Documents").mkdir()
    (tmp_path / "Documents" / "Продажа.xml").write_text("x", encoding="utf-8")
    # Non-object subfolders (Ext, Forms) and stray files are ignored by glob *.xml
    (tmp_path / "Catalogs" / "Контрагенты").mkdir()

    index = _build_object_index(tmp_path)
    assert "Справочник.Контрагенты" in index
    assert "Документ.Продажа" in index


def test_filter_existing():
    index = {"Справочник.Контрагенты", "Документ.Продажа"}
    tables = [
        "Справочник.Контрагенты",
        "Документ.ИмяДокумента",   # placeholder — not in index
        "Документ.Продажа",
    ]
    assert _filter_existing(tables, index) == [
        "Справочник.Контрагенты",
        "Документ.Продажа",
    ]
