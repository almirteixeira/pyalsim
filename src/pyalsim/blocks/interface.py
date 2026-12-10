"""Blocos de interface: inflag, outflag, subsystem, text."""

from __future__ import annotations

from typing import Any

from ..registry import BlockDef, FieldSpec, register
from .base import BlockBase


class InputFlagBlock(BlockBase):
    type = "inflag"
    is_source = True

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("name", "in1")
        self.set_inputs_count(0)

    def compute(self, t: float, dt: float) -> None:
        pass


class OutputFlagBlock(BlockBase):
    type = "outflag"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("name", "out1")
        self.set_outputs_count(0)

    def compute(self, t: float, dt: float) -> None:
        pass


class TextBlock(BlockBase):
    type = "text"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.set_inputs_count(0)
        self.set_outputs_count(0)

    def compute(self, t: float, dt: float) -> None:
        pass


class SubsystemBlock(BlockBase):
    """Sub-diagrama aninhado (params.graph) com inflag/outflag como portas."""

    type = "subsystem"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("name", "Subsystem")
        self._inner_blocks: list[BlockBase] = []
        self._inner_connections: list[Any] = []
        self._innerTime = 0.0
        graph = self.params.get("graph")
        if graph:
            self._build_inner(graph)

    def _build_inner(self, graph: dict) -> None:
        from ..model import BlockData, Connection
        from ..registry import create_block

        inner = [BlockData.from_desc(b) for b in graph.get("blocks") or []]
        self._inner_blocks = [create_block(bd) for bd in inner]
        self._inner_connections = [
            Connection.from_desc(c) for c in graph.get("connections") or []
        ]
        inflags = [f["id"] for f in graph.get("inflags") or [] if f.get("id")]
        outflags = [f["id"] for f in graph.get("outflags") or [] if f.get("id")]
        self.set_inputs_count(len(inflags))
        self.set_outputs_count(max(1, len(outflags)))
        self._inflag_ids = inflags
        self._outflag_ids = outflags

    def reset(self) -> None:
        self._innerTime = 0.0
        for b in self._inner_blocks:
            b.reset()
        super().reset()

    def compute(self, t: float, dt: float) -> None:
        if not self._inner_blocks:
            self.outputs = [0.0] * max(1, self.outputCount)
            return
        by_id = {b.id: b for b in self._inner_blocks}
        for i, fid in enumerate(getattr(self, "_inflag_ids", [])):
            b = by_id.get(fid)
            if b is not None:
                b.outputs[0] = self.inputs[i] if i < len(self.inputs) else 0.0
        for b in self._inner_blocks:
            for i in range(b.inputCount):
                conn = next(
                    (
                        c
                        for c in self._inner_connections
                        if c.to_id == b.id and c.to_port == i
                    ),
                    None,
                )
                if conn is not None:
                    sb = by_id.get(conn.from_id)
                    b.inputs[i] = sb.outputs[conn.from_port] if sb is not None else 0.0
                else:
                    b.inputs[i] = 0.0
        for b in self._inner_blocks:
            b.compute(self._innerTime, dt)
        self._innerTime += dt
        for i, oid in enumerate(getattr(self, "_outflag_ids", [])):
            b = by_id.get(oid)
            self.outputs[i] = b.inputs[0] if b is not None and b.inputs else 0.0


register(
    BlockDef(
        type="inflag",
        label="Flag de Entrada",
        category="Utilitários",
        is_source=True,
        fields=(FieldSpec("name", "text", "in1"),),
        factory=InputFlagBlock,
    )
)
register(
    BlockDef(
        type="outflag",
        label="Flag de Saída",
        category="Utilitários",
        fields=(FieldSpec("name", "text", "out1"),),
        factory=OutputFlagBlock,
    )
)
register(
    BlockDef(
        type="text",
        label="Texto",
        category="Utilitários",
        fields=(FieldSpec("content", "text", "Texto"),),
        factory=TextBlock,
    )
)
register(
    BlockDef(
        type="subsystem",
        label="Subsystem",
        category="Sistema",
        fields=(FieldSpec("name", "text", "Subsystem"),),
        factory=SubsystemBlock,
    )
)
