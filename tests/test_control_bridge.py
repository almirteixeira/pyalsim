"""Ponte python-control: API completa (step/initial/nyquist) e portas nomeadas."""

import numpy as np
import pytest

control = pytest.importorskip("control")

from pyalsim import Graph


def make(blocks, connections):
    return Graph.from_desc({"blocks": blocks, "connections": connections})


# step -> transfer -> scope(y) : 1 entrada, 1 saída, 1 estado
MALHA = (
    [
        {
            "id": "s1",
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
        {
            "id": "sc",
            "type": "scope",
            "x": 220,
            "y": 0,
            "w": 120,
            "h": 80,
            "params": {"name": "y"},
        },
    ],
    [
        {"from": "s1", "fromPort": 0, "to": "tr", "toPort": 0},
        {"from": "tr", "fromPort": 0, "to": "sc", "toPort": 0},
    ],
)


def yfinal(resp) -> float:
    return float(np.squeeze(resp.outputs)[..., -1])


def test_portas_nomeadas():
    g = make(*MALHA)
    sys = g.to_control()
    assert list(sys.input_labels) == ["s1"]
    assert list(sys.output_labels) == ["y"]
    assert list(sys.state_labels) == ["tr.x1"]


def test_step_response_compat():
    g = make(*MALHA)
    sys = g.to_control()
    resp = control.step_response(sys)
    assert yfinal(resp) == pytest.approx(1.0, abs=2e-2)


def test_initial_response_compat():
    g = make(*MALHA)
    sys = g.to_control()
    resp = control.initial_response(sys, X0=[1.0])
    assert float(np.squeeze(resp.outputs)[0]) == pytest.approx(1.0)


def test_nyquist_bode_compat():
    g = make(*MALHA)
    sys = g.to_control()
    control.nyquist(sys)
    control.bode_plot(sys)
    control.pole_zero_map(sys)


def test_feedback_compat():
    g = make(*MALHA)
    sys = g.to_control()
    cl = control.feedback(sys)  # 1/(s+1) realimentado -> 1/(s+2), CC = 0.5
    resp = control.step_response(cl)
    assert yfinal(resp) == pytest.approx(0.5, abs=2e-2)


def test_state_names_ordem_deterministica():
    g = make(
        [
            {
                "id": "a",
                "type": "integrator",
                "x": 0,
                "y": 0,
                "w": 80,
                "h": 56,
                "params": {"initial": 0},
            },
            {
                "id": "b",
                "type": "transfer",
                "x": 100,
                "y": 0,
                "w": 120,
                "h": 60,
                "num": [1],
                "den": [1, 2, 1],
            },
            {
                "id": "c",
                "type": "sum",
                "x": 200,
                "y": 0,
                "w": 72,
                "h": 56,
                "signs": "+-",
            },
            {"id": "sc", "type": "scope", "x": 300, "y": 0, "w": 120, "h": 80},
        ],
        [
            {"from": "a", "fromPort": 0, "to": "c", "toPort": 0},
            {"from": "b", "fromPort": 0, "to": "c", "toPort": 1},
            {"from": "c", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    assert g.state_names() == ["a.x1", "b.x1", "b.x2"]
    sys = g.to_control()
    assert list(sys.state_labels) == ["a.x1", "b.x1", "b.x2"]
    # sistema autônomo (sem fontes): initial_response(X0) funciona direto
    resp = control.initial_response(sys, T=np.linspace(0, 1, 20), X0=[1.0, 0.0, 0.0])
    assert float(np.squeeze(resp.outputs)[0]) == pytest.approx(1.0)


def test_nao_linear_vira_iosystem():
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
                "id": "sat",
                "type": "saturation",
                "x": 100,
                "y": 0,
                "w": 80,
                "h": 56,
                "params": {"min": -0.5, "max": 0.5},
            },
            {
                "id": "sc",
                "type": "scope",
                "x": 200,
                "y": 0,
                "w": 120,
                "h": 80,
                "params": {"name": "y"},
            },
        ],
        [
            {"from": "s", "fromPort": 0, "to": "sat", "toPort": 0},
            {"from": "sat", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    sys = g.to_control()
    assert not isinstance(sys, control.StateSpace)
    T = np.linspace(0, 1, 50)
    resp = control.input_output_response(sys, timepts=T, inputs=np.ones_like(T))
    assert float(np.squeeze(resp.outputs)[-1]) == pytest.approx(0.5, abs=1e-6)


def test_transport_delay_exige_pade():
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
                "id": "d",
                "type": "transport_delay",
                "x": 100,
                "y": 0,
                "w": 110,
                "h": 60,
                "params": {"delay": 0.5, "initial": 0},
            },
            {"id": "sc", "type": "scope", "x": 220, "y": 0, "w": 120, "h": 80},
        ],
        [
            {"from": "s", "fromPort": 0, "to": "d", "toPort": 0},
            {"from": "d", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    with pytest.raises(ValueError, match="pade"):
        g.to_control()
    sys = g.to_control(pade=3)
    assert sys.nstates >= 3


def test_forced_response_vs_simulate_euler():
    g = make(*MALHA)
    res_euler = g.simulate(duration=1.0, dt=0.001, method="euler")
    res_ctl = g.simulate(duration=1.0, dt=0.001, method="control")
    assert float(res_ctl["y"][-1]) == pytest.approx(1 - np.exp(-1), abs=1e-3)
    assert float(res_euler["y"][-1]) == pytest.approx(float(res_ctl["y"][-1]), abs=5e-3)


def test_entradas_nomeadas_multiplas():
    g = make(
        [
            {
                "id": "ref",
                "type": "inflag",
                "x": 0,
                "y": 0,
                "w": 60,
                "h": 56,
                "params": {"name": "ref"},
            },
            {
                "id": "pert",
                "type": "inflag",
                "x": 0,
                "y": 100,
                "w": 60,
                "h": 56,
                "params": {"name": "pert"},
            },
            {
                "id": "s1",
                "type": "sum",
                "x": 120,
                "y": 0,
                "w": 72,
                "h": 56,
                "signs": "+-",
            },
            {
                "id": "sc",
                "type": "scope",
                "x": 240,
                "y": 0,
                "w": 120,
                "h": 80,
                "params": {"name": "y"},
            },
        ],
        [
            {"from": "ref", "fromPort": 0, "to": "s1", "toPort": 0},
            {"from": "pert", "fromPort": 0, "to": "s1", "toPort": 1},
            {"from": "s1", "fromPort": 0, "to": "sc", "toPort": 0},
        ],
    )
    sys = g.to_control()
    assert sorted(sys.input_labels) == ["pert", "ref"]
    assert list(sys.output_labels) == ["y"]
    resp = control.forced_response(
        sys, T=np.linspace(0, 1, 10), U=np.vstack([np.ones(10), 0.25 * np.ones(10)])
    )
    assert float(np.squeeze(resp.outputs)[-1]) == pytest.approx(0.75)
