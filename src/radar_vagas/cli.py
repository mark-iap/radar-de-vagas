"""Linha de comando: `radar collect` e `radar load-sample`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from radar_vagas.criteria import load_criteria
from radar_vagas.pipeline import collect_remotive, default_paths, save_sample
from radar_vagas.sources.remotive import SourceError
from radar_vagas.store import connect


def main(argv: list[str] | None = None) -> int:
    criteria_path, sample_path, db_path = default_paths()
    parser = argparse.ArgumentParser(
        prog="radar",
        description="Coleta vagas, calcula a nota e grava num SQLite local.",
    )
    parser.add_argument("--db", type=Path, default=db_path, help="Caminho do arquivo SQLite.")
    parser.add_argument("--criteria", type=Path, default=criteria_path, help="YAML com as regras da nota.")
    sub = parser.add_subparsers(dest="command", required=True)

    collect = sub.add_parser("collect", help="Baixa vagas da API pública da Remotive.")
    collect.add_argument("--category", default=None, help="Slug de categoria, ex.: software-dev.")
    collect.add_argument("--search", default=None, help="Texto para filtrar título e descrição.")
    collect.add_argument("--limit", type=int, default=None, help="Máximo de vagas gravadas nesta rodada.")
    collect.add_argument("--reset", action="store_true", help="Apaga o banco antes de gravar.")

    sample = sub.add_parser("load-sample", help="Carrega a amostra fictícia (funciona offline).")
    sample.add_argument("--sample", type=Path, default=sample_path)
    sample.add_argument(
        "--keep",
        action="store_true",
        help="Não apaga o banco. Por padrão a amostra substitui o arquivo.",
    )

    args = parser.parse_args(argv)
    try:
        criteria = load_criteria(args.criteria)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Não consegui ler os critérios: {exc}", file=sys.stderr)
        return 1

    if args.command == "load-sample":
        result = save_sample(args.db, args.sample, args.criteria, reset=not args.keep)
        _print_result("amostra", result, args.db)
        return 0

    if args.reset and args.db.exists():
        args.db.unlink()
    conn = connect(args.db)
    try:
        try:
            result = collect_remotive(
                conn,
                criteria,
                category=args.category,
                search=args.search,
                limit=args.limit,
            )
        except SourceError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    finally:
        conn.close()
    _print_result("remotive", result, args.db)
    print("Fonte: Remotive (https://remotive.com). Cada vaga no painel aponta para o anúncio original.")
    return 0


def app() -> None:
    sys.exit(main())


def _print_result(origin: str, result, db_path: Path) -> None:
    merge = result.merge
    print(f"Origem: {origin}")
    print(f"Lidas: {result.fetched}")
    print(f"Inválidas (sem título, empresa ou id): {result.invalid}")
    print(f"Duplicadas removidas no lote: {result.duplicates_removed}")
    print(
        "Banco: "
        f"{merge.inserted} novas, {merge.updated} atualizadas, "
        f"{merge.replaced} trocadas por uma cópia melhor, {merge.skipped} ignoradas"
    )
    print(f"Arquivo: {db_path}")


if __name__ == "__main__":
    app()
