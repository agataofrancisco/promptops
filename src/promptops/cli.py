"""Linha de comandos PromptOps: servir a API, demo, verificacao de PRs e exportacao."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import uvicorn

from promptops.config import get_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="promptops")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="Servir a API localmente (127.0.0.1)")
    serve.add_argument("--port", type=int, default=8000)

    sub.add_parser("seed-demo", help="Cria a demo (prompt, dataset, producao inicial)")

    check = sub.add_parser("ci-check", help="Avalia prompts alterados entre duas arvores")
    check.add_argument("--base-dir", type=Path, required=True)
    check.add_argument("--head-dir", type=Path, required=True)
    check.add_argument("--summary-file", type=Path, default=None)

    sim = sub.add_parser("simulate-ab", help="Simulacao A/B SINTETICA com efeito conhecido")
    sim.add_argument("--users", type=int, default=10_000)
    sim.add_argument("--treatment-percent", type=float, default=10.0)
    sim.add_argument("--effect", type=float, default=0.0)
    sim.add_argument("--seed", type=int, default=7)

    args = parser.parse_args(argv)
    if args.command == "serve":
        uvicorn.run("promptops.main:app", host="127.0.0.1", port=args.port)
        return 0
    if args.command == "seed-demo":
        from promptops.demo import seed_demo

        print(seed_demo(get_settings()))
        return 0
    if args.command == "simulate-ab":
        import json

        from promptops.simulate import SimulationParams, run_simulation

        params = SimulationParams(
            users=args.users,
            treatment_percent=args.treatment_percent,
            effect=args.effect,
            seed=args.seed,
        )
        print(json.dumps(run_simulation(params), ensure_ascii=False, indent=2, default=str))
        return 0
    if args.command == "ci-check":
        from promptops.api.app import build_env
        from promptops.ci import check_prompt_changes, render_markdown

        result = check_prompt_changes(args.base_dir, args.head_dir, build_env(get_settings()))
        markdown = render_markdown(result)
        print(markdown)
        if args.summary_file is not None:
            args.summary_file.write_text(markdown, encoding="utf-8")
        return result.exit_code
    return 2


if __name__ == "__main__":
    sys.exit(main())
