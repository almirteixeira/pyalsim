"""Blocos não-lineares: pid, saturation, transport_delay, expression."""

from __future__ import annotations

import ast
import math
import operator
from typing import Any

from ..registry import BlockDef, FieldSpec, register
from .base import BlockBase


class PIDBlock(BlockBase):
    """PID com anti-windup por reversão da parcela integral (mesmo do web)."""

    type = "pid"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("kp", 1.0)
        self.params.setdefault("ki", 0.0)
        self.params.setdefault("kd", 0.0)
        self.integral = 0.0
        self.prevError = 0.0

    def reset(self) -> None:
        self.integral = 0.0
        self.prevError = 0.0
        super().reset()

    def n_states(self) -> int:
        return 1

    def compute(self, t: float, dt: float) -> None:
        error = self.inputs[0] if self.inputs else 0.0
        p = float(self.params.get("kp") or 0) * error
        self.integral += error * dt
        i = float(self.params.get("ki") or 0) * self.integral
        d = float(self.params.get("kd") or 0) * (error - self.prevError) / dt
        self.prevError = error
        output = p + i + d
        mn = self.params.get("min")
        mx = self.params.get("max")
        mn = float(mn) if mn is not None and math.isfinite(float(mn)) else -math.inf
        mx = float(mx) if mx is not None and math.isfinite(float(mx)) else math.inf
        if mn > mx:
            mn, mx = mx, mn
        if output > mx:
            output = mx
            self.integral -= error * dt
        elif output < mn:
            output = mn
            self.integral -= error * dt
        self.outputs[0] = output


class SaturationBlock(BlockBase):
    type = "saturation"

    def __init__(self, data: Any) -> None:
        super().__init__(data)

    def _limits(self) -> tuple[float, float]:
        mn = self.params.get("min")
        mx = self.params.get("max")
        mn = float(mn) if mn is not None and math.isfinite(float(mn)) else -math.inf
        mx = float(mx) if mx is not None and math.isfinite(float(mx)) else math.inf
        return (mx, mn) if mn > mx else (mn, mx)

    def compute(self, t: float, dt: float) -> None:
        u = self.inputs[0] if self.inputs else 0.0
        mn, mx = self._limits()
        self.outputs[0] = max(mn, min(mx, u))


class TransportDelayBlock(BlockBase):
    """Atraso de transporte: buffer de histórico + interpolação linear."""

    type = "transport_delay"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("delay", 1.0)
        self.params.setdefault("initial", 0.0)
        self.history: list[dict[str, float]] = []

    def reset(self) -> None:
        self.history = []
        super().reset()

    def compute(self, t: float, dt: float) -> None:
        T = max(0.0, float(self.params.get("delay") or 0))
        u = self.inputs[0] if self.inputs else 0.0
        h = self.history
        h.append({"t": t - dt, "v": u})
        keep = math.floor(T / dt) + 2
        if len(h) > keep + 64:
            del h[: len(h) - keep]
        if t < T:
            self.outputs[0] = float(self.params.get("initial") or 0)
            return
        target = t - T
        idx = (target - h[0]["t"]) / dt
        lo = math.floor(idx + 1e-9)
        lo = max(0, min(lo, len(h) - 1))
        hi = lo + 1
        if hi > len(h) - 1:
            self.outputs[0] = h[lo]["v"]
        else:
            frac = min(1.0, max(0.0, idx - lo))
            self.outputs[0] = h[lo]["v"] + (h[hi]["v"] - h[lo]["v"]) * frac


# ---- expression: avaliador sandbox (ast restrito, ^ -> potência) ----

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_MATH_FUNCS = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "atan2": math.atan2,
    "sinh": math.sinh,
    "cosh": math.cosh,
    "tanh": math.tanh,
    "exp": math.exp,
    "log": math.log,
    "log10": math.log10,
    "sqrt": math.sqrt,
    "abs": abs,
    "floor": math.floor,
    "ceil": math.ceil,
    "pow": operator.pow,
    "min": min,
    "max": max,
    "hypot": math.hypot,
    "degrees": math.degrees,
    "radians": math.radians,
}


