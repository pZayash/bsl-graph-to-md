"""Tests for the structural query layer (graph.py)."""

from __future__ import annotations

from pathlib import Path

from bsl_graph_to_md import graph as g


def _md(out: Path, fqn: str, body: str) -> None:
    out.joinpath(f"{fqn}.md").write_text(body, encoding="utf-8")


def _corpus(tmp_path: Path) -> Path:
    """A → B → C, C → A (cycle), plus a dangling link and a fenced fake link."""
    out = tmp_path / "docs"
    out.mkdir()
    _md(out, "ОбщийМодуль.A.Модуль", "# A\n[[ОбщийМодуль.B.Модуль#Делать]]\n")
    _md(
        out,
        "ОбщийМодуль.B.Модуль",
        "# B\n[[ОбщийМодуль.C.Модуль]]\n[[Справочник.Нет]]\n",
    )
    _md(out, "ОбщийМодуль.C.Модуль", "# C\n[[ОбщийМодуль.A.Модуль]]\n")
    _md(out, "Справочник.Контрагенты", "# К\n```bsl\n[[НеСсылка.Внутри]]\n```\n")
    return out


def test_build_graph_edges_and_dangling(tmp_path):
    graph = g.build_graph(_corpus(tmp_path))
    assert "ОбщийМодуль.A.Модуль" in graph.nodes
    assert graph.edges_from["ОбщийМодуль.A.Модуль"] == {"ОбщийМодуль.B.Модуль"}
    assert graph.edges_to["ОбщийМодуль.C.Модуль"] == {"ОбщийМодуль.B.Модуль"}
    # dangling target dropped (not a node)
    assert "Справочник.Нет" not in graph.nodes
    assert "Справочник.Нет" not in graph.edges_from["ОбщийМодуль.B.Модуль"]
    # fenced link ignored
    assert not graph.edges_from.get("Справочник.Контрагенты")


def test_roundtrip_jsonl(tmp_path):
    out = _corpus(tmp_path)
    built = g.build_graph(out)
    g.write_graph(out, built)
    assert (out / g.GRAPH_FILE).is_file()
    loaded = g.load_graph(out)
    assert loaded.nodes == built.nodes
    assert dict(loaded.edges_from) == dict(built.edges_from)
    assert dict(loaded.edges_to) == dict(built.edges_to)


def test_rdeps_with_cycle_and_depth(tmp_path):
    graph = g.build_graph(_corpus(tmp_path))
    # who (transitively) reaches C? B at depth1, A at depth2, then C revisited (cycle)
    rows = g.rdeps(graph, "ОбщийМодуль.C.Модуль", depth=3)
    by_node = {n: (d, c) for n, d, c in rows}
    assert by_node["ОбщийМодуль.B.Модуль"] == (1, False)
    assert by_node["ОбщийМодуль.A.Модуль"] == (2, False)
    # cycle back to start flagged, not re-expanded
    assert any(n == "ОбщийМодуль.C.Модуль" and c for n, _, c in rows)


def test_depth_limit(tmp_path):
    graph = g.build_graph(_corpus(tmp_path))
    rows = g.rdeps(graph, "ОбщийМодуль.C.Модуль", depth=1)
    assert {n for n, _, _ in rows} == {"ОбщийМодуль.B.Модуль"}


def test_boundary(tmp_path):
    graph = g.build_graph(_corpus(tmp_path))
    deps, rdeps = g.boundary(graph, "ОбщийМодуль.B.Модуль")
    assert deps == ["ОбщийМодуль.C.Модуль"]
    assert rdeps == ["ОбщийМодуль.A.Модуль"]


def test_search_tiers(tmp_path):
    graph = g.build_graph(_corpus(tmp_path))
    # exact
    assert g.search(graph, "ОбщийМодуль.A.Модуль") == ["ОбщийМодуль.A.Модуль"]
    # substring
    assert g.search(graph, "Контрагенты") == ["Справочник.Контрагенты"]
    # casefold fallback (lowercase partial)
    assert g.search(graph, "контрагенты") == ["Справочник.Контрагенты"]


def test_search_no_match_suggestions(tmp_path):
    graph = g.build_graph(_corpus(tmp_path))
    assert g.search(graph, "КонтрагентыXYZ") == []
    sug = g.suggestions(graph, "Контрагентыzzz")
    assert "Справочник.Контрагенты" in sug


def test_backlinks_written(tmp_path):
    out = _corpus(tmp_path)
    graph = g.build_graph(out)
    touched = g.write_backlinks(out, graph)
    assert touched == 3  # A, B, C each have one caller
    b = (out / "ОбщийМодуль.B.Модуль.md").read_text(encoding="utf-8")
    assert g.BACKLINK_HEADING in b
    assert "- [[ОбщийМодуль.A.Модуль]]" in b


def test_backlinks_do_not_pollute_graph(tmp_path):
    """Rebuilding after backlinks must yield identical edges (derived links are
    stripped by the scan)."""
    out = _corpus(tmp_path)
    before = g.build_graph(out)
    g.write_backlinks(out, before)
    after = g.build_graph(out)
    assert dict(after.edges_from) == dict(before.edges_from)
    assert dict(after.edges_to) == dict(before.edges_to)


def test_backlinks_idempotent(tmp_path):
    out = _corpus(tmp_path)
    graph = g.build_graph(out)
    g.write_backlinks(out, graph)
    first = (out / "ОбщийМодуль.B.Модуль.md").read_text(encoding="utf-8")
    g.write_backlinks(out, g.build_graph(out))
    second = (out / "ОбщийМодуль.B.Модуль.md").read_text(encoding="utf-8")
    assert first == second  # section replaced, not duplicated
