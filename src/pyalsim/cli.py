"""CLI: ``pyalsim run diagrama.json --dt 0.01 --dur 10``."""

from __future__ import annotations

import argparse
from pathlib import Path

from .io import load
from .registry import _ensure_loaded


def main(argv: list[str] | None = None) -> int:
    _ensure_loaded()
    p = argparse.ArgumentParser(prog="pyalsim", description="Simula diagramas AlSim")
    sub = p.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="roda uma simulação e grava CSV")
    run.add_argument("graph", type=Path)
    run.add_argument("--dt", type=float, default=0.01)
    run.add_argument("--dur", type=float, default=10.0)
    run.add_argument("--method", default="euler")
    run.add_argument("--out", type=Path, default=None)
    run.add_argument("--plot", type=Path, default=None,
                     help="grava também o gráfico dos scopes (PNG)")

    info = sub.add_parser("info", help="mostra blocos, portas e estados")
    info.add_argument("graph", type=Path)

    args = p.parse_args(argv)
    g = load(args.graph)

    if args.cmd == "info":
        print(f"blocos: {len(g.blocks)}  conexões: {len(g.connections)}")
        print("entradas:", [n for n, _ in g.input_ports()])
        print("saídas:  ", [n for n, _, _ in g.output_ports()])
        print("estados: ", g.state_names())
        return 0

    res = g.simulate(duration=args.dur, dt=args.dt, method=args.method)
    out = args.out or args.graph.with_suffix(".csv")
    res.to_csv(out)
    print(f"{len(res.t)} amostras -> {out}")
    if args.plot:
        res.plot_scopes(title=args.graph.stem, save=args.plot)
        print(f"gráfico -> {args.plot}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
