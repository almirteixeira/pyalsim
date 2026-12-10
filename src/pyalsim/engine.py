"""Motor de simulação — porte fiel do ``engine.js`` (Euler/RK2) + solvers scipy.

Modos de ``method``:
- ``"euler"`` / ``"rk2"`` — atualização simultânea do web (golden tests);
- ``"rk45"``, ``"radau"``, ``"bdf"``, ``"lsoda"``... — ``scipy.integrate.solve_ivp``
  (o mesmo motor por baixo da python-control);
- ``"control"`` — ``control.forced_response`` (resposta LTI da própria control).
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from .model import Graph, state_count
from .registry import create_block
from .results import SimResult

if TYPE_CHECKING:
    from .blocks.base import BlockBase

SCIPY_METHODS = {"rk45", "rk23", "dop853", "radau", "bdf", "lsoda"}
DISCRETE_METHODS = {"euler", "rk2"}
# solve_ivp exige nomes capitalizados
_SCIPY_NAME = {
    "rk45": "RK45",
    "rk23": "RK23",
    "dop853": "DOP853",
    "radau": "Radau",
    "bdf": "BDF",
    "lsoda": "LSODA",
}

# Filtro da derivada do PID no modo contínuo (kd≠0): y += kd*N*(e - xf)
PID_FILTER_N = 100.0


class _Runtime:
    """Blocos instanciados + mapa de conexões pronto para steppar."""

    def __init__(self, graph: Graph) -> None:
        self.blocks: list[BlockBase] = [create_block(b) for b in graph.blocks.values()]
        self.by_id: dict[str, BlockBase] = {b.id: b for b in self.blocks}
        self.conn_map: dict[tuple[str, int], tuple[str, int]] = {}
        for c in graph.connections:
            self.conn_map[(c.to_id, c.to_port)] = (c.from_id, c.from_port)
        for b in self.blocks:
            b.reset()

    def resolve_inputs(
        self, output_lookup: dict[str, list[float]] | None = None
    ) -> None:
        for b in self.blocks:
            for i in range(b.inputCount):
                key = (b.id, i)
                if key in self.conn_map:
                    src_id, src_port = self.conn_map[key]
                    outs = (
                        output_lookup[src_id]
                        if output_lookup
                        else self.by_id[src_id].outputs
                    )
                    b.inputs[i] = outs[src_port] if src_port < len(outs) else 0.0
                else:
                    b.inputs[i] = 0.0

    def step(self, t: float, dt: float, method: str) -> None:
        if method == "rk2":
            snaps = [b.snapshot() for b in self.blocks]
            self.resolve_inputs(None)
            for b in self.blocks:
                b.compute(t, dt / 2)
            mid = {b.id: list(b.outputs) for b in self.blocks}
            for b, s in zip(self.blocks, snaps):
                b.restore(s)
            self.resolve_inputs(mid)
            for b in self.blocks:
                b.compute(t, dt)
            return
        # euler: atualização simultânea (fiel ao engine.js)
        self.resolve_inputs(None)
        for b in self.blocks:
            b.compute(t, dt)


# ---------------------------------------------------------------------------
# Modelo contínuo (scipy / control): estados concatenados + álgebra topológica
# ---------------------------------------------------------------------------


class ContinuousModel:
    """Estados: transfer | integrator | pid(int, xf). Fontes viram portas externas.

    - ``u_vec`` (lista alinhada a ``graph.input_ports()``): valor de cada porta.
      ``None`` na posição = usa o gerador do próprio bloco (params).
    - ``external_ports=True``: fontes são exclusivamente portas (modo ``to_control``).
    """

    def __init__(
        self,
        graph: Graph,
        external_ports: bool = False,
        pid_filter_n: float = PID_FILTER_N,
    ) -> None:
        self.graph = graph
        self.external_ports = external_ports
        self.pid_filter_n = pid_filter_n
        self.rt = _Runtime(graph)
        self.order = self._topo_order()
        self.input_blocks = [
            (name, self.rt.by_id[b.id]) for name, b in graph.input_ports()
        ]
        self.output_ports = [
            (name, self.rt.by_id[b.id], ch) for name, b, ch in graph.output_ports()
        ]
        self.stateful = [
            b for b in self.rt.blocks if state_count(graph.blocks[b.id]) > 0
        ]
        self.n = sum(state_count(graph.blocks[b.id]) for b in self.stateful)
        self.slices: dict[str, slice] = {}
        off = 0
        for b in self.stateful:
            k = state_count(graph.blocks[b.id])
            self.slices[b.id] = slice(off, off + k)
            off += k

    # -- topologia (só arestas com feedthrough; estados cortam o grafo) --
    @staticmethod
    def _has_feedthrough(b: BlockBase) -> bool:
        """A saída do bloco depende da entrada no mesmo instante?

        É o que fecha laços algébricos: integrador, transfer com b0=0,
        atraso de transporte e fontes têm saída conhecida sem ler a entrada.
        """
        t = b.type
        if t in (
            "integrator", "transport_delay", "inflag", "outflag", "text",
            "step", "sine", "ramp", "constant", "const_rt",
        ):
            return False
        if t == "transfer":
            bb = list(b.num or [1.0])
            den = b.den or [1.0, 1.0]
            while len(bb) < len(den):
                bb.insert(0, 0.0)
            return bool(bb) and bb[0] != 0
        if t == "pid":
            kp = float(b.params.get("kp") or 0)
            kd = float(b.params.get("kd") or 0)
            return kp != 0 or kd != 0
        from .registry import get_block_def

        bdef = get_block_def(t)
        # scopes só observam (não alimentam ninguém); gain/sum/sat/expr/subsystem sim
        return not (bdef is not None and bdef.is_scope)

    def _topo_order(self) -> list[BlockBase]:
        ft = {b.id for b in self.rt.blocks if self._has_feedthrough(b)}
        deps: dict[str, set[str]] = {b.id: set() for b in self.rt.blocks}
        for (to_id, _), (from_id, _) in self.rt.conn_map.items():
            if to_id in ft and from_id in ft:
                deps.setdefault(to_id, set()).add(from_id)
        order: list[BlockBase] = []
        seen: set[str] = set()
        stack: list[str] = []

        def visit(bid: str) -> None:
            if bid in seen:
                return
            if bid in stack:
                ciclo = " -> ".join(stack[stack.index(bid) :] + [bid])
                raise ValueError(
                    f"laço puramente algébrico: {ciclo}. "
                    "Quebre com um integrador/transfer com estado, ou use method='euler'."
                )
            stack.append(bid)
            for d in sorted(deps.get(bid, ())):
                visit(d)
            stack.pop()
            seen.add(bid)
            order.append(self.rt.by_id[bid])

        for b in self.rt.blocks:
            visit(b.id)
        return order

    # -- estado --
    def get_x(self) -> list[float]:
        x = [0.0] * self.n
        for b in self.stateful:
            sl = self.slices[b.id]
            if b.type == "transfer":
                vals = list(b.state)
            elif b.type == "integrator":
                vals = [b.xstate]
            else:
                vals = [b.integral]
                if sl.stop - sl.start == 2:
                    vals.append(0.0)  # xf do filtro da derivada
            for i, v in enumerate(vals):
                x[sl.start + i] = float(v)
        return x

    def set_x(self, x: Any) -> None:
        for b in self.stateful:
            sl = self.slices[b.id]
            vals = [float(x[i]) for i in range(sl.start, sl.stop)]
            if b.type == "transfer":
                b.state = vals
            elif b.type == "integrator":
                b.xstate = vals[0]
            else:
                b.integral = vals[0]
                b._xf = vals[1] if len(vals) > 1 else 0.0

    def _pid_xf(self, x: Any, b: BlockBase) -> float:
        sl = self.slices[b.id]
        return float(x[sl.start + 1]) if sl.stop - sl.start == 2 else 0.0

    def _output_of(self, b: BlockBase) -> float:
        """y do bloco dinâmico a partir do estado atual (sem integrar)."""
        if b.type == "integrator":
            return float(b.xstate)
        if b.type == "transfer":
            a = list(b.den)
            bb = list(b.num)
            while len(bb) < len(a):
                bb.insert(0, 0.0)
            if a and a[0] not in (1, 0):
                f = 1.0 / a[0]
                a = [v * f for v in a]
                bb = [v * f for v in bb]
            u = b.inputs[0] if b.inputs else 0.0
            n = len(a) - 1
            if n == 0:
                return bb[0] * u
            y = bb[0] * u
            for i in range(n):
                idx = n - i
                y += (bb[idx] - bb[0] * a[idx]) * b.state[i]
            return y
        # pid
        inp = b.inputs[0] if b.inputs else 0.0
        kp = float(b.params.get("kp") or 0)
        ki = float(b.params.get("ki") or 0)
        kd = float(b.params.get("kd") or 0)
        y = kp * inp + ki * float(b.integral)
        if kd != 0:
            y += kd * self.pid_filter_n * (inp - float(getattr(b, "_xf", 0.0)))
        return y

    # -- avaliação --
    def algebraic(self, t: float, u_vec: list[float] | None) -> None:
        """Resolve portas + entradas/saídas sem estado em ordem topológica."""
        rt = self.rt
        skip: set[str] = set()
        for j, (name, blk) in enumerate(self.input_blocks):
            if u_vec is not None and j < len(u_vec) and u_vec[j] is not None:
                blk.outputs[0] = float(u_vec[j])
                skip.add(blk.id)
            elif self.external_ports:
                blk.outputs[0] = 0.0
                skip.add(blk.id)
        for b in self.order:
            for i in range(b.inputCount):
                key = (b.id, i)
                if key in rt.conn_map:
                    src_id, src_port = rt.conn_map[key]
                    outs = rt.by_id[src_id].outputs
                    b.inputs[i] = outs[src_port] if src_port < len(outs) else 0.0
                else:
                    b.inputs[i] = 0.0
            if b.id in skip or b.type in ("outflag", "text"):
                continue
            if state_count(self.graph.blocks[b.id]) > 0:
                b.outputs[0] = self._output_of(b)  # saída algébrica do estado atual
                continue
            b.compute(t, 0.0)

    def outputs_vec(self) -> list[float]:
        out = []
        for name, b, ch in self.output_ports:
            v = b.inputs[ch] if ch < len(b.inputs) else 0.0
            out.append(float(v))
        return out

    def deriv(self, t: float, x: Any, u_vec: list[float] | None) -> list[float]:
        self.set_x(x)
        self.algebraic(t, u_vec)
        dx = [0.0] * self.n
        for b in self.stateful:
            inp = b.inputs[0] if b.inputs else 0.0
            sl = self.slices[b.id]
            if b.type == "integrator":
                dx[sl.start] = inp
            elif b.type == "transfer":
                a = list(b.den)
                if a and a[0] not in (1, 0):
                    f = 1.0 / a[0]
                    a = [v * f for v in a]
                n = len(a) - 1
                vals = [float(x[i]) for i in range(sl.start, sl.stop)]
                if n == 1:
                    dx[sl.start] = inp - a[1] * vals[0]
                else:
                    for i in range(n - 1):
                        dx[sl.start + i] = vals[i + 1]
                    acc = inp
                    for i in range(n):
                        acc -= a[i + 1] * vals[n - 1 - i]
                    dx[sl.start + n - 1] = acc
            elif b.type == "pid":
                kp = float(b.params.get("kp") or 0)
                ki = float(b.params.get("ki") or 0)
                kd = float(b.params.get("kd") or 0)
                integral = float(x[sl.start])
                xf = self._pid_xf(x, b)
                out = kp * inp + ki * integral
                if kd != 0:
                    out += kd * self.pid_filter_n * (inp - xf)
                lo = b.params.get("min")
                hi = b.params.get("max")
                lo = (
                    float(lo)
                    if lo is not None and math.isfinite(float(lo))
                    else -math.inf
                )
                hi = (
                    float(hi)
                    if hi is not None and math.isfinite(float(hi))
                    else math.inf
                )
                if (out >= hi and inp > 0) or (out <= lo and inp < 0):
                    dx[sl.start] = 0.0  # anti-windup: integração condicional
                else:
                    dx[sl.start] = inp
                if kd != 0:
                    dx[sl.start + 1] = self.pid_filter_n * (inp - xf)
        return dx


# ---------------------------------------------------------------------------
# Laçamento discreto (paridade web)
# ---------------------------------------------------------------------------


def _record_targets(
    graph: Graph, rt: _Runtime, probes: list[str] | None
) -> list[tuple[str, Any, str]]:
    """(nome_série, bloco_runtime, modo) — 'histN' (scope), 'input' (outflag), 'output'."""
    targets: list[tuple[str, Any, str]] = []
    used: set[str] = set()
    for name, b, ch in graph.output_ports():
        rb = rt.by_id[b.id]
        if b.type == "outflag":
            targets.append((name, rb, "input"))
        else:
            targets.append((name, rb, f"hist{ch}"))
        used.add(name)
    for p in probes or []:
        b = graph.blocks.get(p)
        if b is None:
            raise KeyError(f"probe inexistente: {p!r}")
        if p not in used:
            targets.append((p, rt.by_id[p], "output"))
    return targets


def _u_vec_at(
    graph: Graph, u: dict[str, Any] | None, t: float, override: set[str]
) -> list[float]:
    vec: list[float] = []
    for name, blk in graph.input_ports():
        if name in (u or {}):
            v = u[name]
            override.add(blk.id)
            vec.append(float(v(t) if callable(v) else v))
        else:
            vec.append(None)  # type: ignore[arg-type]
    return vec


def _simulate_discrete(
    graph: Graph,
    duration: float,
    dt: float,
    method: str,
    u: dict[str, Any] | None,
    probes: list[str] | None,
) -> SimResult:
    import numpy as np

    rt = _Runtime(graph)
    targets = _record_targets(graph, rt, probes)
    series: dict[str, list[float]] = {name: [] for name, _, _ in targets}
    times: list[float] = []
    total_steps = math.ceil(duration / dt)
    t = 0.0
    input_blocks = [(name, rt.by_id[b.id]) for name, b in graph.input_ports()]
    for _ in range(total_steps + 1):
        driven: set[str] = set()
        for name, blk in input_blocks:
            if u and name in u:
                v = u[name]
                blk.outputs[0] = float(v(t) if callable(v) else v)
                driven.add(blk.id)
        rt.resolve_inputs(None)
        for b in rt.blocks:
            if b.id in driven:
                continue
            b.compute(t, dt)
        times.append(t)
        for name, b, how in targets:
            if how.startswith("hist"):
                ch = int(how[4:])
                h = b.history[-1] if b.history else None
                if h is None:
                    v = 0.0
                elif "vals" in h:
                    v = h["vals"][ch] if ch < len(h["vals"]) else 0.0
                else:
                    v = h["val"]
            elif how == "input":
                v = b.inputs[0] if b.inputs else 0.0
            else:
                v = b.outputs[0] if b.outputs else 0.0
            series[name].append(float(v))
        t += dt
    for b in rt.blocks:
        if b.data is not None and getattr(b, "params", None) is not None:
            b.data.params = dict(b.params)
    return SimResult(
        t=np.asarray(times, dtype=float),
        series={k: np.asarray(v, dtype=float) for k, v in series.items()},
    )


def _source_waveform(b: Any, t: float) -> float:
    b.compute(t, 0.0)
    return float(b.outputs[0])


def _simulate_scipy(
    graph: Graph,
    duration: float,
    dt: float,
    method: str,
    u: dict[str, Any] | None,
    probes: list[str] | None,
) -> SimResult:
    import numpy as np
    from scipy.integrate import solve_ivp

    mal = {b.type for b in graph.blocks.values() if b.type in ("transport_delay", "subsystem")}
    if mal:
        raise ValueError(
            f"method={method!r} não suporta {sorted(mal)} (memória/histórico fora do "
            "vetor de estados); use 'euler'/'rk2' ou to_control(pade=n)."
        )
    model = ContinuousModel(graph, external_ports=False)
    targets = _record_targets(graph, model.rt, probes)
    n_steps = math.ceil(duration / dt)
    t_eval = np.linspace(0.0, n_steps * dt, n_steps + 1)
    x0 = model.get_x()

    def vec_at(t: float) -> list[float | None]:
        out: list[float | None] = []
        for name, blk in model.input_blocks:
            if u and name in u:
                v = u[name]
                out.append(float(v(t) if callable(v) else v))
            else:
                out.append(None)  # gerador do próprio bloco
        return out

    def f(t: float, x: Any) -> list[float]:
        return model.deriv(t, x, vec_at(t))

    sol = solve_ivp(
        f,
        (0.0, float(t_eval[-1])),
        x0,
        method=_SCIPY_NAME[method],
        t_eval=t_eval,
        rtol=1e-6,
        atol=1e-8,
    )
    if not sol.success:
        raise RuntimeError(f"solve_ivp falhou: {sol.message}")

    series: dict[str, list[float]] = {name: [] for name, _, _ in targets}
    for k, t in enumerate(sol.t):
        model.set_x(sol.y[:, k])
        model.algebraic(float(t), vec_at(float(t)))
        for name, b, how in targets:
            if how.startswith("hist") or how == "input":
                ch = int(how[4:]) if how.startswith("hist") else 0
                v = b.inputs[ch] if ch < len(b.inputs) else 0.0
            else:
                v = b.outputs[0] if b.outputs else 0.0
            series[name].append(float(v))
    return SimResult(
        t=np.asarray(sol.t, dtype=float),
        series={k: np.asarray(v, dtype=float) for k, v in series.items()},
    )


def _simulate_control(
    graph: Graph,
    duration: float,
    dt: float,
    u: dict[str, Any] | None,
    probes: list[str] | None,
) -> SimResult:
    """Resposta via python-control (``forced_response``) — grafos lineares."""
    import numpy as np

    from .control_bridge import build_input_matrix, is_linear, to_control

    if not is_linear(graph):
        raise ValueError(
            "method='control' exige grafo linear (gain/sum/transfer/integrator/pid); "
            "use 'euler'/'rk2' ou solver scipy para não-lineares."
        )
    sys = to_control(graph)
    n_steps = math.ceil(duration / dt)
    T = np.linspace(0.0, n_steps * dt, n_steps + 1)
    U = build_input_matrix(graph, T, u)
    import control as ct

    if U is None or U.size == 0:
        resp = ct.initial_response(sys, T=T, X0=[0.0] * sys.nstates)
    else:
        resp = ct.forced_response(sys, T=T, U=U)
    y = np.atleast_2d(resp.outputs)
    names = [p[0] for p in graph.output_ports()]
    series = {name: y[i] for i, name in enumerate(names) if i < y.shape[0]}
    return SimResult(t=np.asarray(resp.time, dtype=float), series=series)


def simulate_graph(
    graph: Graph,
    duration: float = 10.0,
    dt: float = 0.01,
    method: str = "euler",
    u: dict[str, Any] | None = None,
    probes: list[str] | None = None,
) -> SimResult:
    if dt <= 0:
        raise ValueError("dt deve ser > 0")
    if method in DISCRETE_METHODS:
        return _simulate_discrete(graph, duration, dt, method, u, probes)
    if method in SCIPY_METHODS:
        return _simulate_scipy(graph, duration, dt, method, u, probes)
    if method in ("control", "exact", "zoh"):
        return _simulate_control(graph, duration, dt, u, probes)
    raise ValueError(
        f"method desconhecido: {method!r} (use 'euler', 'rk2', {sorted(SCIPY_METHODS)}, 'control')"
    )
