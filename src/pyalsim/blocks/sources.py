"""Blocos fonte: step, sine, ramp, constant, const_rt (portes de *sources*)."""

from __future__ import annotations

import math
from typing import Any

from ..registry import BlockDef, FieldSpec, register
from .base import BlockBase


class StepBlock(BlockBase):
    type = "step"
    is_source = True

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("time", 1.0)
        self.params.setdefault("initial", 0.0)
        self.params.setdefault("final", 1.0)
        self.set_inputs_count(0)

    def compute(self, t: float, dt: float) -> None:
        self.outputs[0] = (
            float(self.params["final"])
            if t >= float(self.params["time"])
            else float(self.params["initial"])
        )


class SineBlock(BlockBase):
    type = "sine"
    is_source = True

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("amp", 1.0)
        self.params.setdefault("freq", 1.0)
        self.params.setdefault("phase", 0.0)
        self.params.setdefault("bias", 0.0)
        self.set_inputs_count(0)

    def compute(self, t: float, dt: float) -> None:
        amp = float(self.params.get("amp") or 0)
        freq = float(self.params.get("freq") or 0)
        phase = float(self.params.get("phase") or 0)
        bias = float(self.params.get("bias") or 0)
        w = 2 * math.pi * freq
        self.outputs[0] = bias + amp * math.sin(w * t + phase)


class RampBlock(BlockBase):
    type = "ramp"
    is_source = True

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("slope", 1.0)
        self.params.setdefault("start", 0.0)
        self.params.setdefault("initial", 0.0)
        self.set_inputs_count(0)

    def compute(self, t: float, dt: float) -> None:
        s = float(self.params.get("slope") or 0)
        t0 = float(self.params.get("start") or 0)
        y0 = float(self.params.get("initial") or 0)
        self.outputs[0] = y0 + s * (t - t0) if t >= t0 else y0


class ConstantBlock(BlockBase):
    type = "constant"
    is_source = True

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("value", 1.0)
        self.set_inputs_count(0)

    def compute(self, t: float, dt: float) -> None:
        self.outputs[0] = float(self.params.get("value") or 0)


class LiveConstantBlock(BlockBase):
    """Constante RT — valor editável entre simulações (vira params estático)."""

    type = "const_rt"
    is_source = True

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("value", 1.0)
        self.params.setdefault("step", 0.1)
        self.set_inputs_count(0)

    def compute(self, t: float, dt: float) -> None:
        self.outputs[0] = float(self.params.get("value") or 0)


register(
    BlockDef(
        type="step",
        label="Step Input",
        category="Fontes",
        is_source=True,
        fields=(
            FieldSpec("time", default=1.0),
            FieldSpec("initial", default=0.0),
            FieldSpec("final", default=1.0),
        ),
        factory=StepBlock,
    )
)
register(
    BlockDef(
        type="sine",
        label="Sine Wave",
        category="Fontes",
        is_source=True,
        fields=(
            FieldSpec("amp", default=1.0),
            FieldSpec("freq", default=1.0),
            FieldSpec("phase", default=0.0),
            FieldSpec("bias", default=0.0),
        ),
        factory=SineBlock,
    )
)
register(
    BlockDef(
        type="ramp",
        label="Ramp",
        category="Fontes",
        is_source=True,
        fields=(
            FieldSpec("slope", default=1.0),
            FieldSpec("start", default=0.0),
            FieldSpec("initial", default=0.0),
        ),
        factory=RampBlock,
    )
)
register(
    BlockDef(
        type="constant",
        label="Constante",
        category="Fontes",
        is_source=True,
        fields=(FieldSpec("value", default=1.0),),
        factory=ConstantBlock,
    )
)
register(
    BlockDef(
        type="const_rt",
        label="Constante RT",
        category="Fontes",
        is_source=True,
        fields=(FieldSpec("value", default=1.0), FieldSpec("step", default=0.1)),
        factory=LiveConstantBlock,
    )
)
