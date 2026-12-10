"""Blocos lineares: gain, sum, transfer, integrator (portes de *linear*)."""

from __future__ import annotations

from typing import Any

from ..registry import BlockDef, FieldSpec, register
from .base import BlockBase


class GainBlock(BlockBase):
    type = "gain"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("k", 1.0)

    def compute(self, t: float, dt: float) -> None:
        self.outputs[0] = (self.inputs[0] if self.inputs else 0.0) * float(
            self.params.get("k") or 0
        )


class SumBlock(BlockBase):
    type = "sum"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        signs = data.signs or "+-"
        self.signs = [(-1 if c == "-" else 1) for c in signs]
        self.set_inputs_count(len(self.signs))

    def compute(self, t: float, dt: float) -> None:
        s = 0.0
        for i in range(self.inputCount):
            s += (self.inputs[i] if i < len(self.inputs) else 0.0) * self.signs[i]
        self.outputs[0] = s


class TransferBlock(BlockBase):
    """Função de transferência — porte linha a linha do ``TransferFunctionBlock``."""

    type = "transfer"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.num = list(data.num if data.num is not None else [1.0])
        self.den = list(data.den if data.den is not None else [1.0, 1.0])
        self.state: list[float] = [0.0]

    def reset(self) -> None:
        order = len(self.den) - 1
        self.state = [0.0] * max(1, order)
        super().reset()

    def n_states(self) -> int:
        return max(1, len(self.den) - 1)

    def compute(self, t: float, dt: float) -> None:
        a = list(self.den)
        b = list(self.num)
        while len(b) < len(a):
            b.insert(0, 0.0)
        if a[0] != 1 and a[0] != 0:
            factor = 1.0 / a[0]
            a = [x * factor for x in a]
            b = [x * factor for x in b]
        u = self.inputs[0] if self.inputs else 0.0
        n = len(a) - 1
        if n == 0:
            self.outputs[0] = b[0] * u
            return
        x = list(self.state)
        acc = u
        for i in range(n):
            acc -= a[i + 1] * x[n - 1 - i]
        next_x = list(x)
        if n == 1:
            next_x[0] += (u - a[1] * x[0]) * dt
        else:
            for i in range(n - 1):
                next_x[i] += x[i + 1] * dt
            next_x[n - 1] += acc * dt
        self.state = next_x
        y = b[0] * u
        for i in range(n):
            idx = n - i
            c_coeff = b[idx] - b[0] * a[idx]
            y += c_coeff * x[i]
        self.outputs[0] = y


class IntegratorBlock(BlockBase):
    type = "integrator"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("initial", 0.0)
        self.xstate = float(self.params.get("initial") or 0)

    def reset(self) -> None:
        self.xstate = float(self.params.get("initial") or 0)
        super().reset()
        self.outputs[0] = self.xstate

    def n_states(self) -> int:
        return 1

    def compute(self, t: float, dt: float) -> None:
        u = self.inputs[0] if self.inputs else 0.0
        self.xstate += u * dt
        self.outputs[0] = self.xstate


register(
    BlockDef(
        type="gain",
        label="Gain",
        category="Utilitários",
        fields=(FieldSpec("k", default=1.0),),
        factory=GainBlock,
    )
)
register(
    BlockDef(
        type="sum",
        label="Sum",
        category="Utilitários",
        factory=SumBlock,
    )
)
register(
    BlockDef(
        type="transfer",
        label="Transfer Fcn",
        category="Contínuo",
        has_state=True,
        state_count_fn=lambda b: max(1, len(b.den or [1, 1]) - 1),
        factory=TransferBlock,
    )
)
register(
    BlockDef(
        type="integrator",
        label="Integrator",
        category="Contínuo",
        has_state=True,
        state_count_fn=lambda b: 1,
        fields=(FieldSpec("initial", default=0.0),),
        factory=IntegratorBlock,
    )
)
