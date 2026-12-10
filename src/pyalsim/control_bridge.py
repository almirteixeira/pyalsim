"""Ponte para a ``python-control`` — §9 do planejamento.

``to_control()`` devolve um sistema que aceita a API completa da control:
``step_response``, ``initial_response(sys, X0=[...])``, ``nyquist``, ``bode_plot``,
``forced_response`` etc. Portas nomeadas (§9.1): entradas = inflags + fontes;
saídas = outflags + scopes; estados = transfer/integrator/pid (ordem determinística).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np

from .engine import PID_FILTER_N, ContinuousModel
from .model import Graph, state_count

if TYPE_CHECKING:
    from numpy.typing import NDArray

LINEAR_TYPES = {"gain", "sum", "transfer", "integrator", "pid", "text"}
# Blocos que viram portas/saídas (não são dinâmica): fora da checagem de linearidade
PORT_TYPES = {"inflag", "outflag", "step", "sine", "ramp", "constant", "const_rt"}


def _scope_type(t: str) -> bool:
    from .registry import get_block_def

    bdef = get_block_def(t)
    return bdef is not None and bdef.is_scope


def is_linear(graph: Graph) -> bool:
    """True se toda a dinâmica é LTI (fontes e scopes são só portas)."""
    for b in graph.blocks.values():
        if b.type in PORT_TYPES or _scope_type(b.type):
            continue
        if b.type not in LINEAR_TYPES:
            return False
        if b.type == "pid":
            mn, mx = b.params.get("min"), b.params.get("max")
            if mn is not None or mx is not None:
                return False  # saturação do PID é não-linear
    return True


def _has_transport_delay(graph: Graph) -> bool:
    return any(b.type == "transport_delay" for b in graph.blocks.values())


def _apply_pade(graph: Graph, order: int) -> Graph:
    """Substitui cada transport_delay por um transfer de Padé (explícito)."""
    import control as ct

    g = Graph.from_desc(graph.to_desc())
    conns_from: dict[str, list[Any]] = {}
    for c in g.connections:
        conns_from.setdefault(c.from_id, []).append(c)
    for b in list(g.blocks.values()):
        if b.type != "transport_delay":
            continue
        T = float(b.params.get("delay") or 0)
        num, den = ct.pade(T, order)
        b.type = "transfer"
        b.num = [float(v) for v in np.atleast_1d(num)]
        b.den = [float(v) for v in np.atleast_1d(den)]
        b.params = {}
    return g


def _probe_lti(
    model: ContinuousModel, pid_filter_n: float = PID_FILTER_N
) -> tuple[NDArray, NDArray, NDArray, NDArray]:
    """Monta (A, B, C, D) por sondagem — o modelo é linear, logo exato."""
    n = model.n
    m = len(model.input_blocks)
    p = len(model.output_ports)
    A = np.zeros((n, n))
    B = np.zeros((n, m))
    C = np.zeros((p, n))
    D = np.zeros((p, m))
    t = 0.0
    u0 = [0.0] * m
    for i in range(n):
        x = np.zeros(n)
        x[i] = 1.0
        A[:, i] = model.deriv(t, x, u0)
        model.set_x(x)
        model.algebraic(t, u0)
        C[:, i] = model.outputs_vec()
    x0 = np.zeros(n)
    for j in range(m):
        u = list(u0)
        u[j] = 1.0
        B[:, j] = model.deriv(t, x0, u)
        model.set_x(x0)
        model.algebraic(t, u)
        D[:, j] = model.outputs_vec()
    return A, B, C, D


def to_control(
    graph: Graph,
    inputs: list[str] | None = None,
    outputs: list[str] | None = None,
    pade: int | None = None,
    name: str = "alsim",
) -> Any:
    """Converte o diagrama num sistema ``python-control``.

    - Grafo linear -> ``ct.StateSpace`` (nyquist/bode/step/initial_response ok).
    - Grafo com não-linearidades -> ``ct.NonlinearIOSystem`` (resposta temporal ok;
      análise em frequência recusa com erro claro da própria control).
    - ``pade=n``: aproxima cada ``transport_delay`` por Padé de ordem n.
    - ``inputs``/``outputs``: força a seleção/nome de portas.
    """
    import control as ct

    if _has_transport_delay(graph):
        if pade is None:
            raise ValueError(
                "transport_delay não é LTI de dimensão finita; "
                "use to_control(pade=n) para aproximação de Padé explícita, "
                "ou simulate() no domínio do tempo."
            )
        graph = _apply_pade(graph, pade)

    model = ContinuousModel(graph, external_ports=True)
    in_names = [n for n, _ in model.input_blocks]
    out_names = [n for n, _, _ in model.output_ports]
    if not out_names:
        raise ValueError(
            "o diagrama não tem saídas: acrescente um scope ou outflag para "
            "escolher o que observar (scope vira saída do sistema)."
        )
    state_names = []
    for b in model.stateful:
        k = state_count(graph.blocks[b.id])
        for i in range(k):
            state_names.append(f"{b.id}.x{i + 1}")

    if inputs is not None:
        in_names = list(inputs)
    if outputs is not None:
        out_names = list(outputs)

    def make_nonlinear() -> Any:
        def updfcn(t: float, x: Any, u: Any, params: Any = None) -> Any:
            return np.asarray(model.deriv(float(t), x, [float(v) for v in u]))

        def outfcn(t: float, x: Any, u: Any, params: Any = None) -> Any:
            model.set_x(x)
            model.algebraic(float(t), [float(v) for v in u])
            return np.asarray(model.outputs_vec())

        n = model.n
        return ct.NonlinearIOSystem(
            updfcn,
            outfcn,
            inputs=in_names,
            outputs=out_names,
            states=state_names if n else [],
            name=name,
        )

    if not is_linear(graph):
        return make_nonlinear()

    A, B, C, D = _probe_lti(model)
    if len(in_names) == 0:
        # control 0.10 não monta StateSpace com 0 entradas (D é esmagado);
        # o sistema autônomo (só X0) segue funcional como IOSystem linear.
        return make_nonlinear()
    try:
        return ct.ss(
            A,
            B,
            C,
            D,
            inputs=in_names,
            outputs=out_names,
            states=state_names,
            name=name,
        )
    except TypeError:
        return ct.ss(A, B, C, D, name=name)


def build_input_matrix(
    graph: Graph, T: NDArray, u: dict[str, Any] | None = None
) -> NDArray | None:
    """Matriz U (n_inputs, len(T)) com as formas de onda das fontes/params."""
    model = ContinuousModel(graph, external_ports=True)
    m = len(model.input_blocks)
    if m == 0:
        return None
    U = np.zeros((m, len(T)))
    for j, (name, blk) in enumerate(model.input_blocks):
        for k, t in enumerate(T):
            if u and name in u:
                v = u[name]
                U[j, k] = float(v(t) if callable(v) else v)
            elif blk.type == "inflag":
                U[j, k] = 0.0
            else:
                blk.compute(float(t), 0.0)
                U[j, k] = float(blk.outputs[0])
    return U
