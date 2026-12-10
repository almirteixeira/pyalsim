"""Round-trip fiel do JSON exportado pelo AlSim."""

import json

import pytest

from pyalsim import dumps, load, loads

SCHEMA = {
    "blocks": [
        {
            "id": "a1",
            "type": "step",
            "x": 100,
            "y": 80,
            "w": 72,
            "h": 56,
            "flipped": False,
            "params": {"time": 1, "initial": 0, "final": 1},
        },
        {
            "id": "c3",
            "type": "sum",
            "x": 180,
            "y": 80,
            "w": 72,
            "h": 56,
            "flipped": False,
            "signs": "+-",
        },
        {
            "id": "b2",
            "type": "transfer",
            "x": 260,
            "y": 80,
            "w": 120,
            "h": 60,
            "flipped": False,
            "num": [1],
            "den": [1, 1],
        },
        {
            "id": "p1",
            "type": "pid",
            "x": 300,
            "y": 200,
            "w": 80,
            "h": 60,
            "params": {"kp": 8, "ki": 4, "kd": 2, "min": None, "max": None},
        },
    ],
    "connections": [
        {
            "from": "a1",
            "fromPort": 0,
            "to": "c3",
            "toPort": 0,
            "waypoints": [{"x": 120, "y": 100}],
        },
    ],
}


def test_load_graph():
    g = loads(json.dumps(SCHEMA))
    assert set(g.blocks) == {"a1", "c3", "b2", "p1"}
    assert g.blocks["c3"].signs == "+-"
    assert g.blocks["b2"].num == [1]
    assert g.blocks["b2"].den == [1, 1]
    assert g.connections[0].waypoints == [{"x": 120, "y": 100}]


def test_roundtrip_preserva_tudo():
    g = loads(json.dumps(SCHEMA))
    out = json.loads(dumps(g))
    assert out == SCHEMA


def test_roundtrip_preserva_campos_desconhecidos():
    d = {
        "blocks": [
            {
                "id": "x",
                "type": "step",
                "x": 0,
                "y": 0,
                "w": 72,
                "h": 56,
                "futuro_campo": 42,
            }
        ],
        "connections": [],
    }
    out = json.loads(dumps(loads(json.dumps(d))))
    assert out["blocks"][0]["futuro_campo"] == 42


def test_nan_vira_null_no_save():
    g = loads(
        json.dumps(
            {
                "blocks": [
                    {
                        "id": "p1",
                        "type": "pid",
                        "x": 0,
                        "y": 0,
                        "w": 80,
                        "h": 60,
                        "params": {"kp": 1, "min": None, "max": None},
                    }
                ],
                "connections": [],
            }
        )
    )
    g.blocks["p1"].params["min"] = float("nan")
    out = json.loads(dumps(g))
    assert out["blocks"][0]["params"]["min"] is None


def test_save_load_arquivo(tmp_path):
    p = tmp_path / "g.json"
    g = loads(json.dumps(SCHEMA))
    from pyalsim import save

    save(g, p)
    g2 = load(p)
    assert g2.to_desc() == g.to_desc()


def test_json_invalido():
    with pytest.raises(ValueError):
        loads(json.dumps({"nope": 1}))
