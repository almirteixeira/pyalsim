"""Leitura/escrita do JSON de esquemas do AlSim (round-trip fiel)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .model import Graph


def _nan_to_none(obj: Any) -> Any:
    """JSON.stringify do JS grava NaN/Infinity como null — replicar aqui."""
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, dict):
        return {k: _nan_to_none(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_nan_to_none(v) for v in obj]
    return obj


def loads(text: str) -> Graph:
    return Graph.from_desc(json.loads(text))


def load(path: str | Path) -> Graph:
    return loads(Path(path).read_text(encoding="utf-8"))


def dumps(graph: Graph, indent: int | None = 2) -> str:
    return json.dumps(_nan_to_none(graph.to_desc()), indent=indent, ensure_ascii=False)


def save(graph: Graph, path: str | Path, indent: int | None = 2) -> None:
    Path(path).write_text(dumps(graph, indent=indent), encoding="utf-8")
