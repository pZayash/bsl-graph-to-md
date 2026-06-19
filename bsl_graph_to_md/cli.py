"""CLI entry point."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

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


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.verify:
        return _verify(args.out.resolve())
    result = run(args.conf, args.out, clean=args.clean)
    if result.message:
        print(result.message, file=sys.stderr)
    if result.exit_code == 0:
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
