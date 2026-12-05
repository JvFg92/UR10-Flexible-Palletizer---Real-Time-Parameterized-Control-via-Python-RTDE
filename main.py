"""Ponto de entrada principal do supervisor RTDE de paletização flexível no UR10 CB3."""

from __future__ import annotations

import argparse
from pathlib import Path

from ur10_palletizer import PalletizerCLI, PalletizerSupervisor


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Supervisor externo via RTDE para paletização flexível no URSim (UR10 CB3)."
    )
    parser.add_argument("--host", default="127.0.0.1", help="IP do URSim/controlador (padrão: 127.0.0.1)")
    parser.add_argument(
        "--no-upload",
        action="store_true",
        help="Não envia palletizer.script pela porta 30002 (use se iniciou o .urp no Polyscope).",
    )
    parser.add_argument(
        "--recipe",
        type=int,
        default=1,
        help="ID da receita inicial a carregar ao conectar (padrão: 1).",
    )
    parser.add_argument(
        "--log",
        action="store_true",
        help="Inicia automaticamente a gravação de telemetria em data/palletizer_*.csv.",
    )
    parser.add_argument(
        "--auto-start",
        action="store_true",
        help="Inicia a paletização imediatamente e abre o monitor ao vivo (watch).",
    )
    parser.add_argument(
        "--script",
        type=Path,
        default=None,
        help="Caminho alternativo para o arquivo URScript.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    kwargs = {"host": args.host, "upload_script": not args.no_upload}
    if args.script is not None:
        kwargs["script_path"] = args.script

    print(f"[RTDE] Conectando ao URSim em {args.host}:30004...")
    with PalletizerSupervisor(**kwargs) as sup:
        if args.recipe != 1:
            ok, msg = sup.load_recipe_by_id(args.recipe)
            print(f"[{'OK' if ok else 'AVISO'}] {msg}")
        if args.log:
            log_path = sup.start_logging()
            print(f"[LOG] Telemetria sendo gravada em: {log_path}")

        cli = PalletizerCLI(sup)
        if args.auto_start:
            sup.start()
            cli.watch_live()
        cli.run()


if __name__ == "__main__":
    main()
