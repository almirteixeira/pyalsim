"""Modelo de dados do grafo AlSim: Block, Connection, Graph.

Espelha o contrato do JSON exportado por ``serializeGraph()`` do editor web:
``{ "blocks": [...], "connections": [...] }``, com campos específicos por tipo
(``num``/``den`` na raiz para ``transfer``, ``signs`` na raiz para ``sum``,
``params`` para o resto).
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Any

from .results import SimResult

# Chaves padrão do desc de bloco (fora disso vai para `extra`, preservado no save)
_STD_KEYS = {
    "id",
    "type",
    "x",
    "y",
    "w",
    "h",
    "flipped",
    "label",
    "params",
    "num",
    "den",
    "signs",
    "inputCount",
    "outputCount",
}


def _f(value: Any, default: float = 0.0) -> float:
    """Coerce params JS (string/None/NaN) para float; None/''/NaN -> default."""
    if value is None:
        return default
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return v if math.isfinite(v) else default


def state_count(b: BlockData) -> int:
    """Nº de estados de um bloco (runtime e documento concordam)."""
    if b.type == "transfer":
        return max(1, len(b.den or [1, 1]) - 1)
    if b.type == "integrator":
        return 1
    if b.type == "pid":
        kd = _f(b.params.get("kd"), 0.0)
        return 2 if kd != 0 else 1  # + estado do filtro da derivada
    return 0


def _dedupe_names(ports: list[tuple[str, Any]]) -> list[tuple[str, Any]]:
    seen: dict[str, int] = {}
    out: list[tuple[str, Any]] = []
    for name, obj in ports:
        n = seen.get(name, 0)
        seen[name] = n + 1
        out.append((name if n == 0 else f"{name}_{n + 1}", obj))
    return out


@dataclass
class Connection:
    from_id: str
    from_port: int
    to_id: str
    to_port: int
    waypoints: list[dict] = field(default_factory=list)

    @classmethod
    def from_desc(cls, d: dict) -> Connection:
        return cls(
            from_id=d["from"],
            from_port=int(d.get("fromPort", 0)),
            to_id=d["to"],
            to_port=int(d.get("toPort", 0)),
            waypoints=copy.deepcopy(d.get("waypoints") or []),
        )

    def to_desc(self) -> dict:
        return {
            "from": self.from_id,
            "fromPort": self.from_port,
            "to": self.to_id,
            "toPort": self.to_port,
            "waypoints": copy.deepcopy(self.waypoints),
        }


@dataclass
class BlockData:
    """Dados editáveis de um bloco (o que o JSON serializa)."""

    id: str
    type: str
    x: float = 0.0
    y: float = 0.0
    w: float = 100.0
    h: float = 60.0
    flipped: bool | None = None
    label: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    num: list[float] | None = None
    den: list[float] | None = None
    signs: str | None = None
    input_count: int | None = None
    output_count: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_desc(cls, d: dict) -> BlockData:
        extra = {k: copy.deepcopy(v) for k, v in d.items() if k not in _STD_KEYS}
        bd = cls(
            id=str(d["id"]),
            type=str(d["type"]),
            x=_f(d.get("x")),
            y=_f(d.get("y")),
            w=_f(d.get("w"), 100.0),
            h=_f(d.get("h"), 60.0),
            flipped=bool(d["flipped"]) if "flipped" in d else None,
            label=d.get("label"),
            params=copy.deepcopy(d.get("params") or {}),
            num=copy.deepcopy(d["num"]) if d.get("num") is not None else None,
            den=copy.deepcopy(d["den"]) if d.get("den") is not None else None,
            signs=d.get("signs"),
            input_count=d.get("inputCount"),
            output_count=d.get("outputCount"),
            extra=extra,
        )
        return bd

    def to_desc(self) -> dict:
        d: dict[str, Any] = {
            "id": self.id,
            "type": self.type,
            "x": self.x,
            "y": self.y,
            "w": self.w,
            "h": self.h,
        }
        if self.flipped is not None:
            d["flipped"] = self.flipped
        if self.label is not None:
            d["label"] = self.label
        if self.num is not None:
            d["num"] = list(self.num)
        if self.den is not None:
            d["den"] = list(self.den)
        if self.signs is not None:
            d["signs"] = self.signs
        if self.input_count is not None:
            d["inputCount"] = self.input_count
        if self.output_count is not None:
            d["outputCount"] = self.output_count
        if self.params:
            d["params"] = copy.deepcopy(self.params)
        for k, v in self.extra.items():
            d[k] = copy.deepcopy(v)
        return d

    # ---- edição ----
    def set(self, **kwargs: Any) -> BlockData:
        """Altera parâmetros/campos específicos com validação leve.

        Chaves conhecidas do tipo (``num``, ``den``, ``signs``) atualizam os
        campos de raiz; o resto entra em ``params``.
        """
        from .registry import get_block_def

        bdef = get_block_def(self.type)
        for key, value in kwargs.items():
            if key in ("num", "den", "signs", "label"):
                setattr(self, key, value)
                continue
            if bdef is not None:
                spec = bdef.field(key)
                if spec is not None:
                    value = spec.coerce(value)
            self.params[key] = value
        return self

    def signal_name(self) -> str:
        """Nome estável do sinal deste bloco (portas nomeadas, §9.1 do plano)."""
        name = self.params.get("name")
        if name:
            return str(name)
        if self.label:
            return str(self.label)
        return self.id


class Graph:
    """Diagrama de blocos: documento editável + ponto de entrada de simulação."""

    def __init__(
        self,
        blocks: list[BlockData] | None = None,
        connections: list[Connection] | None = None,
        inflags: list[dict] | None = None,
        outflags: list[dict] | None = None,
    ) -> None:
        self.blocks: dict[str, BlockData] = {}
        for b in blocks or []:
            self.blocks[b.id] = b
        self.connections: list[Connection] = list(connections or [])
        # Formato subset de subsystem (exportSubsystem): [{id, name}]
        self.inflags: list[dict] = copy.deepcopy(inflags or [])
        self.outflags: list[dict] = copy.deepcopy(outflags or [])

    # ---- acesso ----
    def get(self, block_id: str) -> BlockData:
        try:
            return self.blocks[block_id]
        except KeyError:
            raise KeyError(f"bloco inexistente: {block_id!r}") from None

    def __getitem__(self, block_id: str) -> BlockData:
        return self.get(block_id)

    def __contains__(self, block_id: str) -> bool:
        return block_id in self.blocks

    def set_param(self, block_id: str, **kwargs: Any) -> Graph:
        self.get(block_id).set(**kwargs)
        return self

    # ---- portas (§9.1 do plano) ----
    def input_ports(self) -> list[tuple[str, BlockData]]:
        """Entradas do sistema: inflags **e** fontes (cada nó injetável)."""
        from .registry import get_block_def

        ports: list[tuple[str, BlockData]] = []
        for b in self.blocks.values():
            bdef = get_block_def(b.type)
            if b.type == "inflag" or (bdef is not None and bdef.is_source):
                ports.append((b.signal_name(), b))
        return _dedupe_names(ports)

    def output_ports(self) -> list[tuple[str, BlockData, int]]:
        """Saídas do sistema: outflags + scopes (multi-canal vira várias portas)."""
        from .registry import get_block_def

        flat: list[tuple[str, BlockData]] = []
        channels: dict[str, int] = {}
        for b in self.blocks.values():
            bdef = get_block_def(b.type)
            if bdef is not None and bdef.is_scope:
                n = bdef.channel_count(b)
                channels[b.id] = n
                for i in range(n):
                    name = b.signal_name() if n == 1 else f"{b.signal_name()}.u{i}"
                    flat.append((name, b))
            elif b.type == "outflag":
                channels[b.id] = 1
                flat.append((b.signal_name(), b))
        names = _dedupe_names(flat)
        ports: list[tuple[str, BlockData, int]] = []
        ch_pos: dict[str, int] = {}
        for name, b in names:
            i = ch_pos.get(b.id, 0)
            ch_pos[b.id] = i + 1
            ports.append((name, b, i))
        return ports

    def state_names(self) -> list[str]:
        """Ordem determinística dos estados (para ``X0`` de initial_response)."""
        names: list[str] = []
        for b in self.blocks.values():
            for i in range(state_count(b)):
                names.append(f"{b.id}.x{i + 1}")
        return names

    # ---- simulação ----
    def simulate(
        self,
        duration: float = 10.0,
        dt: float = 0.01,
        method: str = "euler",
        u: dict[str, Any] | None = None,
        probes: list[str] | None = None,
    ) -> SimResult:
        """Roda a simulação e devolve um ``SimResult`` (séries em NumPy).

        ``method``: ``"euler"`` / ``"rk2"`` (paridade com o web) ou um solver de
        ``scipy.integrate.solve_ivp`` (``"rk45"``, ``"radau"``, ``"bdf"``, ...).
        ``u``: sinais de entrada por nome de port (float, array ou callable(t)).
        """
        from .engine import simulate_graph

        return simulate_graph(
            self, duration=duration, dt=dt, method=method, u=u, probes=probes
        )

    def run(self, *args: Any, **kwargs: Any) -> SimResult:
        return self.simulate(*args, **kwargs)

    # ---- ponte python-control ----
    def to_control(self, **kwargs: Any):
        from .control_bridge import to_control

        return to_control(self, **kwargs)

    # ---- serialização ----
    def to_desc(self) -> dict:
        d: dict[str, Any] = {
            "blocks": [b.to_desc() for b in self.blocks.values()],
            "connections": [c.to_desc() for c in self.connections],
        }
        if self.inflags:
            d["inflags"] = copy.deepcopy(self.inflags)
        if self.outflags:
            d["outflags"] = copy.deepcopy(self.outflags)
        return d

    @classmethod
    def from_desc(cls, d: dict) -> Graph:
        if not isinstance(d, dict) or "blocks" not in d:
            raise ValueError("JSON inválido de esquema: esperado objeto com 'blocks'")
        blocks = [BlockData.from_desc(b) for b in d.get("blocks") or []]
        conns = [Connection.from_desc(c) for c in d.get("connections") or []]
        return cls(
            blocks=blocks,
            connections=conns,
            inflags=d.get("inflags"),
            outflags=d.get("outflags"),
        )
