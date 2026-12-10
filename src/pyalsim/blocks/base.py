"""Runtime base dos blocos — espelho da classe ``Block`` do ``engine.js``."""

from __future__ import annotations

import copy
from typing import Any

# Chaves de estado mutável usadas pelo snapshot/restore do RK2 (engine.js)
STATE_KEYS = (
    "outputs",
    "inputs",
    "state",
    "xstate",
    "integral",
    "prevError",
    "history",
    "_pos",
    "_angle",
    "_val",
    "signs",
    "inputCount",
    "outputCount",
    "num",
    "den",
    "vars",
    "params",
    "_innerTime",
)


class BlockBase:
    """Runtime de bloco: estado instantâneo + ``compute(t, dt)``."""

    type: str = "?"
    is_source: bool = False
    is_scope: bool = False

    def __init__(self, data: Any) -> None:
        self.data = data  # BlockData (fonte de verdade editável)
        self.id = data.id
        self.params: dict[str, Any] = dict(data.params or {})
        self.inputCount = 1
        self.outputCount = 1
        self.inputs: list[float] = [0.0] * self.inputCount
        self.outputs: list[float] = [0.0] * max(1, self.outputCount)
        self.label = data.label or self.type

    # ---- ciclo de vida ----
    def reset(self) -> None:
        self.outputs = [0.0] * max(1, self.outputCount)
        self.inputs = [0.0] * self.inputCount

    def compute(self, t: float, dt: float) -> None:
        pass

    def n_states(self) -> int:
        return 0

    def set_outputs_count(self, n: int) -> None:
        self.outputCount = max(0, n)
        self.outputs = [0.0] * max(1, self.outputCount)

    def set_inputs_count(self, n: int) -> None:
        self.inputCount = max(0, n)
        self.inputs = [0.0] * self.inputCount

    # ---- snapshot/restore (RK2) ----
    def snapshot(self) -> dict[str, Any]:
        snap: dict[str, Any] = {}
        for k in STATE_KEYS:
            if not hasattr(self, k):
                continue
            v = getattr(self, k)
            snap[k] = copy.deepcopy(v)
        return snap

    def restore(self, snap: dict[str, Any]) -> None:
        for k, v in snap.items():
            setattr(self, k, copy.deepcopy(v))


class MissingBlock(BlockBase):
    """Placeholder para diagramas com plugin ausente (``MissingBlock`` do web)."""

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.missing = True
        self.inputCount = 0
        self.outputCount = 0
        self.inputs = []
        self.outputs = [0.0]
