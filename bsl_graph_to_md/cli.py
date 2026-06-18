"""CLI entry point."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = run(args.conf, args.out, clean=args.clean)
    if result.message:
        print(result.message, file=sys.stderr)
    if result.exit_code == 0:
        s = result.stats
        print(
            f"Готово: bsl={s.bsl_processed} obj={s.obj_processed} skd={s.skd_processed} "
            f"evt={s.evt_processed} md={s.md_created} skipped={s.skipped} "
            f"errors={s.errors_count} ({s.duration_seconds}s)",
            file=sys.stderr,
        )
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
