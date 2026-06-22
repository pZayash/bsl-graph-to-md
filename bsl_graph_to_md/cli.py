"""CLI entry point."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from bsl_graph_to_md import graph as graphmod
from bsl_graph_to_md.link_check import (
    check_links,
    write_ungrounded_log,
    write_unresolved_log,
)
from bsl_graph_to_md.runner import run

DEFAULT_CONF = "conf"
DEFAULT_OUT = "docs/bsl-graph"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bsl-graph-to-md",
        description="Конвертация BSL-модулей 1С (граф вызовов, FQN) → Markdown для qmd.",
    )
    parser.add_argument(
        "--conf",
        type=Path,
        default=Path(DEFAULT_CONF),
        help=f"Корень выгрузки конфигуратора (по умолчанию: {DEFAULT_CONF})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(DEFAULT_OUT),
        help=f"Каталог вывода Markdown (по умолчанию: {DEFAULT_OUT})",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Очистить выходной каталог перед генерацией",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Только проверка ссылок в готовом каталоге (без генерации)",
    )
    parser.add_argument(
        "--backlinks",
        action="store_true",
        help="Дописать в каждый .md секцию '## Входящие вызовы' (обратные рёбра)",
    )
    return parser


def _verify(out_dir: Path) -> int:
    if not out_dir.is_dir():
        print(f"Каталог не найден: {out_dir}", file=sys.stderr)
        return 1
    report = check_links(out_dir)
    write_unresolved_log(out_dir, report)
    write_ungrounded_log(out_dir, report)
    print(
        f"Проверка ссылок: файлов={report.md_files} ссылок={report.total_links} "
        f"целей={report.unique_targets} висячих={report.dangling_targets} "
        f"(вхождений={report.dangling_occurrences})",
        file=sys.stderr,
    )
    if report.by_prefix:
        top = sorted(report.by_prefix.items(), key=lambda kv: -kv[1])
        breakdown = ", ".join(f"{p}={c}" for p, c in top)
        print(f"Висячие по типам: {breakdown}", file=sys.stderr)
        print(f"Подробности: {out_dir / '_unresolved.log'}", file=sys.stderr)
    print(
        f"Заземление якорей: с якорем={report.anchor_links} "
        f"незаземлённых={report.ungrounded_anchors} "
        f"(вхождений={report.ungrounded_occurrences})",
        file=sys.stderr,
    )
    if report.ungrounded:
        print(f"Подробности: {out_dir / '_ungrounded.log'}", file=sys.stderr)
    return 0


def _build_graph_sidecar(out_dir: Path, *, backlinks: bool = False) -> None:
    """(Re)write `_graph.jsonl` next to the corpus. With `backlinks`, also append
    the derived `## Входящие вызовы` section to each node's `.md`. The graph is
    built from the source-only scan (backlinks stripped), so it stays clean."""
    if not out_dir.is_dir():
        return
    graph = graphmod.build_graph(out_dir)
    graphmod.write_graph(out_dir, graph)
    if backlinks:
        graphmod.write_backlinks(out_dir, graph)


def _query(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="bsl-graph-to-md query",
        description="Структурные запросы к графу (_graph.jsonl).",
    )
    parser.add_argument(
        "command", choices=("search", "boundary", "deps", "rdeps")
    )
    parser.add_argument("target", help="Шаблон поиска или FQN узла")
    parser.add_argument("--out", type=Path, default=Path(DEFAULT_OUT))
    parser.add_argument("--depth", type=int, default=2, help="Глубина обхода")
    parser.add_argument(
        "--files",
        action="store_true",
        help="boundary: печатать пути {FQN}.md по одному на строку",
    )
    args = parser.parse_args(argv)

    out_dir = args.out.resolve()
    graph = graphmod.load_graph(out_dir)
    if not graph.nodes:
        print(
            f"Граф не найден или пуст: {out_dir / graphmod.GRAPH_FILE}. "
            f"Сгенерируйте каталог сначала.",
            file=sys.stderr,
        )
        return 1

    if args.command == "search":
        hits = graphmod.search(graph, args.target)
        if not hits:
            sug = graphmod.suggestions(graph, args.target)
            sug_str = " ".join(f'"{s}"' for s in sug)
            print(f'(error no-match "{args.target}" :suggestions [{sug_str}])')
            return 1
        for h in hits:
            print(f"(node {h})")
        return 0

    if args.target not in graph.nodes:
        sug = graphmod.suggestions(graph, args.target)
        sug_str = " ".join(f'"{s}"' for s in sug)
        print(f'(error no-match "{args.target}" :suggestions [{sug_str}])')
        return 1

    if args.command == "boundary":
        deps, rdeps = graphmod.boundary(graph, args.target)
        if args.files:
            for fqn in [args.target, *deps, *rdeps]:
                print(f"{fqn}.md")
            return 0
        print(f"(boundary {args.target} :deps {len(deps)} :rdeps {len(rdeps)})")
        for fqn in deps:
            print(f"(dep {fqn})")
        for fqn in rdeps:
            print(f"(rdep {fqn})")
        return 0

    walk = graphmod.deps if args.command == "deps" else graphmod.rdeps
    rows = walk(graph, args.target, args.depth)
    print(f"({args.command} {args.target} :depth {args.depth} :count {len(rows)})")
    for node, depth, is_cycle in rows:
        cyc = " :cycle" if is_cycle else ""
        print(f"(node {node} :depth {depth}{cyc})")
    return 0


def main(argv: list[str] | None = None) -> int:
    # FQN output is Cyrillic; force UTF-8 so piped `query` output is portable
    # (Windows consoles default to cp1251, which corrupts names downstream).
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "query":
        return _query(argv[1:])

    args = build_parser().parse_args(argv)
    if args.verify:
        rc = _verify(args.out.resolve())
        _build_graph_sidecar(args.out.resolve())
        return rc
    result = run(args.conf, args.out, clean=args.clean)
    if result.message:
        print(result.message, file=sys.stderr)
    if result.exit_code == 0:
        _build_graph_sidecar(args.out.resolve(), backlinks=args.backlinks)
        s = result.stats
        print(
            f"Готово: bsl={s.bsl_processed} obj={s.obj_processed} skd={s.skd_processed} "
            f"evt={s.evt_processed} job={s.job_processed} md={s.md_created} skipped={s.skipped} "
            f"errors={s.errors_count} ({s.duration_seconds}s)",
            file=sys.stderr,
        )
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