def _eval_node(node: ast.AST, names: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, names)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise ValueError(f"constante não numérica: {node.value!r}")
    if isinstance(node, ast.Name):
        if node.id in names:
            return float(names[node.id])
        raise ValueError(f"nome desconhecido: {node.id!r}")
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        return _BIN_OPS[type(node.op)](
            _eval_node(node.left, names), _eval_node(node.right, names)
        )
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand, names))
    if isinstance(node, ast.Call):
        fn = node.func
        if (
            isinstance(fn, ast.Attribute)
            and isinstance(fn.value, ast.Name)
            and fn.value.id in ("Math", "math")
        ):
            fname = fn.attr
        elif isinstance(fn, ast.Name):
            fname = fn.id
        else:
            raise ValueError("chamada de função não permitida")
        if fname not in _MATH_FUNCS:
            raise ValueError(f"função desconhecida: {fname}")
        return float(_MATH_FUNCS[fname](*[_eval_node(a, names) for a in node.args]))
    raise ValueError(f"expressão não permitida: {type(node).__name__}")


def eval_expression(
    expr: str, t: float, dt: float, inputs: list[float], vars_: dict[str, float]
) -> float:
    code = expr.replace("^", "**")
    tree = ast.parse(code, mode="eval")
    names: dict[str, float] = {
        "pi": math.pi,
        "e": math.e,
        "t": float(t),
        "dt": float(dt),
    }
    names.update({k: float(v) for k, v in vars_.items()})
    for i, u in enumerate(inputs):
        names[f"u{i}"] = float(u or 0)
    names["inputs"] = [float(u or 0) for u in inputs]  # tipo especial: lista
    # repassa lista para uN via coerção — mantém simples: só escalares acima
    return _eval_node(tree, names)


class ExpressionBlock(BlockBase):
    type = "expression"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.params.setdefault("expr", "a")
        self.params.setdefault("vars", "a=1")
        n = int(float(self.params.get("inputs") or 0))
        self.params["inputs"] = n
        self.set_inputs_count(n)
        self.vars = self._parse_vars(self.params.get("vars") or "")

    @staticmethod
    def _parse_vars(text: str) -> dict[str, float]:
        out: dict[str, float] = {}
        for pair in text.split(","):
            pair = pair.strip()
            if not pair or "=" not in pair:
                continue
            k, _, v = pair.partition("=")
            k = k.strip()
            if k.isidentifier():
                try:
                    out[k] = float(v.strip())
                except ValueError:
                    pass
        return out

    def compute(self, t: float, dt: float) -> None:
        expr = self.params.get("expr") or "0"
        try:
            y = eval_expression(str(expr), t, dt, list(self.inputs), self.vars)
        except (ValueError, SyntaxError, ZeroDivisionError, OverflowError):
            y = 0.0
        self.outputs[0] = y if math.isfinite(y) else 0.0


register(
    BlockDef(
        type="pid",
        label="PID",
        category="Contínuo",
        has_state=True,
        state_count_fn=lambda b: 1,
        fields=(
            FieldSpec("kp", default=1.0),
            FieldSpec("ki", default=0.0),
            FieldSpec("kd", default=0.0),
            FieldSpec("min"),
            FieldSpec("max"),
        ),
        factory=PIDBlock,
    )
)
register(
    BlockDef(
        type="saturation",
        label="Saturação",
        category="Utilitários",
        fields=(FieldSpec("min"), FieldSpec("max")),
        factory=SaturationBlock,
    )
)
register(
    BlockDef(
        type="transport_delay",
        label="Transport Delay",
        category="Contínuo",
        fields=(FieldSpec("delay", default=1.0), FieldSpec("initial", default=0.0)),
        factory=TransportDelayBlock,
    )
)
register(
    BlockDef(
        type="expression",
        label="Expressão Livre",
        category="Utilitários",
        fields=(
            FieldSpec("expr", "text", "a"),
            FieldSpec("vars", "text", "a=1"),
            FieldSpec("inputs", "number", 0),
        ),
        factory=ExpressionBlock,
    )
)
