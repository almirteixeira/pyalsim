"""Scopes: registradores de sinal que viram **saídas** do sistema (§9.1)."""

from __future__ import annotations

from typing import Any

from ..registry import BlockDef, FieldSpec, register
from .base import BlockBase


class ScopeBlock(BlockBase):
    """Scope de 1 canal — grava history [{t, val}] como o web."""

    type = "scope"
    is_scope = True

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.history: list[dict[str, float]] = []
        self.set_outputs_count(0)

    def reset(self) -> None:
        self.history = []
        super().reset()

    def compute(self, t: float, dt: float) -> None:
        self.history.append({"t": t, "val": self.inputs[0] if self.inputs else 0.0})


class MultiScopeBlock(ScopeBlock):
    """Scope de N canais — cada canal vira uma saída nomeada ``id.uN``."""

    type = "multi_scope"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        n = int(float(self.params.get("inputs") or 2))
        self.params["inputs"] = n
        self.set_inputs_count(n)
        self.history = []

    def compute(self, t: float, dt: float) -> None:
        vals = [
            self.inputs[i] if i < len(self.inputs) else 0.0
            for i in range(self.inputCount)
        ]
        self.history.append({"t": t, "vals": vals})


class ValueScopeBlock(ScopeBlock):
    type = "value_scope"


class RtScopeBlock(ScopeBlock):
    type = "rt_scope"


class MotorScopeBlock(ScopeBlock):
    type = "motor_scope"


class TankScopeBlock(ScopeBlock):
    type = "tank_scope"


class LinearActScopeBlock(ScopeBlock):
    type = "linear_act_scope"


def _scope_def(type_name: str, label: str, factory: type, order: int = 0) -> None:
    register(
        BlockDef(
            type=type_name,
            label=label,
            category="Saída",
            is_scope=True,
            channels_fn=lambda b: (
                int(float((b.params or {}).get("inputs") or 1))
                if type_name == "multi_scope"
                else 1
            ),
            fields=(FieldSpec("inputs", "number", 2),)
            if type_name == "multi_scope"
            else (),
            factory=factory,
            extra={"order": order},
        )
    )


_scope_def("scope", "Scope", ScopeBlock, 10)
_scope_def("rt_scope", "Scope RT", RtScopeBlock, 20)
_scope_def("multi_scope", "Multi Scope", MultiScopeBlock, 30)
_scope_def("value_scope", "Value Scope", ValueScopeBlock, 40)
_scope_def("motor_scope", "Motor Scope", MotorScopeBlock, 50)
_scope_def("tank_scope", "Tank Scope", TankScopeBlock, 60)
_scope_def("linear_act_scope", "Linear Act Scope", LinearActScopeBlock, 70)
