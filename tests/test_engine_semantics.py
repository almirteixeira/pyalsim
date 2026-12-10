"""Semântica de simulação — paridade com o engine.js (atualização simultânea)."""

import math

import numpy as np
import pytest

from pyalsim import Graph


def make(blocks, connections):
    return Graph.from_desc({"blocks": blocks, "connections": connections})


def test_step_no_tempo():
    g = make(
        [
            {
                "id": "s",
                "type": "step",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"time": 1.0, "initial": 0, "final": 2},
            },
            {"id": "sc", "type": "scope", "x": 100, "y": 0, "w": 120, "h": 80},
        ],
        [{"from": "s", "fromPort": 0, "to": "sc", "toPort": 0}],
    )
    res = g.simulate(duration=2.0, dt=0.5, method="euler")
    y = res["sc"]
    # atualização simultânea: scope vê a saída do passo anterior (1 passo de atraso)
    assert y[0] == 0.0
    assert y[2] == 0.0  # t=1.0 ainda com o valor antigo
    assert y[3] == 2.0
    assert y[-1] == 2.0


def test_cadeia_tem_um_passo_de_atraso_por_bloco():
    """step -> gain -> scope: 2 passos de atraso (sincronia total do JS)."""
    g = make(
        [
            {
                "id": "s",
                "type": "step",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"time": 0, "initial": 0, "final": 1},
            },
            {
                "id": "g1",
                "type": "gain",
                "x": 100,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"k": 3},
            },
            {"id": "sc", "type": "scope", "x": 200, "y": 0, "w": 120, "h": 80},
        ],
        [
            {"from": "s", "fromPort": 0, "to": "g1", "toPort": 0},
            {"from": "g1", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    y = g.simulate(duration=1.0, dt=0.1, method="euler")["sc"]
    assert y[0] == 0.0 and y[1] == 0.0
    assert y[2] == 3.0  # 2 passos depois


def test_sum_signs():
    g = make(
        [
            {
                "id": "c",
                "type": "constant",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"value": 5},
            },
            {
                "id": "s",
                "type": "sum",
                "x": 100,
                "y": 0,
                "w": 72,
                "h": 56,
                "signs": "+-",
            },
            {"id": "sc", "type": "scope", "x": 200, "y": 0, "w": 120, "h": 80},
        ],
        [
            {"from": "c", "fromPort": 0, "to": "s", "toPort": 0},
            {"from": "s", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    y = g.simulate(duration=0.2, dt=0.01, method="euler")["sc"]
    assert y[-1] == 5.0  # segunda entrada não conectada = 0 -> 5 - 0


def test_integrador_euler():
    g = make(
        [
            {
                "id": "c",
                "type": "constant",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"value": 1},
            },
            {
                "id": "i",
                "type": "integrator",
                "x": 100,
                "y": 0,
                "w": 80,
                "h": 56,
                "params": {"initial": 0},
            },
            {"id": "sc", "type": "scope", "x": 200, "y": 0, "w": 120, "h": 80},
        ],
        [
            {"from": "c", "fromPort": 0, "to": "i", "toPort": 0},
            {"from": "i", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    res = g.simulate(duration=1.0, dt=0.1, method="euler", probes=["i"])
    # probe lê a saída direta do integrador (sem o atraso do scope)
    assert res["i"][-1] == pytest.approx(1.0)


def test_transfer_primeira_ordem_vs_analitico():
    g = make(
        [
            {
                "id": "s",
                "type": "step",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"time": 0, "initial": 0, "final": 1},
            },
            {
                "id": "tr",
                "type": "transfer",
                "x": 100,
                "y": 0,
                "w": 120,
                "h": 60,
                "num": [1],
                "den": [1, 1],
            },
            {"id": "sc", "type": "scope", "x": 200, "y": 0, "w": 120, "h": 80},
        ],
        [
            {"from": "s", "fromPort": 0, "to": "tr", "toPort": 0},
            {"from": "tr", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    res = g.simulate(duration=2.0, dt=0.001, method="euler")
    exact = 1 - math.exp(-2.0)
    assert res["sc"][-1] == pytest.approx(exact, abs=2e-3)


def test_pid_anti_windup():
    g = make(
        [
            {
                "id": "s",
                "type": "step",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"time": 0, "initial": 0, "final": 10},
            },
            {
                "id": "p",
                "type": "pid",
                "x": 100,
                "y": 0,
                "w": 80,
                "h": 60,
                "params": {"kp": 1, "ki": 10, "kd": 0, "min": -1, "max": 1},
            },
            {"id": "sc", "type": "scope", "x": 200, "y": 0, "w": 120, "h": 80},
        ],
        [
            {"from": "s", "fromPort": 0, "to": "p", "toPort": 0},
            {"from": "p", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    y = g.simulate(duration=2.0, dt=0.01, method="euler")["sc"]
    assert np.all(y <= 1.0 + 1e-12)  # nunca estoura a saturação


def test_saturation_e_transport_delay():
    g = make(
        [
            {
                "id": "s",
                "type": "step",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"time": 0, "initial": 0, "final": 5},
            },
            {
                "id": "sat",
                "type": "saturation",
                "x": 100,
                "y": 0,
                "w": 80,
                "h": 56,
                "params": {"min": -1, "max": 1},
            },
            {
                "id": "d",
                "type": "transport_delay",
                "x": 200,
                "y": 0,
                "w": 110,
                "h": 60,
                "params": {"delay": 0.5, "initial": 0},
            },
            {"id": "sc", "type": "scope", "x": 320, "y": 0, "w": 120, "h": 80},
        ],
        [
            {"from": "s", "fromPort": 0, "to": "sat", "toPort": 0},
            {"from": "sat", "fromPort": 0, "to": "d", "toPort": 0},
            {"from": "d", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    res = g.simulate(duration=1.5, dt=0.01, method="euler")
    t = res.t
    y = res["sc"]
    assert y[t < 0.45].max() == pytest.approx(0.0, abs=1e-9)
    assert y[-1] == pytest.approx(1.0)


def test_expression_blocos():
    g = make(
        [
            {
                "id": "e",
                "type": "expression",
                "x": 0,
                "y": 0,
                "w": 120,
                "h": 60,
                "params": {"expr": "a * t^2", "vars": "a=2", "inputs": 0},
            },
            {"id": "sc", "type": "scope", "x": 200, "y": 0, "w": 120, "h": 80},
        ],
        [{"from": "e", "fromPort": 0, "to": "sc", "toPort": 0}],
    )
    res = g.simulate(duration=1.0, dt=0.5, method="euler", probes=["e"])
    assert res["e"][-1] == pytest.approx(2.0 * 1.0**2)


def test_edicao_de_parametros_entre_simulacoes():
    g = make(
        [
            {
                "id": "c",
                "type": "constant",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"value": 1},
            },
            {
                "id": "g1",
                "type": "gain",
                "x": 100,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"k": 1},
            },
            {"id": "sc", "type": "scope", "x": 200, "y": 0, "w": 120, "h": 80},
        ],
        [
            {"from": "c", "fromPort": 0, "to": "g1", "toPort": 0},
            {"from": "g1", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    r1 = g.simulate(duration=0.5, dt=0.01)
    assert r1["sc"][-1] == pytest.approx(1.0)
    g.set_param("g1", k=7)
    r2 = g.simulate(duration=0.5, dt=0.01)
    assert r2["sc"][-1] == pytest.approx(7.0)


def test_rk2_uma_entrada_uma_saida():
    g = make(
        [
            {
                "id": "s",
                "type": "step",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"time": 0, "initial": 0, "final": 1},
            },
            {
                "id": "tr",
                "type": "transfer",
                "x": 100,
                "y": 0,
                "w": 120,
                "h": 60,
                "num": [1],
                "den": [1, 1],
            },
            {"id": "sc", "type": "scope", "x": 200, "y": 0, "w": 120, "h": 80},
        ],
        [
            {"from": "s", "fromPort": 0, "to": "tr", "toPort": 0},
            {"from": "tr", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    res = g.simulate(duration=2.0, dt=0.01, method="rk2", probes=["tr"])
    assert res["tr"][-1] == pytest.approx(1 - math.exp(-2), abs=5e-3)


def test_multi_scope_uma_serie_por_canal():
    g = make(
        [
            {
                "id": "c",
                "type": "constant",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "params": {"value": 2},
            },
            {
                "id": "ms",
                "type": "multi_scope",
                "x": 200,
                "y": 0,
                "w": 180,
                "h": 120,
                "params": {"inputs": 2},
            },
        ],
        [{"from": "c", "fromPort": 0, "to": "ms", "toPort": 0}],
    )
    res = g.simulate(duration=0.2, dt=0.01)
    assert res["ms.u0"][-1] == pytest.approx(2.0)
    assert res["ms.u1"][-1] == pytest.approx(0.0)
